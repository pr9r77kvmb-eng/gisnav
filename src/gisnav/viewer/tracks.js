// gisnav web viewer tracking (handoff addendum B4, decision 0012). Foreground only and deliberately simple:
// - a toggle logs the phone's GPS fixes into a track; the live position dot works without it;
// - iOS stops web-app geolocation while the screen is locked or another app is in front. That is not fought: a time
//   without saved points longer than CFG.gapS is drawn as a thin dashed line, never as a path actually taken;
// - recording keeps the screen awake by itself (one Screen Wake Lock, see "wake lock" below); the power button or another
//   app in front still stops the position;
// - a track left ON when the app is closed or locked resumes when the app is opened again;
// - a track list: show/hide, colour, rename, delete (with confirmation), "hide all past tracks", GPX export.
// Storage (IndexedDB, store.js): tracks {id, name, start, end, color, visible, dist_m, n, tide?}
//                                points {id, track, t, lat, lon, acc, spd}   (t ms since epoch, acc m, spd m/s)
// Tide (decision 0027 item 4; packs with routing/tides.json, tides.js): rec.tide = {datum: 'MLLW', samples: [{t, lon,
// lat, station, name, distance_m, h_m, trend, next_t, next_h_m}], outside?: true}, sampled at the nearest station at
// the first point, every TIDE_EVERY_MS and at the last point; a saved route gets one sample at its departure (when
// saved). outside: a sample fell outside the pack's tide table window, so no tide was recorded for it.
// The active track id is kept in localStorage ('gisnav:track'), so a reload resumes it.
import * as store from './store.js';
import { bankWord, INNER_WORD } from './tides.js';

// Every logging threshold in one place (B4).
export const CFG = {
  everyS: 5,           // save a point after this many seconds ...
  everyM: 5,           // ... or after moving this many metres, whichever comes first
  maxAccM: 30,         // drop fixes whose accuracy is worse than this
  maxKn: 40,           // drop fixes implying a jump faster than this from the last saved point ...
  jumpResetAfter: 3,   // ... unless this many in a row do (then the last saved point was the bad one)
  gapS: 60,            // more than this between saved points: the joining segment is a gap, drawn dashed
};
const COLORS = ['#d81b60', '#1e6fd9', '#2e7d32', '#ef6c00', '#8e24aa', '#00897b', '#6d4c41', '#c62828'];
const SRC = 'gisnav-tracks';
const LAYERS = ['gisnav-track-casing', 'gisnav-track-line', 'gisnav-track-gap'];
const KEY = 'gisnav:track';
const R = 6371008.8;
export const TIDE_EVERY_MS = 10 * 60000;
const FT = 0.3048;

let ctx = null;          // {map, pos, startGps, stopGps, status, $}
const T = {
  active: null,          // track record being logged
  pts: [],               // its points
  last: null,            // last saved point (any track: the logging reference)
  jumps: 0,              // consecutive fixes rejected as jumps
  past: new Map(),       // track id -> points, for visible past tracks
  chain: Promise.resolve(),
  tides: null,           // the pack's tide table (tides.js Tides) while a track is logged, or null
  tideTry: null,         // time of the last tide sample attempt
};

