// Caches only the public shell, static assets and the (data-free) on-field form page.
const C = 'rn1', OK = ['/', '/onfield', '/static/app.css', '/static/app.js'];
self.addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(['/', '/static/app.css', '/static/app.js']))));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url); if (e.request.method !== 'GET' || !OK.includes(u.pathname)) return;
  e.respondWith(fetch(e.request).then(r => { const k = r.clone(); caches.open(C).then(c => c.put(e.request, k)); return r; }).catch(() => caches.match(e.request)));
});
