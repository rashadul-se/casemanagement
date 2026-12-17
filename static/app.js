const stub = {setAttribute() {}, classList: {toggle() {}, contains() { return false; }}, dataset: {}, style: {}, set onclick(f) {}};
const $ = s => document.querySelector(s) || stub, net = $('#net');

// ---- UI: drawer, expand/collapse, density, remembered state, row clamping ----
const side = $('#side'), scrim = $('#scrim'), ls = (k, v) => { try { return v === undefined ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch (e) {} };
const drawer = on => { side.classList.toggle('open', on); scrim.classList.toggle('on', on); $('#menu').setAttribute('aria-expanded', on); };
$('#menu').onclick = () => drawer(!side.classList.contains('open')); scrim.onclick = () => drawer(false);
addEventListener('keydown', e => { if (e.key === 'Escape') drawer(false); });
const cards = [...document.querySelectorAll('details.card')], ui = JSON.parse(ls('ui') || '{}'), pk = location.pathname + ':';
cards.forEach(d => { const k = pk + d.dataset.k; if (k in ui) d.open = ui[k]; d.addEventListener('toggle', () => { ui[k] = d.open; ls('ui', JSON.stringify(ui)); }); });
const ex = $('#expand'); ex.onclick = () => { const on = ex.getAttribute('aria-pressed') !== 'true'; cards.forEach(d => d.open = on); ex.setAttribute('aria-pressed', on); ex.textContent = on ? 'Collapse all' : 'Expand all'; };
const dn = $('#density'), setD = c => { document.body.classList.toggle('compact', c); dn.textContent = c ? 'Comfortable' : 'Compact'; ls('compact', c ? '1' : '0'); }; setD(ls('compact') === '1'); dn.onclick = () => setD(!document.body.classList.contains('compact'));
document.querySelectorAll('table[data-clamp]').forEach(t => {            // render 8 rows first; the rest on demand
  const r = [...t.tBodies[0].rows]; if (r.length <= 8) return; r.slice(8).forEach(x => x.hidden = true);
  const b = document.createElement('button'); b.className = 'ghost sm'; b.textContent = 'Show all ' + r.length; b.onclick = () => { r.forEach(x => x.hidden = false); b.remove(); }; t.parentElement.after(b);
});
const upd = () => { net.className = 'net ' + (navigator.onLine ? 'ok' : 'bad'); net.textContent = navigator.onLine ? 'Online' : 'Offline' }; upd();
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

if (innerWidth < 1280) document.querySelectorAll('.fin details.card').forEach(d => { if (!((pk + d.dataset.k) in ui)) d.open = false; });
