"""Integration tests for South America H3 grids, bilinear sampling, and bundle size."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from weather_pipeline.cli import write_forecast_bundle
from weather_pipeline.region import bilinear_sample_regular_grid, build_south_america_grids
from weather_pipeline.synthetic import generate_synthetic_frames


def test_bilinear_sample_matches_linear_field():
    lats = np.array([-20.0, -19.0, -18.0])
    lons = np.array([290.0, 291.0, 292.0])  # [0, 360) ECMWF convention = -70, -69, -68
    grid_lon, grid_lat = np.meshgrid(lons, lats)
    field = 2.0 * grid_lat + 0.5 * grid_lon

    sample = bilinear_sample_regular_grid(
        field,
        lats,
        lons,
        target_lats=np.array([-19.5, -18.25]),
        target_lons=np.array([-69.5, -68.5]),
    )
    expected = np.array([2.0 * -19.5 + 0.5 * 290.5, 2.0 * -18.25 + 0.5 * 291.5], dtype=np.float32)
    np.testing.assert_allclose(sample, expected, atol=1e-4)


def test_synthetic_bundle_end_to_end_and_bandwidth_budget(tmp_path: Path):
    grids = build_south_america_grids()
    assert 1_000 < len(grids.r3.cells_int) < 3_000
    assert 7_000 < len(grids.r4.cells_int) < 20_000

    steps = [6, 12, 18]
    run_dt, frames_by_res = generate_synthetic_frames(grids, steps)
    manifest_path = write_forecast_bundle(
        output_dir=tmp_path,
        grids=grids,
        run_dt=run_dt,
        frames_by_res=frames_by_res,
        is_synthetic=True,
    )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["model"] == "ecmwf-ifs"
    assert manifest["steps"] == steps
    assert manifest["resolutions"]["3"]["cells"] == len(grids.r3.cells_int)
    assert manifest["resolutions"]["4"]["cells"] == len(grids.r4.cells_int)

    # Low-bandwidth guarantee: initial r3 grid + first r3 frame should stay well under 30 KB gzipped!
    r3_meta = manifest["resolutions"]["3"]
    assert r3_meta["grid_gzip_bytes"] < 15_000
    assert r3_meta["avg_frame_gzip_bytes"] < 15_000

    # Verify all referenced files exist
    for res_key in ("3", "4"):
        meta = manifest["resolutions"][res_key]
        assert (tmp_path / meta["grid_path"]).is_file()
        for step in steps:
            rel = meta["step_template"].replace("{step:03d}", f"{step:03d}")
            assert (tmp_path / rel).is_file()
