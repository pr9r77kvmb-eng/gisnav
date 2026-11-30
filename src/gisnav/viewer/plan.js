// Route planner on the map (owner item O5, option A). Tap to add points; each leg follows the shortest way along
// trails, tracks and roads of the pack's routing/trails.json (routing.js). A tap far from the network, or between
// networks that do not connect, gives a straight dashed leg. The plan is kept per pack across reloads; it can be
// saved as a track (Tracks list, GPX) or exported as GPX directly.
import * as routing from './routing.js';

const SRC = 'gisnav-plan';
const LAYERS = ['gisnav-plan-casing', 'gisnav-plan-line', 'gisnav-plan-off', 'gisnav-plan-pts', 'gisnav-plan-num'];
const SNAP_PX = 30, SNAP_MIN_M = 60, SNAP_MAX_M = 2000;
const M_PER_MI = 1609.344, M_PER_FT = 0.3048;

let ctx = null;
const P = { on: false, packId: null, graph: null, loading: null, pts: [], legs: [] };
// pts: [{lon, lat, ele, snap|null}]; legs[i] joins pts[i] and pts[i + 1]

export const active = () => P.on;
export const _state = P;

function key() { return 'gisnav:plan:' + P.packId; }
function persist() {
  try { localStorage.setItem(key(), JSON.stringify(P.pts.map((p) => [p.lon, p.lat]))); } catch (e) { /* full */ }
}

export function fmtDist(m) {
  const mi = m / M_PER_MI;
  return `${mi < 10 ? mi.toFixed(2) : mi.toFixed(1)} mi (${(m / 1000).toFixed(m < 10000 ? 2 : 1)} km)`;
}
const ft = (m) => Math.round(m / M_PER_FT).toLocaleString('en-US');

async function graph() {
  if (P.graph) return P.graph;
  if (!P.loading) {
    P.loading = (async () => {
      const text = await ctx.packText('routing/trails.json');
      if (text == null) return null;
      const t0 = performance.now();
      const g = routing.makeGraph(JSON.parse(text));
      g.loadMs = Math.round(performance.now() - t0);
      return g;
    })();
  }
  try { P.graph = await P.loading; } finally { P.loading = null; }
  return P.graph;
}

function mpp() {
  const lat = ctx.map.getCenter().lat;
  return 40075016.686 * Math.cos(lat * Math.PI / 180) / (512 * 2 ** ctx.map.getZoom());
}

function point(g, lon, lat) {
  const reach = Math.min(SNAP_MAX_M, Math.max(SNAP_MIN_M, SNAP_PX * mpp()));
  const s = g ? routing.snap(g, lon, lat, reach) : null;
  return s ? { lon: s.lon, lat: s.lat, ele: s.ele, snap: s } : { lon, lat, ele: NaN, snap: null };
}

function leg(g, a, b) {
  if (g && a.snap && b.snap) {
    const r = routing.route(g, a.snap, b.snap);
    if (r) return r;
    return { ...routing.straight(a, b), unconnected: true };
  }
  return routing.straight(a, b);
}

export async function add(lon, lat) {
  const g = await graph();
  const p = point(g, lon, lat);
  if (P.pts.length) P.legs.push(leg(g, P.pts[P.pts.length - 1], p));
  P.pts.push(p);
  persist();
  render();
  return p;
}

export function undo() {
  P.pts.pop();
  P.legs.pop();
  persist();
  render();
}

export function clear() {
  P.pts = [];
  P.legs = [];
  persist();
  render();
}

export function totals() {
  let d = 0, up = 0, down = 0, off = 0;
  for (const l of P.legs) { d += l.dist_m; up += l.up_m; down += l.down_m; if (l.offTrail) off += l.dist_m; }
  return { dist_m: d, up_m: up, down_m: down, off_m: off };
}

