// Route planner on the map (owner item O5, option A). Tap to add points; each leg follows the shortest way along
// trails, tracks and roads of the pack's routing/trails.json (routing.js). A tap far from the network, or between
// networks that do not connect, gives a straight dashed leg. The plan is kept per pack across reloads; it can be
// saved as a track (Tracks list, GPX) or exported as GPX directly.
// Water mode (decision 0027, step 6; packs with routing/depth.pmtiles): each leg keeps water charted at least as deep
// as the slider (3-16 ft, charted depth, no tide or margin); with no such passage the least-shallow route through
// charted water is drawn with the stretches below the slider in red (0027 amendment 1). Taps join the route with a
// dashed connector (the route starts at the nearest suitable water, up to about 500 m away).
import * as routing from './routing.js';
import * as WR from './waterrouting.js';
import { labelBand } from './tracks.js';

const SRC = 'gisnav-plan';
const LAYERS = ['gisnav-plan-zoc', 'gisnav-plan-casing', 'gisnav-plan-line', 'gisnav-plan-thin', 'gisnav-plan-shoal',
                'gisnav-plan-off', 'gisnav-plan-pts', 'gisnav-plan-num'];
const N_LINES = 6;                                   // LAYERS[0..5] draw below the hazard / label band, the rest on top
// Thin margin (decision 0050): stretches over satellite depths with under 1.5 ft below the keel by the estimate draw
// yellow dashes over the route line, distinct from red (shallower than the slider) and the orange inferred casing.
const THIN_COLOR = '#ffd600';
const TINT = 'gisnav-plan-tint', ZOC_LOW = 4;        // CATZOC C (4), D (5), U (6): amber casing (0027 item 3)
const ZOC_AMBER_MAX = 6;
const CONF_GEBCO = 10;                               // 0051: GEBCO deep water between the banks, unsurveyed: amber                             // 8 (owner) is not (0049)
const CONF_SDB = 7;     // satellite-derived (inferred) depth: the route's orange inferred casing (0049 question B default)
const INFERRED_COLOR = '#9a3d00';                   // the inferred-feature orange (gisnav.sdb.style.INK day)
const M_PER_NM = 1852, DFT_MIN = 3, DFT_MAX = 16, DFT_DEFAULT = 4;
const SNAP_PX = 30, SNAP_MIN_M = 60, SNAP_MAX_M = 2000;
const M_PER_MI = 1609.344, M_PER_FT = 0.3048;

let ctx = null;
const P = { on: false, packId: null, graph: null, loading: null, pts: [], legs: [],
            mode: 'land', dft: DFT_DEFAULT, depth: null, gen: 0, busy: false };
// pts: [{lon, lat, ele, snap|null}]; legs[i] joins pts[i] and pts[i + 1]. Water legs carry pieces
// [{kind: 'deep' | 'shoal' | 'off', coords}], shallow_m, shoalest_ft and noRoute.

export const active = () => P.on;
export const _state = P;

function key() { return 'gisnav:plan:' + P.packId; }
function pref(name, v) {
  const k = `gisnav:plan:${name}:${P.packId}`;
  try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, String(v)); } catch (e) { /* off */ }
  return null;
}
export const hasWater = () => !!(ctx && ctx.manifest() && ctx.manifest().routing && ctx.manifest().routing.depth);
const waterOn = () => P.mode === 'water' && hasWater();   // the chosen mode, if this pack can route on water
function persist() {
  try { localStorage.setItem(key(), JSON.stringify(P.pts.map((p) => [p.lon, p.lat]))); } catch (e) { /* full */ }
}

export function fmtDist(m) {
  const mi = m / M_PER_MI;
  return `${mi < 10 ? mi.toFixed(2) : mi.toFixed(1)} mi (${(m / 1000).toFixed(m < 10000 ? 2 : 1)} km)`;
}
const ft = (m) => Math.round(m / M_PER_FT).toLocaleString('en-US');
export function fmtNm(m) {
  const nm = m / M_PER_NM;
  return `${nm < 10 ? nm.toFixed(2) : nm.toFixed(1)} nm (${(m / 1000).toFixed(m < 10000 ? 2 : 1)} km)`;
}

