"""ECMWF IFS Open Data (0.25°) fetcher and GRIB2 -> H3 processor."""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

import numpy as np

from weather_pipeline.format import WeatherFrame
from weather_pipeline.region import (
    SouthAmericaGrids,
    bilinear_sample_regular_grid,
    rollup_r4_to_r3,
)

LOGGER = logging.getLogger(__name__)

# ECMWF IFS Open Data parameters:
# 2t  = 2-metre temperature (K)
# tp  = Total precipitation accumulated from step 0 (m)
# 10u = 10-metre U wind component (m/s)
# 10v = 10-metre V wind component (m/s)
ECMWF_PARAMS = ["2t", "tp", "10u", "10v"]


def _extract_var_2d(datasets: list, short_names: tuple[str, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Find a variable across cfgrib hypercube datasets and return (values_2d, lats, lons)."""
    for ds in datasets:
        for name in short_names:
            if name in ds.data_vars:
                da = ds[name].squeeze()
                lats = ds["latitude"].values
                lons = ds["longitude"].values
                return da.values, lats, lons
    available = [list(ds.data_vars) for ds in datasets]
    raise KeyError(f"None of {short_names} found in GRIB2 datasets. Available: {available}")


def fetch_ecmwf_ifs_frames(
    grids: SouthAmericaGrids,
    steps: list[int],
    cache_dir: Path,
    source: str = "ecmwf",
    run_date: str | None = None,
    run_time: int | None = None,
) -> tuple[dt.datetime, dict[int, list[WeatherFrame]]]:
    """Download ECMWF IFS 0.25° GRIB2 files and aggregate to South America H3 res 3 & 4.

    Returns (run_datetime_utc, {3: [WeatherFrame...], 4: [WeatherFrame...]}).
    """
    try:
        import cfgrib
        from ecmwf.opendata import Client
    except ImportError as exc:
        raise RuntimeError(
            "ECMWF dependencies not installed. Run `uv sync --extra ecmwf` inside pipeline/ "
            "and ensure libeccodes is installed on the host."
        ) from exc

    cache_dir.mkdir(parents=True, exist_ok=True)
    client = Client(source=source, model="ifs", resol="0p25")

    # Ensure step 0 is fetched if we need incremental precipitation from step 0 -> first step,
    # and include every preceding step for exact 6-hour accumulation differences.
    sorted_steps = sorted(steps)
    prev_tp_r4: np.ndarray | None = None
    run_dt: dt.datetime | None = None

    frames_r4: list[WeatherFrame] = []
    frames_r3: list[WeatherFrame] = []

    for step in sorted_steps:
        grib_path = cache_dir / f"ifs_0p25_step_{step:03d}.grib2"
        req: dict = {
            "type": "fc",
            "step": step,
            "param": ECMWF_PARAMS,
            "target": str(grib_path),
        }
        if run_date is not None:
            req["date"] = run_date
        if run_time is not None:
            req["time"] = run_time

        LOGGER.info("Retrieving ECMWF IFS 0.25° step=%dh -> %s", step, grib_path)
        result = client.retrieve(**req)

        if run_dt is None and getattr(result, "datetime", None) is not None:
            dt_val = result.datetime
            run_dt = dt_val if dt_val.tzinfo else dt_val.replace(tzinfo=dt.timezone.utc)

        datasets = cfgrib.open_datasets(str(grib_path), backend_kwargs={"indexpath": ""})
        try:
            if run_dt is None and datasets:
                time_val = datasets[0]["time"].values
                run_dt = dt.datetime.utcfromtimestamp(
                    np.datetime64(time_val, "s").astype(int)
                ).replace(tzinfo=dt.timezone.utc)

            t2m_k, lats, lons = _extract_var_2d(datasets, ("t2m", "2t"))
            tp_m, _, _ = _extract_var_2d(datasets, ("tp",))
            u10, _, _ = _extract_var_2d(datasets, ("u10", "10u"))
            v10, _, _ = _extract_var_2d(datasets, ("v10", "10v"))
        finally:
            for ds in datasets:
                ds.close()

        t2m_r4 = bilinear_sample_regular_grid(t2m_k - 273.15, lats, lons, grids.r4.lats, grids.r4.lons)
        tp_cum_mm_r4 = bilinear_sample_regular_grid(tp_m * 1000.0, lats, lons, grids.r4.lats, grids.r4.lons)
        u10_r4 = bilinear_sample_regular_grid(u10, lats, lons, grids.r4.lats, grids.r4.lons)
        v10_r4 = bilinear_sample_regular_grid(v10, lats, lons, grids.r4.lats, grids.r4.lons)

        # ECMWF `tp` is cumulative since step 0. Convert to per-step incremental rain (mm).
        if prev_tp_r4 is None:
            tp_inc_r4 = np.maximum(0.0, tp_cum_mm_r4).astype(np.float32)
        else:
            tp_inc_r4 = np.maximum(0.0, tp_cum_mm_r4 - prev_tp_r4).astype(np.float32)
        prev_tp_r4 = tp_cum_mm_r4

        frame_r4 = WeatherFrame(
            resolution=4,
            step_hours=step,
            t2m_c=t2m_r4,
            tp_mm=tp_inc_r4,
            u10_ms=u10_r4,
            v10_ms=v10_r4,
        )
        frames_r4.append(frame_r4)

        frame_r3 = WeatherFrame(
            resolution=3,
            step_hours=step,
            t2m_c=rollup_r4_to_r3(t2m_r4, grids.r4_to_r3_idx, len(grids.r3.cells_int)),
            tp_mm=rollup_r4_to_r3(tp_inc_r4, grids.r4_to_r3_idx, len(grids.r3.cells_int)),
            u10_ms=rollup_r4_to_r3(u10_r4, grids.r4_to_r3_idx, len(grids.r3.cells_int)),
            v10_ms=rollup_r4_to_r3(v10_r4, grids.r4_to_r3_idx, len(grids.r3.cells_int)),
        )
        frames_r3.append(frame_r3)

        # Remove GRIB2 file immediately after parsing to keep GitHub Actions disk usage low
        grib_path.unlink(missing_ok=True)

    if run_dt is None:
        now = dt.datetime.now(dt.timezone.utc)
        run_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)

    return run_dt, {3: frames_r3, 4: frames_r4}