export function dist(a, b) {
  const p1 = a.lat * Math.PI / 180, p2 = b.lat * Math.PI / 180;
  const dp = p2 - p1, dl = (b.lon - a.lon) * Math.PI / 180;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function defaultName(t = Date.now()) {
  const d = new Date(t);
  const mon = d.toLocaleString('en-US', { month: 'short' });
  return `${mon} ${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

// The logging rule, without side effects: 'save', 'skip' (too soon and too close) or 'drop:<reason>'.
export function judge(fix, last, jumps = 0, cfg = CFG) {
  if (!(fix.acc <= cfg.maxAccM)) return 'drop:accuracy';
  if (!last) return 'save';
  const dt = (fix.t - last.t) / 1000;
  if (dt <= 0) return 'drop:time';
  const d = dist(last, fix);
  if (d / dt > cfg.maxKn * 1852 / 3600 && jumps + 1 < cfg.jumpResetAfter) return 'drop:jump';
  return dt >= cfg.everyS || d >= cfg.everyM ? 'save' : 'skip';
}

// ------------------------------------------------------------------------------------------------ storage

const req = (r) => new Promise((res, rej) => { r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
export const listTracks = async () => (await store.getAll('tracks')).sort((a, b) => b.start - a.start);
export async function trackPoints(id) {
  const pts = await store.tx(['points'], 'readonly', (t) => req(t.objectStore('points').index('track').getAll(id)));
  return pts.sort((a, b) => a.t - b.t || a.id - b.id);
}
export async function deleteTrack(id) {
  await store.tx(['tracks', 'points'], 'readwrite', async (t) => {
    t.objectStore('tracks').delete(id);
    const keys = await req(t.objectStore('points').index('track').getAllKeys(id));
    for (const k of keys) t.objectStore('points').delete(k);
  });
  T.past.delete(id);
}

// ------------------------------------------------------------------------------------------------ tide

async function tideTable() {
  try { return ctx && ctx.tides ? await ctx.tides() : null; } catch (e) { return null; }
}

// Adds a tide sample for point p to rec (no-op without a table). Returns true when rec changed.
export function addTide(rec, table, p) {
  if (!table) return false;
  rec.tide = rec.tide || { datum: 'MLLW', samples: [] };
  const s = table.sample(p.lon, p.lat, p.t);
  if (!s) { if (rec.tide.outside) return false; rec.tide.outside = true; return true; }
  const last = rec.tide.samples[rec.tide.samples.length - 1];
  if (last && last.t === p.t) return false;
  rec.tide.samples.push({ ...s, lon: +p.lon.toFixed(6), lat: +p.lat.toFixed(6) });
  return true;
}

// A sample is due at the first point and TIDE_EVERY_MS after the last attempt.
export const tideDue = (lastTry, t) => lastTry == null || t - lastTry >= TIDE_EVERY_MS;

const ft = (m) => (m / FT).toFixed(1);
export function tideText(s) {
  const at = new Date(s.t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const w = bankWord(s);                           // inner bank (decision 0057)
  return `${at} ${ft(s.h_m)} ft ${s.trend} (${s.bank ? w : `${s.name}, ${(s.distance_m / 1000).toFixed(1)} km${w ? `, ${w}` : ''}`})`;
}
function tideLine(rec) {
  const t = rec.tide;
  if (!t) return '';
  const ss = t.samples;
  const parts = [];
  if (ss.length) parts.push(`Tide above MLLW: start ${tideText(ss[0])}`);
  if (ss.length > 1) parts.push(`end ${tideText(ss[ss.length - 1])}`);
  if (t.outside) parts.push(ss.length ? 'later samples outside the pack tide table' : 'No tide: outside the pack tide table');
  return parts.join(' · ');
}

// Distance and duration over the solid segments plus the straight chord across each gap (a lower bound for it).
// Nautical miles for a track recorded, or a route planned, on water (rec.water: the pack had sea routing; for a route,
// Water mode), statute miles on land. Records from before 2026-12-04 have no rec.water and follow the open pack.
const seaPack = () => !!(ctx && ctx.water && ctx.water());
function distText(rec) {
  const water = rec.water != null ? rec.water : seaPack();
  return water ? `${(rec.dist_m / 1852).toFixed(2)} nm` : `${(rec.dist_m / 1609.344).toFixed(2)} mi`;
}
function stats(rec) {
  if (rec.kind === 'route') return `planned route · ${distText(rec)}`;
  const dur = rec.end && rec.start ? (rec.end - rec.start) / 1000 : 0;
  const h = Math.floor(dur / 3600), m = Math.floor((dur % 3600) / 60);
  return `${distText(rec)} · ${h ? h + ' h ' : ''}${m} min`;
}

// ------------------------------------------------------------------------------------------------ logging

async function startTrack() {
  const now = Date.now();
  const used = new Set((await listTracks()).map((r) => r.color));
  const rec = { name: defaultName(now), start: now, end: now, dist_m: 0, n: 0, visible: true, water: seaPack(),
                color: COLORS.find((c) => !used.has(c)) || COLORS[(await listTracks()).length % COLORS.length] };
  rec.id = await store.put('tracks', rec);
  T.active = rec; T.pts = []; T.last = null; T.jumps = 0;
  T.tides = await tideTable(); T.tideTry = null;
  localStorage.setItem(KEY, String(rec.id));
  return rec;
}

async function resumeTrack(id) {
  const rec = await store.get('tracks', id);
  if (!rec) { localStorage.removeItem(KEY); return null; }
  T.active = rec; T.pts = await trackPoints(id); T.last = T.pts[T.pts.length - 1] || null; T.jumps = 0;
  T.tides = await tideTable();
  const ss = rec.tide ? rec.tide.samples : [];
  T.tideTry = ss.length ? ss[ss.length - 1].t : (T.pts.length ? T.pts[0].t : null);
  rec.visible = true;
  return rec;
}

function onFix(f) {
  if (!T.active) return;
  const fix = { lat: f.lat, lon: f.lon, t: f.t || Date.now(), acc: f.acc, spd: f.spd ?? null };
  const verdict = judge(fix, T.last, T.jumps);
  if (verdict === 'drop:jump') { T.jumps += 1; return; }
  if (verdict !== 'save') return;
  T.jumps = 0;
  const rec = T.active;
  const prev = T.last;
  if (prev && prev.track === rec.id) rec.dist_m += dist(prev, fix);
  const p = { track: rec.id, ...fix };
  T.last = p;
  T.pts.push(p);
  rec.n += 1;
  rec.end = fix.t;
  if (rec.n === 1) rec.start = Math.min(rec.start, fix.t);
  if (T.tides && tideDue(T.tideTry, fix.t)) { T.tideTry = fix.t; addTide(rec, T.tides, p); }
  draw();
  T.chain = T.chain.then(() => store.tx(['points', 'tracks'], 'readwrite', (t) => {
    t.objectStore('points').add(p).onsuccess = (e) => { p.id = e.target.result; };
    t.objectStore('tracks').put(rec);
  })).catch((e) => ctx.status('Track not saved: ' + e.message, 6000));
}

let switching = false;   // a second tap while a start/stop is still being written does nothing
export async function setTracking(on) {
  if (switching) return;
  switching = true;
  if (on) W.closed = false;
  W.rec = !!on; syncWake();           // before the first await: the browser grants the lock to a tap only
  try {
    if (on && !T.active) {
      await startTrack();
      ctx.startGps();
    } else if (!on && T.active) {
      await T.chain;
      const last = T.pts[T.pts.length - 1];
      if (last && addTide(T.active, T.tides, last)) await store.put('tracks', T.active);   // end sample
      T.tides = null;
      T.past.set(T.active.id, T.pts);
      T.active = null; T.pts = [];
      localStorage.removeItem(KEY);
      renderButton();
      await reloadPast();             // the finished track stays on the map as a past track
    }
  } finally {
    switching = false;
    if (W.rec !== !!T.active) { W.rec = !!T.active; syncWake(); }   // the start or the stop failed
  }
  renderButton();
  draw();
  if (!ctx.$('tracks').hidden) renderList();
}
export const tracking = () => !!T.active;

// A planned route (plan.js) saved as a track: no times, so the points get 1 ms steps (never a gap) and the
// list shows it like any other track (GPX, colour, rename, delete).
export async function saveRoute(name, coords, distM, water = seaPack()) {
  const now = Date.now();
  const recs = await listTracks();
  const used = new Set(recs.map((r) => r.color));
  const rec = { name, start: now, end: now + coords.length, dist_m: distM, n: coords.length, visible: true, kind: 'route',
                water: !!water,
                color: COLORS.find((c) => !used.has(c)) || COLORS[recs.length % COLORS.length] };
  if (coords.length) addTide(rec, await tideTable(), { lon: coords[0][0], lat: coords[0][1], t: now });   // departure
  rec.id = await store.put('tracks', rec);
  await store.tx(['points'], 'readwrite', (t) => {
    const os = t.objectStore('points');
    coords.forEach((c, i) => os.add({ track: rec.id, t: now + i, lat: c[1], lon: c[0], acc: null, spd: null,
                                      ele: c[2] == null || Number.isNaN(c[2]) ? null : c[2] }));
  });
  await reloadPast();
  if (!ctx.$('tracks').hidden) renderList();
  return rec;
}

// ------------------------------------------------------------------------------------------------ drawing

function features(rec, pts) {
  const out = [];
  let run = [];
  const flush = () => {
    if (run.length > 1) out.push(line(run, rec, false));
    run = [];
  };
  for (let i = 0; i < pts.length; i++) {
    const p = pts[i];
    if (i && (p.t - pts[i - 1].t) / 1000 > CFG.gapS) {
      flush();
      out.push(line([pts[i - 1], p], rec, true));
    }
    run.push(p);
  }
  flush();
  return out;
}
function line(pts, rec, gap) {
  return { type: 'Feature', properties: { track: rec.id, name: rec.name, color: rec.color, gap },
           geometry: { type: 'LineString', coordinates: pts.map((p) => [p.lon, p.lat]) } };
}

let pastFeatures = [];
async function reloadPast() {
  const feats = [], recs = await listTracks();
  // the marine routing disclaimer while a saved water route is on the map (owner, 2026-12-26; decision 0013)
  ctx.$('tr-sea').hidden = !recs.some((r) => r.kind === 'route' && r.visible && (r.water != null ? r.water : seaPack()));
  for (const rec of recs) {
    if (T.active && rec.id === T.active.id) continue;
    if (!rec.visible) { T.past.delete(rec.id); continue; }
    if (!T.past.has(rec.id)) T.past.set(rec.id, await trackPoints(rec.id));
    feats.push(...features(rec, T.past.get(rec.id)));
  }
  pastFeatures = feats;
  draw();
}

function draw() {
  const src = ctx && ctx.map.getSource(SRC);
  if (!src) return;
  const active = T.active ? features(T.active, T.pts) : [];
  src.setData({ type: 'FeatureCollection', features: pastFeatures.concat(active) });
}

// The first pack layer of the symbol band (gisnav:order 900 and up) above the last pack layer below it. The viewer does
// not keep the pack's layers sorted by order (with Imagery on, covering fills such as marine-overscale, 1100, go under
// the photo: app.js sortedLayers), so the first layer of order 900 or more can sit low in the stack; routes and tracks
// put there were hidden under the imagery (owner, 2026-12-04, east Andros: "the route did not populate").
export function labelBand(map) {
  const ord = (l) => Number((l.metadata || {})['gisnav:order']);
  const pack = map.getStyle().layers.filter((l) => Number.isFinite(ord(l)) && !l.id.startsWith('gisnav-'));
  let last = -1;
  pack.forEach((l, i) => { if (ord(l) < 900) last = i; });
  return pack.slice(last + 1).find((l) => ord(l) >= 900);
}

// Tracks draw above every fill and line of the pack (trails included) and below its point symbols and labels
// (gisnav:order 900 and up: hazards, aids, soundings, labels), so a track never hides a hazard (0003).
export function raise() {
  const map = ctx && ctx.map;
  if (!map || !map.getLayer(LAYERS[0])) return;
  const before = labelBand(map);
  for (const id of LAYERS) map.moveLayer(id, before ? before.id : undefined);
}

function ensureLayers() {
  const map = ctx.map;
  try {
    if (!map.getSource(SRC)) map.addSource(SRC, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  } catch (e) { return; }   // the style is still loading; style.load calls again
  const add = (l) => { if (!map.getLayer(l.id)) map.addLayer({ ...l, source: SRC, metadata: { 'gisnav:group': 'tracks' } }); };
  add({ id: 'gisnav-track-casing', type: 'line', filter: ['!', ['get', 'gap']],
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#ffffff', 'line-opacity': 0.75,
                 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 4, 16, 7] } });
  add({ id: 'gisnav-track-line', type: 'line', filter: ['!', ['get', 'gap']],
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': ['get', 'color'], 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2, 16, 4] } });
  add({ id: 'gisnav-track-gap', type: 'line', filter: ['get', 'gap'],
        paint: { 'line-color': ['get', 'color'], 'line-width': 1.2, 'line-dasharray': [2, 3], 'line-opacity': 0.8 } });
  raise();
  draw();
}

// ------------------------------------------------------------------------------------------------ GPX

// Tide samples go in the track's <extensions> (GPX 1.1 allows any namespace there), heights in metres and feet.
export const GPX_NS = 'urn:gisnav:gpx:1';
function gpxTide(rec) {
  const t = rec.tide;
  if (!t || (!t.samples.length && !t.outside)) return '';
  const iso = (ms) => (ms == null ? '' : new Date(ms).toISOString());
  const smp = t.samples.map((s) => `        <gisnav:sample time="${iso(s.t)}" lat="${s.lat}" lon="${s.lon}" ` +
    `station="${xml(s.station)}" name="${xml(s.name)}" distance_m="${s.distance_m}" height_m="${s.h_m.toFixed(3)}" ` +
    `height_ft="${ft(s.h_m)}" trend="${s.trend}" next_time="${iso(s.next_t)}" ` +
    `next_height_m="${s.next_h_m == null ? '' : s.next_h_m.toFixed(3)}"` +
    `${s.bank ? ` bank_lag_min="${s.bank.lag_min}" bank_range="${s.bank.range}" bank_weight="${s.bank.w}"` : ''}` +
    `${s.inner ? ` note="${xml(INNER_WORD)}"` : ''}/>\n`).join('');
  // the inner-bank figures rest on a second source (CC BY 4.0: credited with them)
  const src = 'NOAA CO-OPS predictions' + (t.samples.some((s) => s.bank) ? '; inner-bank lag and range: Geyman and Maloof (2020), PANGAEA, CC BY 4.0' : '');
  return `    <extensions>\n      <gisnav:tide datum="${xml(t.datum)}" source="${xml(src)}"` +
    `${t.outside ? ' outside_table="true"' : ''}>\n${smp}      </gisnav:tide>\n    </extensions>\n`;
}
const xml = (s) => String(s).replace(/[<>&"']/g, (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&apos;' }[c]));
export function gpx(rec, pts) {
  const segs = [[]];
  pts.forEach((p, i) => {
    if (i && (p.t - pts[i - 1].t) / 1000 > CFG.gapS) segs.push([]);
    segs[segs.length - 1].push(p);
  });
  const route = rec.kind === 'route';
  const trkpt = (p) => `      <trkpt lat="${p.lat.toFixed(7)}" lon="${p.lon.toFixed(7)}">` +
    (p.ele != null ? `<ele>${p.ele.toFixed(1)}</ele>` : '') + (route ? '' : `<time>${new Date(p.t).toISOString()}</time>`) + '</trkpt>';
  return '<?xml version="1.0" encoding="UTF-8"?>\n' +
    `<gpx version="1.1" creator="gisnav web viewer" xmlns="http://www.topografix.com/GPX/1/1" xmlns:gisnav="${GPX_NS}">\n` +
    `  <metadata><name>${xml(rec.name)}</name><time>${new Date(rec.start).toISOString()}</time></metadata>\n` +
    `  <trk>\n    <name>${xml(rec.name)}</name>\n` + gpxTide(rec) +
    segs.filter((s) => s.length).map((s) => `    <trkseg>\n${s.map(trkpt).join('\n')}\n    </trkseg>\n`).join('') +
    '  </trk>\n</gpx>\n';
}
async function exportGpx(rec, share) {
  const text = gpx(rec, await trackPoints(rec.id));
  const name = rec.name.replace(/[^\w .-]+/g, '-').trim() + '.gpx';
  const file = new File([text], name, { type: 'application/gpx+xml' });
  if (share && navigator.canShare && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file], title: rec.name }); } catch (e) { /* cancelled */ }
    return;
  }
  download(file);
}
export function download(file) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(file);
  a.download = file.name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

// ------------------------------------------------------------------------------------------------ wake lock

// One lock for two wishes: a track is being recorded, or the "Keep screen awake" checkbox is on (saved in gisnav:wake,
// which recording never changes). syncWake() alone asks for it or lets it go; everything else only calls syncWake().
// WebKit grants a lock to a tap; after one grant also without a tap, until the page is loaded again (WakeLock.cpp). So a
// refusal waits for the next tap or the next return to the front: a refusal never leads to a new request by itself.
export const WAKE_RETRY_MS = 30000;   // a lock the system takes away is asked for again at once, at most this often
const W = {
  rec: false,            // recording wants the lock (set at the tap, before the track exists)
  lock: null,            // the WakeLockSentinel held
  pending: false,        // a request is under way
  again: false,          // a tap or a return to the front came meanwhile: worth one more try if it is refused
  tap: false,            // refused: ask again at the next tap
  auto: -Infinity,       // time of the last request after a system release
  problem: null,         // why there is no lock: 'none' (no such function), 'tap' (needs a tap), 'refused'
  closed: false,         // the user closed the notice
  said: false,           // the checkbox's refusal was reported
};
const wakeBox = () => localStorage.getItem('gisnav:wake') === '1';
const visible = () => document.visibilityState === 'visible';
const tapNow = () => !navigator.userActivation || navigator.userActivation.isActive;

async function syncWake() {
  if (!(W.rec || wakeBox())) {
    const lock = W.lock;
    W.lock = null;
    wakeProblem(null);
    if (lock && !lock.released) await lock.release().catch(() => {});
    return;
  }
  if (W.lock && !W.lock.released) { wakeProblem(null); return; }
  if (!visible()) return;                                    // visibilitychange asks
  if (!navigator.wakeLock) { wakeProblem('none'); return; }
  if (W.pending) { W.again = true; return; }
  W.pending = true; W.again = false;
  const tapped = tapNow();
  let lock = null;
  try { lock = await navigator.wakeLock.request('screen'); } catch (e) { /* refused */ }
  W.pending = false;
  if (lock) {
    W.lock = lock;
    lock.addEventListener('release', () => wakeLost(lock));
    if (lock.released) wakeLost(lock);
    else syncWake();                                         // nobody wants it any more: let it go
  } else if (W.again || !(W.rec || wakeBox())) syncWake();
  else if (visible()) wakeProblem(tapped ? 'refused' : 'tap');
}

// The lock ended without us: hidden page (visibilitychange asks again) or the system took it away.
function wakeLost(lock) {
  if (W.lock !== lock) return;
  W.lock = null;
  if (!visible() || W.pending) return;
  if (Date.now() - W.auto < WAKE_RETRY_MS) { wakeProblem('tap'); return; }
  W.auto = Date.now();
  syncWake();
}

const WAKE_TEXT = {
  none: 'This browser cannot keep the screen on. Recording goes on, but if the phone locks, the track will have a gap.',
  refused: 'The phone did not allow the screen to stay on. Recording goes on, but if the phone locks, the track will have a gap.',
  tap: 'Tap the screen once to keep it on while recording. If the phone locks, the track will have a gap.',
};
function wakeProblem(kind) {
  W.problem = kind;
  W.tap = kind === 'tap' || kind === 'refused';
  if (!kind) { W.closed = false; W.said = false; }
  const el = ctx.$('rec-wake');
  el.hidden = !(kind && W.rec && !W.closed);
  el.textContent = el.hidden ? '' : WAKE_TEXT[kind] + (kind === 'tap' ? '' : ' ✕');
  if (kind && !W.rec && !W.said) {
    W.said = true;
    ctx.status(kind === 'none' ? 'This browser cannot keep the screen awake.'
      : kind === 'tap' ? 'Tap the screen once to keep it awake.' : 'The phone did not allow the screen to stay awake.', 5000);
  }
}
function wakeTap() { if (W.tap && tapNow()) syncWake(); }
for (const ev of ['touchend', 'click']) document.addEventListener(ev, wakeTap, { capture: true, passive: true });
document.addEventListener('visibilitychange', () => { if (ctx && visible()) syncWake(); });

// ------------------------------------------------------------------------------------------------ UI

function renderButton() {
  const b = ctx.$('rec');
  b.setAttribute('aria-pressed', String(!!T.active));
  b.textContent = T.active ? '● Record' : 'Record';
  b.title = T.active ? `Recording "${T.active.name}": tap to stop` : 'Start recording a track';
  ctx.$('panel-toggle').classList.toggle('recording', !!T.active);   // Rec sits in the menu: show it on the Menu button
}

export const show = () => renderList();   // the Tracks tab of the Route panel was opened

async function renderList() {
  const $ = ctx.$;
  const ul = $('tr-list');
  const recs = await listTracks();
  ul.innerHTML = recs.length ? '' : '<li class="small">No tracks yet. Tap Rec on the map to record one.</li>';
  $('tr-wake').checked = wakeBox();
  for (const r0 of recs) {
    const isActive = T.active && T.active.id === r0.id;
    const r = isActive ? T.active : r0;
    const li = document.createElement('li');
    li.dataset.track = r.id;
    li.innerHTML = `<div class="row">
        <input type="checkbox" data-act="show" aria-label="Show ${xml(r.name)}" ${r.visible || isActive ? 'checked' : ''} ${isActive ? 'disabled' : ''}>
        <input type="color" data-act="color" value="${r.color}" aria-label="Colour of ${xml(r.name)}">
        <input type="text" data-act="name" value="${xml(r.name)}" aria-label="Name" maxlength="80">
      </div>
      <div class="small">${new Date(r.start).toLocaleDateString()} · ${stats(r)} · ${r.n} points${isActive ? ' · <b>recording</b>' : ''}</div>
      ${r.tide ? `<div class="small" data-tide>${xml(tideLine(r))}</div>` : ''}
      <div class="row">
        <button type="button" data-act="zoom">Show on map</button>
        <button type="button" data-act="gpx">GPX</button>
        ${navigator.canShare ? '<button type="button" data-act="share">Share GPX</button>' : ''}
        <button type="button" data-act="delete" ${isActive ? 'disabled title="Stop recording first"' : ''}>Delete</button>
      </div><div class="small result"></div>`;
    const out = li.querySelector('.result');
    const save = async () => { await store.put('tracks', { ...r }); };
    li.querySelector('[data-act="show"]').addEventListener('change', async (e) => {
      r.visible = e.target.checked; await save(); await reloadPast();
    });
    li.querySelector('[data-act="color"]').addEventListener('change', async (e) => {
      r.color = e.target.value; await save(); await reloadPast();
    });
    li.querySelector('[data-act="name"]').addEventListener('change', async (e) => {
      r.name = e.target.value.trim() || defaultName(r.start); e.target.value = r.name; await save(); await reloadPast();
      renderButton();
    });
    li.querySelector('[data-act="zoom"]').addEventListener('click', async () => {
      const pts = isActive ? T.pts : await trackPoints(r.id);
      if (!pts.length) { out.textContent = 'No points yet.'; return; }
      if (!r.visible) { r.visible = true; await save(); await reloadPast(); }
      let w = 180, s = 90, e = -180, n = -90;
      for (const p of pts) { w = Math.min(w, p.lon); e = Math.max(e, p.lon); s = Math.min(s, p.lat); n = Math.max(n, p.lat); }
      if (ctx.closeRoutes) ctx.closeRoutes();   // show the map, not the panel
      ctx.map.fitBounds([[w, s], [e, n]], { padding: 60, maxZoom: 16, animate: false });
    });
    li.querySelector('[data-act="gpx"]').addEventListener('click', () => exportGpx(r, false));
    const sh = li.querySelector('[data-act="share"]');
    if (sh) sh.addEventListener('click', () => exportGpx(r, true));
    li.querySelector('[data-act="delete"]').addEventListener('click', () => {
      out.innerHTML = `Delete "${xml(r.name)}" and its ${r.n} points? <button type="button" data-yes>Delete</button> <button type="button" data-no>Keep</button>`;
      out.querySelector('[data-no]').addEventListener('click', () => { out.textContent = ''; });
      out.querySelector('[data-yes]').addEventListener('click', async () => {
        await deleteTrack(r.id); await reloadPast(); renderList();
      });
    });
    ul.appendChild(li);
  }
}

async function hideAllPast() {
  for (const r of await listTracks()) {
    if (r.visible && !(T.active && T.active.id === r.id)) { r.visible = false; await store.put('tracks', r); }
  }
  await reloadPast();
  renderList();
}

export async function init(c) {
  ctx = c;
  const { map, pos, $ } = c;
  pos.listeners.add(onFix);
  map.on('style.load', ensureLayers);
  ensureLayers();
  $('rec').addEventListener('click', () => setTracking(!T.active).catch((e) => c.status('Tracking: ' + e.message, 6000)));
  $('tr-hide-all').addEventListener('click', hideAllPast);
  $('tr-wake').addEventListener('change', (e) => {
    localStorage.setItem('gisnav:wake', e.target.checked ? '1' : '0');
    syncWake();
  });
  $('rec-wake').addEventListener('click', () => { if (W.problem !== 'tap') { W.closed = true; $('rec-wake').hidden = true; } });
  if (wakeBox()) syncWake();
  const id = Number(localStorage.getItem(KEY));
  try {
    if (id && await resumeTrack(id)) { W.rec = true; syncWake(); c.startGps(); }
    await reloadPast();
  } catch (e) { c.status('Tracks unavailable: ' + e.message, 6000); }
  renderButton();
}

// For tests and debugging.
export const _state = T;
export { onFix as _onFix, W as _wake };
