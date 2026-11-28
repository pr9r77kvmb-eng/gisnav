// gisnav web viewer. Planning only: NOT FOR NAVIGATION.
// Loads packs from the LAN server (docs/pack-format.md sections 3 and 5) with MapLibre GL JS + the pmtiles protocol.
import * as maplibregl from './vendor/maplibre-gl/maplibre-gl.mjs';

const params = new URLSearchParams(location.search);
const HAD_CAMERA = /(^#|&)map=/.test(location.hash);   // read before MapLibre writes the hash
const CONFIG = {
  nmeaFallbackS: Number(params.get('nmea_fallback_s') || 10),   // NMEA stale longer than this -> phone GPS
  aisMaxAgeS: Number(params.get('ais_max_age_s') || 360),       // drop AIS targets older than 6 min
};
const LEVELS = { base: 0, standard: 1, full: 2 };
const $ = (id) => document.getElementById(id);

const protocol = new pmtiles.Protocol();
maplibregl.addProtocol('pmtiles', protocol.tile);

const state = {
  packs: [], packId: null, manifest: null, packUrl: null,
  palette: params.get('palette') || pref('palette') || 'day',
  level: params.get('level') || pref('level') || 'standard',
  layers: [],          // [{id, order, group, display, idx}] in the pack's style order
  groups: [],          // group names, index 0 = top of the list = drawn on top within a band
  groupOn: {},
};

function pref(k, v) {
  try {
    if (v === undefined) return localStorage.getItem('gisnav:' + k);
    localStorage.setItem('gisnav:' + k, typeof v === 'string' ? v : JSON.stringify(v));
  } catch (e) { return null; }
}
function status(msg, ms) {
  $('status').textContent = msg || '';
  if (msg && ms) setTimeout(() => { if ($('status').textContent === msg) $('status').textContent = ''; }, ms);
}
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
async function getJSON(url) {
  const r = await fetch(url, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

// ----------------------------------------------------------------------------------------------- map

const map = new maplibregl.Map({
  container: 'map',
  style: { version: 8, sources: {}, layers: [{ id: 'blank', type: 'background', paint: { 'background-color': '#f2efe6' } }] },
  center: [-80.25, 25.55], zoom: 8,
  hash: 'map',
  attributionControl: false,
  maxPitch: 0,
  dragRotate: false,
});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
map.addControl(new maplibregl.ScaleControl({ unit: 'nautical', maxWidth: 120 }), 'bottom-left');
map.addControl(new maplibregl.ScaleControl({ unit: 'imperial', maxWidth: 120 }), 'bottom-left');
map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: 'Not for navigation' }), 'bottom-right');
window.gisnav = { map, state, CONFIG };

// ----------------------------------------------------------------------------------------------- packs + style

async function loadIndex() {
  let idx;
  try {
    idx = await getJSON('/packs');
  } catch (e) {
    status('Cannot reach the pack server: ' + e.message);
    return;
  }
  state.packs = idx.packs || [];
  const sel = $('pack');
  sel.innerHTML = '';
  for (const p of state.packs) {
    const o = document.createElement('option');
    o.value = p.id;
    o.textContent = `${p.name} (v${p.pack_version}, ${(p.total_bytes / 1e6).toFixed(1)} MB)`;
    sel.appendChild(o);
  }
  if (!state.packs.length) { status('No packs on the server yet.'); return; }
  const want = params.get('pack') || pref('pack');
  const pick = state.packs.find((p) => p.id === want) || state.packs[0];
  sel.value = pick.id;
  await loadPack(pick.id, !HAD_CAMERA);
}

async function loadPack(id, fit) {
  status('Loading ' + id + ' ...');
  state.packId = id;
  pref('pack', id);
  state.packUrl = new URL(`/packs/${encodeURIComponent(id)}`, location.href).href;
  state.manifest = await getJSON(`${state.packUrl}/manifest.json`);
  state.groupOn = {};
  state.groups = [];
  try { Object.assign(state.groupOn, JSON.parse(pref('groups:' + id) || '{}')); } catch (e) { /* ignore */ }
  await loadStyle();
  if (fit) {
    const [w, s, e, n] = state.manifest.region.bbox;
    const side = !$('panel').hidden && window.innerWidth > 600 ? $('panel').offsetWidth + 20 : 20;
    map.fitBounds([[w, s], [e, n]], { padding: { top: 20, bottom: 20, right: 20, left: side }, animate: false });
  }
}

