"""Unit tests for WLG1 / WLF1 compact binary format encoding and decoding."""

from __future__ import annotations

import numpy as np
import pytest

from weather_pipeline.format import WeatherFrame, decode_frame, decode_grid, encode_frame, encode_grid


def test_grid_roundtrip():
    cells = np.array([0x83A810FFFFFFFFF, 0x83A811FFFFFFFFF, 0x83A812FFFFFFFFF], dtype="<u8")
    payload = encode_grid(3, cells)
    assert payload[:4] == b"WLG1"
    assert len(payload) == 12 + 3 * 8

    res, decoded = decode_grid(payload)
    assert res == 3
    np.testing.assert_array_equal(decoded, cells)


def test_frame_roundtrip_and_missing_values():
    frame = WeatherFrame(
        resolution=4,
        step_hours=24,
        t2m_c=np.array([-12.34, 25.67, np.nan], dtype=np.float32),
        tp_mm=np.array([0.0, 42.86, np.nan], dtype=np.float32),
        u10_ms=np.array([-15.22, 8.14, np.nan], dtype=np.float32),
        v10_ms=np.array([3.44, -9.96, np.nan], dtype=np.float32),
    )
    payload = encode_frame(frame)
    assert payload[:4] == b"WLF1"
    assert len(payload) == 12 + 3 * 8

    out = decode_frame(payload)
    assert out.resolution == 4
    assert out.step_hours == 24
    np.testing.assert_allclose(out.t2m_c[:2], [-12.3, 25.7], atol=0.06)
    np.testing.assert_allclose(out.tp_mm[:2], [0.0, 42.9], atol=0.06)
    np.testing.assert_allclose(out.u10_ms[:2], [-15.2, 8.1], atol=0.06)
    np.testing.assert_allclose(out.v10_ms[:2], [3.4, -10.0], atol=0.06)
    assert np.isnan(out.t2m_c[2])
    assert np.isnan(out.tp_mm[2])
    assert np.isnan(out.u10_ms[2])
    assert np.isnan(out.v10_ms[2])


def test_rejects_corrupt_magic_and_truncated_buffers():
    with pytest.raises(ValueError, match="Invalid grid magic"):
        decode_grid(b"BAD!12345678")
    with pytest.raises(ValueError, match="Invalid frame magic"):
        decode_frame(b"BAD!12345678")
    with pytest.raises(ValueError, match="too short"):
        decode_frame(b"WLF1")
