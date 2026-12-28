/**
 * South America Weather — Main application controller.
 * Focused on minimal network usage, fast startup, and smooth H3 forecast playback.
 */

import { decodeFrame, decodeGrid } from "./decoder.js";
import { createH3CanvasLayer, precomputeGridGeometry } from "./h3-layer.js";
import {
  LOCALE_SHORT_CODES,
  applyTranslations,
  formatNumber,
  formatValidDate,
  getLocale,
  setLocale,
  t,
  translateSourceLabel,
} from "./i18n.js";
import { LAYER_META, formatBytes, formatLegendTicks, legendGradient, windCompass } from "./scales.js";

// Feature-detect native Popover API and conditionally load polyfill only if missing
if (!Object.hasOwn(HTMLElement.prototype, "popover")) {
  import("https://unpkg.com/@oddbird/popover-polyfill@0.4.2/dist/popover.min.js").catch(() => {});
}

const ZOOM_R4_THRESHOLD = 6;
const TILE_LIGHT = "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png?key=cb1_28w3_1_91e338b49cc6497d9db8b8f6";
const TILE_DARK = "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png?key=cb1_28w3_1_91e338b49cc6497d9db8b8f6";

const state = {
  manifest: null,
  layer: "tp",
  stepIndex: 0,
  resMode: "auto", // "auto" | "3" | "4"
  activeRes: 3,
  playing: false,
  playTimer: 0,
  pinnedCell: null,
  bytesTransferred: 0,
  grids: new Map(),      // res -> precomputed grid
  gridPromises: new Map(),
  frames: new Map(),     // `${res}:${step}` -> decoded frame
  framePromises: new Map(),
};

const el = {
  stepSlider: document.getElementById("step-slider"),
  validTime: document.getElementById("valid-time"),
  stepOffset: document.getElementById("step-offset"),
  btnPlay: document.getElementById("btn-play"),
  btnPrev: document.getElementById("btn-prev"),
  btnNext: document.getElementById("btn-next"),
  legendTitle: document.getElementById("legend-title"),
  legendBar: document.getElementById("legend-bar"),
  legendTicks: document.getElementById("legend-ticks"),
  inspector: document.getElementById("inspector"),
  insCoords: document.getElementById("ins-coords"),
  insCell: document.getElementById("ins-cell"),
  insTemp: document.getElementById("ins-temp"),
  insRain: document.getElementById("ins-rain"),
  insWind: document.getElementById("ins-wind"),
  insClose: document.getElementById("ins-close"),
  langCode: document.getElementById("lang-code"),
  languageSelect: document.getElementById("language-select"),
  resolutionSelect: document.getElementById("resolution-select"),
  cityList: document.getElementById("city-list"),
  metaModel: document.getElementById("meta-model"),
  metaSource: document.getElementById("meta-source"),
  metaRun: document.getElementById("meta-run"),
  metaBytes: document.getElementById("meta-bytes"),
  toast: document.getElementById("status-toast"),
};

let map;
let tileLayer = null;
let h3Layer = null;

function trackBytes(size) {
  state.bytesTransferred += size;
  el.metaBytes.textContent = formatBytes(state.bytesTransferred, getLocale());
}

function showToast(message, durationMs = 2800) {
  el.toast.textContent = message;
  el.toast.hidden = false;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    el.toast.hidden = true;
  }, durationMs);
}

function updateLegend() {
  const meta = LAYER_META[state.layer];
  const locale = getLocale();
  el.legendTitle.textContent = t(meta.titleKey, null, locale);
  el.legendBar.style.backgroundImage = legendGradient(state.layer);
  el.legendTicks.replaceChildren(
    ...formatLegendTicks(state.layer, locale).map((tick) => {
      const span = document.createElement("span");
      span.textContent = tick;
      return span;
    })
  );
}

function updatePlayButtonLabel() {
  el.btnPlay.setAttribute("aria-label", t(state.playing ? "aria.pause" : "aria.play"));
}

