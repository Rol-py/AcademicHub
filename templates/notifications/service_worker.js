/* Academic Hub service worker — offline shell, static caching and Web Push. */
const CACHE_NAME = "{{ cache_name }}";
const OFFLINE_URL = "/offline/";
const STATIC_PREFIX = "{{ static_url }}";
const ASSET_VERSION = "{{ asset_version }}";
const PRECACHE = [
  OFFLINE_URL,
  "{{ static_url }}css/app.css?v=" + ASSET_VERSION,
  "{{ static_url }}js/app.js?v=" + ASSET_VERSION,
  "{{ static_url }}img/favicon.svg",
  "{{ static_url }}img/pwa-192.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
      .catch(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Navigations: network first, offline page as the fallback.
  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
    return;
  }

  // Static assets: network first so updates land immediately, with the cache
  // kept as an offline fallback. (Cache-first here is what once pinned an old
  // app.js in place and stopped the theme toggle from working.)
  if (url.pathname.startsWith(STATIC_PREFIX)) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(() => caches.match(request))
    );
  }
});

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (error) {
    data = { title: "Academic Hub", body: event.data ? event.data.text() : "" };
  }

  const title = data.title || "Academic Hub";
  const options = {
    body: data.body || "",
    icon: STATIC_PREFIX + "img/pwa-192.png",
    badge: STATIC_PREFIX + "img/pwa-192.png",
    tag: data.tag || undefined,
    renotify: false,
    data: { url: data.url || "/" },
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || "/";

  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((clientList) => {
        for (const client of clientList) {
          if (client.url.indexOf(self.location.origin) === 0 && "focus" in client) {
            if ("navigate" in client) client.navigate(target);
            return client.focus();
          }
        }
        if (self.clients.openWindow) return self.clients.openWindow(target);
        return undefined;
      })
  );
});

function readCookie(name) {
  const match = document.cookie.match(new RegExp("(^|; )" + name + "=([^;]*)"));
  return match ? decodeURIComponent(match[2]) : "";
}

self.addEventListener("pushsubscriptionchange", (event) => {
  const options = event.oldSubscription
    ? {
        userVisibleOnly: true,
        applicationServerKey: event.oldSubscription.options.applicationServerKey,
      }
    : undefined;

  event.waitUntil(
    self.registration.pushManager
      .subscribe(options)
      .then((subscription) =>
        fetch("/notifications/subscribe/", {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": readCookie("csrftoken"),
          },
          body: JSON.stringify(subscription.toJSON()),
        })
      )
      .catch(() => undefined)
  );
});
