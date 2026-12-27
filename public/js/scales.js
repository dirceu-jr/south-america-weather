/**
 * Meteorological color scales and compact formatting helpers.
 */

export const LAYER_META = {
  tp: {
    title: "Rain (mm / 6h)",
    ticks: ["0.5", "2", "6", "15", "30", "50+"],
    stops: [
      [0.3, [125, 211, 252, 0.42]],
      [2.0, [56, 189, 248, 0.62]],
      [6.0, [14, 116, 214, 0.72]],
      [15.0, [79, 70, 229, 0.8]],
      [30.0, [147, 51, 234, 0.86]],
      [50.0, [219, 39, 119, 0.9]],
    ],
  },
  t2m: {
    title: "Temperature (°C)",
    ticks: ["-5°", "5°", "15°", "25°", "32°", "40°"],
    stops: [
      [-8, [99, 102, 241, 0.72]],
      [0, [56, 189, 248, 0.72]],
      [10, [34, 197, 94, 0.68]],
      [20, [250, 204, 21, 0.7]],
      [28, [249, 115, 22, 0.74]],
      [36, [220, 38, 38, 0.8]],
      [42, [136, 19, 55, 0.84]],
    ],
  },
  wind: {
    title: "Wind Speed (km/h)",
    ticks: ["0", "15", "30", "50", "70", "90+"],
    stops: [
      [0, [148, 163, 184, 0.28]],
      [15, [45, 212, 191, 0.56]],
      [30, [14, 165, 233, 0.68]],
      [50, [234, 179, 8, 0.76]],
      [70, [249, 115, 22, 0.82]],
      [90, [225, 29, 72, 0.88]],
    ],
  },
};

export function colorForValue(layer, value) {
  if (Number.isNaN(value)) return null;
  if (layer === "tp" && value < 0.3) return null;

  const { stops } = LAYER_META[layer];
  if (value <= stops[0][0]) {
    const [r, g, b, a] = stops[0][1];
    return `rgba(${r},${g},${b},${a})`;
  }
  const last = stops[stops.length - 1];
  if (value >= last[0]) {
    const [r, g, b, a] = last[1];
    return `rgba(${r},${g},${b},${a})`;
  }

  for (let i = 0; i < stops.length - 1; i += 1) {
    const [v0, c0] = stops[i];
    const [v1, c1] = stops[i + 1];
    if (value >= v0 && value <= v1) {
      const t = (value - v0) / (v1 - v0);
      const r = Math.round(c0[0] + (c1[0] - c0[0]) * t);
      const g = Math.round(c0[1] + (c1[1] - c0[1]) * t);
      const b = Math.round(c0[2] + (c1[2] - c0[2]) * t);
      const a = (c0[3] + (c1[3] - c0[3]) * t).toFixed(2);
      return `rgba(${r},${g},${b},${a})`;
    }
  }
  return null;
}

export function legendGradient(layer) {
  const { stops } = LAYER_META[layer];
  const min = stops[0][0];
  const max = stops[stops.length - 1][0];
  const cssStops = stops.map(([val, [r, g, b]]) => {
    const pct = Math.round(((val - min) / (max - min)) * 100);
    return `rgb(${r} ${g} ${b}) ${pct}%`;
  });
  return `linear-gradient(to right, ${cssStops.join(", ")})`;
}

const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];

/**
 * Convert meteorological (u, v) wind vector (m/s) to "blowing from" compass label.
 */
export function windCompass(u, v) {
  if (Number.isNaN(u) || Number.isNaN(v)) return "";
  const deg = (Math.atan2(-u, -v) * 180) / Math.PI;
  const norm = (deg + 360) % 360;
  return COMPASS[Math.round(norm / 45) % 8];
}

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