// Routing cell at a point for the tap readout (decision 0049): {v, code} or null when the pack has no depth raster.
export async function depthAt(lon, lat) {
  const dep = depthRaster();
  if (!dep) return null;
  const [gx, gy] = WR.globalCell(lon, lat, WR.ZF);
  await dep.load(WR.ZF, [[gx >> 8, gy >> 8]]);
  return { v: dep.v(WR.ZF, gx, gy), code: dep.zoc(gx, gy) };
}

// The pack's depth raster, opened once per pack; null when the pack has none.
function depthRaster() {
  if (P.depth) return P.depth;
  if (!hasWater()) return null;
  const arch = ctx.packArchive(ctx.manifest().routing.depth.file);
  if (!arch) return null;
  P.depth = new WR.Depth(async (z, x, y) => { const r = await arch.getZxy(z, x, y); return r ? new Uint8Array(r.data) : null; });
  return P.depth;
}

const vToFt = (v) => (v >= 251 ? 83 : Math.floor(v / 3.048 + 1e-9));   // cell value -> charted whole feet (251: > 82)
const near = (a, b) => routing.straight(a, b).dist_m < 1;

async function waterLeg(a, b) {
  const dep = depthRaster();
  const r = dep ? await WR.routeLeg(dep, [a.lon, a.lat], [b.lon, b.lat], P.dft) : null;
  if (!r || !r.coords) {
    return { ...routing.straight(a, b), water: true, noRoute: true, reason: r ? r.reason : 'no depth data',
             pieces: [{ kind: 'off', coords: [[a.lon, a.lat], [b.lon, b.lat]] }], shallow_m: 0 };
  }
  const pieces = [], first = r.coords[0], last = r.coords[r.coords.length - 1];
  if (!near(a, { lon: first[0], lat: first[1] })) pieces.push({ kind: 'off', coords: [[a.lon, a.lat], first] });
  for (const p of r.pieces) pieces.push({ kind: p.shallow ? 'shoal' : 'deep', coords: p.coords });
  if (!near({ lon: last[0], lat: last[1] }, b)) pieces.push({ kind: 'off', coords: [last, [b.lon, b.lat]] });
  const coords = [];
  for (const p of pieces) {
    for (const c of p.coords) {
      const l = coords[coords.length - 1];
      if (!l || l[0] !== c[0] || l[1] !== c[1]) coords.push([c[0], c[1], NaN]);
    }
  }
  let dist = 0;
  for (let i = 1; i < coords.length; i++) {
    dist += routing.straight({ lon: coords[i - 1][0], lat: coords[i - 1][1] }, { lon: coords[i][0], lat: coords[i][1] }).dist_m;
  }
  let shoalest = Infinity;
  for (const [x, y] of r.raw) shoalest = Math.min(shoalest, dep.v(WR.ZF, x, y));
  // survey quality: a routed segment whose midpoint cell is CATZOC C, D or U gets the amber casing and counts
  const zoc = [], inf = [];
  let zocM = 0, infM = 0;
  for (const p of pieces) {
    if (p.kind === 'off') continue;
    for (let i = 1; i < p.coords.length; i++) {
      const a0 = p.coords[i - 1], b0 = p.coords[i];
      const [gx, gy] = WR.globalCell((a0[0] + b0[0]) / 2, (a0[1] + b0[1]) / 2, WR.ZF);
      const zc = dep.zoc(gx, gy);
      if ((zc >= ZOC_LOW && zc <= ZOC_AMBER_MAX) || zc === CONF_GEBCO) {
        zoc.push([a0, b0]);
        zocM += routing.straight({ lon: a0[0], lat: a0[1] }, { lon: b0[0], lat: b0[1] }).dist_m;
      } else if (zc === CONF_SDB || zc === WR.CONF_SDB_LOOSE) {
        inf.push([a0, b0]);
        infM += routing.straight({ lon: a0[0], lat: a0[1] }, { lon: b0[0], lat: b0[1] }).dist_m;
      }
    }
  }
  return { coords, dist_m: dist, up_m: 0, down_m: 0, edges: [], water: true, pieces, shallow_m: r.shallow_km * 1000,
           shoalest_ft: vToFt(shoalest), zoc, zoc_m: zocM, inf, inf_m: infM, fallback: !!r.stats.fallback, ms: Math.round(r.stats.total_ms),
           hard_m: (r.hard_km || 0) * 1000, hard_max_ft: r.hard_max_dm ? vToFt(r.hard_max_dm) : null,
           thin: r.thin || [], thin_m: (r.thin_km || 0) * 1000 };
}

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
  if (waterOn()) {                                   // a water leg takes up to ~2 s: one at a time, in tap order
    if (P.busy) { ctx.status('Still routing the last leg ...', 2000); return null; }
    const p = { lon, lat, ele: NaN, snap: null };
    P.busy = true;
    try {
      if (P.pts.length) P.legs.push(await waterLeg(P.pts[P.pts.length - 1], p));
      P.pts.push(p);
    } finally { P.busy = false; }
    persist();
    render();
    return p;
  }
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
  let d = 0, up = 0, down = 0, off = 0, shallow = 0, shoalest = Infinity, zoc = 0, inf = 0, hard = 0, hardFt = 0, thin = 0;
  for (const l of P.legs) {
    d += l.dist_m; up += l.up_m; down += l.down_m; if (l.offTrail) off += l.dist_m;
    if (l.water) {
      shallow += l.shallow_m; zoc += l.zoc_m || 0; inf += l.inf_m || 0; thin += l.thin_m || 0; hard += l.hard_m || 0; hardFt = Math.max(hardFt, l.hard_max_ft || 0);
      if (l.shoalest_ft != null) shoalest = Math.min(shoalest, l.shoalest_ft);
    }
  }
  return { dist_m: d, up_m: up, down_m: down, off_m: off, shallow_m: shallow, shoalest_ft: shoalest, zoc_m: zoc, inf_m: inf,
           thin_m: thin, hard_m: hard, hard_max_ft: hardFt };
}

