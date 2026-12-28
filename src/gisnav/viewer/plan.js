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
import { bankWord } from './tides.js';

const SRC = 'gisnav-plan';
const LAYERS = ['gisnav-plan-zoc', 'gisnav-plan-casing', 'gisnav-plan-line', 'gisnav-plan-thin', 'gisnav-plan-shoal',
                'gisnav-plan-off', 'gisnav-plan-pts', 'gisnav-plan-num'];
const N_LINES = 6;                                   // LAYERS[0..5] draw below the hazard / label band, the rest on top
// Thin margin (decision 0050): stretches over satellite depths with under 1.5 ft below the keel by the estimate draw
// yellow dashes over the route line, distinct from red (shallower than the slider) and the orange inferred casing.
const THIN_COLOR = '#ffd600';
const TINT = 'gisnav-plan-tint';
// Survey-quality (amber: CATZOC C, D, U, GEBCO) and inferred (orange: satellite codes 7, 9) marking: waterrouting.js
// zocLow / inferredCode (0027 item 3, 0049 question B, 0051)
const INFERRED_COLOR = '#9a3d00';                   // the inferred-feature orange (gisnav.sdb.style.INK day)
const NO_PASSAGE_COLOR = '#d50000';                 // a leg with no passage: red dashed straight line
const M_PER_NM = 1852, DFT_MIN = 3, DFT_MAX = 16, DFT_DEFAULT = 4;
const SNAP_PX = 30, SNAP_MIN_M = 60, SNAP_MAX_M = 2000;
const M_PER_MI = 1609.344, M_PER_FT = 0.3048;

let ctx = null;
const P = { on: false, packId: null, packKey: null, graph: null, loading: null, pts: [], legs: [],
            mode: 'land', dft: DFT_DEFAULT, depth: null, gen: 0, busy: false, failed: null, restoring: null,
            pending: null };
// gen (critique finding 17): every change that makes a running request stale (pack switch, re-route, Clear) bumps it;
// a request checks it after each await and drops its result if it changed, and a running search stops at its next
// pause (waterrouting.js opt.cancelled). busy: a leg or re-route is running; a tap waits with a message; Stop, Undo
// and Clear end it (stop(), undo(), clear()); Save and GPX stay off until the route is whole.
// packKey: pack id + manifest sha (or version); a pack updated in place gets a new key, so the depth raster, the trail
// graph and the legs of the old version are dropped (critique 2026-12-05 finding 1). failed: why the last re-route
// failed (its legs are gone; the taps are kept and the next change re-routes them all, finding 3).
// pending: the tap whose leg add() is routing (not yet in pts); a re-route that supersedes it takes it along, so a
// slider or mode change never drops a tap (review #147 finding 7); Clear and a pack switch drop it.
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
  // bank connectors (decision 0054; packs with routing/connectors.pmtiles): the router's connector search; plane 1 the
  // traced channel pieces and plane 2 the zones (reef side, drying banks; 0055 amendment 2026-12-07), read always
  const cn = ctx.manifest().routing.connectors, carch = cn ? ctx.packArchive(cn.file) : null;
  if (carch) P.depth.connectors(async (z, x, y) => { const r = await carch.getZxy(z, x, y); return r ? new Uint8Array(r.data) : null; });
  // unverified rocks (0057): a caution cost near each; the router waits for the list, a failed read routes without it
  const rk = ctx.manifest().routing.rocks;
  if (rk) P.depth.rocks(ctx.packText(rk.file).then((t) => (t ? JSON.parse(t).rocks : null)));
  // depth warnings (0061): water where another source contradicts our depths; a failed read routes without them
  const dw = ctx.manifest().routing.warnings;
  if (dw) P.depth.warnings(ctx.packText(dw.file).then((t) => (t ? JSON.parse(t) : null)));
  // preferred lines (0069): which of two owner lines a route takes between the same two places
  const pf = ctx.manifest().routing.prefer;
  if (pf) P.depth.prefer(pf.lines);
  return P.depth;
}

