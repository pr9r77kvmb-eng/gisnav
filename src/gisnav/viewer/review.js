// Channel review mode (decision 0048): the owner validates candidate Bahamas channel lines and waypoints on the
// imagery and depths of the open pack, moves their points, draws new lines and adds notes. Everything stays on the
// phone (localStorage) until the owner exports one GeoJSON file and shares it back; nothing is sent anywhere.
// Candidates: review/bahamas-channels.json (python -m gisnav.channel_review candidates). The export is read by
// python -m gisnav.channel_review import (format FORMAT below; tests/test_channel_review.py checks both ends).

export const FORMAT = 'gisnav-channel-review-v1';
export const CANDIDATES_URL = 'review/bahamas-channels.json';
const KEY = 'gisnav:review:bahamas-channels';
const REVIEW_GROUPS = ['base', 'Depths', 'Satellite depths', 'Chart land', 'Imagery', 'Hazards', 'Lights',
  'Aids to navigation', 'labels', 'Chart labels', 'Overscale'];
const SRC = { cand: 'rv-cand', own: 'rv-own', vtx: 'rv-vtx' };
const COLOR = { router: '#d81b60', 'ais-2023': '#00838f', 'water-path': '#8d6e63', 'depth-cut': '#ef6c00',
  research: '#f57c00', 'nga-pub147': '#f57c00', 'osm-seamarks': '#7b1fa2', 'noaa-enc': '#7b1fa2',
  'owner-observation': '#1565c0', 'imagery-trace': '#ff6d00' };
const SOURCE_TEXT = { router: 'gisnav router', 'ais-2023': 'AIS 2023 traffic (bench)', 'water-path': 'way by water',
  'depth-cut': 'cut from depths', research: 'research position', 'nga-pub147': 'NGA Pub. 147',
  'osm-seamarks': 'OpenStreetMap', 'noaa-enc': 'NOAA chart', 'owner-observation': 'your earlier screenshot',
  'imagery-trace': 'traced from imagery (pilot)' };

let ctx = null;
let cand = null;                 // the candidates FeatureCollection
let byId = new Map();
let S = blank();                 // review state (stored)
let on = false, sel = null, area = '', edit = false, vsel = -1, drag = null;
let draw = null;                 // {kind, pts: [[lon, lat]...]} while drawing

function blank() { return { v: 1, build: null, items: {}, drawn: [] }; }
function now() { return new Date().toISOString(); }
function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { ctx && ctx.status('Could not save the review on this phone: ' + e.message, 6000); } }
function load() {
  try { const s = JSON.parse(localStorage.getItem(KEY) || 'null'); if (s && s.v === 1) return { ...blank(), ...s }; } catch (e) { /* ignore */ }
  return blank();
}
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------------------------------------- state helpers

export function item(id) { return S.items[id] || null; }
// A candidate judged in an earlier import (property reviewed) keeps that verdict when its points or note change.
function touch(id, patch) {
  const f = byId.get(id);
  S.items[id] = { ...(S.items[id] || { status: (f && f.properties.reviewed) || 'pending' }), ...patch, updated: now() };
  save();
}
function status(f) {
  const it = S.items[f.id];
  if (it) return it.status;                  // what the owner did on this phone wins over the build's flag
  return f.properties.reviewed || 'pending';
}
function geomOf(f) {
  const it = S.items[f.id];
  if (it && it.coords) return { type: f.geometry.type, coordinates: it.coords };
  return f.geometry;
}
function ownerKind(f) {
  const it = S.items[f.id];
  if (it && it.kind) return it.kind;
  const k = f.properties.kind;
  return f.geometry.type === 'Point' ? 'waypoint' : k === 'caution' ? 'caution' : k === 'area' ? 'area' : 'channel';
}
function inArea(f) { return !area || f.properties.area === area; }
function hideDone() { return !!($('rv-hide-done') && $('rv-hide-done').checked); }

// ------------------------------------------------------------------------------------------- export

