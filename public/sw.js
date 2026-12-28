/**
 * South America Weather Service Worker:
 *  - CacheFirst for immutable versioned forecast binaries (/api/v1/data/runs/*) & vendor assets
 *  - StaleWhileRevalidate for /api/v1/latest & /api/v1/models
 *  - NetworkFirst for HTML navigation
 */

const SHELL_CACHE = "south-america-weather-shell-v2";
const DATA_CACHE = "south-america-weather-data-v1";
const MAX_DATA_ENTRIES = 80;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) =>
      cache.addAll([
        "/",
        "/css/app.css",
        "/vendor/leaflet.css",
        "/vendor/leaflet.js",
        "/vendor/h3-js.umd.js",
        "/js/app.js",
        "/js/decoder.js",
        "/js/h3-layer.js",
        "/js/i18n.js",
        "/js/scales.js",
      ])
    )
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== SHELL_CACHE && k !== DATA_CACHE)
          .map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

async function trimCache(cacheName, maxEntries) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  if (keys.length > maxEntries) {
    await Promise.all(keys.slice(0, keys.length - maxEntries).map((k) => cache.delete(k)));
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // 1. Immutable forecast run binaries & self-hosted vendor libraries -> CacheFirst
  if (url.pathname.startsWith("/api/v1/data/runs/") || url.pathname.startsWith("/vendor/")) {
    event.respondWith(
      caches.open(DATA_CACHE).then(async (cache) => {
        const cached = await cache.match(request);
        if (cached) return cached;
        const response = await fetch(request);
        if (response.ok) {
          cache.put(request, response.clone());
          trimCache(DATA_CACHE, MAX_DATA_ENTRIES);
        }
        return response;
      })
    );
    return;
  }

  // 2. Latest manifest & models -> StaleWhileRevalidate
  if (url.pathname.startsWith("/api/v1/")) {
    event.respondWith(
      caches.open(DATA_CACHE).then(async (cache) => {
        const cached = await cache.match(request);
        const networkPromise = fetch(request).then((res) => {
          if (res.ok) cache.put(request, res.clone());
          return res;
        });
        return cached || networkPromise;
      })
    );
    return;
  }

  // 3. HTML navigation -> NetworkFirst
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((res) => {
          const copy = res.clone();
          caches.open(SHELL_CACHE).then((c) => c.put(request, copy));
          return res;
        })
        .catch(() => caches.match("/"))
    );
  }
});
