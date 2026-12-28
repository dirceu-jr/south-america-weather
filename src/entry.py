"""South America Weather Cloudflare Python Worker (no FastAPI).

Serves:
  - /api/v1/health                -> Worker & binding status
  - /api/v1/models                -> Active & roadmap forecast/nowcast models
  - /api/v1/latest                -> Latest manifest for DEFAULT_MODEL
  - /api/v1/models/<id>/latest    -> Latest manifest for a specific model
  - /api/v1/data/<key>            -> Streaming immutable H3 binary grids/frames from R2
  - /*                            -> Static frontend via Cloudflare Workers Assets
"""

from __future__ import annotations

import json
from urllib.parse import urlparse

from workers import Request, Response, WorkerEntrypoint

from router import MODELS_CATALOG, etag_matches, object_headers, resolve_route


def _log(level: str, message: str, **fields: object) -> None:
    payload = {"level": level, "message": message, **fields}
    print(json.dumps(payload, separators=(",", ":")))


def _json_response(data: object, status: int = 200, cache_control: str = "no-cache") -> Response:
    return Response(
        json.dumps(data, separators=(",", ":")),
        status=status,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": cache_control,
            "X-Content-Type-Options": "nosniff",
        },
    )


class Default(WorkerEntrypoint):
    """Main Cloudflare Python Worker entrypoint."""

    async def fetch(self, request):
        url = urlparse(request.url)
        path = url.path
        method = request.method.upper()

        default_model = getattr(self.env, "DEFAULT_MODEL", "ecmwf-ifs") or "ecmwf-ifs"
        match = resolve_route(path, default_model=default_model)

        if match.kind == "asset":
            return await self.env.ASSETS.fetch(request)

        if method not in ("GET", "HEAD"):
            return Response(
                json.dumps({"error": "Method not allowed"}),
                status=405,
                headers={
                    "Allow": "GET, HEAD",
                    "Content-Type": "application/json; charset=utf-8",
                },
            )

        if match.kind == "bad_request":
            return _json_response({"error": match.message}, status=400)

        if match.kind == "not_found":
            return _json_response({"error": match.message}, status=404)

        if match.kind == "health":
            has_bucket = getattr(self.env, "WEATHER_BUCKET", None) is not None
            return _json_response(
                {
                    "ok": True,
                    "service": "south-america-weather",
                    "default_model": default_model,
                    "r2_bound": has_bucket,
                },
                cache_control="no-cache",
            )

        if match.kind == "models":
            return _json_response(
                {"models": MODELS_CATALOG, "default_model": default_model},
                cache_control="public, max-age=3600",
            )

        if match.kind == "object" and match.key:
            return await self._serve_forecast_object(request, match.key, method)

        return _json_response({"error": "Not found"}, status=404)

    async def _serve_forecast_object(self, request, key: str, method: str):
        if_none_match = request.headers.get("if-none-match")
        bucket = getattr(self.env, "WEATHER_BUCKET", None)

        if bucket is not None:
            try:
                obj = await bucket.head(key) if method == "HEAD" else await bucket.get(key)
            except Exception as exc:
                _log("error", "r2_read_failed", key=key, error=str(exc))
                return _json_response({"error": "Storage read error"}, status=502)

            if obj is not None:
                etag = getattr(obj, "httpEtag", None)
                headers = object_headers(key, etag=etag, source="r2")
                if etag_matches(if_none_match, etag):
                    return Response(None, status=304, headers=headers)
                if method == "HEAD":
                    return Response(None, status=200, headers=headers)
                # Stream R2 object body directly without buffering in Worker memory
                return Response(obj.body, status=200, headers=headers)

        # Optional fallback to bundled sample dataset in static assets for local dev / cold start
        allow_fallback = str(getattr(self.env, "ALLOW_SAMPLE_FALLBACK", "true")).lower() == "true"
        if allow_fallback and getattr(self.env, "ASSETS", None) is not None:
            asset_req = Request(f"https://assets.local/data/{key}", method=method)
            asset_res = await self.env.ASSETS.fetch(asset_req)
            if asset_res.status == 200:
                headers = object_headers(key, etag=asset_res.headers.get("etag"), source="sample-assets")
                if etag_matches(if_none_match, headers.get("ETag")):
                    return Response(None, status=304, headers=headers)
                if method == "HEAD":
                    return Response(None, status=200, headers=headers)
                return Response(asset_res.body, status=200, headers=headers)

        _log("warn", "forecast_object_not_found", key=key)
        return _json_response({"error": "Forecast data not found", "key": key}, status=404)
