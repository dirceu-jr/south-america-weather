# Weather Lite

Low-bandwidth, fast-loading South America weather forecast web application powered by **ECMWF IFS 0.25° Open Data**, **Uber H3** (resolutions 3 & 4), **Leaflet**, and **Cloudflare Python Workers + R2**.

## Architecture

```
GitHub Actions (daily 07:30 UTC)
  └── ECMWF IFS 0.25° Open Data (2t, tp, 10u, 10v · +6h..+120h)
        └── South America H3 Res 4 (~12k cells) + Res 3 rollup (~1.7k cells)
              └── Quantized columnar binary (WLG1 grids + WLF1 frames)
                    └── Cloudflare R2 (immutable run objects + latest/manifest.json)
                          └── Cloudflare Python Worker (no FastAPI) + Static Assets
                                └── Leaflet Canvas H3 UI + Service Worker
```

### Why It's Fast & Low-Bandwidth

- **Zero GeoJSON polygons over the wire**: H3 cell IDs are shipped once per resolution (`WLG1`, ~8 KB gzipped for r3) and hexagon boundaries are computed client-side by `h3-js`.
- **Columnar `int16`/`uint16` weather frames (`WLF1`)**: All four fields (`2t`, 6h `tp`, `10u`, `10v`) at 0.1 unit precision are packed per timestep in H3-sorted order (~6–10 KB gzipped at r3, ~35–55 KB gzipped at r4).
- **Adaptive H3 resolution**: Starts at continent-level H3 `r3` (~60 km) and lazy-loads regional `r4` (~22 km, matching ECMWF's native 0.25° grid) only when zooming in (`zoom >= 6`).
- **Zero-Tile Vector Map mode**: Toggleable (and auto-enabled when `navigator.connection.saveData` is active) to render an inline South America vector outline with zero external map tile downloads.
- **Edge & Service Worker caching**: Immutable run binaries carry `Cache-Control: public, max-age=31536000, immutable`, ETag `304 Not Modified`, and `CacheFirst` Service Worker caching.

## Project Structure

- `src/entry.py`, `src/router.py` — Pure-Python Cloudflare Worker (no FastAPI) serving `/api/v1/*` from R2 (with optional local sample fallback) and static assets via `env.ASSETS`.
- `public/` — Lightweight vanilla HTML/CSS/JS Leaflet + Canvas H3 frontend, self-hosted Leaflet & `h3-js` vendor bundles, and Service Worker.
- `pipeline/` — Python ingestion package (`weather-ingest`) supporting both live `--source ecmwf` and offline `--source synthetic` South America sample runs.
- `.github/workflows/daily-ingest.yml` — Scheduled daily ECMWF IFS → H3 → Cloudflare R2 pipeline.
- `.github/workflows/deploy.yml` — Test + Cloudflare Worker deployment workflow.

## Quick Start (Local Development)

### 1. Generate a local South America H3 dataset

```bash
cd pipeline
uv sync --extra dev
uv run weather-ingest --source synthetic --output-dir ../public/data
```

To test live ECMWF IFS 0.25° Open Data locally (requires `libeccodes`, e.g. `brew install eccodes` on macOS):

```bash
cd pipeline
uv sync --extra ecmwf --extra r2
uv run weather-ingest --source ecmwf --steps 6,12,18,24 --output-dir ../public/data
```

### 2. Run the Python Worker locally

From the repository root:

```bash
uv sync
uv run pywrangler dev
```

Open the local URL printed by Wrangler (typically `http://127.0.0.1:8787`). The Worker serves the UI from `public/` and automatically falls back to `public/data/` when local R2 is empty.

### 3. Run Unit Tests

```bash
cd pipeline
uv run pytest ../tests -v
```

## Production Deployment (Cloudflare + GitHub Actions)

1. Create the R2 bucket:
   ```bash
   npx wrangler r2 bucket create weather-lite-data
   ```
2. Add repository secrets in GitHub (`Settings → Secrets and variables → Actions`):
   - `CLOUDFLARE_API_TOKEN` — Workers Scripts & Assets deploy permission
   - `CLOUDFLARE_ACCOUNT_ID` — Your Cloudflare Account ID
   - `R2_ACCOUNT_ID` — Your Cloudflare Account ID
   - `R2_ACCESS_KEY_ID` — R2 API token Access Key ID (Object Read & Write on `weather-lite-data`)
   - `R2_SECRET_ACCESS_KEY` — R2 API token Secret Access Key
3. Deploy the Worker (`uv run pywrangler deploy` or push to `main`) and trigger **Daily ECMWF IFS Ingest** from the Actions tab for the initial load.

## API Endpoints

| Endpoint | Description | Caching |
| --- | --- | --- |
| `GET /api/v1/health` | Worker & R2 binding health check | `no-cache` |
| `GET /api/v1/models` | Active & roadmap models (`ecmwf-ifs`, `weathernext-3`, `nowcast-sa`) | `max-age=3600` |
| `GET /api/v1/latest` | Latest forecast manifest for `DEFAULT_MODEL` | `max-age=300, stale-while-revalidate=3600` |
| `GET /api/v1/models/{model}/latest` | Latest manifest for a specific model | `max-age=300, stale-while-revalidate=3600` |
| `GET /api/v1/data/{key}` | Streams immutable `WLG1`/`WLF1` binary directly from R2 | `max-age=31536000, immutable` |

## Roadmap

- **WeatherNext 3**: Add a second ingestion adapter writing under `runs/weathernext-3/{run_id}/` and `latest/weathernext-3/manifest.json` — the Worker API and frontend manifest schema already support multi-model switching.
- **Forecast → Nowcast**: Add higher-frequency 1-hour / 15-minute `nowcast-sa` runs using the same `WLG1`/`WLF1` binary wire format at H3 res 4–5.
