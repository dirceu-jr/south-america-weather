"""South America region geometry and H3 resolution 3/4 grid utilities."""

from __future__ import annotations

from dataclasses import dataclass

import h3
import numpy as np

# South America bounding box (lat_min, lon_min, lat_max, lon_max)
SA_BOUNDS = (-56.5, -82.5, 13.5, -34.0)

# Coarse clockwise/CCW polygon around South America + ~1.5° coastal shelf buffer.
# Coordinates are (lat, lon) as expected by h3.LatLngPoly.
SOUTH_AMERICA_OUTER_RING: tuple[tuple[float, float], ...] = (
    (12.8, -72.0),   # Guajira Peninsula (Colombia / Venezuela)
    (11.6, -63.0),   # Margarita / Trinidad
    (9.5, -60.0),    # Orinoco Delta
    (7.0, -56.5),    # Guyana / Suriname coast
    (4.8, -51.5),    # French Guiana
    (1.5, -49.5),    # Amazon mouth
    (-1.5, -44.0),   # Maranhao
    (-3.8, -38.0),   # Ceara
    (-5.5, -34.5),   # Rio Grande do Norte (easternmost bulge)
    (-9.5, -34.6),   # Pernambuco / Alagoas
    (-13.5, -37.8),  # Bahia
    (-18.5, -38.6),  # Espirito Santo
    (-22.8, -40.5),  # Cabo Frio / Rio de Janeiro
    (-25.5, -46.8),  # Sao Paulo / Parana
    (-29.5, -49.0),  # Santa Catarina / RS
    (-34.2, -52.5),  # Chui / Uruguay
    (-36.0, -56.0),  # Rio de la Plata
    (-39.0, -57.5),  # Mar del Plata
    (-42.5, -63.0),  # Peninsula Valdes
    (-47.5, -65.0),  # Santa Cruz
    (-52.5, -67.5),  # Strait of Magellan (East)
    (-55.8, -66.2),  # Tierra del Fuego / Cape Horn
    (-55.5, -72.0),  # Southern Chile fjords
    (-49.5, -76.2),  # Chilean Patagonia
    (-42.0, -75.2),  # Chiloe
    (-34.0, -73.0),  # Central Chile
    (-25.0, -71.8),  # Atacama coast
    (-18.5, -71.8),  # Arica / Southern Peru
    (-14.5, -77.2),  # Paracas
    (-8.5, -80.2),   # Trujillo
    (-4.5, -82.0),   # Piura / Cabo Blanco (westernmost)
    (-1.0, -81.5),   # Ecuador coast
    (2.5, -79.2),    # Colombia Pacific
    (7.5, -78.6),    # Darien / Panama border
    (9.5, -76.5),    # Gulf of Uraba
    (11.5, -75.0),   # Cartagena / Santa Marta
    (12.8, -72.0),   # Close ring
)


@dataclass(frozen=True, slots=True)
class H3Grid:
    """Sorted H3 cell grid with precomputed centroids for fast sampling."""

    resolution: int
    cells_str: tuple[str, ...]
    cells_int: np.ndarray  # uint64 sorted ascending
    lats: np.ndarray       # float64
    lons: np.ndarray       # float64


@dataclass(frozen=True, slots=True)
class SouthAmericaGrids:
    """Paired Resolution 4 (regional) and Resolution 3 (continent) H3 grids."""

    r4: H3Grid
    r3: H3Grid
    # For each cell in r4, index of its parent cell in r3 (shape: len(r4))
    r4_to_r3_idx: np.ndarray


def _build_grid_from_cells(resolution: int, cells: set[str]) -> H3Grid:
    sorted_pairs = sorted((int(c, 16), c) for c in cells)
    cells_int = np.fromiter((p[0] for p in sorted_pairs), dtype="<u8", count=len(sorted_pairs))
    cells_str = tuple(p[1] for p in sorted_pairs)

    lats = np.empty(len(cells_str), dtype=np.float64)
    lons = np.empty(len(cells_str), dtype=np.float64)
    for i, cell in enumerate(cells_str):
        lat, lon = h3.cell_to_latlng(cell)
        lats[i] = lat
        lons[i] = lon

    return H3Grid(
        resolution=resolution,
        cells_str=cells_str,
        cells_int=cells_int,
        lats=lats,
        lons=lons,
    )


