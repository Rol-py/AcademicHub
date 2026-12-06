/* Academic Hub service worker: app shell caching and Web Push notifications. */

const CACHE_NAME = 'academic-hub-v1';
const SHELL = '/';
const ICON = '/static/app/icons/icon-192.png';
const BADGE = '/static/app/icons/badge-96.png';

const OFFLINE_HTML = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Academic Hub</title><style>
html,body{height:100%;margin:0}body{display:grid;place-items:center;background:#0b0d10;color:#eef1f6;
font-family:system-ui,-apple-system,"Segoe UI",sans-serif;text-align:center;padding:24px}
main{max-width:340px}h1{font-size:22px;font-weight:600;letter-spacing:-.02em}p{color:#9aa3af;line-height:1.6}
</style></head><body><main><h1>You are offline</h1>
<p>Academic Hub will reopen as soon as your connection returns. Your saved records are still on the server.</p>
</main></body></html>`;

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll([SHELL, '/manifest.webmanifest']))
      .catch(() => undefined)
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') self.skipWaiting();
  if (event.data && event.data.type === 'PING') {
    event.source?.postMessage({ type: 'PONG' });
  }
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/') || url.pathname === '/sw.js') return;

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(SHELL, copy));
          return response;
        })
        .catch(async () => {
          const cached = await caches.match(SHELL);
          if (cached) return cached;
          return new Response(OFFLINE_HTML, {
            headers: { 'Content-Type': 'text/html; charset=utf-8' },
          });
        })
    );
    return;
  }

  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(request).then((cached) => {
        const network = fetch(request)
          .then((response) => {
            if (response && response.ok) {
              const copy = response.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
            }
            return response;
          })
          .catch(() => cached);
        return cached || network;
      })
    );
  }
});

self.addEventListener('push', (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (error) {
    payload = { title: 'Academic Hub', body: event.data ? event.data.text() : '' };
  }

  const title = payload.title || 'Academic Hub';
  const options = {
    body: payload.body || '',
    icon: ICON,
    badge: BADGE,
    tag: payload.tag || undefined,
    renotify: Boolean(payload.tag),
    silent: false,
    data: { url: payload.url || '/' },
    timestamp: payload.timestamp || Date.now(),
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || '/';
  const absolute = new URL(target, self.location.origin).href;

  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clientList) => {
      for (const client of clientList) {
        if (client.url.indexOf(self.location.origin) === 0 && 'focus' in client) {
          if ('navigate' in client) client.navigate(absolute);
          return client.focus();
        }
      }
      if (self.clients.openWindow) return self.clients.openWindow(absolute);
      return undefined;
    })
  );
});

self.addEventListener('pushsubscriptionchange', (event) => {
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clientList) => {
      clientList.forEach((client) =>
        client.postMessage({ type: 'pushsubscriptionchange' })
      );
    })
  );
});