export function coords() {
  const out = [];
  for (const l of P.legs) for (const c of l.coords) {
    const p = out[out.length - 1];
    if (!p || p[0] !== c[0] || p[1] !== c[1]) out.push(c);
  }
  if (!out.length && P.pts.length) out.push([P.pts[0].lon, P.pts[0].lat, P.pts[0].ele]);
  return out;
}

// ----------------------------------------------------------------------------------------------- drawing

function features() {
  const f = [];
  for (const l of P.legs) {
    f.push({ type: 'Feature', properties: { off: !!l.offTrail },
             geometry: { type: 'LineString', coordinates: l.coords.map((c) => [c[0], c[1]]) } });
  }
  P.pts.forEach((p, i) => f.push({ type: 'Feature', properties: { n: String(i + 1), free: !p.snap },
                                  geometry: { type: 'Point', coordinates: [p.lon, p.lat] } }));
  return { type: 'FeatureCollection', features: f };
}

export function raise() {
  const map = ctx && ctx.map;
  if (!map || !map.getLayer(LAYERS[0])) return;
  const ids = new Set(LAYERS);
  const before = map.getStyle().layers.find((l) => !ids.has(l.id) && Number((l.metadata || {})['gisnav:order'] ?? 0) >= 900);
  for (const id of LAYERS.slice(0, 3)) map.moveLayer(id, before ? before.id : undefined);
  for (const id of LAYERS.slice(3)) map.moveLayer(id);     // waypoints above everything, like a marker
}

