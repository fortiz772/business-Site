// Service worker: caches the static app shell only, so the PWA installs
// and launches offline. It deliberately never caches API responses —
// Section 10 requires "no sensitive data stored unencrypted in browser
// caches," and task/notification/approval data can be sensitive. The
// "offline-safe last synchronized brief" instead comes from a small,
// explicitly-chosen, non-sensitive summary the Today page writes to
// localStorage itself (see app/page.tsx) — never from this cache.
const SHELL_CACHE = "acc-shell-v1";
const SHELL_ASSETS = ["/", "/manifest.json", "/icons/icon.svg"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL_ASSETS)).catch(() => undefined)
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== SHELL_CACHE).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // Never intercept API calls — always go to the network so data stays
  // live and nothing sensitive is written into the Cache Storage API.
  if (url.pathname.startsWith("/api") || event.request.method !== "GET") {
    return;
  }

  event.respondWith(
    caches.match(event.request).then((cached) => cached || fetch(event.request).catch(() => cached))
  );
});
