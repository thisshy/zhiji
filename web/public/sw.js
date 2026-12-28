// Only static assets belong in this cache. Local voices and history never do.
const v = 'zhiji-shell-18'
self.addEventListener('install', (e) =>
  e.waitUntil(
    caches
      .open(v)
      .then((c) => c.addAll(['/', '/mark.svg', '/icon-192.png']))
      .then(() => self.skipWaiting()),
  ),
)
self.addEventListener('activate', (e) =>
  e.waitUntil(
    caches
      .keys()
      .then((names) =>
        Promise.all(
          names.filter((x) => x.startsWith('zhiji-shell-') && x !== v).map((x) => caches.delete(x)),
        ),
      )
      .then(() => self.clients.claim()),
  ),
)
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url)
  if (u.origin !== location.origin || e.request.method !== 'GET' || u.pathname.startsWith('/api/')) return
  if (u.pathname === '/' || u.pathname.startsWith('/assets/') || u.pathname.endsWith('.svg')) {
    e.respondWith(
      fetch(e.request)
        .then((r) => {
          if (r.ok) {
            const copy = r.clone()
            caches.open(v).then((c) => c.put(e.request, copy))
          }
          return r
        })
        .catch(() => caches.match(e.request)),
    )
  }
})
