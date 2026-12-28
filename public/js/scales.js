/**
 * Meteorological color scales and compact formatting helpers.
 */

import { COMPASS_LABELS, DEFAULT_LOCALE, formatNumber } from "./i18n.js";

export const LAYER_META = {
  tp: {
    titleKey: "legend.tp",
    title: "Rain (mm / 6h)",
    ticks: [
      { value: 0.5 },
      { value: 2 },
      { value: 6 },
      { value: 15 },
      { value: 30 },
      { value: 50, suffix: "+" },
    ],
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
    titleKey: "legend.t2m",
    title: "Temperature (°C)",
    ticks: [
      { value: -5, suffix: "°" },
      { value: 5, suffix: "°" },
      { value: 15, suffix: "°" },
      { value: 25, suffix: "°" },
      { value: 32, suffix: "°" },
      { value: 40, suffix: "°" },
    ],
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
    titleKey: "legend.wind",
    title: "Wind Speed (km/h)",
    ticks: [
      { value: 0 },
      { value: 15 },
      { value: 30 },
      { value: 50 },
      { value: 70 },
      { value: 90, suffix: "+" },
    ],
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

export function formatLegendTicks(layer, locale = DEFAULT_LOCALE) {
  const { ticks } = LAYER_META[layer];
  return ticks.map(({ value, suffix = "" }) => `${formatNumber(value, {}, locale)}${suffix}`);
}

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
  const cssStops = stops.map(([, [r, g, b]], idx) => {
    const pct = Math.round((idx / (stops.length - 1)) * 100);
    return `rgb(${r} ${g} ${b}) ${pct}%`;
  });
  return `linear-gradient(to right, ${cssStops.join(", ")})`;
}

/**
 * Convert meteorological (u, v) wind vector (m/s) to localized "blowing from" compass label.
 */
export function windCompass(u, v, locale = DEFAULT_LOCALE) {
  if (Number.isNaN(u) || Number.isNaN(v)) return "";
  const compass = COMPASS_LABELS[locale] ?? COMPASS_LABELS[DEFAULT_LOCALE];
  const deg = (Math.atan2(-u, -v) * 180) / Math.PI;
  const norm = (deg + 360) % 360;
  return compass[Math.round(norm / 45) % 8];
}

export function formatBytes(bytes, locale = DEFAULT_LOCALE) {
  if (bytes < 1024) return `${formatNumber(bytes, {}, locale)} B`;
  if (bytes < 1024 * 1024) {
    return `${formatNumber(bytes / 1024, { minimumFractionDigits: 1, maximumFractionDigits: 1 }, locale)} KB`;
  }
  return `${formatNumber(bytes / (1024 * 1024), { minimumFractionDigits: 2, maximumFractionDigits: 2 }, locale)} MB`;
}
