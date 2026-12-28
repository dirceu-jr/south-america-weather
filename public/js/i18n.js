/**
 * Lightweight zero-dependency internationalization for South America Weather.
 * Supported locales:
 *   - es-419: South American / Latin American Spanish
 *   - pt-BR:  Brazilian Portuguese
 *   - en-US:  American English
 */

export const SUPPORTED_LOCALES = ["es-419", "pt-BR", "en-US"];
export const DEFAULT_LOCALE = "en-US";
export const LOCALE_SHORT_CODES = {
  "es-419": "ES",
  "pt-BR": "PT",
  "en-US": "EN",
};
const STORAGE_KEY = "saw:locale";

export const MESSAGES = {
  "en-US": {
    "meta.title": "South America Weather — Forecast",
    "meta.description":
      "South America Weather — Fast, low-bandwidth South America weather forecast powered by ECMWF IFS and Uber H3.",
    "brand.name": "South America Weather",

    "aria.controls": "Weather controls",
    "aria.layer": "Weather layer",
    "aria.selectVariable": "Select forecast variable",
    "aria.settingsBtn": "Options, cities, and data usage",
    "aria.main": "South America H3 weather map",
    "aria.map": "Interactive weather map of South America",
    "aria.inspector": "Selected cell forecast",
    "aria.closeInspector": "Close cell readout",
    "aria.legend": "Color scale",
    "aria.timeline": "Forecast timeline",
    "aria.play": "Play forecast animation",
    "aria.pause": "Pause forecast animation",
    "aria.prevStep": "Previous 6-hour step",
    "aria.nextStep": "Next 6-hour step",
    "aria.stepSlider": "Forecast time step",
    "aria.optionsPanel": "Options and forecast details",
    "aria.closeOptions": "Close options",
    "aria.leafletTitle": "A JavaScript library for interactive maps",

    "layer.tp": "Rain",
    "layer.t2m": "Temp",
    "layer.wind": "Wind",

    "legend.tp": "Rain (mm / 6h)",
    "legend.t2m": "Temperature (°C)",
    "legend.wind": "Wind Speed (km/h)",

    "inspector.temp": "Temp",
    "inspector.rain": "Rain (6h)",
    "inspector.wind": "Wind",

    "timeline.loading": "Loading forecast…",

    "panel.title": "Options & Info",
    "panel.language": "Language",
    "panel.resolution": "H3 Resolution",
    "panel.resAuto": "Auto (r3 overview / r4 zoom)",
    "panel.res3": "Force H3 r3 (~60 km, lightest)",
    "panel.res4": "Force H3 r4 (~22 km, detailed)",
    "panel.quickJump": "Quick Jump",
    "panel.detailsSummary": "Model & Bandwidth Details",
    "panel.metaModel": "Active Model",
    "panel.metaSource": "Source",
    "panel.metaRun": "Run Time",
    "panel.metaWire": "Wire Format",
    "panel.metaBytes": "Session Data",
    "panel.wireFormatValue": "WLG1/WLF1 int16 columnar H3",

    "city.saoPaulo": "São Paulo",
    "city.rio": "Rio de Janeiro",
    "city.buenosAires": "Buenos Aires",
    "city.bogota": "Bogotá",
    "city.lima": "Lima",
    "city.santiago": "Santiago",
    "city.manaus": "Manaus",
    "city.southAmerica": "South America",

    "source.ecmwf": "ECMWF IFS 0.25° Open Data",
    "source.synthetic": "Synthetic South America Sample (ECMWF IFS schema)",

    "error.frameLoad": "Failed to load forecast frame: {detail}",
    "error.manifestLoad": "Unable to load forecast manifest: {detail}",
  },

  "es-419": {
    "meta.title": "Clima Sudamérica — Pronóstico",
    "meta.description":
      "Clima Sudamérica — Pronóstico meteorológico rápido y de bajo consumo para Sudamérica con ECMWF IFS y Uber H3.",
    "brand.name": "Clima Sudamérica",

    "aria.controls": "Controles del clima",
    "aria.layer": "Capa meteorológica",
    "aria.selectVariable": "Seleccionar variable del pronóstico",
    "aria.settingsBtn": "Opciones, ciudades y uso de datos",
    "aria.main": "Mapa meteorológico H3 de Sudamérica",
    "aria.map": "Mapa meteorológico interactivo de Sudamérica",
    "aria.inspector": "Pronóstico de la celda seleccionada",
    "aria.closeInspector": "Cerrar lectura de la celda",
    "aria.legend": "Escala de colores",
    "aria.timeline": "Línea de tiempo del pronóstico",
    "aria.play": "Reproducir animación del pronóstico",
    "aria.pause": "Pausar animación del pronóstico",
    "aria.prevStep": "Paso anterior de 6 horas",
    "aria.nextStep": "Siguiente paso de 6 horas",
    "aria.stepSlider": "Paso horario del pronóstico",
    "aria.optionsPanel": "Opciones y detalles del pronóstico",
    "aria.closeOptions": "Cerrar opciones",
    "aria.leafletTitle": "Biblioteca JavaScript para mapas interactivos",

    "layer.tp": "Lluvia",
    "layer.t2m": "Temp.",
    "layer.wind": "Viento",

    "legend.tp": "Lluvia (mm / 6h)",
    "legend.t2m": "Temperatura (°C)",
    "legend.wind": "Velocidad del viento (km/h)",

    "inspector.temp": "Temp.",
    "inspector.rain": "Lluvia (6h)",
    "inspector.wind": "Viento",

    "timeline.loading": "Cargando pronóstico…",

    "panel.title": "Opciones e información",
    "panel.language": "Idioma",
    "panel.resolution": "Resolución H3",
    "panel.resAuto": "Automática (vista r3 / zoom r4)",
    "panel.res3": "Forzar H3 r3 (~60 km, más liviano)",
    "panel.res4": "Forzar H3 r4 (~22 km, detallado)",
    "panel.quickJump": "Salto rápido",
    "panel.detailsSummary": "Detalles del modelo y datos",
    "panel.metaModel": "Modelo activo",
    "panel.metaSource": "Fuente",
    "panel.metaRun": "Hora de emisión",
    "panel.metaWire": "Formato binario",
    "panel.metaBytes": "Datos de la sesión",
    "panel.wireFormatValue": "WLG1/WLF1 int16 columnar H3",

    "city.saoPaulo": "São Paulo",
    "city.rio": "Río de Janeiro",
    "city.buenosAires": "Buenos Aires",
    "city.bogota": "Bogotá",
    "city.lima": "Lima",
    "city.santiago": "Santiago",
    "city.manaus": "Manaos",
    "city.southAmerica": "Sudamérica",

    "source.ecmwf": "ECMWF IFS 0.25° Datos Abiertos",
    "source.synthetic": "Muestra sintética de Sudamérica (esquema ECMWF IFS)",

    "error.frameLoad": "No se pudo cargar el cuadro del pronóstico: {detail}",
    "error.manifestLoad": "No se pudo cargar el manifiesto del pronóstico: {detail}",
  },

  "pt-BR": {
    "meta.title": "Clima América do Sul — Previsão",
    "meta.description":
      "Clima América do Sul — Previsão do tempo rápida e de baixo consumo de dados para a América do Sul com ECMWF IFS e Uber H3.",
    "brand.name": "Clima América do Sul",

    "aria.controls": "Controles do tempo",
    "aria.layer": "Camada meteorológica",
    "aria.selectVariable": "Selecionar variável da previsão",
    "aria.settingsBtn": "Opções, cidades e uso de dados",
    "aria.main": "Mapa meteorológico H3 da América do Sul",
    "aria.map": "Mapa meteorológico interativo da América do Sul",
    "aria.inspector": "Previsão da célula selecionada",
    "aria.closeInspector": "Fechar leitura da célula",
    "aria.legend": "Escala de cores",
    "aria.timeline": "Linha do tempo da previsão",
    "aria.play": "Reproduzir animação da previsão",
    "aria.pause": "Pausar animação da previsão",
    "aria.prevStep": "Etapa anterior de 6 horas",
    "aria.nextStep": "Próxima etapa de 6 horas",
    "aria.stepSlider": "Etapa horária da previsão",
    "aria.optionsPanel": "Opções e detalhes da previsão",
    "aria.closeOptions": "Fechar opções",
    "aria.leafletTitle": "Biblioteca JavaScript para mapas interativos",

    "layer.tp": "Chuva",
    "layer.t2m": "Temp.",
    "layer.wind": "Vento",

    "legend.tp": "Chuva (mm / 6h)",
    "legend.t2m": "Temperatura (°C)",
    "legend.wind": "Velocidade do vento (km/h)",

    "inspector.temp": "Temp.",
    "inspector.rain": "Chuva (6h)",
    "inspector.wind": "Vento",

    "timeline.loading": "Carregando previsão…",

    "panel.title": "Opções e informações",
    "panel.language": "Idioma",
    "panel.resolution": "Resolução H3",
    "panel.resAuto": "Automática (visão r3 / zoom r4)",
    "panel.res3": "Forçar H3 r3 (~60 km, mais leve)",
    "panel.res4": "Forçar H3 r4 (~22 km, detalhado)",
    "panel.quickJump": "Acesso rápido",
    "panel.detailsSummary": "Detalhes do modelo e dados",
    "panel.metaModel": "Modelo ativo",
    "panel.metaSource": "Fonte",
    "panel.metaRun": "Hora da rodada",
    "panel.metaWire": "Formato binário",
    "panel.metaBytes": "Dados da sessão",
    "panel.wireFormatValue": "WLG1/WLF1 int16 colunar H3",

    "city.saoPaulo": "São Paulo",
    "city.rio": "Rio de Janeiro",
    "city.buenosAires": "Buenos Aires",
    "city.bogota": "Bogotá",
    "city.lima": "Lima",
    "city.santiago": "Santiago",
    "city.manaus": "Manaus",
    "city.southAmerica": "América do Sul",

    "source.ecmwf": "ECMWF IFS 0.25° Dados Abertos",
    "source.synthetic": "Amostra sintética da América do Sul (esquema ECMWF IFS)",

    "error.frameLoad": "Falha ao carregar o quadro da previsão: {detail}",
    "error.manifestLoad": "Não foi possível carregar o manifesto da previsão: {detail}",
  },
};