// Re-route every leg from the same taps (mode or slider changed). A newer call supersedes an older one.
async function reroute() {
  const gen = ++P.gen, taps = P.pts.map((p) => [p.lon, p.lat]);
  P.busy = true; render();
  const pts = [], legs = [];
  try {
    for (const [lon, lat] of taps) {
      if (gen !== P.gen) return;
      if (waterOn()) {
        const p = { lon, lat, ele: NaN, snap: null };
        if (pts.length) legs.push(await waterLeg(pts[pts.length - 1], p));
        pts.push(p);
      } else {
        const g = await graph(), p = point(g, lon, lat);
        if (pts.length) legs.push(leg(g, pts[pts.length - 1], p));
        pts.push(p);
      }
    }
    if (gen !== P.gen) return;
    P.pts = pts; P.legs = legs;
  } finally { if (gen === P.gen) { P.busy = false; persist(); render(); } }
}

export async function setMode(mode) {
  mode = mode === 'water' && hasWater() ? 'water' : 'land';
  if (mode === P.mode) { render(); return; }
  P.mode = mode; pref('mode', mode);
  await reroute();
}

export async function setDepth(dft) {
  dft = Math.max(DFT_MIN, Math.min(DFT_MAX, Math.round(Number(dft) || DFT_DEFAULT)));
  if (dft === P.dft) { render(); return; }
  P.dft = dft; pref('dft', dft);
  if (waterOn()) await reroute(); else render();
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
    if (l.pieces) {
      for (const [a, b] of (l.zoc || [])) {
        f.push({ type: 'Feature', properties: { off: false, shoal: false, zoc: true },
                 geometry: { type: 'LineString', coordinates: [[a[0], a[1]], [b[0], b[1]]] } });
      }
      for (const [a, b] of (l.inf || [])) {
        f.push({ type: 'Feature', properties: { off: false, shoal: false, zoc: true, inferred: true },
                 geometry: { type: 'LineString', coordinates: [[a[0], a[1]], [b[0], b[1]]] } });
      }
      for (const [a, b] of (l.thin || [])) {
        f.push({ type: 'Feature', properties: { off: false, shoal: false, thin: true },
                 geometry: { type: 'LineString', coordinates: [[a[0], a[1]], [b[0], b[1]]] } });
      }
      for (const p of l.pieces) {
        f.push({ type: 'Feature', properties: { off: p.kind === 'off', shoal: p.kind === 'shoal' },
                 geometry: { type: 'LineString', coordinates: p.coords.map((c) => [c[0], c[1]]) } });
      }
      continue;
    }
    f.push({ type: 'Feature', properties: { off: !!l.offTrail, shoal: false },
             geometry: { type: 'LineString', coordinates: l.coords.map((c) => [c[0], c[1]]) } });
  }
  P.pts.forEach((p, i) => f.push({ type: 'Feature', properties: { n: String(i + 1), free: !p.snap },
                                  geometry: { type: 'Point', coordinates: [p.lon, p.lat] } }));
  return { type: 'FeatureCollection', features: f };
}