const vToFt = (v) => (v >= 251 ? 83 : Math.floor(v / 3.048 + 1e-9));   // cell value -> charted whole feet (251: > 82)
const near = (a, b) => routing.straight(a, b).dist_m < 1;

async function waterLeg(a, b, gen) {
  const dep = depthRaster();
  const r = dep ? await WR.routeLeg(dep, [a.lon, a.lat], [b.lon, b.lat], P.dft, { cancelled: () => gen !== P.gen }) : null;
  if (!r || !r.coords) {
    return { ...routing.straight(a, b), water: true, noRoute: true, reason: r ? r.reason : 'no depth data',
             limit: !!(r && r.limit), mem: !!(r && r.mem),
             pieces: [{ kind: 'none', coords: [[a.lon, a.lat], [b.lon, b.lat]] }], shallow_m: 0 };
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
  // shoalest depth, survey-quality (amber) and inferred (orange) stretches: from the cells the drawn line crosses
  // (waterrouting.js done(): shoalestAlong, and thinRuns per run of cells by code)
  const km = (k) => (r[k] || 0) * 1000;
  return { coords, dist_m: dist, up_m: 0, down_m: 0, edges: [], water: true, pieces, shallow_m: r.shallow_km * 1000,
           shallow_inf_m: km('shallow_inf_km'), shoalest_ft: vToFt(r.shoalest), shoalest_code: r.shoalest_code ?? null,
           shoalest_at: r.shoalest_at ?? null, zoc: r.zoc || [], zoc_m: km('zoc_km'), gebco_m: km('gebco_km'), bridge_m: km('bridge_km'), bridge_thin_m: km('bridge_thin_km'), inf: r.inf || [],
           inf_m: km('inf_km'), net_m: km('net_km'), fallback: !!r.stats.fallback, ms: Math.round(r.stats.total_ms),
           rocks_near: r.rocks_near || 0, warn: r.warn || [], hard_m: km('hard_km'), hard_max_ft: r.hard_max_dm ? vToFt(r.hard_max_dm) : null,
           thin: r.thin || [], thin_m: km('thin_km'), thin7_m: km('thin7_km'), loose_m: km('loose_km') };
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

// The routing text shows before a search starts (critique finding 15): one frame for the page to draw it.
const frame = () => new Promise((r) => (typeof requestAnimationFrame === 'function' && !document.hidden
  ? requestAnimationFrame(() => setTimeout(r, 0)) : setTimeout(r, 0)));

export async function add(lon, lat) {
  if (P.busy) { ctx.status('Still routing ... Stop ends it.', 2500); return null; }
  if (P.failed) {                                    // the legs are gone: route every leg again with the new tap
    const p = { lon, lat, ele: NaN, snap: null };
    P.pts.push(p);
    await reroute();
    return p;
  }
  const gen = P.gen;
  if (waterOn()) {                                   // a water leg takes up to ~3 s: one at a time, in tap order
    const p = { lon, lat, ele: NaN, snap: null };
    let l = null;
    P.busy = true; P.pending = p;
    try {
      if (P.pts.length) {
        render(); await frame();
        if (gen !== P.gen) return null;
        l = await waterLeg(P.pts[P.pts.length - 1], p, gen);
      }
    } catch (e) {
      if (gen !== P.gen) return null;                // superseded: the search was stopped
      P.busy = false; render();
      throw e;
    } finally { if (P.pending === p) P.pending = null; if (gen === P.gen) P.busy = false; }
    if (gen !== P.gen) return null;                  // pack switched or Clear: stale; a re-route took the tap along
    if (l) P.legs.push(l);
    P.pts.push(p);
    persist();
    render();
    return p;
  }
  let g;
  const pend = { lon, lat, ele: NaN, snap: null };
  P.busy = true; P.pending = pend;                   // the trail network may still be loading
  try { g = await graph(); } finally { if (P.pending === pend) P.pending = null; if (gen === P.gen) P.busy = false; }
  if (gen !== P.gen) return null;
  const p = point(g, lon, lat);
  if (P.pts.length) P.legs.push(leg(g, P.pts[P.pts.length - 1], p));
  P.pts.push(p);
  persist();
  render();
  return p;
}

// Stop what is routing (the Stop button; owner 2026-12-06). The search ends at its next pause (waterrouting.js
// SLICE_MS) and its result is dropped, as with Clear.
// - A tap whose leg is routing: the tap is dropped; points, legs and the saved list stay as they were before it.
// - A re-route (slider, mode, restore): the taps stay, without legs, in the "Route not recalculated" state (the old
//   legs were not checked at the new setting); the next change routes them again.
export function stop() {
  if (!P.busy) return false;
  const tap = !!P.pending;
  P.gen++; P.busy = false; P.pending = null;
  if (!tap) { P.legs = []; P.failed = 'stopped'; persist(); }
  render();
  ctx.status(tap ? 'Stopped: the point was not added.' : 'Stopped.', 3000);
  return true;
}

// Undo takes the last point off. While that point's leg is still routing it is the same as Stop. During a re-route
// the last tap goes and the rest are routed again.
export function undo() {
  if (P.busy && P.pending) { stop(); return; }
  const again = P.busy || P.failed;
  P.pts.pop();
  P.legs.pop();
  persist();
  if (again) { reroute(); return; }
  render();
}

// Clear also stops a running leg or re-route (its result is dropped).
export function clear() {
  P.gen++; P.busy = false; P.pending = null;
  P.pts = [];
  P.legs = [];
  P.failed = null;
  persist();
  render();
}

// A leg with no passage (noRoute) is left out of every figure (critique finding 8): it is not a route. limit lists
// the legs where the search gave up without ruling a route out (router review 2026-12-05); mem those too long for
// the router's memory ceiling (decision 0053); no_route holds them all.
export function totals(legs = P.legs) {
  const t = { dist_m: 0, up_m: 0, down_m: 0, off_m: 0, shallow_m: 0, shallow_inf_m: 0, shoalest_ft: Infinity,
              shoalest_code: null, shoalest_at: null, zoc_m: 0, gebco_m: 0, bridge_m: 0, bridge_thin_m: 0, inf_m: 0, net_m: 0, thin_m: 0, thin7_m: 0, loose_m: 0, hard_m: 0, rocks_near: 0,
              hard_max_ft: 0, warn: [], no_route: [], limit: [], mem: [] };
  legs.forEach((l, i) => {
    if (l.noRoute) { t.no_route.push(i + 1); if (l.mem) t.mem.push(i + 1); else if (l.limit) t.limit.push(i + 1); return; }
    t.dist_m += l.dist_m; t.up_m += l.up_m || 0; t.down_m += l.down_m || 0; if (l.offTrail) t.off_m += l.dist_m;
    if (!l.water) return;
    for (const k of ['shallow_m', 'shallow_inf_m', 'zoc_m', 'gebco_m', 'bridge_m', 'bridge_thin_m', 'inf_m', 'net_m', 'thin_m', 'thin7_m', 'loose_m', 'hard_m', 'rocks_near']) {
      t[k] += l[k] || 0;
    }
    for (const w of l.warn || []) {                  // depth warnings (0061), summed by kind
      const o = t.warn.find((x) => x.id === w.id);
      if (o) o.m += w.km * 1000; else t.warn.push({ id: w.id, note: w.note, m: w.km * 1000 });
    }
    t.hard_max_ft = Math.max(t.hard_max_ft, l.hard_max_ft || 0);
    if (l.shoalest_ft != null && l.shoalest_ft < t.shoalest_ft) { t.shoalest_ft = l.shoalest_ft; t.shoalest_code = l.shoalest_code ?? null; t.shoalest_at = l.shoalest_at ?? null; }
  });
  return t;
}

// Re-route every leg from the same taps (mode, slider or pack version changed). A newer call supersedes an older one.
// On a failure the old legs are dropped, never left on screen under the new setting (critique finding 3): the taps
// stay, the reason is shown, and the next change (slider, mode, a tap, Undo) routes them all again.
// A tap still routing in add() (P.pending) joins the taps (review #147 finding 7). Nothing is saved until the re-route
// ends, and the saved list is then every tap (a restore runs through here, review #147 finding 3).
async function reroute() {
  if (P.pending) { P.pts = [...P.pts, P.pending]; P.pending = null; }
  const gen = ++P.gen, taps = P.pts.map((p) => [p.lon, p.lat]);
  P.busy = true; render();
  const pts = [], legs = [];
  try {
    if (taps.length > 1 && waterOn()) await frame();
    for (const [lon, lat] of taps) {
      if (gen !== P.gen) return;
      if (waterOn()) {
        const p = { lon, lat, ele: NaN, snap: null };
        if (pts.length) legs.push(await waterLeg(pts[pts.length - 1], p, gen));
        pts.push(p);
      } else {
        const g = await graph(), p = point(g, lon, lat);
        if (pts.length) legs.push(leg(g, pts[pts.length - 1], p));
        pts.push(p);
      }
    }
    if (gen !== P.gen) return;
    P.pts = pts; P.legs = legs; P.failed = null;
  } catch (e) {
    if (gen !== P.gen) return;
    P.legs = []; P.failed = (e && (e.message || e.name)) || String(e);
    ctx.status('Route not recalculated: ' + P.failed, 6000);
  } finally { if (gen === P.gen) { P.busy = false; persist(); render(); } }
}

export async function setMode(mode) {
  mode = mode === 'water' && hasWater() ? 'water' : 'land';
  if (mode === P.mode && !P.failed) { render(); return; }
  P.mode = mode; pref('mode', mode);
  await reroute();
}

export async function setDepth(dft) {
  dft = Math.max(DFT_MIN, Math.min(DFT_MAX, Math.round(Number(dft) || DFT_DEFAULT)));
  if (dft === P.dft && !P.failed) { render(); return; }
  P.dft = dft; pref('dft', dft);
  if (waterOn() || P.failed) await reroute(); else render();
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
      // no orange edge over satellite depths (owner, 2026-12-07: "too busy with explainer text and colors"): the
      // yellow dashes mark the stretches that are not high confidence (waterrouting.js done(): off the traced network)
      for (const [a, b] of (l.thin || [])) {
        f.push({ type: 'Feature', properties: { off: false, shoal: false, thin: true },
                 geometry: { type: 'LineString', coordinates: [[a[0], a[1]], [b[0], b[1]]] } });
      }
      for (const p of l.pieces) {
        f.push({ type: 'Feature', properties: { off: p.kind === 'off' || p.kind === 'none', none: p.kind === 'none',
                                                shoal: p.kind === 'shoal' },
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
  add({ id: 'gisnav-plan-off', type: 'line', filter: ['all', line, ['get', 'off']],   // no passage: red (finding 8)
        paint: { 'line-color': ['case', ['coalesce', ['get', 'none'], false], NO_PASSAGE_COLOR, '#6a1b9a'],
                 'line-width': ['case', ['coalesce', ['get', 'none'], false], 3, 2], 'line-dasharray': [2, 2] } });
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
  $('pl-stop').hidden = !P.busy;
  if (waterOn()) { renderWater(t, n); return; }
  if (P.failed) { renderFailed(n); return; }
  $('pl-stats').textContent = n < 2 ? (n ? '1 point. Tap the next one.' : 'Tap the map to add the first point.')
    : `${fmtDist(t.dist_m)} · up ${ft(t.up_m)} ft · down ${ft(t.down_m)} ft · ${n} points`;
  const notes = [];
  if (P.legs.some((l) => l.unconnected)) notes.push('Some points are on trails that do not connect: those legs are straight dashed lines.');
  else if (t.off_m > 0) notes.push(`${fmtDist(t.off_m)} off the trail network (dashed).`);
  if (P.graph === null && P.on && !P.loading) notes.push('This pack has no route network: legs are straight lines. Download a newer version of the pack.');
  const names = [];
  for (const l of P.legs) for (const nm of (P.graph ? routing.legNames(P.graph, l) : [])) if (names[names.length - 1] !== nm) names.push(nm);
  $('pl-legs').textContent = names.length ? 'Via ' + names.slice(0, 12).join(' → ') + (names.length > 12 ? ' ...' : '') : '';
  $('pl-note').textContent = notes.join('\n');
  $('pl-detail').textContent = '';
  for (const id of ['pl-undo', 'pl-clear']) $(id).disabled = !n && !P.busy;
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
  $('pl-sea').hidden = !water;                       // the marine routing disclaimer (owner, 2026-12-26; decision 0013)
  $('pl-depth').value = String(P.dft);
  $('pl-depth-v').textContent = `${P.dft} ft`;
  const help = $('pl-help');
  help.replaceChildren(...legend(water, hasBottom()).map(([sw, text]) => {
    const li = document.createElement('li');
    if (sw) { const s = document.createElement('span'); s.className = `sw sw-${sw}`; li.append(s); }
    li.append(text);
    return li;
  }));
}

// The route legend behind the Details tap (owner, 2026-12-07: "much shorter ... compact the information"): one short
// item per colour or dash, [swatch class or null, text] (pure; tests/test_route_panel_compact.py).
export function legend(water, bottom) {
  if (!water) {
    return [[null, 'Tap the map to add points. Legs follow trails, tracks and quiet roads by the shortest way.'],
            ['off', 'straight line to a grey point, off the network']];
  }
  return [[null, 'Legs keep to water at least the slider deep: charted depth, else satellite less 1-2 ft; no tide added.'],
          ['route', 'route'],
          ['shoal', 'shallower than the slider'],
          ['off', 'to the nearest deep-enough water'],
          ['none', 'no passage, or none found'],
          ['thin', 'under 1.5 ft to spare, outside the checked range, or where another source contradicts our depths'],
          ['zoc', 'poorly surveyed, or bridged: no depth measured'],
          [null, 'Andros: routes stay inside the reef where the slider allows, and off drying banks.'],
          ...(bottom ? [[null, 'Coral and rock avoided, sand preferred; the depth rule is unchanged.']] : [])];
}

// Where the shallowest figure comes from, by its plane-1 code (critique finding 5): the headline names it. A satellite
// cell holds the routed depth, the estimate less its margin (1 ft code 7, 2 ft code 9; waterrouting.js), so the
// headline calls it that, as the tap readout does (review #147 Q1, owner 2026-12-06: "Say 'routed depth'").
export function sourceWord(code) {
  if (code === WR.CONF_SDB) return 'routed depth (satellite less 1 ft)';
  if (code === WR.CONF_SDB_LOOSE) return 'routed depth (satellite less 2 ft)';
  if (code === WR.CONF_GEBCO) return 'by the GEBCO grid';
  if (code === WR.CONF_BRIDGE) return 'bridged, inferred (copied from the bank end, not measured)';
  if (code === 8) return "by the owner's depth";
  if (code != null && code >= 0 && code <= 6) return 'charted';
  return 'source unknown to this app version';
}
// The same in one word, for the headline (the full words are in the details)
export function sourceShort(code) {
  if (code === WR.CONF_SDB || code === WR.CONF_SDB_LOOSE) return 'satellite';
  if (code === WR.CONF_GEBCO) return 'GEBCO';
  if (code === WR.CONF_BRIDGE) return 'bridged';
  if (code === 8) return "owner's";
  if (code != null && code >= 0 && code <= 6) return 'charted';
  return 'unknown source';
}

// Headline, notes and details of a water route (pure; tests/test_viewer_nav.py, tests/test_route_panel_compact.py).
// t: totals(); n: points; dft: slider (ft). Owner, 2026-12-07: "clean up the text so it's much shorter and only
// important info is called out". Headline: distance, points, shallowest routed depth. Notes: one short line per thing
// the skipper must look at, only when there is some: no route, red, thin water, outside the checked range, coral or
// rock. Details (behind the Details tap): every other figure (the shallowest depth's source, amber, the satellite
// share), one line each; the legend is legend().
export function waterText(t, n, dft) {
  const nm = fmtNm;
  const shoal = Number.isFinite(t.shoalest_ft)
    ? ` · shallowest ${t.shoalest_ft > 82 ? '> 82' : t.shoalest_ft} ft (${sourceShort(t.shoalest_code)})` : '';
  let head;
  // "No passage" only where the search ruled a route out; where it gave up, "No route found" (router review
  // 2026-12-05: a search limit read as a fact)
  const lim = t.limit || [], mem = t.mem || [], none = t.no_route.filter((i) => !lim.includes(i) && !mem.includes(i));
  const legsOf = (L) => `leg${L.length > 1 ? 's' : ''} ${L.join(', ')}`;
  const drawn = 'drawn as a red dashed straight line, left out of the distance; Save and GPX are off until it is moved.';
  if (n < 2) head = n ? '1 point. Tap the next one.' : 'Tap the water to add the first point.';
  else if (t.no_route.length) {
    head = [none.length ? `No passage on ${legsOf(none)}` : '', lim.length ? `No route found on ${legsOf(lim)}` : '',
            mem.length ? `Too long: ${legsOf(mem)}` : '']
      .filter(Boolean).join(' · ') + (t.dist_m > 0 ? ` · other legs ${nm(t.dist_m)}${shoal}` : '');
  } else head = `${nm(t.dist_m)} · ${n} points${shoal}`;
  const notes = [];
  if (none.length) notes.push(`No passage on ${legsOf(none)} (${t.reason || 'no route'}): ${drawn}`);
  if (lim.length) {
    notes.push(`No route found on ${legsOf(lim)} (search limit reached): the search stopped before it found a way or `
               + 'ruled one out. Add a point between and each part is searched on its own. '
               + (none.length ? 'Drawn the same way.' : drawn[0].toUpperCase() + drawn.slice(1)));
  }
  if (mem.length) {                                  // decision 0053: over the router's memory ceiling, not searched
    notes.push(`${legsOf(mem)[0].toUpperCase() + legsOf(mem).slice(1)} too long for this device to search in one piece: `
               + 'add a point between and each part is searched on its own. '
               + (none.length || lim.length ? 'Drawn the same way.' : drawn[0].toUpperCase() + drawn.slice(1)));
  }
  if (t.shallow_m > 0) {
    const inf = t.shallow_inf_m || 0;
    // finding 5: red over satellite depths says so, never "charted"
    const word = t.bridge_m > 1 ? 'inferred' : 'satellite';           // a bridged gap may be part of it
    const on = inf >= 0.99 * t.shallow_m ? ` (${word})` : inf > 0 ? `, ${nm(inf)} of it ${word}` : '';
    notes.push(`Too shallow (red): ${nm(t.shallow_m)} under ${dft} ft${on}`);
  }
  if (t.thin7_m > 0) notes.push(`Thin water (yellow): ${nm(t.thin7_m)} under 1.5 ft below keel`);
  if (t.loose_m > 0) notes.push(`Outside checked range (yellow): ${nm(t.loose_m)} under ${dft + 1.5} ft`);
  if (t.bridge_thin_m > 0) notes.push(`Bridged, not measured (yellow): ${nm(t.bridge_thin_m)} under ${dft + 1.5} ft`);
  for (const w of t.warn || []) notes.push(`${w.note} (yellow): ${nm(w.m)}`);       // 0061
  if (t.rocks_near) notes.push(`Unverified rock${t.rocks_near > 1 ? 's' : ''} within 160 ft: ${t.rocks_near}`);
  const hard = t.hard_m >= M_PER_NM / 100;
  if (hard) notes.push(`Coral or rock: ${nm(t.hard_m)} with ${t.hard_max_ft} ft or less`);
  const details = [];
  if (Number.isFinite(t.shoalest_ft)) {
    details.push(`Shallowest ${t.shoalest_ft > 82 ? '> 82' : t.shoalest_ft} ft: ${sourceWord(t.shoalest_code)}.`);
  }
  const zocOnly = t.zoc_m - (t.gebco_m || 0) - (t.bridge_m || 0);
  if (zocOnly > 1) details.push(`Amber: ${nm(zocOnly)} over survey zone C, D or U.`);
  if ((t.gebco_m || 0) > 1) details.push(`Amber: ${nm(t.gebco_m)} over the GEBCO global grid (not a survey).`);
  if ((t.bridge_m || 0) > 1) details.push(`Amber: ${nm(t.bridge_m)} bridged, inferred: the depth is copied from the bank end, not measured.`);
  if (t.inf_m > 0) details.push(`Satellite depths: ${nm(t.inf_m)}${t.net_m > 0 ? `, ${nm(t.net_m)} of it on channels traced from the imagery` : ''}.`);
  if (hard) details.push('Coral and rock: Allen Coral Atlas, and coral heads found in Sentinel-2 pictures where marked.');
  return { head, notes, details };
}

function renderFailed(n) {
  const $ = ctx.$;
  $('pl-stats').textContent = `Route not recalculated: ${P.failed}`;
  $('pl-legs').textContent = '';
  $('pl-note').textContent = `The old route was removed: it was not checked${waterOn() ? ` at ${P.dft} ft` : ''}. `
    + 'Move the slider, switch mode, Undo or tap again to retry.';
  $('pl-detail').textContent = '';
  for (const id of ['pl-undo', 'pl-clear']) $(id).disabled = !n && !P.busy;   // both end a running search
  for (const id of ['pl-save', 'pl-gpx']) $(id).disabled = true;
  renderTide(n);
}

function renderWater(t, n) {
  const $ = ctx.$;
  if (P.failed && !P.busy) { renderFailed(n); return; }
  const bad = P.legs.find((l) => l.noRoute), ruled = P.legs.find((l) => l.noRoute && !l.limit);
  const { head, notes, details } = waterText({ ...t, reason: ruled && ruled.reason }, n, P.dft);
  $('pl-stats').textContent = P.busy ? 'Routing ...' : head;
  $('pl-legs').textContent = '';
  $('pl-note').textContent = notes.join('\n');        // one line each (style.css: pre-line)
  $('pl-detail').textContent = details.join('\n');
  for (const id of ['pl-undo', 'pl-clear']) $(id).disabled = !n && !P.busy;   // both end a running search
  for (const id of ['pl-save', 'pl-gpx']) $(id).disabled = n < 2 || P.busy || !!bad;
  renderTide(n);
}

// Tide now at the station nearest the first point (0027 item 5; packs with routing/tides.json): predicted height
// above MLLW, rising or falling, and the next high or low, on one short line; the station's distance and the datum in
// the details. Shown, never added to the route's depths.
let tideGen = 0;
const hhmm = (ms) => new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
export function tideNowText(s) {
  if (!s) return 'Tide: none here (outside the pack tide table)';
  const nx = s.next_t == null ? '' : ` · ${s.next_type === 'H' ? 'high' : 'low'} ${(s.next_h_m / 0.3048).toFixed(1)} ft at ${hhmm(s.next_t)}`;
  const w = bankWord(s);
  return `Tide ${(s.h_m / 0.3048).toFixed(1)} ft ${s.trend}${nx} · ${s.bank ? w : w ? `${s.name}: ${w}` : s.name}`;
}
export function tideDetailText(s) {
  if (!s) return '';
  const end = 'heights above MLLW, not added to the routed depths.';
  if (s.bank) {
    return `Tide: ${s.name} station's prediction moved ${(s.bank.lag_min / 60).toFixed(1)} h later, ${Math.round(s.bank.range * 100)} % of its range`
      + `${s.bank.w < 0.995 ? ', blended with the ocean-side tide near the edge of the inner bank' : ''}; ${end} Lag and range: Geyman and Maloof (2020), CC BY 4.0.`;
  }
  return `Tide: ${s.name} station, ${(s.distance_m / 1000).toFixed(1)} km from point 1; ${end}`;
}
// A second line for the leg with the least depth, when its shallowest place has another tide than point 1 (decision
// 0057: the line above reads point 1 only, so a route from Nassau onto the bank got no word). '' when the two agree.
export function tideShoalText(s1, s2) {
  if (!s2 || (!s2.bank && !s2.inner)) return '';
  if (s1 && !!s1.bank === !!s2.bank && !!s1.inner === !!s2.inner && s1.station === s2.station &&
      (!s2.bank || Math.abs(s1.bank.lag_min - s2.bank.lag_min) < 30)) return '';
  return tideNowText(s2).replace(/^Tide/, 'At the shallowest place: tide');
}
function renderTide(n) {
  const el = ctx.$('pl-tide'), eld = ctx.$('pl-tide-d');
  const gen = ++tideGen;
  if (!el) return;
  const put = (a, b) => { el.textContent = a; if (eld) eld.textContent = b; };
  if (!n || !ctx.tides) { put('', ''); return; }
  const p = P.pts[0], sh = totals(P.legs).shoalest_at;
  ctx.tides().then((td) => {
    if (gen !== tideGen) return;
    const now = Date.now(), s = td ? td.sample(p.lon, p.lat, now) : undefined;
    const s2 = td && sh ? td.sample(sh[0], sh[1], now) : null, w2 = tideShoalText(s, s2);
    put(td ? tideNowText(s) + (w2 ? `\n${w2}` : '') : '', td ? [tideDetailText(s), w2 ? `Shallowest place: ${tideDetailText(s2).replace(/^Tide: /, '').replace('from point 1', 'from it')}` : ''].filter(Boolean).join('\n') : '');
  }).catch(() => { if (gen === tideGen) put('', ''); });
}

// ----------------------------------------------------------------------------------------------- mode, pack, GPX

export async function setOn(on) {
  P.on = on;
  const $ = ctx.$;
  $('plan').hidden = !on;          // the Plan tab of the Route panel (app.js opens and closes the panel)
  document.body.classList.toggle('planning', on);
  if (!on && P.depth && !P.busy) P.depth.clear();   // depth tiles released when the planner closes (finding 15)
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

// The saved taps, once per pack version: a second call while they are being restored (Plan tapped twice while the
// trail network loads) waits for the first (critique finding 17); a pack switch stops it. Every saved tap goes into
// pts at once and reroute() routes them (review #147 finding 3): the saved list is never rewritten with a part of the
// plan (an app kill mid-restore keeps it whole), a slider or mode change mid-restore re-routes every tap, and a leg
// that fails shows the "Route not recalculated" state with every tap kept, never the routed part as the whole route.
function restore() {
  if (P.restoring && P.restoring.gen === P.gen) return P.restoring.p;
  if (P.pts.length) return Promise.resolve();
  let saved = [];
  try { saved = JSON.parse(localStorage.getItem(key()) || '[]'); } catch (e) { saved = []; }
  if (!Array.isArray(saved)) saved = [];
  saved = saved.filter((t) => Array.isArray(t) && Number.isFinite(t[0]) && Number.isFinite(t[1]));
  if (!saved.length) return Promise.resolve();
  P.pts = saved.map(([lon, lat]) => ({ lon, lat, ele: NaN, snap: null }));
  P.legs = []; P.failed = null;
  const p = reroute().finally(() => { if (P.restoring && P.restoring.p === p) P.restoring = null; });
  P.restoring = { gen: P.gen, p };                   // reroute() has bumped P.gen synchronously
  return p;
}

// id: the pack; ver: its manifest sha256 or version. The same id with a new version (an update installed in place)
// drops the old depth raster, graph and legs and re-routes from the saved taps (critique finding 1).
export function onPack(id, ver = null) {
  const k = `${id}@${ver}`;
  if (k === P.packKey) return;
  P.packKey = k; P.failed = null;
  P.packId = id; P.graph = null; P.loading = null; P.pts = []; P.legs = []; P.depth = null; P.gen++; P.busy = false;
  P.pending = null;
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
  $('pl-stop').addEventListener('click', stop);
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
