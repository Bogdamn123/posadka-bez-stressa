const CACHE_PREFIX = "posadka-mobile-";
const CACHE = CACHE_PREFIX + "v1";
const SHELL = ["./", "./index.html", "./app.css", "./app.js", "./demo.json", "./manifest.webmanifest", "./icon-192.png", "./icon-512.png"];
const scope = self.registration.scope;
const assets = new Set(SHELL.map((path) => new URL(path, scope).href));

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => {
    return cache.addAll(SHELL.map((path) => new Request(new URL(path, scope), { cache: "reload" })));
  }));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then(async (names) => {
    await Promise.all(names.filter((name) => name.startsWith(CACHE_PREFIX) && name !== CACHE).map((name) => caches.delete(name)));
    await self.clients.claim();
  }));
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  url.search = "";
  const key = event.request.mode === "navigate" && assets.has(url.href) ? scope : url.href;
  if (event.request.method !== "GET" || !assets.has(key)) return;
  event.respondWith(caches.open(CACHE).then(async (cache) => {
    return await cache.match(key) || await fetch(event.request);
  }));
});
