/**
 * High-FPS Canvas overlay for rendering thousands of Uber H3 hexagons + wind vectors on Leaflet.
 * Uses chunked geometry precomputation with scheduler.yield() fallback to preserve responsive INP.
 */

import { colorForValue } from "./scales.js";

async function yieldToMain() {
  if ("scheduler" in globalThis && "yield" in globalThis.scheduler) {
    return globalThis.scheduler.yield();
  }
  return new Promise((resolve) => setTimeout(resolve, 0));
}

/**
 * Precompute H3 polygon boundaries and centroids once per grid, yielding periodically
 * so main-thread interactions stay under the 50ms INP budget.
 */
export async function precomputeGridGeometry(grid) {
  const { cells, count } = grid;
  const boundaries = new Array(count);
  const centersLat = new Float32Array(count);
  const centersLon = new Float32Array(count);
  const minLat = new Float32Array(count);
  const maxLat = new Float32Array(count);
  const minLon = new Float32Array(count);
  const maxLon = new Float32Array(count);

  const CHUNK = 600;
  for (let i = 0; i < count; i += 1) {
    const cell = cells[i];
    const verts = globalThis.h3.cellToBoundary(cell);
    boundaries[i] = verts;

    const [clat, clon] = globalThis.h3.cellToLatLng(cell);
    centersLat[i] = clat;
    centersLon[i] = clon;

    let loLat = 90;
    let hiLat = -90;
    let loLon = 180;
    let hiLon = -180;
    for (let j = 0; j < verts.length; j += 1) {
      const [lat, lon] = verts[j];
      if (lat < loLat) loLat = lat;
      if (lat > hiLat) hiLat = lat;
      if (lon < loLon) loLon = lon;
      if (lon > hiLon) hiLon = lon;
    }
    minLat[i] = loLat;
    maxLat[i] = hiLat;
    minLon[i] = loLon;
    maxLon[i] = hiLon;

    if (i > 0 && i % CHUNK === 0) {
      await yieldToMain();
    }
  }

  return {
    ...grid,
    boundaries,
    centersLat,
    centersLon,
    minLat,
    maxLat,
    minLon,
    maxLon,
  };
}

