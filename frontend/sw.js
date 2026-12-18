/* Service worker for the installable phone app (PWA). Caches only the static shell under /app/ so the app opens fast and shows
   its sign-in screen offline. It never caches API calls, tokens or medical data (those are not under /app/ and are ignored here). */
const CACHE = "healthchain-shell-v1";
const SHELL = ["index.html", "css/tokens.css", "css/style.css", "css/otp.css", "js/theme.js", "icon-192.png", "icon-512.png", "favicon.svg", "manifest.webmanifest"];
self.addEventListener("install", (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || !u.pathname.startsWith("/app/")) return;   // API etc.: untouched
  if (e.request.mode === "navigate") {                                                                       // pages: network first
    e.respondWith(fetch(e.request).catch(() => caches.match("index.html")));
    return;
  }
  e.respondWith(caches.match(e.request).then((hit) => {                                                       // static files: cache, refresh in background
    const net = fetch(e.request).then((r) => { if (r.ok) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); } return r; }).catch(() => hit);
    return hit || net;
  }));
});