function syncLeafletAttribution() {
  if (!map) return;
  const title = t("aria.leafletTitle").replaceAll('"', "&quot;");
  map.attributionControl?.setPrefix(
    `<a href="https://leafletjs.com" title="${title}">Leaflet</a>`
  );
}

function applyLocale(nextLocale, { persist = true } = {}) {
  const locale = setLocale(nextLocale, { persist });
  applyTranslations(document, locale);
  if (el.languageSelect) {
    el.languageSelect.value = locale;
  }
  if (el.langCode) {
    el.langCode.textContent = LOCALE_SHORT_CODES[locale] ?? "EN";
  }
  updatePlayButtonLabel();
  updateLegend();
  syncLeafletAttribution();
  el.metaBytes.textContent = formatBytes(state.bytesTransferred, locale);

  if (state.manifest) {
    el.metaSource.textContent = translateSourceLabel(state.manifest.source, locale);
    updateTimeDisplay();
  }
  if (state.pinnedCell) {
    inspectLatLng(state.pinnedCell, false);
  }
}

function syncSliderFallback() {
  if (!CSS.supports("accent-color", "auto")) {
    const max = Number(el.stepSlider.max) || 1;
    const pct = (Number(el.stepSlider.value) / max) * 100;
    el.stepSlider.style.setProperty("--progress", `${pct}%`);
  }
}

function updateTimeDisplay() {
  if (!state.manifest) return;
  const step = state.manifest.steps[state.stepIndex];
  const runMs = Date.parse(state.manifest.run_time);
  const validDate = new Date(runMs + step * 3600_000);
  el.validTime.textContent = formatValidDate(validDate, getLocale());
  el.validTime.dateTime = validDate.toISOString();
  el.stepOffset.textContent = `+${step}h`;
  el.stepSlider.value = String(state.stepIndex);
  syncSliderFallback();
}

function targetResolution() {
  if (state.resMode === "3") return 3;
  if (state.resMode === "4") return 4;
  return map.getZoom() >= ZOOM_R4_THRESHOLD ? 4 : 3;
}

async function fetchBinary(apiPath) {
  const res = await fetch(apiPath);
  if (!res.ok) {
    throw new Error(`HTTP ${res.status} for ${apiPath}`);
  }
  const buf = await res.arrayBuffer();
  trackBytes(buf.byteLength);
  return buf;
}

async function ensureGrid(res) {
  if (state.grids.has(res)) return state.grids.get(res);
  if (state.gridPromises.has(res)) return state.gridPromises.get(res);

  const meta = state.manifest.resolutions[String(res)];
  const promise = (async () => {
    const buf = await fetchBinary(`/api/v1/data/${meta.grid_path}`);
    const decoded = decodeGrid(buf);
    const enriched = await precomputeGridGeometry(decoded);
    state.grids.set(res, enriched);
    return enriched;
  })();

  state.gridPromises.set(res, promise);
  try {
    return await promise;
  } finally {
    state.gridPromises.delete(res);
  }
}

async function ensureFrame(res, step) {
  const key = `${res}:${step}`;
  if (state.frames.has(key)) return state.frames.get(key);
  if (state.framePromises.has(key)) return state.framePromises.get(key);

  const meta = state.manifest.resolutions[String(res)];
  const relPath = meta.step_template.replace("{step:03d}", String(step).padStart(3, "0"));
  const promise = (async () => {
    const buf = await fetchBinary(`/api/v1/data/${relPath}`);
    const decoded = decodeFrame(buf);
    state.frames.set(key, decoded);
    return decoded;
  })();

  state.framePromises.set(key, promise);
  try {
    return await promise;
  } finally {
    state.framePromises.delete(key);
  }
}