// One FeatureCollection: every candidate the owner judged or annotated, and every line or point the owner drew.
export function exportFC() {
  const feats = [];
  // Every item touched on this phone goes out, "pending" too: an Undecide withdraws an earlier verdict on import.
  for (const f of (cand ? cand.features : [])) {
    const it = S.items[f.id];
    if (!it) continue;
    const kind = ownerKind(f);
    feats.push({ type: 'Feature', geometry: kind === 'area' ? null : geomOf(f), properties: {
      review_id: f.id, origin: 'candidate', status: it.status, kind, name: it.name || f.properties.name || null,
      note: it.note || null, depth_ft: it.depth_ft ?? null, edited: !!it.coords,
      candidate_source: f.properties.source, candidate_confidence: f.properties.confidence, updated: it.updated } });
  }
  // Items stored under ids no longer in this candidates build: sent as they are, with their moved points if any.
  for (const [id, it] of Object.entries(S.items)) {
    if (byId.has(id)) continue;
    const g = it.coords ? (typeof it.coords[0] === 'number' ? { type: 'Point', coordinates: it.coords } : { type: 'LineString', coordinates: it.coords }) : null;
    feats.push({ type: 'Feature', geometry: g, properties: { review_id: id, origin: 'candidate', status: it.status,
      kind: it.kind || (g && g.type === 'Point' ? 'waypoint' : 'channel'), name: it.name || null, note: it.note || null,
      depth_ft: it.depth_ft ?? null, edited: !!it.coords, candidate_source: null, candidate_confidence: null,
      stale: true, updated: it.updated } });
  }
  for (const d of S.drawn) {
    feats.push({ type: 'Feature', geometry: d.status === 'deleted' ? null : { type: d.kind === 'waypoint' ? 'Point' : 'LineString', coordinates: d.kind === 'waypoint' ? d.coords[0] : d.coords },
      properties: { review_id: d.id, origin: 'owner', status: d.status, kind: d.kind, name: d.name || null,
        note: d.note || null, depth_ft: d.depth_ft ?? null, edited: true, updated: d.updated } });
  }
  return { type: 'FeatureCollection',
    gisnav_review: { format: FORMAT, region: 'bahamas', candidates_build: cand ? cand.gisnav_review.build : null,
      exported: now(), counts: counts() },
    features: feats };
}

export function counts() {
  const c = { pending: 0, accepted: 0, rejected: 0, drawn: S.drawn.filter((d) => d.status === 'drawn').length };
  for (const f of (cand ? cand.features : [])) c[status(f)] = (c[status(f)] || 0) + 1;
  return c;
}

async function shareExport() {
  const fc = exportFC();
  const d = new Date();
  const stamp = `${d.toISOString().slice(0, 10)}-${String(d.getHours()).padStart(2, '0')}${String(d.getMinutes()).padStart(2, '0')}`;
  const file = new File([JSON.stringify(fc, null, 1)], `bahamas-channel-review-${stamp}.geojson`, { type: 'application/geo+json' });
  // iPhone: the share sheet (Mail, Messages, AirDrop, Save to Files). Elsewhere, or if sharing is refused: download.
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file], title: 'gisnav channel review' }); return 'shared'; } catch (e) {
      if (e.name === 'AbortError') return 'cancelled';
    }
  }
  ctx.download(file);
  return 'downloaded';
}

// ------------------------------------------------------------------------------------------- map layers

