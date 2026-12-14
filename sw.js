/* SIFT service worker: shell cache + network-first market/paper data. */
const VERSION = "sift-pwa-20261213audit2";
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

// Page loads: always the network copy (no HTTP cache), so a new HTML page never runs with old files.
// Fetch by URL rather than re-using the navigation request: Safari can fail a navigation whose
// request is re-built with options, and refuses a redirected response for a navigation.
// If the network fails, use this page's last good copy, then a small offline page. Never a blank screen
// and never a different page standing in for the one that was tapped.
const OFFLINE_HTML = '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>SIFT · offline</title></head>' +
  '<body style="font-family:-apple-system,system-ui,sans-serif;background:#f7f8fa;color:#121820;margin:0;padding:2rem 1.2rem">' +
  '<h1 style="font-size:1.4rem;margin:0 0 .6rem">This page could not load</h1>' +
  '<p style="color:#5a6b7d;line-height:1.5">SIFT could not reach the network and has no saved copy of this page yet. Check your connection and try again.</p>' +
  '<p><button onclick="location.reload()" style="font:inherit;padding:.55rem 1rem;border-radius:8px;border:1px solid #c9a24a;background:#f4e8c8">Try again</button> ' +
  '<a href="./" style="margin-left:.8rem;color:#8a5a00">SIFT home</a></p><p style="color:#5a6b7d;font-size:.8rem">Paper trading, not financial advice.</p></body></html>';

async function navigate(request) {
  const url = request.url;
  try {
    const fresh = await fetch(url, { cache: "no-store", credentials: "same-origin", redirect: "follow" });
    if (fresh.redirected) return Response.redirect(fresh.url, 302);
    if (fresh.ok) {
      const copy = fresh.clone();
      caches.open(SHELL).then((cache) => cache.put(url, copy)).catch(() => {});
    }
    return fresh;
  } catch (err) {
    const cached = (await caches.match(url)) || (url === BASE ? await caches.match(BASE + "index.html") : null);
    if (cached) return cached;
    return new Response(OFFLINE_HTML, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8", "X-SIFT-Cache": "offline" } });
  }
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
    event.respondWith(navigate(request));
    return;
  }

  event.respondWith(cacheFirst(request));
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});