async function renderCurrentView() {
  if (!state.manifest) return;
  const res = targetResolution();
  const step = state.manifest.steps[state.stepIndex];
  state.activeRes = res;
  updateTimeDisplay();

  try {
    const [grid, frame] = await Promise.all([ensureGrid(res), ensureFrame(res, step)]);
    // Discard stale async load if user already switched step or resolution
    if (state.manifest.steps[state.stepIndex] !== step || targetResolution() !== res) {
      return;
    }
    h3Layer.setData(grid, frame);
    if (state.pinnedCell) {
      inspectLatLng(state.pinnedCell, false);
    }
    // Prefetch next step at lightweight r3 for seamless playback without wasting mobile data
    if (res === 3 && !navigator.connection?.saveData) {
      const nextStep = state.manifest.steps[(state.stepIndex + 1) % state.manifest.steps.length];
      if (!state.frames.has(`3:${nextStep}`)) {
        ensureFrame(3, nextStep).catch(() => {});
      }
    }
  } catch (err) {
    showToast(t("error.frameLoad", { detail: err.message }));
  }
}

function inspectLatLng(latlng, updateHighlight = true) {
  const grid = state.grids.get(state.activeRes);
  const step = state.manifest?.steps[state.stepIndex];
  const frame = state.frames.get(`${state.activeRes}:${step}`);
  if (!grid || !frame) return;

  const cell = globalThis.h3.latLngToCell(latlng.lat, latlng.lng, grid.resolution);
  const idx = grid.indexByCell.get(cell);
  if (idx === undefined) {
    if (updateHighlight && !state.pinnedCell) {
      h3Layer.setHighlight(-1);
      el.inspector.hidden = true;
    }
    return;
  }

  if (updateHighlight) h3Layer.setHighlight(idx);
  const locale = getLocale();
  const t2m = frame.t2m[idx];
  const tp = frame.tp[idx];
  const wind = frame.windKmh[idx];
  const dir = windCompass(frame.u10[idx], frame.v10[idx], locale);

  const fmtCoord = (v) => formatNumber(v, { minimumFractionDigits: 2, maximumFractionDigits: 2 }, locale);
  const fmtOneDec = (v) => formatNumber(v, { minimumFractionDigits: 1, maximumFractionDigits: 1 }, locale);

  el.insCoords.textContent = `${fmtCoord(latlng.lat)}°, ${fmtCoord(latlng.lng)}°`;
  el.insCell.textContent = cell;
  el.insTemp.textContent = Number.isNaN(t2m) ? "--" : `${fmtOneDec(t2m)} °C`;
  el.insRain.textContent = Number.isNaN(tp) ? "--" : `${fmtOneDec(tp)} mm`;
  el.insWind.textContent = Number.isNaN(wind)
    ? "--"
    : `${formatNumber(Math.round(wind), {}, locale)} km/h ${dir}`;
  el.inspector.hidden = false;
}

function syncBasemap() {
  const L = globalThis.L;
  const isDark = window.matchMedia("(prefers-color-scheme: dark)").matches;

  if (tileLayer) {
    map.removeLayer(tileLayer);
    tileLayer = null;
  }

  tileLayer = L.tileLayer(isDark ? TILE_DARK : TILE_LIGHT, {
    attribution: "&copy; OpenStreetMap &copy; CARTO &middot; ECMWF Open Data",
    subdomains: "abcd",
    maxZoom: 11,
    minZoom: 3,
    updateWhenIdle: true,
    keepBuffer: 1, // Low memory & fewer off-screen tile requests
  }).addTo(map);
}

function togglePlayback(forceState) {
  const next = typeof forceState === "boolean" ? forceState : !state.playing;
  state.playing = next;
  el.btnPlay.setAttribute("aria-pressed", String(next));
  updatePlayButtonLabel();

  clearInterval(state.playTimer);
  if (next && state.manifest) {
    state.playTimer = setInterval(() => {
      state.stepIndex = (state.stepIndex + 1) % state.manifest.steps.length;
      renderCurrentView();
    }, 850);
  }
}

function stepBy(delta) {
  if (!state.manifest) return;
  togglePlayback(false);
  const len = state.manifest.steps.length;
  state.stepIndex = (state.stepIndex + delta + len) % len;
  renderCurrentView();
}