export function createH3CanvasLayer() {
  const L = globalThis.L;

  const H3CanvasLayer = L.Layer.extend({
    initialize() {
      this._grid = null;
      this._frame = null;
      this._variable = "tp";
      this._showWindArrows = true;
      this._highlightIdx = -1;
      this._rafId = 0;
    },

    onAdd(map) {
      this._map = map;
      this._canvas = L.DomUtil.create("canvas", "leaflet-layer weather-h3-canvas");
      this._canvas.style.pointerEvents = "none";
      this._ctx = this._canvas.getContext("2d", { alpha: true });

      const pane = map.getPane("overlayPane");
      pane.appendChild(this._canvas);

      map.on("moveend zoomend resize viewreset", this._scheduleDraw, this);
      this._resizeAndDraw();
    },

    onRemove(map) {
      map.off("moveend zoomend resize viewreset", this._scheduleDraw, this);
      if (this._rafId) cancelAnimationFrame(this._rafId);
      if (this._canvas?.parentNode) {
        this._canvas.parentNode.removeChild(this._canvas);
      }
      this._map = null;
    },

    setData(grid, frame) {
      this._grid = grid;
      this._frame = frame;
      this._scheduleDraw();
    },

    setVariable(variable) {
      this._variable = variable;
      this._scheduleDraw();
    },

    setShowWindArrows(enabled) {
      this._showWindArrows = enabled;
      this._scheduleDraw();
    },

    setHighlight(index) {
      if (this._highlightIdx === index) return;
      this._highlightIdx = index;
      this._scheduleDraw();
    },

    _scheduleDraw() {
      if (!this._map || this._rafId) return;
      this._rafId = requestAnimationFrame(() => {
        this._rafId = 0;
        this._resizeAndDraw();
      });
    },

    _resizeAndDraw() {
      if (!this._map || !this._canvas) return;
      const size = this._map.getSize();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const topLeft = this._map.containerPointToLayerPoint([0, 0]);
      L.DomUtil.setPosition(this._canvas, topLeft);

      const pxW = Math.round(size.x * dpr);
      const pxH = Math.round(size.y * dpr);
      if (this._canvas.width !== pxW || this._canvas.height !== pxH) {
        this._canvas.width = pxW;
        this._canvas.height = pxH;
        this._canvas.style.width = `${size.x}px`;
        this._canvas.style.height = `${size.y}px`;
      }

      const ctx = this._ctx;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, size.x, size.y);

      const grid = this._grid;
      const frame = this._frame;
      if (!grid || !frame || grid.resolution !== frame.resolution) return;

      const bounds = this._map.getBounds().pad(0.08);
      const south = bounds.getSouth();
      const north = bounds.getNorth();
      const west = bounds.getWest();
      const east = bounds.getEast();

      const values =
        this._variable === "t2m"
          ? frame.t2m
          : this._variable === "wind"
            ? frame.windKmh
            : frame.tp;

      const { boundaries, minLat, maxLat, minLon, maxLon, count } = grid;
      const zoom = this._map.getZoom();
      const drawStroke = zoom >= 6;
      ctx.lineWidth = zoom >= 7 ? 0.8 : 0.45;
      ctx.strokeStyle = "rgba(15, 23, 42, 0.14)";

      for (let i = 0; i < count; i += 1) {
        if (maxLat[i] < south || minLat[i] > north || maxLon[i] < west || minLon[i] > east) {
          continue;
        }
        const fill = colorForValue(this._variable, values[i]);
        if (!fill) continue;

        const verts = boundaries[i];
        ctx.beginPath();
        for (let j = 0; j < verts.length; j += 1) {
          const pt = this._map.latLngToContainerPoint(verts[j]);
          if (j === 0) ctx.moveTo(pt.x, pt.y);
          else ctx.lineTo(pt.x, pt.y);
        }
        ctx.closePath();
        ctx.fillStyle = fill;
        ctx.fill();
        if (drawStroke) ctx.stroke();
      }

      // Wind direction arrows when Wind layer is active
      if (this._variable === "wind" && this._showWindArrows) {
        this._drawWindArrows(ctx, grid, frame, south, north, west, east, zoom);
      }

      // Highlight hovered / tapped H3 cell
      if (this._highlightIdx >= 0 && this._highlightIdx < count) {
        const verts = boundaries[this._highlightIdx];
        ctx.beginPath();
        for (let j = 0; j < verts.length; j += 1) {
          const pt = this._map.latLngToContainerPoint(verts[j]);
          if (j === 0) ctx.moveTo(pt.x, pt.y);
          else ctx.lineTo(pt.x, pt.y);
        }
        ctx.closePath();
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#ffffff";
        ctx.stroke();
        ctx.lineWidth = 1;
        ctx.strokeStyle = "#0f172a";
        ctx.stroke();
      }
    },

    _drawWindArrows(ctx, grid, frame, south, north, west, east, zoom) {
      const { centersLat, centersLon, count } = grid;
      const { u10, v10, windKmh } = frame;
      // Thin arrows slightly at wide zooms to keep the canvas crisp
      const stride = grid.resolution === 4 ? (zoom >= 7 ? 2 : 5) : (zoom >= 5 ? 1 : 2);
      const isDark = window.matchMedia("(prefers-color-scheme: dark)").matches;

      ctx.strokeStyle = isDark ? "rgba(248, 250, 252, 0.78)" : "rgba(15, 23, 42, 0.72)";
      ctx.lineWidth = 1.25;
      ctx.lineCap = "round";

      ctx.beginPath();
      for (let i = 0; i < count; i += stride) {
        const lat = centersLat[i];
        const lon = centersLon[i];
        if (lat < south || lat > north || lon < west || lon > east) continue;
        const spd = windKmh[i];
        if (Number.isNaN(spd) || spd < 5) continue;

        const u = u10[i];
        const v = v10[i];
        const mag = Math.hypot(u, v);
        if (mag < 0.1) continue;

        const pt = this._map.latLngToContainerPoint([lat, lon]);
        const len = Math.min(18, 6 + spd * 0.14);
        // Screen Y points down, whereas meteorological +v points north
        const dx = (u / mag) * len;
        const dy = (-v / mag) * len;

        const x0 = pt.x - dx * 0.5;
        const y0 = pt.y - dy * 0.5;
        const x1 = pt.x + dx * 0.5;
        const y1 = pt.y + dy * 0.5;

        ctx.moveTo(x0, y0);
        ctx.lineTo(x1, y1);

        // Arrowhead wings
        const angle = Math.atan2(dy, dx);
        const head = 4;
        ctx.moveTo(x1, y1);
        ctx.lineTo(x1 - head * Math.cos(angle - 0.55), y1 - head * Math.sin(angle - 0.55));
        ctx.moveTo(x1, y1);
        ctx.lineTo(x1 - head * Math.cos(angle + 0.55), y1 - head * Math.sin(angle + 0.55));
      }
      ctx.stroke();
    },
  });

  return new H3CanvasLayer();
}