function ensureLayers() {
  const map = ctx.map;
  try {
    if (!map.getSource(SRC)) map.addSource(SRC, { type: 'geojson', data: features() });
  } catch (e) { return; }
  const meta = { 'gisnav:group': 'route' };
  const add = (l) => { if (!map.getLayer(l.id)) map.addLayer({ ...l, source: SRC, metadata: meta }); };
  const line = ['==', ['geometry-type'], 'LineString'];
  add({ id: 'gisnav-plan-casing', type: 'line', filter: ['all', line, ['!', ['get', 'off']]],
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#ffffff', 'line-opacity': 0.85, 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 5, 16, 9] } });
  add({ id: 'gisnav-plan-line', type: 'line', filter: ['all', line, ['!', ['get', 'off']]],
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#6a1b9a', 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2.5, 16, 5] } });
  add({ id: 'gisnav-plan-off', type: 'line', filter: ['all', line, ['get', 'off']],
        paint: { 'line-color': '#6a1b9a', 'line-width': 2, 'line-dasharray': [2, 2] } });
  add({ id: 'gisnav-plan-pts', type: 'circle', filter: ['==', ['geometry-type'], 'Point'],
        paint: { 'circle-radius': 9, 'circle-color': ['case', ['get', 'free'], '#9e9e9e', '#6a1b9a'],
                 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2 } });
  add({ id: 'gisnav-plan-num', type: 'symbol', filter: ['==', ['geometry-type'], 'Point'],
        layout: { 'text-field': ['get', 'n'], 'text-size': 11, 'text-allow-overlap': true, 'text-ignore-placement': true,
                  'text-font': fontStack() },
        paint: { 'text-color': '#ffffff' } });
  raise();
}

function fontStack() {
  // the pack ships its own glyphs: reuse the first text-font any style layer uses
  const l = (ctx.map.getStyle().layers || []).find((x) => x.layout && x.layout['text-font'] && Array.isArray(x.layout['text-font']));
  return l ? l.layout['text-font'] : ['Noto Sans Regular'];
}

function render() {
  const src = ctx.map.getSource(SRC);
  if (src) src.setData(features());
  const $ = ctx.$;
  const t = totals();
  const n = P.pts.length;
  $('pl-stats').textContent = n < 2 ? (n ? '1 point. Tap the next one.' : 'Tap the map to add the first point.')
    : `${fmtDist(t.dist_m)} · up ${ft(t.up_m)} ft · down ${ft(t.down_m)} ft · ${n} points`;
  const notes = [];
  if (P.legs.some((l) => l.unconnected)) notes.push('Some points are on trails that do not connect: those legs are straight dashed lines.');
  else if (t.off_m > 0) notes.push(`${fmtDist(t.off_m)} off the trail network (dashed).`);
  if (P.graph === null && P.on && !P.loading) notes.push('This pack has no route network: legs are straight lines. Download a newer version of the pack.');
  const names = [];
  for (const l of P.legs) for (const nm of (P.graph ? routing.legNames(P.graph, l) : [])) if (names[names.length - 1] !== nm) names.push(nm);
  $('pl-legs').textContent = names.length ? 'Via ' + names.slice(0, 12).join(' → ') + (names.length > 12 ? ' ...' : '') : '';
  $('pl-note').textContent = notes.join(' ');
  for (const id of ['pl-undo', 'pl-clear']) $(id).disabled = !n;
  for (const id of ['pl-save', 'pl-gpx']) $(id).disabled = n < 2;
}

// ----------------------------------------------------------------------------------------------- mode, pack, GPX

export async function setOn(on) {
  P.on = on;
  const $ = ctx.$;
  $('route').setAttribute('aria-pressed', String(on));
  $('plan').hidden = !on;
  document.body.classList.toggle('planning', on);
  if (on) {
    ctx.status('Loading the trail network ...');
    try {
      const g = await graph();
      ctx.status(g ? '' : 'This pack has no route network.', g ? 0 : 5000);
    } catch (e) { P.graph = null; ctx.status('Route network unreadable: ' + e.message, 6000); }
    await restore();
  }
  render();
}

async function restore() {
  if (P.pts.length) return;
  let saved = [];
  try { saved = JSON.parse(localStorage.getItem(key()) || '[]'); } catch (e) { saved = []; }
  for (const [lon, lat] of saved) await add(lon, lat);
}

export function onPack(id) {
  if (id === P.packId) return;
  P.packId = id; P.graph = null; P.loading = null; P.pts = []; P.legs = [];
  if (ctx && ctx.map.getSource(SRC)) render();
  if (P.on) restore().then(render).catch(() => {});
}

const xml = (s) => String(s).replace(/[<>&"']/g, (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&apos;' }[c]));
export function gpx(name, cs) {
  const pt = (c) => `      <trkpt lat="${c[1].toFixed(7)}" lon="${c[0].toFixed(7)}">` +
    (c[2] == null || Number.isNaN(c[2]) ? '' : `<ele>${Number(c[2]).toFixed(1)}</ele>`) + '</trkpt>';
  return '<?xml version="1.0" encoding="UTF-8"?>\n' +
    '<gpx version="1.1" creator="gisnav web viewer" xmlns="http://www.topografix.com/GPX/1/1">\n' +
    `  <metadata><name>${xml(name)}</name></metadata>\n  <trk>\n    <name>${xml(name)}</name>\n    <trkseg>\n` +
    cs.map(pt).join('\n') + '\n    </trkseg>\n  </trk>\n</gpx>\n';
}

function routeName() {
  const d = new Date();
  return `Route ${d.toISOString().slice(0, 10)} ${String(d.getHours()).padStart(2, '0')}${String(d.getMinutes()).padStart(2, '0')}`;
}

export async function init(c) {
  ctx = c;
  const { map, $ } = c;
  map.on('style.load', () => { ensureLayers(); render(); });
  ensureLayers();
  $('route').addEventListener('click', () => setOn(!P.on));
  $('close-plan').addEventListener('click', () => setOn(false));
  $('pl-undo').addEventListener('click', undo);
  $('pl-clear').addEventListener('click', clear);
  $('pl-save').addEventListener('click', async () => {
    const name = routeName();
    await c.saveRoute(name, coords(), totals().dist_m);
    c.status(`Saved "${name}" to Tracks.`, 4000);
  });
  $('pl-gpx').addEventListener('click', () => {
    const name = routeName();
    c.download(new File([gpx(name, coords())], name.replace(/[^\w .-]+/g, '-') + '.gpx', { type: 'application/gpx+xml' }));
  });
  render();
}
