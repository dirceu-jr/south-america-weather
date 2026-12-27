"""Unit tests for the Cloudflare Python Worker routing, security, and caching helpers."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow importing pure-Python Worker router directly from src/
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from router import etag_matches, is_valid_object_key, object_headers, resolve_route


def test_resolve_api_and_asset_routes():
    assert resolve_route("/").kind == "asset"
    assert resolve_route("/js/app.js").kind == "asset"
    assert resolve_route("/api/v1/health").kind == "health"
    assert resolve_route("/api/v1/models").kind == "models"

    latest = resolve_route("/api/v1/latest")
    assert latest.kind == "object"
    assert latest.key == "latest/ecmwf-ifs/manifest.json"

    model_latest = resolve_route("/api/v1/models/weathernext-3/latest")
    assert model_latest.kind == "object"
    assert model_latest.key == "latest/weathernext-3/manifest.json"

    grid = resolve_route("/api/v1/data/runs/ecmwf-ifs/20261227T00Z/r3/grid.bin")
    assert grid.kind == "object"
    assert grid.key == "runs/ecmwf-ifs/20261227T00Z/r3/grid.bin"

    frame = resolve_route("/api/v1/data/runs/ecmwf-ifs/20261227T00Z/r4/step-120.bin")
    assert frame.kind == "object"
    assert frame.key == "runs/ecmwf-ifs/20261227T00Z/r4/step-120.bin"


def test_rejects_path_traversal_and_invalid_keys():
    bad_keys = [
        "../secret.json",
        "runs/ecmwf-ifs/../../etc/passwd",
        "/runs/ecmwf-ifs/20261227T00Z/r3/grid.bin",
        "runs/ecmwf-ifs/20261227T00Z/r9/grid.bin",
        "runs/ecmwf-ifs/20261227T00Z/r3/evil.js",
        "latest/BAD_UPPER/manifest.json",
    ]
    for key in bad_keys:
        assert not is_valid_object_key(key), f"Should reject {key}"
        assert resolve_route(f"/api/v1/data/{key}").kind == "bad_request"


def test_cache_headers_and_etag_matching():
    bin_headers = object_headers("runs/ecmwf-ifs/20261227T00Z/r3/step-006.bin", etag='"abc123"')
    assert bin_headers["Content-Type"] == "application/octet-stream"
    assert "immutable" in bin_headers["Cache-Control"]
    assert bin_headers["ETag"] == '"abc123"'

    manifest_headers = object_headers("latest/ecmwf-ifs/manifest.json", etag='"m1"')
    assert manifest_headers["Content-Type"] == "application/json; charset=utf-8"
    assert "stale-while-revalidate" in manifest_headers["Cache-Control"]

    assert etag_matches('"abc123"', '"abc123"')
    assert etag_matches('W/"abc123"', '"abc123"')
    assert etag_matches('"other", "abc123"', '"abc123"')
    assert etag_matches("*", '"abc123"')
    assert not etag_matches('"nope"', '"abc123"')
    assert not etag_matches(None, '"abc123"')
