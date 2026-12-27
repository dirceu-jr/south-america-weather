"""Compact binary formats (WLG1 & WLF1) for low-bandwidth H3 weather delivery.

Binary layouts (all integers little-endian):

1. Grid file (WLG1) — downloaded once per resolution & cached immutably:
   - Bytes 0..4   : b"WLG1" magic
   - Byte  4      : uint8  resolution (e.g. 3 or 4)
   - Byte  5      : uint8  version (1)
   - Bytes 6..8   : uint16 flags (0)
   - Bytes 8..12  : uint32 cell_count
   - Bytes 12..   : uint64[cell_count] sorted H3 cell indices (int form)

2. Frame file (WLF1) — downloaded per forecast timestep & cached immutably:
   - Bytes 0..4   : b"WLF1" magic
   - Byte  4      : uint8  resolution (e.g. 3 or 4)
   - Byte  5      : uint8  version (1)
   - Bytes 6..8   : uint16 step_hours (e.g. 6..120)
   - Bytes 8..12  : uint32 cell_count (matches grid order)
   - Columnar payload (aligned with sorted H3 grid for strong gzip/Brotli compression):
     - int16[cell_count]  t2m_c10   : 2m temperature (°C * 10), -32768 = missing
     - uint16[cell_count] tp_mm10   : 6h precipitation (mm * 10), 65535 = missing
     - int16[cell_count]  u10_ms10  : 10m U wind (m/s * 10), -32768 = missing
     - int16[cell_count]  v10_ms10  : 10m V wind (m/s * 10), -32768 = missing
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

import numpy as np

GRID_MAGIC = b"WLG1"
FRAME_MAGIC = b"WLF1"
FORMAT_VERSION = 1

HEADER_STRUCT = struct.Struct("<4sBBHI")
MISSING_I16 = -32768
MISSING_U16 = 65535


@dataclass(frozen=True, slots=True)
class WeatherFrame:
    resolution: int
    step_hours: int
    t2m_c: np.ndarray  # float32 (°C), NaN for missing
    tp_mm: np.ndarray  # float32 (mm / 6h), NaN for missing
    u10_ms: np.ndarray  # float32 (m/s), NaN for missing
    v10_ms: np.ndarray  # float32 (m/s), NaN for missing


def encode_grid(resolution: int, cell_ints: np.ndarray) -> bytes:
    """Encode sorted uint64 H3 cell indices to WLG1 binary format."""
    cells = np.asarray(cell_ints, dtype="<u8")
    if cells.ndim != 1:
        raise ValueError("cell_ints must be a 1D array")
    header = HEADER_STRUCT.pack(GRID_MAGIC, resolution, FORMAT_VERSION, 0, len(cells))
    return header + cells.tobytes()


def decode_grid(payload: bytes) -> tuple[int, np.ndarray]:
    """Decode WLG1 binary payload into (resolution, uint64 cell indices)."""
    if len(payload) < HEADER_STRUCT.size:
        raise ValueError("Grid payload too short")
    magic, res, version, _flags, count = HEADER_STRUCT.unpack_from(payload, 0)
    if magic != GRID_MAGIC:
        raise ValueError(f"Invalid grid magic: {magic!r}")
    if version != FORMAT_VERSION:
        raise ValueError(f"Unsupported grid version: {version}")
    expected_len = HEADER_STRUCT.size + count * 8
    if len(payload) != expected_len:
        raise ValueError(f"Grid payload size mismatch: {len(payload)} != {expected_len}")
    cells = np.frombuffer(payload, dtype="<u8", count=count, offset=HEADER_STRUCT.size).copy()
    return res, cells


def _quantize_i16(values: np.ndarray, scale: float = 10.0) -> np.ndarray:
    arr = np.asarray(values, dtype=np.float64)
    out = np.full(arr.shape, MISSING_I16, dtype="<i2")
    valid = np.isfinite(arr)
    scaled = np.rint(arr[valid] * scale)
    clipped = np.clip(scaled, -32767, 32767).astype("<i2")
    out[valid] = clipped
    return out


def _quantize_u16(values: np.ndarray, scale: float = 10.0) -> np.ndarray:
    arr = np.asarray(values, dtype=np.float64)
    out = np.full(arr.shape, MISSING_U16, dtype="<u2")
    valid = np.isfinite(arr)
    scaled = np.rint(np.maximum(0.0, arr[valid]) * scale)
    clipped = np.clip(scaled, 0, 65534).astype("<u2")
    out[valid] = clipped
    return out


def encode_frame(frame: WeatherFrame) -> bytes:
    """Encode a WeatherFrame into quantized columnar WLF1 binary format."""
    n = len(frame.t2m_c)
    for name, arr in (
        ("tp_mm", frame.tp_mm),
        ("u10_ms", frame.u10_ms),
        ("v10_ms", frame.v10_ms),
    ):
        if len(arr) != n:
            raise ValueError(f"Array {name} length {len(arr)} != {n}")

    header = HEADER_STRUCT.pack(
        FRAME_MAGIC,
        frame.resolution,
        FORMAT_VERSION,
        frame.step_hours,
        n,
    )
    t2m_q = _quantize_i16(frame.t2m_c, 10.0)
    tp_q = _quantize_u16(frame.tp_mm, 10.0)
    u10_q = _quantize_i16(frame.u10_ms, 10.0)
    v10_q = _quantize_i16(frame.v10_ms, 10.0)
    return header + t2m_q.tobytes() + tp_q.tobytes() + u10_q.tobytes() + v10_q.tobytes()


def decode_frame(payload: bytes) -> WeatherFrame:
    """Decode WLF1 binary payload back into float32 WeatherFrame."""
    if len(payload) < HEADER_STRUCT.size:
        raise ValueError("Frame payload too short")
    magic, res, version, step_hours, count = HEADER_STRUCT.unpack_from(payload, 0)
    if magic != FRAME_MAGIC:
        raise ValueError(f"Invalid frame magic: {magic!r}")
    if version != FORMAT_VERSION:
        raise ValueError(f"Unsupported frame version: {version}")
    expected_len = HEADER_STRUCT.size + count * 8
    if len(payload) != expected_len:
        raise ValueError(f"Frame payload size mismatch: {len(payload)} != {expected_len}")

    offset = HEADER_STRUCT.size
    t2m_raw = np.frombuffer(payload, dtype="<i2", count=count, offset=offset)
    offset += count * 2
    tp_raw = np.frombuffer(payload, dtype="<u2", count=count, offset=offset)
    offset += count * 2
    u10_raw = np.frombuffer(payload, dtype="<i2", count=count, offset=offset)
    offset += count * 2
    v10_raw = np.frombuffer(payload, dtype="<i2", count=count, offset=offset)

    t2m = np.where(t2m_raw == MISSING_I16, np.nan, t2m_raw.astype(np.float32) / 10.0)
    tp = np.where(tp_raw == MISSING_U16, np.nan, tp_raw.astype(np.float32) / 10.0)
    u10 = np.where(u10_raw == MISSING_I16, np.nan, u10_raw.astype(np.float32) / 10.0)
    v10 = np.where(v10_raw == MISSING_I16, np.nan, v10_raw.astype(np.float32) / 10.0)

    return WeatherFrame(
        resolution=res,
        step_hours=step_hours,
        t2m_c=t2m,
        tp_mm=tp,
        u10_ms=u10,
        v10_ms=v10,
    )