async function loadStyle() {
  const m = state.manifest;
  const entry = m.styles.find((s) => s.palette === state.palette) || m.styles[0];
  const r = await fetch(`${state.packUrl}/${entry.file}`, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`style ${entry.file}: HTTP ${r.status}`);
  // {PACK} -> absolute pack URL; {fontstack} and {range} stay for MapLibre.
  const style = JSON.parse((await r.text()).replaceAll('{PACK}', state.packUrl));
  delete style.center; delete style.zoom; delete style.bearing; delete style.pitch;
  readLayers(style);
  arrange(style);
  document.body.classList.toggle('night', state.palette === 'night');
  for (const b of document.querySelectorAll('[data-palette]')) b.setAttribute('aria-pressed', String(b.dataset.palette === state.palette));
  $('level').value = state.level;
  map.setStyle(style, { diff: false });
  map.once('idle', () => { document.body.dataset.ready = '1'; status(''); });
  renderLayerList();
}

function readLayers(style) {
  state.layers = style.layers.map((l, idx) => {
    const md = l.metadata || {};
    return { id: l.id, idx, order: Number(md['gisnav:order'] ?? 500), group: md['gisnav:group'] || 'other',
             display: md['gisnav:display'] || 'standard', off: (l.layout || {}).visibility === 'none' };
  });
  // Groups: saved order first, then new groups by their highest z-order (top of the list = on top).
  const saved = (() => { try { return JSON.parse(pref('order:' + state.packId) || '[]'); } catch (e) { return []; } })();
  const top = {};
  for (const l of state.layers) top[l.group] = Math.max(top[l.group] ?? -1, l.order);
  const fresh = Object.keys(top).filter((g) => !saved.includes(g)).sort((a, b) => top[b] - top[a]);
  state.groups = saved.filter((g) => g in top).concat(fresh);
  // A group starts off when every one of its layers ships with visibility "none" (e.g. the CATZOC overlay).
  for (const g of state.groups) {
    if (!(g in state.groupOn)) state.groupOn[g] = state.layers.some((l) => l.group === g && !l.off);
  }
}

function layerVisible(l) {
  return state.groupOn[l.group] !== false && (LEVELS[l.display] ?? 1) <= (LEVELS[state.level] ?? 1);
}

function sortedLayers() {
  // Band (gisnav:order) first, then the user's group order within a band, then the pack's order.
  const rank = (g) => state.groups.length - state.groups.indexOf(g);
  return [...state.layers].sort((a, b) => a.order - b.order || rank(a.group) - rank(b.group) || a.idx - b.idx);
}

function arrange(style) {
  const byId = Object.fromEntries(style.layers.map((l) => [l.id, l]));
  style.layers = sortedLayers().map((l) => {
    const sl = byId[l.id];
    sl.layout = { ...(sl.layout || {}), visibility: layerVisible(l) ? 'visible' : 'none' };
    return sl;
  });
}

function applyToMap() {
  if (!map.getStyle()) return;
  for (const l of state.layers) {
    if (map.getLayer(l.id)) map.setLayoutProperty(l.id, 'visibility', layerVisible(l) ? 'visible' : 'none');
  }
  for (const l of sortedLayers()) if (map.getLayer(l.id)) map.moveLayer(l.id);
  pref('groups:' + state.packId, state.groupOn);
  pref('order:' + state.packId, state.groups);
}

function renderLayerList() {
  const ol = $('layers');
  ol.innerHTML = '';
  state.groups.forEach((g, i) => {
    const li = document.createElement('li');
    li.draggable = true;
    li.dataset.group = g;
    const n = state.layers.filter((l) => l.group === g).length;
    li.innerHTML = `<label><input type="checkbox" ${state.groupOn[g] !== false ? 'checked' : ''}> ${esc(g)} <span class="small">(${n})</span></label>
      <button type="button" class="up" aria-label="Move ${esc(g)} up" ${i === 0 ? 'disabled' : ''}>&#9650;</button>
      <button type="button" class="down" aria-label="Move ${esc(g)} down" ${i === state.groups.length - 1 ? 'disabled' : ''}>&#9660;</button>`;
    li.querySelector('input').addEventListener('change', (e) => { state.groupOn[g] = e.target.checked; applyToMap(); });
    li.querySelector('.up').addEventListener('click', () => moveGroup(i, i - 1));
    li.querySelector('.down').addEventListener('click', () => moveGroup(i, i + 1));
    li.addEventListener('dragstart', (e) => { e.dataTransfer.setData('text/plain', String(i)); li.classList.add('dragging'); });
    li.addEventListener('dragend', () => li.classList.remove('dragging'));
    li.addEventListener('dragover', (e) => e.preventDefault());
    li.addEventListener('drop', (e) => { e.preventDefault(); moveGroup(Number(e.dataTransfer.getData('text/plain')), i); });
    ol.appendChild(li);
  });
}