export const COMPASS_LABELS = {
  "en-US": ["N", "NE", "E", "SE", "S", "SW", "W", "NW"],
  "es-419": ["N", "NE", "E", "SE", "S", "SO", "O", "NO"],
  "pt-BR": ["N", "NE", "L", "SE", "S", "SO", "O", "NO"],
};

const SOURCE_KEY_BY_RAW = {
  "ECMWF IFS 0.25° Open Data": "source.ecmwf",
  "Synthetic South America Sample (ECMWF IFS schema)": "source.synthetic",
};

/**
 * Map any BCP-47 language tag (e.g. "es-AR", "pt", "en-GB") to a supported locale,
 * or null if unrecognized.
 */
export function matchSupportedLocale(tag) {
  if (!tag || typeof tag !== "string") return null;
  const normalized = tag.trim().toLowerCase().replaceAll("_", "-");
  if (normalized === "es" || normalized.startsWith("es-")) return "es-419";
  if (normalized === "pt" || normalized.startsWith("pt-")) return "pt-BR";
  if (normalized === "en" || normalized.startsWith("en-")) return "en-US";
  return null;
}

function readStoredLocale() {
  try {
    return matchSupportedLocale(globalThis.localStorage?.getItem(STORAGE_KEY));
  } catch {
    return null;
  }
}

