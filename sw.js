// Cache only public app files under this service worker’s scope.
const C = self.registration.scope + "static-pf-v6532";
const scope = self.registration.scope;
// What the app needs to open, saved on the first visit so it works without internet from then on (#500). One that fails is skipped.
const CORE = ["./", "vendor/supabase-2.119.2.js", "vendor/fonts/Figtree.ttf", "vendor/fonts/bricolage-grotesque-latin.woff2", "el-assets/mark-dark.svg", "el-assets/mark-light.svg"];
self.addEventListener("install", e => e.waitUntil((async () => {
  const c = await caches.open(C);
  await Promise.all(CORE.map(f => c.add(f).catch(() => {})));
  await self.skipWaiting();
})()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(k => k !== C && (k.startsWith(scope + "static-") || /^pf-v\d+$/.test(k))).map(k => caches.delete(k)));
  await self.clients.claim();
})()));
self.addEventListener("fetch", e => {
  const req = e.request, u = new URL(req.url);
  if (req.method !== "GET" || !u.href.startsWith(scope) || req.headers.has("authorization") ||
      (u.search && !/^\?v=\d+$/.test(u.search)) || req.cache === "no-store") return;
  e.respondWith((async () => {
    let response;
    try { response = await fetch(req); }
    catch (error) {
      const stored = await caches.match(req, {cacheName: C});
      if (stored) return stored;
      throw error;
    }
    if (response.status === 200 && !response.redirected && response.type === "basic" &&
        !/private|no-store/i.test(response.headers.get("cache-control") || "")) {
      try { await (await caches.open(C)).put(req, response.clone()); } catch {}
    }
    return response;
  })());
});

// Phone notifications (web push, issue #53). The bot sends {title, body, url, tag}; see docs/NOTIFICATIONS.md.
// Phones require every push to show a notification, so a message that can't be read still shows a plain one.
self.addEventListener("push", e => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch (err) { m = {}; }
  const title = String(m.title || "Ellesmont").slice(0, 80);
  e.waitUntil(self.registration.showNotification(title, {
    body: String(m.body || "You have an update in Ellesmont.").slice(0, 240),
    icon: "el-assets/icon-192.png", badge: "el-assets/icon-192.png",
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
