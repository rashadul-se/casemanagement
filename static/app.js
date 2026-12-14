const $ = s => document.querySelector(s), net = $('#net');
$('#menu').onclick = () => $('#side').classList.toggle('open');
const upd = () => { net.className = navigator.onLine ? 'ok' : 'bad' }; upd();
const get = () => JSON.parse(localStorage.getItem('queue') || '[]'), put = q => localStorage.setItem('queue', JSON.stringify(q));
const esc = s => String(s).replace(/[<>&'"]/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;',"'":'&apos;','"':'&quot;'}[c]));
document.querySelectorAll('form[data-offline]').forEach(f => f.addEventListener('submit', e => {
  if (navigator.onLine) return; e.preventDefault();
  const d = Object.fromEntries(new FormData(f)); delete d._csrf;
  put([...get(), {k: crypto.randomUUID(), t: f.dataset.offline, d}]); f.reset(); alert('Saved offline. It will sync automatically.');
}));
async function flush() {
  const q = get(); if (!q.length || !navigator.onLine) return;
  const x = '<batch>' + q.map(o => '<item><_table>' + o.t + '</_table><_key>' + o.k + '</_key>' + Object.entries(o.d).map(([k, v]) => `<${k}>${esc(v)}</${k}>`).join('') + '</item>').join('') + '</batch>';
  try { const r = await fetch('/api/v1/sync', {method: 'POST', headers: {'Content-Type': 'application/xml', 'X-CSRF': $('meta[name=csrf]').content}, body: x}); if (r.ok) put([]); } catch (e) {}
}
addEventListener('online', () => { upd(); flush(); }); addEventListener('offline', upd); flush();
const m = $('#map'); if (m && window.L) {
  const map = L.map('map').setView([25, 30], 2); L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {attribution: '&copy; OpenStreetMap'}).addTo(map);
  JSON.parse(m.dataset.points).forEach(p => L.circleMarker([p.lat, p.lon], {radius: 6 + 3 * Math.sqrt(p.n), color: '#1d4ed8'}).bindTooltip(p.name + ': ' + p.n).addTo(map));
}
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');
