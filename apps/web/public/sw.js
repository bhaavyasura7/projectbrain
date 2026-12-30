// B33 Minimal read-only static asset service worker.
// Never caches /api/, /auth/, /webhooks/, or project mutation responses.
self.addEventListener("install", (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (
    url.origin !== self.location.origin ||
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/auth") ||
    url.pathname.startsWith("/webhooks/") ||
    url.pathname.startsWith("/projects/")
  ) {
    return;
  }
  if (url.pathname.startsWith("/_next/static/") || url.pathname.endsWith(".svg")) {
    event.respondWith(
      caches.open("pb-static-v1").then((cache) =>
        cache.match(req).then(
          (cached) =>
            cached ||
            fetch(req).then((resp) => {
              if (resp.ok) cache.put(req, resp.clone());
              return resp;
            }),
        ),
      ),
    );
  }
});
