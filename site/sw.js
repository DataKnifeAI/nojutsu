const CACHE = "nojutsu-v24";
const ASSETS = [
  "/",
  "/index.html",
  "/styles.css",
  "/theme.js",
  "/app.js",
  "/catalog.json",
  "/members.json",
  "/manifest.webmanifest",
  "/assets/icons/nojutsu-favicon.svg",
  "/assets/cursor-arrow.svg",
  "/assets/cursor-pointer.svg",
  "/assets/nojutsu-hero.jpg",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(ASSETS)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const path = new URL(event.request.url).pathname;
  if (path.startsWith("/overlay/") || path === "/bills.json" || path === "/bills") {
    event.respondWith(fetch(event.request));
    return;
  }
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(event.request, copy));
        return response;
      })
      .catch(() => caches.match(event.request).then((hit) => hit || caches.match("/index.html")))
  );
});
