// Cloze: works offline once opened. Bump the version when the app or decks change.
const V = 10, C = "cloze-v" + V;
const FILES = ["./", "index.html", "manifest.webmanifest", "icon.svg", "data/pol.json", "data/cym.json", "data/deu.json", "data/nob.json"];
// "reload" skips the browser's own cache, which could still hold the previous version for some minutes
self.addEventListener("install", e => e.waitUntil(caches.open(C).then(c => c.addAll(FILES.map(f => new Request(f, { cache: "reload" })))).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil((async () => {
  // other apps share this address, so only this app's caches are touched
  const old = (await caches.keys()).filter(k => k.startsWith("cloze-") && k !== C);
  await Promise.all(old.map(k => caches.delete(k)));
  await self.clients.claim();
  // Pages from before v10 don't look for updates themselves, and Dune can keep one open for days: reload them.
  // Without the #lang part, or it would count as a move within the page.
  if (old.some(k => +k.slice(7) < 10)) for (const c of await self.clients.matchAll({ type: "window" })) c.navigate(c.url.split("#")[0]).catch(() => {});
})()));
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  e.respondWith(caches.open(C).then(c => c.match(e.request, { ignoreSearch: true })).then(hit => hit || fetch(e.request).then(r => {
    if (r.ok && new URL(e.request.url).origin === location.origin) { const copy = r.clone(); caches.open(C).then(c => c.put(e.request, copy)); }
    return r;
  })));
});