function candFC() {
  const out = [];
  for (const f of (cand ? cand.features : [])) {
    const st = status(f);
    if (!inArea(f) && f.id !== sel) continue;
    if (hideDone() && st !== 'pending' && f.id !== sel) continue;
    out.push({ type: 'Feature', id: undefined, geometry: geomOf(f), properties: { id: f.id, st, sel: f.id === sel,
      color: COLOR[f.properties.source] || '#d81b60', name: f.properties.name, gtype: f.geometry.type } });
  }
  return { type: 'FeatureCollection', features: out };
}
function ownFC() {
  const out = S.drawn.filter((d) => d.status === 'drawn').map((d) => ({ type: 'Feature',
    geometry: d.kind === 'waypoint' ? { type: 'Point', coordinates: d.coords[0] } : { type: 'LineString', coordinates: d.coords },
    properties: { id: d.id, kind: d.kind, sel: d.id === sel, name: d.name || '' } }));
  if (draw && draw.pts.length) {
    out.push({ type: 'Feature', geometry: draw.pts.length > 1 ? { type: 'LineString', coordinates: draw.pts } : { type: 'Point', coordinates: draw.pts[0] },
      properties: { id: '_draw', kind: draw.kind, sel: true, name: '' } });
  }
  return { type: 'FeatureCollection', features: out };
}
function vtxFC() {
  const g = selGeom();
  if (!edit || !g) return { type: 'FeatureCollection', features: [] };
  const pts = g.type === 'Point' ? [g.coordinates] : g.coordinates;
  return { type: 'FeatureCollection', features: pts.map((c, i) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: c }, properties: { i, on: i === vsel } })) };
}