function bindEvents() {
  // Layer radio switch
  document.querySelectorAll('input[name="layer"]').forEach((input) => {
    input.addEventListener("change", (e) => {
      state.layer = e.target.value;
      updateLegend();
      h3Layer.setVariable(state.layer);
    });
  });

  // Timeline controls
  el.stepSlider.addEventListener("input", (e) => {
    togglePlayback(false);
    state.stepIndex = Number(e.target.value);
    renderCurrentView();
  });
  el.btnPlay.addEventListener("click", () => togglePlayback());
  el.btnPrev.addEventListener("click", () => stepBy(-1));
  el.btnNext.addEventListener("click", () => stepBy(1));

  // Inspector close
  el.insClose.addEventListener("click", () => {
    state.pinnedCell = null;
    h3Layer.setHighlight(-1);
    el.inspector.hidden = true;
  });

  // Settings controls
  el.languageSelect?.addEventListener("change", (e) => {
    applyLocale(e.target.value, { persist: true });
  });

  el.resolutionSelect.addEventListener("change", (e) => {
    state.resMode = e.target.value;
    renderCurrentView();
  });

  // Quick city jump buttons
  el.cityList.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-lat]");
    if (!btn) return;
    map.setView([Number(btn.dataset.lat), Number(btn.dataset.lon)], Number(btn.dataset.zoom));
    document.getElementById("settings-popover").hidePopover?.();
  });

  // Map interactions
  map.on("zoomend", () => {
    if (state.resMode === "auto" && targetResolution() !== state.activeRes) {
      renderCurrentView();
    }
  });

  map.on("mousemove", (e) => {
    if (!state.pinnedCell) {
      inspectLatLng(e.latlng, true);
    }
  });

  map.on("click", (e) => {
    state.pinnedCell = e.latlng;
    inspectLatLng(e.latlng, true);
  });

  // React to OS dark/light theme changes (per Modern Web Guidance)
  const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
  darkQuery.addEventListener("change", () => {
    syncBasemap();
    h3Layer._scheduleDraw();
  });

  // Keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, select, textarea")) return;
    if (e.code === "Space") {
      e.preventDefault();
      togglePlayback();
    } else if (e.key === "ArrowRight") {
      stepBy(1);
    } else if (e.key === "ArrowLeft") {
      stepBy(-1);
    } else if (e.key === "1" || e.key === "2" || e.key === "3") {
      const mapKey = { "1": "tp", "2": "t2m", "3": "wind" }[e.key];
      const radio = document.querySelector(`input[name="layer"][value="${mapKey}"]`);
      if (radio) {
        radio.checked = true;
        radio.dispatchEvent(new Event("change"));
      }
    }
  });
}

async function init() {
  const L = globalThis.L;
  map = L.map("map", {
    center: [-18.0, -60.0],
    zoom: 4,
    minZoom: 3,
    maxZoom: 10,
    preferCanvas: true,
    maxBounds: [[-62, -92], [20, -24]],
    maxBoundsViscosity: 0.7,
  });
  syncBasemap();
  h3Layer = createH3CanvasLayer();
  h3Layer.addTo(map);
  applyLocale(getLocale(), { persist: false });
  bindEvents();

  // Register lightweight Service Worker for immutable forecast caching
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  try {
    const res = await fetch("/api/v1/latest");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const text = await res.text();
    trackBytes(new TextEncoder().encode(text).byteLength);
    state.manifest = JSON.parse(text);

    el.stepSlider.max = String(Math.max(0, state.manifest.steps.length - 1));
    el.metaModel.textContent = state.manifest.model;
    el.metaSource.textContent = translateSourceLabel(state.manifest.source, getLocale());
    el.metaRun.textContent = state.manifest.run_time;

    await renderCurrentView();
  } catch (err) {
    showToast(t("error.manifestLoad", { detail: err.message }), 6000);
  }
}

init();
