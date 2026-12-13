/* SIFT service worker: shell cache + network-first market/paper data. */
const VERSION = "sift-pwa-20261213terminal3b";
const SHELL = VERSION + "-shell";
const RUNTIME = VERSION + "-runtime";

const BASE = self.registration.scope;
const PRECACHE = [
  BASE,
  BASE + "index.html",
  BASE + "styles.css",
  BASE + "terminal.css",
  BASE + "terminal.js",
  BASE + "site-chrome.js",
  BASE + "site-config.js",
  BASE + "site.webmanifest",
  BASE + "favicon.svg",
  BASE + "favicon.ico",
  BASE + "favicon-32.png",
  BASE + "favicon-16.png",
  BASE + "apple-touch-icon.png",
  BASE + "icon-192.png",
  BASE + "icon-512.png",
  BASE + "icon-192-maskable.png",
  BASE + "icon-512-maskable.png",
  BASE + "brand-mark.svg",
  BASE + "sift-share-logo.jpg",
  BASE + "bots.html",
  BASE + "scoreboard.html",
  BASE + "research.html",
  BASE + "follow_money.html",
  BASE + "methodology.html",
  BASE + "disclaimer.html",
  BASE + "launch.html",
  BASE + "launch/index.html"
];

const DATA_HINT = /(?:^|\/)(data\.js|research_data\.js|new_experiments_data\.js|history\.json|ranks\.json|updates\.json|template\.json|data\/|paper_tests\/|memescan\/data\/|research\/)/i;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL).then((cache) => cache.addAll(PRECACHE)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== SHELL && key !== RUNTIME).map((key) => caches.delete(key)))
    ).then(() => self.clients.claim())
  );
});

function isDataRequest(url) {
  return DATA_HINT.test(url.pathname + url.search) || /\.(?:json|csv)$/i.test(url.pathname);
}

function isNavigation(request) {
  return request.mode === "navigate" || (request.headers.get("accept") || "").includes("text/html");
}

async function networkFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const fresh = await fetch(request, { cache: "no-store" });
    if (fresh && fresh.ok) {
      cache.put(request, fresh.clone());
    }
    return fresh;
  } catch (err) {
    const cached = await cache.match(request);
    if (cached) {
      const headers = new Headers(cached.headers);
      headers.set("X-SIFT-Cache", "stale");
      return new Response(cached.body, {
        status: cached.status,
        statusText: cached.statusText,
        headers
      });
    }
    throw err;
  }
}

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  const fresh = await fetch(request);
  if (fresh && fresh.ok && request.method === "GET") {
    const cache = await caches.open(RUNTIME);
    cache.put(request, fresh.clone());
  }
  return fresh;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (isDataRequest(url)) {
    event.respondWith(
      networkFirst(request, RUNTIME).catch(() =>
        new Response(JSON.stringify({ offline: true, error: "SIFT data unavailable offline" }), {
          status: 503,
          headers: { "Content-Type": "application/json", "X-SIFT-Cache": "unavailable" }
        })
      )
    );
    return;
  }

  if (isNavigation(request)) {
    event.respondWith(
      fetch(request, { cache: "no-store" })
        .then((fresh) => {
          const copy = fresh.clone();
          caches.open(SHELL).then((cache) => cache.put(request, copy));
          return fresh;
        })
        .catch(() => caches.match(request).then((cached) => cached || caches.match(BASE + "index.html")))
    );
    return;
  }

  event.respondWith(cacheFirst(request));
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});