function moveGroup(from, to) {
  if (to < 0 || to >= state.groups.length || from === to) return;
  const [g] = state.groups.splice(from, 1);
  state.groups.splice(to, 0, g);
  applyToMap();
  renderLayerList();
}

// ----------------------------------------------------------------------------------------------- tap-to-inspect

map.on('click', (e) => {
  const t = e.originalEvent && e.originalEvent.target;
  if (t && t.closest && t.closest('.ais-target')) return;
  const p = e.point, r = 8;
  const feats = map.queryRenderedFeatures([[p.x - r, p.y - r], [p.x + r, p.y + r]]);
  const seen = new Set();
  const parts = [];
  for (const f of feats) {
    if (!f.layer || f.layer.type === 'background') continue;
    const key = `${f.source}|${f.sourceLayer}|${f.id}|${JSON.stringify(f.properties)}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const rows = Object.entries(f.properties).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join('');
    parts.push(`<h3>${esc(f.sourceLayer || f.source)} <span class="small">(${esc(f.layer.id)})</span></h3><table>${rows}</table>`);
    if (parts.length >= 12) break;
  }
  if (!parts.length) return;
  new maplibregl.Popup({ maxWidth: '320px' }).setLngLat(e.lngLat)
    .setHTML(`<div class="inspect">${parts.join('')}<div class="nfn">Not for navigation</div></div>`).addTo(map);
});
map.on('mousemove', (e) => {
  const p = e.point;
  const n = map.queryRenderedFeatures([[p.x - 4, p.y - 4], [p.x + 4, p.y + 4]]).filter((f) => f.layer.type !== 'background').length;
  map.getCanvas().style.cursor = n ? 'pointer' : '';
});

// ----------------------------------------------------------------------------------------------- position

const own = (() => {
  const el = document.createElement('div');
  el.className = 'own';
  el.innerHTML = '<div class="arrow"></div><div class="dot"></div><div class="badge">stale fix</div>';
  const acc = document.createElement('div');
  acc.className = 'acc';
  return {
    el, acc,
    marker: new maplibregl.Marker({ element: el, rotationAlignment: 'map' }),
    accMarker: new maplibregl.Marker({ element: acc }),
    shown: false, fix: null,
  };
})();
const pos = {
  mode: 'off', phoneWatch: null, phoneFix: null,
  ws: null, wsRetry: null, nmeaFix: null, nmeaGoodAt: 0, usingFallback: false,
  ais: new Map(),
};
window.gisnav.pos = pos;

function metresPerPixel(lat) {
  return 40075016.686 * Math.cos(lat * Math.PI / 180) / (512 * 2 ** map.getZoom());
}
function drawAcc() {
  const f = own.fix;
  if (!f || !f.acc) { own.acc.style.display = 'none'; return; }
  const d = Math.max(0, 2 * f.acc / metresPerPixel(f.lat));
  own.acc.style.display = d > 22 ? 'block' : 'none';
  own.acc.style.width = own.acc.style.height = `${d}px`;
}
map.on('zoom', drawAcc);

function showFix(f) {
  own.fix = f;
  if (!f) {
    own.marker.remove(); own.accMarker.remove(); own.shown = false;
    return;
  }
  const hdg = f.hdg ?? f.cog;
  own.el.classList.toggle('has-heading', hdg != null && !Number.isNaN(hdg));
  own.el.classList.toggle('nmea', f.source === 'nmea');
  own.el.classList.toggle('stale', !!f.stale);
  own.el.querySelector('.arrow').style.transform = `rotate(${hdg || 0}deg)`;
  own.marker.setLngLat([f.lon, f.lat]);
  own.accMarker.setLngLat([f.lon, f.lat]);
  if (!own.shown) { own.accMarker.addTo(map); own.marker.addTo(map); own.shown = true; }
  drawAcc();
  const bits = [f.source === 'nmea' ? 'Boat NMEA' : 'Phone GPS'];
  if (pos.usingFallback) bits[0] = 'Phone GPS (NMEA stale, fallback)';
  bits.push(`${f.lat.toFixed(5)}, ${f.lon.toFixed(5)}`);
  if (f.acc) bits.push(`±${Math.round(f.acc)} m`);
  if (f.sog != null) bits.push(`${f.sog.toFixed(1)} kn`);
  if (hdg != null) bits.push(`${Math.round(hdg)}°`);
  if (f.stale) bits.push('STALE');
  $('posinfo').textContent = bits.join(' · ');
  document.body.dataset.posSource = pos.usingFallback ? 'phone-fallback' : f.source;
}

function startPhone() {
  if (pos.phoneWatch != null) return;
  if (!('geolocation' in navigator)) { status('No geolocation in this browser.', 5000); return; }
  if (!window.isSecureContext) { status('GPS needs HTTPS (open the https:// address).', 8000); return; }
  pos.phoneWatch = navigator.geolocation.watchPosition((p) => {
    const c = p.coords;
    pos.phoneFix = { lat: c.latitude, lon: c.longitude, acc: c.accuracy,
      sog: c.speed != null ? c.speed * 1.943844 : null, cog: c.heading ?? null, hdg: null,
      source: 'phone', stale: false, t: Date.now() };
    if (pos.mode === 'phone' || (pos.mode === 'nmea' && pos.usingFallback)) showFix(pos.phoneFix);
  }, (err) => status('GPS: ' + err.message, 6000), { enableHighAccuracy: true, maximumAge: 2000, timeout: 30000 });
}
function stopPhone() {
  if (pos.phoneWatch != null) navigator.geolocation.clearWatch(pos.phoneWatch);
  pos.phoneWatch = null; pos.phoneFix = null;
}

function wsUrl() {
  return `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/nmea/ws`;
}
function startNmea() {
  if (pos.ws) return;
  let ws;
  try { ws = new WebSocket(wsUrl()); } catch (e) { status('NMEA: ' + e.message, 5000); return; }
  pos.ws = ws;
  ws.onmessage = (ev) => {
    let m;
    try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (m.type === 'fix') onNmeaFix(m);
    else if (m.type === 'ais') onAis(m);
  };
  ws.onclose = () => {
    pos.ws = null;
    if (pos.mode === 'nmea') pos.wsRetry = setTimeout(startNmea, 3000);
  };
  ws.onerror = () => { /* onclose follows */ };
}
function stopNmea() {
  clearTimeout(pos.wsRetry);
  if (pos.ws) { const ws = pos.ws; pos.ws = null; ws.onclose = null; ws.close(); }
  pos.nmeaFix = null;
  for (const t of pos.ais.values()) t.marker.remove();
  pos.ais.clear();
}
function onNmeaFix(m) {
  if (typeof m.lat !== 'number' || typeof m.lon !== 'number') return;
  const now = Date.now();
  pos.nmeaFix = { lat: m.lat, lon: m.lon, sog: m.sog_kn ?? null, cog: m.cog_deg ?? null, hdg: m.hdg_deg ?? null,
    acc: null, source: 'nmea', stale: !!m.stale, quality: m.fix_quality, t: now };
  if (!m.stale) pos.nmeaGoodAt = now;
  checkNmea();
}
function checkNmea() {
  if (pos.mode !== 'nmea') return;
  const age = (Date.now() - pos.nmeaGoodAt) / 1000;
  const fresh = pos.nmeaFix && age <= CONFIG.nmeaFallbackS;
  if (fresh) {
    if (pos.usingFallback) { pos.usingFallback = false; stopPhone(); }
    showFix({ ...pos.nmeaFix, stale: pos.nmeaFix.stale || age > 3 });
  } else {
    if (!pos.usingFallback) { pos.usingFallback = true; startPhone(); }
    if (pos.phoneFix) showFix(pos.phoneFix);
    else if (pos.nmeaFix) showFix({ ...pos.nmeaFix, stale: true });
    else $('posinfo').textContent = 'Waiting for NMEA (phone GPS fallback on)';
    document.body.dataset.posSource = 'phone-fallback';
  }
}
setInterval(() => { checkNmea(); sweepAis(); }, 1000);

const AIS_SVG = '<svg viewBox="0 0 20 20"><polygon points="10,1 17,18 10,14 3,18" fill="#e08a00" stroke="#222" stroke-width="1.2"/></svg>';
function onAis(m) {
  if (m.mmsi == null || typeof m.lat !== 'number' || typeof m.lon !== 'number') return;
  let t = pos.ais.get(m.mmsi);
  if (!t) {
    const el = document.createElement('div');
    el.className = 'ais-target';
    el.innerHTML = AIS_SVG;
    el.dataset.mmsi = String(m.mmsi);
    t = { el, marker: new maplibregl.Marker({ element: el, rotationAlignment: 'map' }).setLngLat([m.lon, m.lat]).addTo(map) };
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      const d = t.data, age = Math.round((Date.now() - t.seen) / 1000);
      const rows = [['Name', d.name || '-'], ['MMSI', d.mmsi], ['SOG', d.sog_kn != null ? `${d.sog_kn} kn` : '-'],
        ['COG', d.cog_deg != null ? `${d.cog_deg}°` : '-'], ['HDG', d.hdg_deg != null ? `${d.hdg_deg}°` : '-'],
        ['Class', d.class || '-'], ['Type', d.ship_type ?? '-'], ['Age', `${age} s`]];
      new maplibregl.Popup({ maxWidth: '260px' }).setLngLat(t.marker.getLngLat())
        .setHTML(`<div class="inspect"><h3>AIS target</h3><table>${rows.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join('')}</table><div class="nfn">Not for navigation</div></div>`)
        .addTo(map);
    });
    pos.ais.set(m.mmsi, t);
  }
  t.data = m;
  t.seen = Date.now();
  t.marker.setLngLat([m.lon, m.lat]);
  t.marker.setRotation(m.cog_deg ?? m.hdg_deg ?? 0);
}
function sweepAis() {
  const cutoff = Date.now() - CONFIG.aisMaxAgeS * 1000;
  for (const [k, t] of pos.ais) if (t.seen < cutoff) { t.marker.remove(); pos.ais.delete(k); }
}

function setPosMode(mode) {
  pos.mode = mode;
  pref('possrc', mode);
  stopPhone(); stopNmea();
  pos.usingFallback = false; pos.nmeaGoodAt = 0;
  showFix(null);
  $('posinfo').textContent = '';
  delete document.body.dataset.posSource;
  if (mode === 'phone') startPhone();
  if (mode === 'nmea') startNmea();
}

// ----------------------------------------------------------------------------------------------- UI wiring

$('panel-toggle').addEventListener('click', () => {
  const p = $('panel');
  p.hidden = !p.hidden;
  $('panel-toggle').setAttribute('aria-expanded', String(!p.hidden));
});
if (window.matchMedia('(min-width: 601px)').matches) { $('panel').hidden = false; $('panel-toggle').setAttribute('aria-expanded', 'true'); }
$('pack').addEventListener('change', (e) => loadPack(e.target.value, true).catch((err) => status(err.message)));
$('level').addEventListener('change', (e) => { state.level = e.target.value; pref('level', state.level); applyToMap(); });
for (const b of document.querySelectorAll('[data-palette]')) {
  b.addEventListener('click', () => {
    if (state.palette === b.dataset.palette) return;
    state.palette = b.dataset.palette;
    pref('palette', state.palette);
    loadStyle().catch((err) => status(err.message));
  });
}
$('possrc').addEventListener('change', (e) => setPosMode(e.target.value));
$('centre').addEventListener('click', () => {
  if (own.fix) map.easeTo({ center: [own.fix.lon, own.fix.lat], zoom: Math.max(map.getZoom(), 13) });
  else status('No position yet.', 3000);
});
map.on('error', (e) => { if (e && e.error) console.warn('map:', e.error.message || e.error); });

loadIndex().catch((e) => status(e.message));
const startMode = params.get('pos') || pref('possrc');
if (startMode && startMode !== 'off') { $('possrc').value = startMode; setPosMode(startMode); }

if ('serviceWorker' in navigator && window.isSecureContext && params.get('sw') !== '0') {
  navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch((e) => console.warn('service worker:', e.message));
}