function ensureLayers() {
  const map = ctx.map;
  if (!on || !map.isStyleLoaded()) return;
  for (const s of Object.values(SRC)) if (!map.getSource(s)) map.addSource(s, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  const add = (l) => { if (!map.getLayer(l.id)) map.addLayer(l); };
  const isLine = ['==', ['geometry-type'], 'LineString'];
  add({ id: 'rv-area', type: 'fill', source: SRC.cand, filter: ['==', ['geometry-type'], 'Polygon'],
    paint: { 'fill-color': ['match', ['get', 'st'], 'accepted', '#2e7d32', 'rejected', '#9e9e9e', ['get', 'color']], 'fill-opacity': 0.25 } });
  add({ id: 'rv-sel', type: 'line', source: SRC.cand, filter: ['all', ['==', ['get', 'sel'], true], ['!=', ['geometry-type'], 'Point']],
    layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#ffeb3b', 'line-width': 12, 'line-opacity': 0.75 } });
  add({ id: 'rv-casing', type: 'line', source: SRC.cand, filter: isLine,
    layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#ffffff', 'line-width': 5.5, 'line-opacity': 0.8 } });
  const lineish = ['any', isLine, ['==', ['geometry-type'], 'Polygon']];
  add({ id: 'rv-line-rej', type: 'line', source: SRC.cand, filter: ['all', lineish, ['==', ['get', 'st'], 'rejected']],
    paint: { 'line-color': '#616161', 'line-width': 1.5, 'line-dasharray': [2, 2] } });
  add({ id: 'rv-line', type: 'line', source: SRC.cand, filter: ['all', lineish, ['!=', ['get', 'st'], 'rejected']],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': ['match', ['get', 'st'], 'accepted', '#2e7d32', ['get', 'color']], 'line-width': 3 } });
  add({ id: 'rv-point', type: 'circle', source: SRC.cand, filter: ['==', ['geometry-type'], 'Point'],
    paint: { 'circle-radius': ['case', ['get', 'sel'], 9, 6], 'circle-color': ['match', ['get', 'st'], 'accepted', '#2e7d32', 'rejected', '#9e9e9e', ['get', 'color']],
      'circle-stroke-color': ['case', ['get', 'sel'], '#ffeb3b', '#ffffff'], 'circle-stroke-width': ['case', ['get', 'sel'], 3, 1.5] } });
  const ownLine = ['==', ['geometry-type'], 'LineString'];
  add({ id: 'rv-own-line', type: 'line', source: SRC.own, filter: ['all', ownLine, ['!=', ['get', 'kind'], 'caution']],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': '#1565c0', 'line-width': ['case', ['get', 'sel'], 5, 3.5] } });
  add({ id: 'rv-own-caution', type: 'line', source: SRC.own, filter: ['all', ownLine, ['==', ['get', 'kind'], 'caution']],
    paint: { 'line-color': '#e65100', 'line-width': ['case', ['get', 'sel'], 5, 3.5], 'line-dasharray': [2, 1.5] } });
  add({ id: 'rv-own-point', type: 'circle', source: SRC.own, filter: ['==', ['geometry-type'], 'Point'],
    paint: { 'circle-radius': 7, 'circle-color': '#1565c0', 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2 } });
  add({ id: 'rv-vtx', type: 'circle', source: SRC.vtx,
    paint: { 'circle-radius': ['case', ['get', 'on'], 11, 8], 'circle-color': ['case', ['get', 'on'], '#d50000', '#ffffff'],
      'circle-stroke-color': '#212121', 'circle-stroke-width': 2 } });
  render();
}
function removeLayers() {
  const map = ctx.map;
  for (const l of ['rv-area', 'rv-sel', 'rv-casing', 'rv-line-rej', 'rv-line', 'rv-point', 'rv-own-line', 'rv-own-caution', 'rv-own-point', 'rv-vtx']) if (map.getLayer(l)) map.removeLayer(l);
  for (const s of Object.values(SRC)) if (map.getSource(s)) map.removeSource(s);
}
// panel = false: the map and the counts only, so a field being typed in is never rebuilt under the finger.
function render(panel = true) {
  const map = ctx && ctx.map;
  if (on && map && map.getSource(SRC.cand)) {
    map.getSource(SRC.cand).setData(candFC());
    map.getSource(SRC.own).setData(ownFC());
    map.getSource(SRC.vtx).setData(vtxFC());
  }
  if (panel) renderPanel(); else renderCounts();
}

// ------------------------------------------------------------------------------------------- selection

function selFeature() { return sel ? byId.get(sel) : null; }
function selDrawn() { return sel ? S.drawn.find((d) => d.id === sel) : null; }
function selGeom() {
  const f = selFeature();
  if (f) return geomOf(f);
  const d = selDrawn();
  if (d) return d.kind === 'waypoint' ? { type: 'Point', coordinates: d.coords[0] } : { type: 'LineString', coordinates: d.coords };
  return null;
}
export function select(id, fly = false) {
  sel = id; edit = false; vsel = -1;
  if (fly) {
    const g = selGeom();
    if (g) fit(positions(g.coordinates));
  }
  render();
}
function positions(c) { return typeof c[0] === 'number' ? [c] : c.flatMap(positions); }
function fit(pts) {
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const h = ctx.map.getContainer().clientHeight;
  ctx.map.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]],
    { padding: { top: 50, left: 30, right: 30, bottom: Math.round(h * 0.47) }, maxZoom: 15, animate: false });
}
export function next() {
  const list = cand.features.filter((f) => inArea(f) && status(f) === 'pending');
  if (!list.length) { ctx.status(area ? 'Nothing left to review in this area.' : 'Nothing left to review.', 4000); return null; }
  const i = list.findIndex((f) => f.id === sel);
  const f = list[(i + 1) % list.length];
  select(f.id, true);
  return f.id;
}
export function setArea(id) {
  area = id || '';
  const a = (cand.gisnav_review.areas || []).find((x) => x.id === area);
  if (a) { const [w, s, e, n] = a.bbox; fit([[w, s], [e, n]]); }
  if ($('rv-area')) $('rv-area').value = area;
  render();
}

// ------------------------------------------------------------------------------------------- verdicts and edits

export function accept(id = sel) { if (byId.has(id)) { touch(id, { status: 'accepted' }); render(); } }
export function reject(id = sel) { if (byId.has(id)) { touch(id, { status: 'rejected' }); render(); } }
export function undecide(id = sel) { if (byId.has(id)) { touch(id, { status: 'pending' }); render(); } }
export function setNote(text, depthFt, id = sel) {
  const depth = depthFt === '' || depthFt == null || Number.isNaN(Number(depthFt)) ? null : Number(depthFt);
  const d = S.drawn.find((x) => x.id === id);
  if (d) { d.note = text || ''; d.depth_ft = depth; d.updated = now(); save(); render(false); return; }
  if (byId.has(id)) { touch(id, { note: text || '', depth_ft: depth }); render(false); }
}
export function setKind(kind, id = sel) {
  const d = S.drawn.find((x) => x.id === id);
  if (d) { if (d.kind !== 'waypoint' && kind !== 'waypoint') { d.kind = kind; d.updated = now(); save(); } render(); return; }
  if (byId.has(id)) { touch(id, { kind }); render(); }
}
// Replace the selected item's points (moving a point, deleting or adding one).
export function setCoords(coords, id = sel) {
  const d = S.drawn.find((x) => x.id === id);
  if (d) { d.coords = coords; d.updated = now(); save(); render(); return; }
  const f = byId.get(id);
  if (!f || f.geometry.type === 'Polygon' || f.geometry.type === 'MultiPolygon') return;
  touch(id, { coords: f.geometry.type === 'Point' ? coords[0] : coords });
  render();
}
function points() {
  const g = selGeom();
  if (!g) return [];
  return g.type === 'Point' ? [g.coordinates.slice()] : g.coordinates.map((c) => c.slice());
}
export function moveVertex(i, lon, lat) {
  const pts = points();
  if (!pts[i]) return;
  pts[i] = [Math.round(lon * 1e6) / 1e6, Math.round(lat * 1e6) / 1e6];
  setCoords(pts);
}
function deleteVertex() {
  const pts = points();
  if (vsel < 0 || pts.length <= 2) { ctx.status('A line keeps at least two points.', 3000); return; }
  pts.splice(vsel, 1); vsel = Math.min(vsel, pts.length - 1); setCoords(pts);
}
function insertVertex() {
  const pts = points();
  if (pts.length < 2) return;
  const i = vsel < 0 || vsel >= pts.length - 1 ? pts.length - 2 : vsel;
  const a = pts[i], b = pts[i + 1];
  pts.splice(i + 1, 0, [Math.round((a[0] + b[0]) / 2 * 1e6) / 1e6, Math.round((a[1] + b[1]) / 2 * 1e6) / 1e6]);
  vsel = i + 1; setCoords(pts);
}
export function startEdit() {
  const f = selFeature();
  if (!selGeom() || (f && /Polygon/.test(f.geometry.type))) return;
  edit = true; vsel = -1; render();
}
export function endEdit() { edit = false; vsel = -1; render(); }

export function startDraw(kind) { draw = { kind, pts: [] }; sel = null; edit = false; render(); }
export function addDrawPoint(lon, lat) {
  if (!draw) return;
  const p = [Math.round(lon * 1e6) / 1e6, Math.round(lat * 1e6) / 1e6];
  if (draw.kind === 'waypoint') draw.pts = [p]; else draw.pts.push(p);
  render();
}
export function finishDraw() {
  if (!draw) return null;
  const need = draw.kind === 'waypoint' ? 1 : 2;
  if (draw.pts.length < need) { ctx.status(need === 1 ? 'Tap the map where the waypoint goes.' : 'A line needs at least two points.', 3000); return null; }
  const id = 'own-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 6);
  S.drawn.push({ id, kind: draw.kind, coords: draw.pts, note: '', depth_ft: null, name: '', status: 'drawn', updated: now() });
  draw = null; save(); select(id);
  return id;
}
export function cancelDraw() { draw = null; render(); }
function deleteDrawn() {
  const d = selDrawn();
  if (!d) return;
  d.status = 'deleted'; d.updated = now(); save(); select(null);
}

// ------------------------------------------------------------------------------------------- taps and drags

export function tap(e) {
  if (draw) { addDrawPoint(e.lngLat.lng, e.lngLat.lat); return; }
  const map = ctx.map, p = e.point, r = 14;
  const box = [[p.x - r, p.y - r], [p.x + r, p.y + r]];
  if (edit) {
    const v = map.queryRenderedFeatures(box, { layers: ['rv-vtx'] });
    if (v.length) { vsel = v[0].properties.i; render(); return; }
  }
  const hits = map.queryRenderedFeatures(box, { layers: ['rv-own-point', 'rv-own-line', 'rv-own-caution', 'rv-point', 'rv-line', 'rv-line-rej', 'rv-area'].filter((l) => map.getLayer(l)) });
  const id = hits.length ? hits[0].properties.id : null;
  if (id && id !== '_draw') select(id);
  else if (!edit) select(null);
}
function bindDrag() {
  const map = ctx.map;
  const down = (e) => {
    if (!edit || (e.points && e.points.length > 1) || !e.features || !e.features.length) return;
    e.preventDefault();                       // no map pan while a point is held
    drag = e.features[0].properties.i; vsel = drag; render();
  };
  const move = (e) => { if (drag != null) moveVertex(drag, e.lngLat.lng, e.lngLat.lat); };
  const up = () => { drag = null; };
  map.on('mousedown', 'rv-vtx', down);
  map.on('touchstart', 'rv-vtx', down);
  map.on('mousemove', move);
  map.on('touchmove', move);
  map.on('mouseup', up);
  map.on('touchend', up);
}

// ------------------------------------------------------------------------------------------- panel

function renderCounts() {
  if (!on || !$('review')) return;
  const c = counts();
  $('rv-counts').textContent = `${c.pending} to check · ${c.accepted} accepted · ${c.rejected} rejected · ${c.drawn} drawn`;
}
function renderPanel() {
  if (!on || !$('review')) return;
  renderCounts();
  const f = selFeature(), d = selDrawn();
  const card = $('rv-card');
  $('rv-drawing').hidden = !draw;
  $('rv-drawbar').hidden = !!draw;
  if (draw) {
    $('rv-draw-help').textContent = draw.kind === 'waypoint' ? 'Tap the map where the waypoint goes, then Save.'
      : `Tap the map to add points (${draw.pts.length} so far), then Save.`;
  }
  $('rv-editbar').hidden = !edit;
  $('rv-actions').hidden = !(f || d) || edit || !!draw;
  if (!f && !d) {
    card.innerHTML = draw ? '' : '<p class="small">Tap a coloured line or point to check it, or press Next. Accept what matches the water you know, reject what does not, move points onto the real track, or draw the channel yourself.</p>';
    return;
  }
  const it = f ? (S.items[f.id] || {}) : d;
  const st = f ? status(f) : 'drawn';
  const kind = f ? ownerKind(f) : d.kind;
  const g = selGeom();
  const isPoint = g && g.type === 'Point';
  const kinds = kind === 'area' ? [['area', 'Charted area']] : isPoint ? [['waypoint', 'Waypoint']] : [['channel', 'Channel'], ['caution', 'Caution (shallow)']];
  const p = f ? f.properties : null;
  card.innerHTML = `
    <h3>${esc(f ? p.name : (d.kind === 'waypoint' ? 'Your waypoint' : d.kind === 'caution' ? 'Your caution line' : 'Your channel'))}
      <span class="rv-st rv-st-${esc(st)}">${esc(st === 'pending' ? 'to check' : st)}</span></h3>
    ${f ? `<p class="small"><b>${esc(SOURCE_TEXT[p.source] || p.source)}</b> · confidence ${esc(p.confidence)}${p.km ? ` · ${esc(p.km)} km` : ''}${it.coords ? ' · points moved' : ''}</p>
    <p class="small rv-reason">${esc(p.reason)}</p>` : `<p class="small">${g ? (isPoint ? '1 point' : `${g.coordinates.length} points`) : ''}</p>`}
    <div class="rv-grid">
      <label for="rv-kind">Use as</label>
      <select id="rv-kind">${kinds.map(([k, t]) => `<option value="${k}"${k === kind ? ' selected' : ''}>${t}</option>`).join('')}</select>
      <label for="rv-depth">Least depth, ft</label>
      <input id="rv-depth" type="number" inputmode="decimal" min="0" max="200" step="0.5" value="${esc(it.depth_ft ?? '')}" placeholder="optional">
    </div>
    <textarea id="rv-note" rows="2" placeholder="Note (what you know about it)">${esc(it.note || '')}</textarea>`;
  $('rv-kind').addEventListener('change', (e) => setKind(e.target.value));
  const saveNote = () => setNote($('rv-note').value, $('rv-depth').value);
  // Saved on every keystroke as well as on change: a card rebuilt by a tap elsewhere never loses typed text.
  for (const el of ['rv-note', 'rv-depth']) for (const ev of ['input', 'change']) $(el).addEventListener(ev, saveNote);
  $('rv-accept').hidden = !f; $('rv-reject').hidden = !f; $('rv-undo-verdict').hidden = !f || st === 'pending';
  $('rv-del-own').hidden = !d;
  $('rv-edit').hidden = !g || (f && /Polygon/.test(f.geometry.type));
  $('rv-accept').setAttribute('aria-pressed', String(st === 'accepted'));
  $('rv-reject').setAttribute('aria-pressed', String(st === 'rejected'));
}

function bindPanel() {
  const areas = (cand.gisnav_review.areas || []);
  $('rv-area').innerHTML = '<option value="">All areas</option>' + areas.map((a) => `<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('');
  $('rv-area').addEventListener('change', (e) => setArea(e.target.value));
  $('rv-attr').textContent = cand.gisnav_review.attribution || '';
  $('rv-next').addEventListener('click', () => next());
  $('rv-accept').addEventListener('click', () => { accept(); });
  $('rv-reject').addEventListener('click', () => { reject(); });
  $('rv-undo-verdict').addEventListener('click', () => undecide());
  $('rv-edit').addEventListener('click', startEdit);
  $('rv-del-own').addEventListener('click', deleteDrawn);
  $('rv-vdel').addEventListener('click', deleteVertex);
  $('rv-vins').addEventListener('click', insertVertex);
  $('rv-done').addEventListener('click', endEdit);
  $('rv-draw-ch').addEventListener('click', () => startDraw('channel'));
  $('rv-draw-ca').addEventListener('click', () => startDraw('caution'));
  $('rv-draw-wp').addEventListener('click', () => startDraw('waypoint'));
  $('rv-dundo').addEventListener('click', () => { if (draw) { draw.pts.pop(); render(); } });
  $('rv-dsave').addEventListener('click', () => finishDraw());
  $('rv-dcancel').addEventListener('click', cancelDraw);
  $('rv-hide-done').addEventListener('change', render);
  $('rv-export').addEventListener('click', async () => {
    const how = await shareExport();
    if (how !== 'cancelled') ctx.status(how === 'shared' ? 'Review shared.' : 'Review saved as a file (Downloads / Files).', 5000);
  });
  $('rv-close').addEventListener('click', close);
}

// ------------------------------------------------------------------------------------------- open / close

let bound = false;
export function active() { return on; }
export async function open(c) {
  ctx = c;
  if (!cand) {
    const r = await fetch(new URL(CANDIDATES_URL, location.href).href, { cache: 'no-cache' });
    if (!r.ok) throw new Error(`${CANDIDATES_URL}: HTTP ${r.status}`);
    cand = await r.json();
    byId = new Map(cand.features.map((f) => [f.id, f]));
  }
  S = load();
  S.build = cand.gisnav_review.build;
  if (!bound) {
    bindPanel(); bindDrag();
    ctx.map.on('style.load', ensureLayers);
    bound = true;
  }
  on = true;
  $('review').hidden = false;
  if (ctx.showGroups) ctx.showGroups(REVIEW_GROUPS);
  if (ctx.map.isStyleLoaded()) ensureLayers(); else ctx.map.once('idle', ensureLayers);
  render();
}
export function close() {
  on = false; sel = null; edit = false; draw = null;
  if ($('review')) $('review').hidden = true;
  if (ctx) removeLayers();
}
export function _debug() { return { S, sel, area, edit, draw, build: cand && cand.gisnav_review.build, n: cand ? cand.features.length : 0 }; }
