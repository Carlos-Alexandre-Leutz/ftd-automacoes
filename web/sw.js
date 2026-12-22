// Service worker do site: recebe o push enviado pelo computador (scripts/webpush.py) e mostra a notificação.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch { d = { body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(d.title || "FTD automações", { body: d.body || "", data: { url: d.url || "./" }, tag: d.tag || undefined, icon: "icon.png" }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || "./", self.registration.scope).href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((cs) => {
    const c = cs[0];
    return c ? c.focus().then(() => ("navigate" in c ? c.navigate(url) : null)) : self.clients.openWindow(url);
  }));
});
