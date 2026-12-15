// Network first, so the app always shows the newest version. Only this site's own files are saved for offline use:
// sign-in and account data from the database are never stored on the device.
const C = "pf-v57";
self.addEventListener("install", e => { self.skipWaiting(); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== self.location.origin) return;
  e.respondWith(fetch(e.request).then(r => { const c = r.clone(); caches.open(C).then(x => x.put(e.request, c)); return r; })
    .catch(() => caches.match(e.request)));
});

// Phone notifications (web push, issue #53). The bot sends {title, body, url, tag}; see docs/NOTIFICATIONS.md.
// Phones require every push to show a notification, so a message that can't be read still shows a plain one.
self.addEventListener("push", e => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch (err) { m = {}; }
  const title = String(m.title || "Ballastline").slice(0, 80);
  e.waitUntil(self.registration.showNotification(title, {
    body: String(m.body || "You have an update in Ballastline.").slice(0, 240),
    icon: "view/icon-192.png", badge: "view/icon-192.png",
    tag: String(m.tag || "ballastline"),                 // a newer one with the same tag replaces the older one
    data: {url: safeUrl(m.url)},
  }));
});
// Tapping a notification opens the app on the right screen (only ever a page of this site).
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = safeUrl(e.notification.data && e.notification.data.url);
  e.waitUntil(self.clients.matchAll({type: "window", includeUncontrolled: true}).then(list => {
    const open = list.find(c => new URL(c.url).origin === self.location.origin);
    if (open) return open.focus().then(c => (c || open).navigate ? (c || open).navigate(url) : null).catch(() => self.clients.openWindow(url));
    return self.clients.openWindow(url);
  }));
});
function safeUrl(u) {
  const home = new URL("./", self.registration.scope).href;
  if (typeof u !== "string" || !/^#[a-z]+(\/[\w-]*)?$/.test(u)) return home + "#home";
  return home + u;
}
