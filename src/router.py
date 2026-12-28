"""Pure-Python request validation, routing, and cache-header helpers for South America Weather Worker.

Kept free of runtime-only imports (`workers`) so every route rule, cache policy,
ETag check, and key sanitization path can be unit-tested in standard Python.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MODEL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,31}$")
RUN_KEY_RE = re.compile(
    r"^runs/[a-z0-9][a-z0-9-]{1,31}/[0-9]{8}T[0-9]{2}Z/"
    r"(?:manifest\.json|r[34]/(?:grid\.bin|step-[0-9]{3}\.bin))$"
)
LATEST_KEY_RE = re.compile(r"^latest/[a-z0-9][a-z0-9-]{1,31}/manifest\.json$")

MODELS_CATALOG = [
    {
        "id": "ecmwf-ifs",
        "name": "ECMWF IFS 0.25°",
        "provider": "ECMWF Open Data (CC BY 4.0)",
        "mode": "forecast",
        "status": "active",
        "resolutions_h3": [3, 4],
        "horizon_hours": 120,
        "step_hours": 6,
    },
    {
        "id": "weathernext-3",
        "name": "WeatherNext 3",
        "provider": "Google DeepMind",
        "mode": "forecast",
        "status": "planned",
        "resolutions_h3": [3, 4],
        "horizon_hours": 240,
        "step_hours": 6,
    },
    {
        "id": "nowcast-sa",
        "name": "South America Nowcast",
        "provider": "Radar / Satellite Blend",
        "mode": "nowcast",
        "status": "planned",
        "resolutions_h3": [4, 5],
        "horizon_hours": 6,
        "step_hours": 1,
    },
]


@dataclass(frozen=True, slots=True)
class RouteMatch:
    kind: str  # "health" | "models" | "object" | "asset" | "bad_request" | "not_found"
    key: str | None = None
    message: str | None = None


def is_valid_object_key(key: str) -> bool:
    """Strictly allow only canonical forecast run or latest manifest R2 keys."""
    if not key or ".." in key or key.startswith("/"):
        return False
    return bool(RUN_KEY_RE.match(key) or LATEST_KEY_RE.match(key))


def resolve_route(path: str, default_model: str = "ecmwf-ifs") -> RouteMatch:
    """Map an incoming URL path to an API route or static asset pass-through."""
    if not path.startswith("/api/"):
        return RouteMatch(kind="asset")

    if path == "/api/v1/health":
        return RouteMatch(kind="health")

    if path == "/api/v1/models":
        return RouteMatch(kind="models")

    if path == "/api/v1/latest":
        model = default_model if MODEL_ID_RE.match(default_model) else "ecmwf-ifs"
        return RouteMatch(kind="object", key=f"latest/{model}/manifest.json")

    if path.startswith("/api/v1/models/") and path.endswith("/latest"):
        model = path[len("/api/v1/models/") : -len("/latest")]
        if not MODEL_ID_RE.match(model):
            return RouteMatch(kind="bad_request", message="Invalid model identifier")
        return RouteMatch(kind="object", key=f"latest/{model}/manifest.json")

    if path.startswith("/api/v1/data/"):
        key = path[len("/api/v1/data/") :]
        if not is_valid_object_key(key):
            return RouteMatch(kind="bad_request", message="Invalid forecast data key")
        return RouteMatch(kind="object", key=key)

    return RouteMatch(kind="not_found", message="Unknown API endpoint")


def object_headers(key: str, etag: str | None = None, source: str = "r2") -> dict[str, str]:
    """Compute Content-Type, Cache-Control, and security headers for an R2/asset object."""
    is_json = key.endswith(".json")
    is_immutable = key.startswith("runs/") and key.endswith(".bin")
    headers = {
        "Content-Type": "application/json; charset=utf-8" if is_json else "application/octet-stream",
        "Cache-Control": (
            "public, max-age=31536000, immutable"
            if is_immutable
            else "public, max-age=300, stale-while-revalidate=3600"
        ),
        "X-Content-Type-Options": "nosniff",
        "Vary": "Accept-Encoding",
        "X-Weather-Source": source,
    }
    if etag:
        headers["ETag"] = etag
    return headers


def etag_matches(if_none_match: str | None, etag: str | None) -> bool:
    """Check whether an If-None-Match header matches the object's ETag."""
    if not if_none_match or not etag:
        return False
    norm_etag = etag.strip().removeprefix("W/").strip('"')
    for candidate in if_none_match.split(","):
        token = candidate.strip()
        if token == "*":
            return True
        if token.removeprefix("W/").strip('"') == norm_etag:
            return True
    return False
