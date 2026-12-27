"""Physically inspired synthetic South America weather generator for local dev & tests."""

from __future__ import annotations

import datetime as dt

import numpy as np

from weather_pipeline.format import WeatherFrame
from weather_pipeline.region import SouthAmericaGrids, rollup_r4_to_r3


def _andes_elevation_km(lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    """Approximate Andean ridge elevation (km) to produce realistic cold mountain spine."""
    # Spine longitude bends from ~-78° in Colombia/Ecuador to ~-69° in Bolivia/Chile to ~-72° in Patagonia
    ridge_lon = (
        -71.0
        - 5.5 * np.exp(-((lats - 2.0) / 10.0) ** 2)
        + 2.5 * np.exp(-((lats + 18.0) / 8.0) ** 2)
        - 2.0 * np.exp(-((lats + 45.0) / 10.0) ** 2)
    )
    dist = np.abs(lons - ridge_lon)
    width = 2.6 + 1.8 * np.exp(-((lats + 17.5) / 6.0) ** 2)  # Wider Altiplano
    peak = 4.4 * np.exp(-((lats + 17.0) / 22.0) ** 2) + 1.6 * np.exp(-((lats + 42.0) / 14.0) ** 2)
    return peak * np.exp(-((dist / width) ** 2))


def generate_synthetic_frames(
    grids: SouthAmericaGrids,
    steps: list[int],
    run_dt: dt.datetime | None = None,
) -> tuple[dt.datetime, dict[int, list[WeatherFrame]]]:
    """Generate realistic 5-day South America temperature, rain, and wind H3 frames."""
    if run_dt is None:
        now = dt.datetime.now(dt.timezone.utc)
        run_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)

    lats = grids.r4.lats
    lons = grids.r4.lons
    elev_km = _andes_elevation_km(lats, lons)

    frames_r4: list[WeatherFrame] = []
    frames_r3: list[WeatherFrame] = []

    for step in sorted(steps):
        t_hours = float(step)
        valid_utc = (run_dt + dt.timedelta(hours=step)).hour
        # Approximate local solar time across South America (UTC-3 to UTC-5)
        local_solar_h = (valid_utc + lons / 15.0) % 24.0
        diurnal = np.sin(2.0 * np.pi * (local_solar_h - 9.0) / 24.0)

        # Base temperature: warm tropical/subtropical summer in late Dec, cool Patagonia, cold Andes
        lat_temp = 29.5 - 0.34 * np.maximum(0.0, np.abs(lats + 5.0) - 5.0) - 0.0045 * (lats + 4.0) ** 2
        # Dry continental interior heats more in afternoon
        diurnal_amp = np.clip(4.2 - 0.05 * np.abs(lats + 18.0), 1.6, 5.0)
        # Moving synoptic warm/cold front wave across Southern Cone
        front_phase = 0.14 * lons - 0.09 * t_hours + 0.06 * lats
        synoptic_temp = 3.2 * np.sin(front_phase) * np.clip((-lats - 15.0) / 25.0, 0.0, 1.0)
        # Lapse rate: ~6.5°C per km elevation
        t2m_r4 = (lat_temp - 6.5 * elev_km + diurnal_amp * diurnal + synoptic_temp).astype(np.float32)

        # Precipitation (mm per 6h):
        # 1) Amazon / ITCZ afternoon convective rain
        amazon_mask = np.exp(-((lats + 3.5) / 9.5) ** 2 - ((lons + 63.0) / 14.0) ** 2)
        conv_boost = 0.55 + 0.45 * np.maximum(0.0, np.sin(2.0 * np.pi * (local_solar_h - 11.0) / 24.0))
        conv_cells = np.maximum(
            0.0,
            np.sin(0.45 * lats + 0.32 * lons + 0.15 * t_hours)
            * np.cos(0.38 * lats - 0.41 * lons + 0.11 * t_hours),
        )
        amazon_rain = 26.0 * amazon_mask * conv_boost * (0.25 + 1.4 * conv_cells)

        # 2) South Atlantic Convergence Zone (SACZ) diagonal rain band (NW Amazon -> SE Brazil)
        sacz_line = -0.62 * (lons + 55.0) - 16.5 + 2.2 * np.sin(0.07 * t_hours)
        sacz_band = np.exp(-((lats - sacz_line) / 4.2) ** 2) * np.exp(-((lons + 49.0) / 12.0) ** 2)
        sacz_pulses = 0.5 + 0.5 * np.sin(0.28 * lons - 0.18 * t_hours)
        sacz_rain = 32.0 * sacz_band * sacz_pulses

        # 3) Extratropical frontal band sweeping across Southern Chile / Argentina / Uruguay
        front_lon = -74.0 + (t_hours * 0.32) % 28.0
        front_dist = (lons - front_lon) + 0.35 * (lats + 38.0)
        frontal_rain = (
            18.0
            * np.exp(-(front_dist / 3.8) ** 2)
            * np.clip((-lats - 26.0) / 15.0, 0.0, 1.0)
            * (0.6 + 0.4 * np.cos(0.25 * lats))
        )

        # Atacama / Patagonian rain shadow suppression
        atacama_dry = 1.0 - 0.96 * np.exp(-((lats + 22.0) / 5.5) ** 2 - ((lons + 69.5) / 3.0) ** 2)
        raw_rain = (amazon_rain + sacz_rain + frontal_rain) * atacama_dry
        # Zero out tiny drizzle noise for crisp dry areas
        tp_r4 = np.where(raw_rain < 0.35, 0.0, raw_rain).astype(np.float32)

        # 10m Winds (m/s):
        # Easterly trade winds in tropics, strong westerly "Roaring Forties" south of 35°S
        trade_u = -6.5 * np.exp(-((lats + 4.0) / 13.0) ** 2) * (1.0 + 0.25 * np.cos(0.08 * t_hours + 0.1 * lons))
        westerlies_u = 14.5 * np.clip((-lats - 30.0) / 22.0, 0.0, 1.2) * (1.0 + 0.3 * np.sin(front_phase))
        subtropical_u = 2.5 * np.sin(0.15 * lats + 0.1 * lons - 0.08 * t_hours)
        u10_r4 = (trade_u + westerlies_u + subtropical_u).astype(np.float32)

        # South American Low-Level Jet (east of Andes) + synoptic meridional flow
        sallj_v = -5.8 * np.exp(-((lons + 62.0) / 5.0) ** 2 - ((lats + 18.0) / 11.0) ** 2)
        synoptic_v = 5.5 * np.cos(front_phase) * np.clip((-lats - 18.0) / 22.0, 0.0, 1.0)
        coastal_v = 3.2 * np.exp(-((lons + 76.0) / 5.0) ** 2) * np.clip((-lats) / 25.0, 0.0, 1.0)
        v10_r4 = (sallj_v + synoptic_v + coastal_v).astype(np.float32)

        frame_r4 = WeatherFrame(
            resolution=4,
            step_hours=step,
            t2m_c=t2m_r4,
            tp_mm=tp_r4,
            u10_ms=u10_r4,
            v10_ms=v10_r4,
        )
        frames_r4.append(frame_r4)

        frame_r3 = WeatherFrame(
            resolution=3,
            step_hours=step,
            t2m_c=rollup_r4_to_r3(t2m_r4, grids.r4_to_r3_idx, len(grids.r3.cells_int)),
            tp_mm=rollup_r4_to_r3(tp_r4, grids.r4_to_r3_idx, len(grids.r3.cells_int)),
            u10_ms=rollup_r4_to_r3(u10_r4, grids.r4_to_r3_idx, len(grids.r3.cells_int)),
            v10_ms=rollup_r4_to_r3(v10_r4, grids.r4_to_r3_idx, len(grids.r3.cells_int)),
        )
        frames_r3.append(frame_r3)

    return run_dt, {3: frames_r3, 4: frames_r4}
