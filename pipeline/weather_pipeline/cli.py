"""CLI for building South America Weather H3 forecast artifacts and uploading to R2."""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import logging
from pathlib import Path

from weather_pipeline.ecmwf import fetch_ecmwf_ifs_frames
from weather_pipeline.format import WeatherFrame, encode_frame, encode_grid
from weather_pipeline.r2_upload import upload_directory_to_r2
from weather_pipeline.region import SA_BOUNDS, SouthAmericaGrids, build_south_america_grids
from weather_pipeline.synthetic import generate_synthetic_frames

LOGGER = logging.getLogger(__name__)

# 5-day forecast in 6-hour steps (20 steps: +6h to +120h)
DEFAULT_STEPS = list(range(6, 121, 6))


def write_forecast_bundle(
    output_dir: Path,
    grids: SouthAmericaGrids,
    run_dt: dt.datetime,
    frames_by_res: dict[int, list[WeatherFrame]],
    model_id: str = "ecmwf-ifs",
    source_label: str = "ECMWF IFS 0.25° Open Data",
    is_synthetic: bool = False,
) -> Path:
    """Write WLG1 grids, WLF1 frames, and latest/manifest.json to output_dir."""
    run_id = run_dt.strftime("%Y%m%dT%HZ")
    run_rel_prefix = f"runs/{model_id}/{run_id}"
    run_dir = output_dir / run_rel_prefix
    run_dir.mkdir(parents=True, exist_ok=True)

    resolutions_meta: dict[str, dict] = {}
    steps = [f.step_hours for f in frames_by_res[3]]

    for res, grid in ((3, grids.r3), (4, grids.r4)):
        res_dir = run_dir / f"r{res}"
        res_dir.mkdir(parents=True, exist_ok=True)

        grid_bytes = encode_grid(res, grid.cells_int)
        grid_path = res_dir / "grid.bin"
        grid_path.write_bytes(grid_bytes)

        frame_sizes: list[int] = []
        frame_gz_sizes: list[int] = []
        for frame in frames_by_res[res]:
            frame_bytes = encode_frame(frame)
            frame_path = res_dir / f"step-{frame.step_hours:03d}.bin"
            frame_path.write_bytes(frame_bytes)
            frame_sizes.append(len(frame_bytes))
            frame_gz_sizes.append(len(gzip.compress(frame_bytes, compresslevel=6)))

        resolutions_meta[str(res)] = {
            "cells": len(grid.cells_int),
            "grid_path": f"{run_rel_prefix}/r{res}/grid.bin",
            "grid_bytes": len(grid_bytes),
            "grid_gzip_bytes": len(gzip.compress(grid_bytes, compresslevel=6)),
            "step_template": f"{run_rel_prefix}/r{res}/step-{{step:03d}}.bin",
            "avg_frame_bytes": int(sum(frame_sizes) / len(frame_sizes)) if frame_sizes else 0,
            "avg_frame_gzip_bytes": int(sum(frame_gz_sizes) / len(frame_gz_sizes)) if frame_gz_sizes else 0,
        }

    manifest = {
        "schema_version": 1,
        "model": model_id,
        "mode": "forecast",
        "source": source_label,
        "synthetic": is_synthetic,
        "native_resolution_deg": 0.25,
        "run_id": run_id,
        "run_time": run_dt.isoformat().replace("+00:00", "Z"),
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "region": {
            "name": "South America",
            "bounds": list(SA_BOUNDS),  # [south, west, north, east]
        },
        "steps": steps,
        "step_interval_hours": 6,
        "resolutions": resolutions_meta,
        "variables": {
            "t2m": {"label": "Temperature", "unit": "°C", "scale": 10},
            "tp": {"label": "Precipitation (6h)", "unit": "mm", "scale": 10},
            "wind": {"label": "Wind (10m)", "unit": "km/h", "scale": 10},
        },
        "roadmap_models": [
            {"id": "ecmwf-ifs", "label": "ECMWF IFS 0.25°", "mode": "forecast", "status": "active"},
            {"id": "weathernext-3", "label": "WeatherNext 3", "mode": "forecast", "status": "planned"},
            {"id": "nowcast-sa", "label": "South America Nowcast", "mode": "nowcast", "status": "planned"},
        ],
    }

    manifest_json = json.dumps(manifest, separators=(",", ":")) + "\n"
    latest_dir = output_dir / "latest" / model_id
    latest_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = latest_dir / "manifest.json"
    manifest_path.write_text(manifest_json, encoding="utf-8")

    # Also store an immutable copy inside the run directory
    (run_dir / "manifest.json").write_text(manifest_json, encoding="utf-8")
    return manifest_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="South America Weather ECMWF IFS -> H3 ingestion CLI")
    parser.add_argument(
        "--source",
        choices=("ecmwf", "synthetic"),
        default="ecmwf",
        help="Data source: 'ecmwf' (live ECMWF IFS Open Data) or 'synthetic' (local dev sample)",
    )
    parser.add_argument(
        "--ecmwf-mirror",
        choices=("ecmwf", "aws", "azure", "google"),
        default="ecmwf",
        help="ECMWF Open Data mirror when --source=ecmwf",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="Directory to write generated manifest and H3 binaries",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("pipeline/.cache"),
        help="Temporary directory for downloaded GRIB2 files",
    )
    parser.add_argument(
        "--steps",
        type=str,
        default=",".join(str(s) for s in DEFAULT_STEPS),
        help="Comma-separated forecast step hours (default: 6,12,...,120)",
    )
    parser.add_argument("--date", type=str, default=None, help="Optional ECMWF run date YYYY-MM-DD")
    parser.add_argument("--time", type=int, default=None, choices=(0, 6, 12, 18), help="Optional ECMWF cycle UTC")
    parser.add_argument("--upload-r2", action="store_true", help="Upload output directory to Cloudflare R2")
    parser.add_argument("--r2-bucket", type=str, default="south-america-weather-data", help="Cloudflare R2 bucket name")
    parser.add_argument("--keep-runs", type=int, default=5, help="Number of historical runs to retain in R2")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    steps = [int(s.strip()) for s in args.steps.split(",") if s.strip()]

    LOGGER.info("Building South America H3 grids (res 3 & res 4)...")
    grids = build_south_america_grids()
    LOGGER.info("Grid ready: r3=%d cells, r4=%d cells", len(grids.r3.cells_int), len(grids.r4.cells_int))

    if args.source == "synthetic":
        run_dt, frames_by_res = generate_synthetic_frames(grids, steps)
        source_label = "Synthetic South America Sample (ECMWF IFS schema)"
        is_synthetic = True
    else:
        run_dt, frames_by_res = fetch_ecmwf_ifs_frames(
            grids=grids,
            steps=steps,
            cache_dir=args.cache_dir,
            source=args.ecmwf_mirror,
            run_date=args.date,
            run_time=args.time,
        )
        source_label = f"ECMWF IFS 0.25° Open Data ({args.ecmwf_mirror})"
        is_synthetic = False

    manifest_path = write_forecast_bundle(
        output_dir=args.output_dir,
        grids=grids,
        run_dt=run_dt,
        frames_by_res=frames_by_res,
        source_label=source_label,
        is_synthetic=is_synthetic,
    )
    LOGGER.info("Wrote forecast bundle manifest to %s", manifest_path)

    if args.upload_r2:
        count = upload_directory_to_r2(
            output_dir=args.output_dir,
            bucket_name=args.r2_bucket,
            keep_runs=args.keep_runs,
        )
        LOGGER.info("Uploaded %d objects to R2 bucket %s", count, args.r2_bucket)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