def build_south_america_grids() -> SouthAmericaGrids:
    """Generate H3 res 4 cells covering South America + exact parent res 3 cells."""
    poly = h3.LatLngPoly(SOUTH_AMERICA_OUTER_RING)
    r4_cells = set(h3.polygon_to_cells(poly, 4))
    r3_cells = {h3.cell_to_parent(c, 3) for c in r4_cells}

    r4_grid = _build_grid_from_cells(4, r4_cells)
    r3_grid = _build_grid_from_cells(3, r3_cells)

    r3_index = {c: idx for idx, c in enumerate(r3_grid.cells_str)}
    r4_to_r3 = np.fromiter(
        (r3_index[h3.cell_to_parent(c, 3)] for c in r4_grid.cells_str),
        dtype=np.int32,
        count=len(r4_grid.cells_str),
    )

    return SouthAmericaGrids(r4=r4_grid, r3=r3_grid, r4_to_r3_idx=r4_to_r3)


def rollup_r4_to_r3(values_r4: np.ndarray, r4_to_r3_idx: np.ndarray, r3_count: int) -> np.ndarray:
    """Average finite H3 res 4 values into their parent res 3 cells."""
    arr = np.asarray(values_r4, dtype=np.float64)
    valid = np.isfinite(arr)
    sums = np.zeros(r3_count, dtype=np.float64)
    counts = np.zeros(r3_count, dtype=np.int32)
    np.add.at(sums, r4_to_r3_idx[valid], arr[valid])
    np.add.at(counts, r4_to_r3_idx[valid], 1)

    out = np.full(r3_count, np.nan, dtype=np.float32)
    nonzero = counts > 0
    out[nonzero] = (sums[nonzero] / counts[nonzero]).astype(np.float32)
    return out


def bilinear_sample_regular_grid(
    field_2d: np.ndarray,
    grid_lats: np.ndarray,
    grid_lons: np.ndarray,
    target_lats: np.ndarray,
    target_lons: np.ndarray,
) -> np.ndarray:
    """Fast vectorized bilinear interpolation from a regular lat/lon grid (e.g. ECMWF 0.25°)."""
    lats = np.asarray(grid_lats, dtype=np.float64)
    lons = np.asarray(grid_lons, dtype=np.float64)
    data = np.asarray(field_2d, dtype=np.float64)

    # Ensure latitudes are ascending for searchsorted
    if lats[0] > lats[-1]:
        lats = lats[::-1]
        data = data[::-1, :]

    # Normalize longitudes to match grid convention ([0, 360) vs [-180, 180])
    tlons = np.asarray(target_lons, dtype=np.float64)
    if lons.max() > 180.0:
        tlons = np.where(tlons < 0.0, tlons + 360.0, tlons)

    tlats = np.clip(target_lats, lats[0], lats[-1])
    tlons = np.clip(tlons, lons[0], lons[-1])

    iy = np.clip(np.searchsorted(lats, tlats) - 1, 0, len(lats) - 2)
    ix = np.clip(np.searchsorted(lons, tlons) - 1, 0, len(lons) - 2)

    y0, y1 = lats[iy], lats[iy + 1]
    x0, x1 = lons[ix], lons[ix + 1]
    wy = np.where(y1 != y0, (tlats - y0) / (y1 - y0), 0.0)
    wx = np.where(x1 != x0, (tlons - x0) / (x1 - x0), 0.0)

    v00 = data[iy, ix]
    v01 = data[iy, ix + 1]
    v10 = data[iy + 1, ix]
    v11 = data[iy + 1, ix + 1]

    result = (
        v00 * (1.0 - wy) * (1.0 - wx)
        + v01 * (1.0 - wy) * wx
        + v10 * wy * (1.0 - wx)
        + v11 * wy * wx
    )
    return result.astype(np.float32)