export function raise() {
  const map = ctx && ctx.map;
  if (!map || !map.getLayer(LAYERS[0])) return;
  const before = labelBand(map);
  for (const id of LAYERS.slice(0, N_LINES)) map.moveLayer(id, before ? before.id : undefined);
  for (const id of LAYERS.slice(N_LINES)) map.moveLayer(id);     // waypoints above everything, like a marker
}

function ensureLayers() {
  const map = ctx.map;
  try {
    if (!map.getSource(SRC)) map.addSource(SRC, { type: 'geojson', data: features() });
  } catch (e) { return; }
  const meta = { 'gisnav:group': 'route' };
  const add = (l) => { if (!map.getLayer(l.id)) map.addLayer({ ...l, source: SRC, metadata: meta }); };
  const line = ['all', ['==', ['geometry-type'], 'LineString'], ['!', ['coalesce', ['get', 'zoc'], false]],
                ['!', ['coalesce', ['get', 'thin'], false]]];
  add({ id: 'gisnav-plan-zoc', type: 'line', filter: ['all', ['==', ['geometry-type'], 'LineString'], ['get', 'zoc']],
        layout: { 'line-join': 'round' },                // survey zone C, D or U: amber dashed casing (0027 item 3)
        paint: { 'line-color': ['case', ['coalesce', ['get', 'inferred'], false], INFERRED_COLOR, '#ff8f00'],
                 'line-dasharray': [1.5, 1],
                 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 8, 16, 14] } });
  add({ id: 'gisnav-plan-casing', type: 'line', filter: ['all', line, ['!', ['get', 'off']]],
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#ffffff', 'line-opacity': 0.85, 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 5, 16, 9] } });
  add({ id: 'gisnav-plan-line', type: 'line', filter: ['all', line, ['!', ['get', 'off']], ['!', ['get', 'shoal']]],
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#6a1b9a', 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2.5, 16, 5] } });
  add({ id: 'gisnav-plan-thin', type: 'line', filter: ['all', ['==', ['geometry-type'], 'LineString'],
                                                     ['coalesce', ['get', 'thin'], false]],
        layout: { 'line-join': 'round' },                // 0050: under 1.5 ft below the keel by the satellite estimate
        paint: { 'line-color': THIN_COLOR, 'line-dasharray': [1, 1],
                 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2.5, 16, 5] } });
  add({ id: 'gisnav-plan-shoal', type: 'line', filter: ['all', line, ['get', 'shoal']],      // charted below the slider
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#d50000', 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2.5, 16, 5] } });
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

// Charted depth areas whose shoal end is below the slider, tinted on the marine layer while planning on water.
function tint() {
  const map = ctx.map;
  let on = false;
  try { on = P.on && waterOn() && !!map.getSource('marine'); } catch (e) { on = false; }
  if (!on) { if (map.getLayer(TINT)) map.removeLayer(TINT); return; }
  const filter = ['all', ['match', ['geometry-type'], ['Polygon', 'MultiPolygon'], true, false],
                  ['<', ['to-number', ['get', 'drval1_ft'], -1], P.dft]];
  if (map.getLayer(TINT)) { map.setFilter(TINT, filter); return; }
  const ls = map.getStyle().layers, i = ls.findIndex((l) => l.id === 'marine-depare');
  // from z12 the marine tiles carry the finest band (config/marine.yaml band_zoom), the one the router reads; below
  // that a coarser band's depth areas would disagree with the route, so the tint starts at z12
  map.addLayer({ id: TINT, type: 'fill', source: 'marine', 'source-layer': 'depare', filter, minzoom: 12,
                 metadata: { 'gisnav:group': 'route' }, paint: { 'fill-color': '#ff1744', 'fill-opacity': 0.22 } },
               i >= 0 && i + 1 < ls.length ? ls[i + 1].id : undefined);
}

function render() {
  tint();
  const src = ctx.map.getSource(SRC);
  if (src) src.setData(features());
  const $ = ctx.$;
  const t = totals();
  const n = P.pts.length;
  renderModes();
  if (waterOn()) { renderWater(t, n); return; }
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
  renderTide(0);
}

// The pack's routing raster carries the hard-bottom plane (decision 0044)
const hasBottom = () => !!ctx.manifest()?.routing?.depth?.bottom;

function renderModes() {
  const $ = ctx.$, w = hasWater(), water = waterOn();
  $('pl-modes').hidden = !w;
  $('pl-land').setAttribute('aria-pressed', String(!water));
  $('pl-water').setAttribute('aria-pressed', String(water));
  $('pl-depth-l').hidden = !water;
  $('pl-depth').value = String(P.dft);
  $('pl-depth-v').textContent = `${P.dft} ft`;
  $('pl-help').textContent = water
    ? 'Tap the water to add points. Each leg keeps to water charted at least as deep as the slider (chart depth, no '
      + 'tide added); red: charted shallower than the slider; dashed: to the nearest such water, or no passage.'
      + ' Satellite depths (orange casing) are used with at least 1 ft below the keel by the estimate; yellow dashes:'
      + ' under 1.5 ft.'
      + (hasBottom() ? ' Where the pack maps coral and rock, routes keep off them and prefer sand; that never changes'
                       + ' what counts as deep enough.' : '')
    : 'Tap the map to add points. Each leg follows trails, tracks and quiet roads by the shortest way; grey points '
      + 'are off the network and join with a straight dashed line.';
}

function renderWater(t, n) {
  const $ = ctx.$;
  const shoal = Number.isFinite(t.shoalest_ft) ? ` · shallowest ${t.shoalest_ft > 82 ? '> 82' : t.shoalest_ft} ft` : '';
  $('pl-stats').textContent = P.busy ? 'Routing ...'
    : n < 2 ? (n ? '1 point. Tap the next one.' : 'Tap the water to add the first point.')
      : `${fmtNm(t.dist_m)} · ${n} points${shoal}`;
  const notes = [];
  if (t.shallow_m > 0) notes.push(`${fmtNm(t.shallow_m)} charted shallower than ${P.dft} ft (red).`);
  if (t.zoc_m > 0) notes.push(`${fmtNm(t.zoc_m)} over survey zone C, D or U (amber).`);
  if (t.thin_m > 0) {
    notes.push(`${fmtNm(t.thin_m)} with under 1.5 ft below a ${P.dft} ft keel by the satellite estimate (yellow dashes; `
               + 'routed up to 1 ft).');
  }
  if (t.inf_m > 0) notes.push(`${fmtNm(t.inf_m)} over inferred satellite depths (orange; no charted reading within 250 m).`);
  if (t.hard_m >= M_PER_NM / 100) notes.push(`${fmtNm(t.hard_m)} over coral or rock charted ${t.hard_max_ft} ft or less (Allen Coral Atlas).`);
  const bad = P.legs.filter((l) => l.noRoute);
  if (bad.length) {
    notes.push(`${bad.length} leg${bad.length > 1 ? 's' : ''} with no passage through charted water: straight dashed ` +
               `line (${bad[0].reason}).`);
  }
  $('pl-legs').textContent = '';
  $('pl-note').textContent = notes.join(' ');
  for (const id of ['pl-undo', 'pl-clear']) $(id).disabled = !n || P.busy;
  for (const id of ['pl-save', 'pl-gpx']) $(id).disabled = n < 2 || P.busy;
  renderTide(n);
}

// Tide now at the station nearest the first point (0027 item 5; packs with routing/tides.json): predicted height
// above MLLW, rising or falling, and the next high or low. Shown, never added to the route's depths.
let tideGen = 0;
const hhmm = (ms) => new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
export function tideNowText(s) {
  if (!s) return 'Tide now: none, outside the pack tide table.';
  const nx = s.next_t == null ? '' : `; ${s.next_type === 'H' ? 'high' : 'low'} ${(s.next_h_m / 0.3048).toFixed(1)} ft at ${hhmm(s.next_t)}`;
  return `Tide now ${(s.h_m / 0.3048).toFixed(1)} ft above MLLW, ${s.trend}${nx} (${s.name}, ` +
    `${(s.distance_m / 1000).toFixed(1)} km).`;
}
function renderTide(n) {
  const el = ctx.$('pl-tide');
  const gen = ++tideGen;
  if (!el) return;
  if (!n || !ctx.tides) { el.textContent = ''; return; }
  const p = P.pts[0];
  ctx.tides().then((td) => {
    if (gen !== tideGen) return;
    el.textContent = td ? tideNowText(td.sample(p.lon, p.lat, Date.now())) : '';
  }).catch(() => { if (gen === tideGen) el.textContent = ''; });
}

// ----------------------------------------------------------------------------------------------- mode, pack, GPX

export async function setOn(on) {
  P.on = on;
  const $ = ctx.$;
  $('plan').hidden = !on;          // the Plan tab of the Route panel (app.js opens and closes the panel)
  document.body.classList.toggle('planning', on);
  if (on && waterOn()) {
    await restore();
  } else if (on) {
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
  P.packId = id; P.graph = null; P.loading = null; P.pts = []; P.legs = []; P.depth = null; P.gen++; P.busy = false;
  P.mode = pref('mode') === 'water' ? 'water' : 'land';    // used only where the pack has depth data (waterOn)
  P.dft = Math.max(DFT_MIN, Math.min(DFT_MAX, Number(pref('dft')) || DFT_DEFAULT));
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
  $('pl-undo').addEventListener('click', undo);
  $('pl-land').addEventListener('click', () => setMode('land'));
  $('pl-water').addEventListener('click', () => setMode('water'));
  $('pl-depth').addEventListener('input', (e) => { $('pl-depth-v').textContent = `${e.target.value} ft`; });
  $('pl-depth').addEventListener('change', (e) => setDepth(e.target.value));   // re-route on release, not per step
  $('pl-clear').addEventListener('click', clear);
  $('pl-save').addEventListener('click', async () => {
    const name = routeName();
    await c.saveRoute(name, coords(), totals().dist_m, waterOn());
    c.status(`Saved "${name}" to Tracks.`, 4000);
  });
  $('pl-gpx').addEventListener('click', () => {
    const name = routeName();
    c.download(new File([gpx(name, coords())], name.replace(/[^\w .-]+/g, '-') + '.gpx', { type: 'application/gpx+xml' }));
  });
  render();
}