function writeStoredLocale(locale) {
  try {
    globalThis.localStorage?.setItem(STORAGE_KEY, locale);
  } catch {
    // Ignore storage errors in restricted/private browsing contexts
  }
}

/**
 * Resolve initial locale from:
 *   1. `?lang=` query parameter
 *   2. Persisted user preference in localStorage
 *   3. Browser language list (`navigator.languages` / `navigator.language`)
 *   4. Default fallback (`en-US`)
 */
export function detectLocale() {
  if (globalThis.location?.search) {
    const queryLang = new URLSearchParams(globalThis.location.search).get("lang");
    const matchedQuery = matchSupportedLocale(queryLang);
    if (matchedQuery) return matchedQuery;
  }

  const stored = readStoredLocale();
  if (stored) return stored;

  const browserTags = Array.isArray(globalThis.navigator?.languages) && globalThis.navigator.languages.length > 0
    ? globalThis.navigator.languages
    : [globalThis.navigator?.language];

  for (const tag of browserTags) {
    const matched = matchSupportedLocale(tag);
    if (matched) return matched;
  }

  return DEFAULT_LOCALE;
}

let activeLocale = detectLocale();

export function getLocale() {
  return activeLocale;
}

export function setLocale(nextLocale, { persist = true } = {}) {
  const resolved = matchSupportedLocale(nextLocale) ?? DEFAULT_LOCALE;
  activeLocale = resolved;
  if (persist) {
    writeStoredLocale(resolved);
  }
  return activeLocale;
}

/**
 * Look up a translation key with optional `{name}` token interpolation.
 */
export function t(key, params = null, locale = activeLocale) {
  const dict = MESSAGES[locale] ?? MESSAGES[DEFAULT_LOCALE];
  const raw = dict[key] ?? MESSAGES[DEFAULT_LOCALE][key] ?? key;
  if (!params) return raw;
  return raw.replace(/\{(\w+)\}/g, (_, name) =>
    Object.hasOwn(params, name) ? String(params[name]) : `{${name}}`
  );
}

/**
 * Localize known manifest source labels while preserving unknown custom strings.
 */
export function translateSourceLabel(rawSource, locale = activeLocale) {
  if (!rawSource) return "--";
  const key = SOURCE_KEY_BY_RAW[rawSource];
  return key ? t(key, null, locale) : rawSource;
}

/**
 * Format a number using the active locale's decimal and grouping conventions.
 */
export function formatNumber(value, options = {}, locale = activeLocale) {
  return new Intl.NumberFormat(locale, options).format(value);
}

/**
 * Format a forecast valid date/time in the user's local timezone using the active locale.
 */
export function formatValidDate(date, locale = activeLocale) {
  return new Intl.DateTimeFormat(locale, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

/**
 * Apply the active locale to `<html lang>`, `<title>`, `<meta name="description">`,
 * and all `[data-i18n]` / `[data-i18n-aria]` elements in the document.
 */
export function applyTranslations(root = document, locale = activeLocale) {
  if (root === document && document.documentElement) {
    document.documentElement.lang = locale;
    document.title = t("meta.title", null, locale);
    const metaDesc = document.querySelector('meta[name="description"]');
    if (metaDesc) {
      metaDesc.setAttribute("content", t("meta.description", null, locale));
    }
  }

  root.querySelectorAll("[data-i18n]").forEach((node) => {
    const key = node.dataset.i18n;
    if (key) {
      node.textContent = t(key, null, locale);
    }
  });

  root.querySelectorAll("[data-i18n-aria]").forEach((node) => {
    const key = node.dataset.i18nAria;
    if (key) {
      node.setAttribute("aria-label", t(key, null, locale));
    }
  });
}
