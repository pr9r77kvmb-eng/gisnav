// Offline name search (owner item O2): reads the pack's search/names.json (docs/pack-format.md section 1) and
// matches names on the device, no network. It finds named features of the pack only: places, peaks, lakes, rivers,
// bays and channels, islands, parks, trails, roads and forest tracks (by name and by number), campsites, ramps and
// marinas, markers and lights. No street addresses.
//
// Matching, best first: whole name; name starts with the query; every query word starts a word of the name (any
// order); the same allowing one typo per word (two in words of 8+ letters). Common abbreviations are expanded
// (mt, st, ft, pt, ...). A route number matches however it is written: US 89, Highway 89, FR 082, A1A.
// Ties: kind (places and peaks before markers, roads last), then distance from the map centre.

import { bareHighway, nameKey, normalize, refKey, rowKey, TRAIL_ALIAS } from './linenames.js';
export { normalize };

const ABBR = { mt: 'mount', mtn: 'mountain', st: 'saint', ste: 'sainte', ft: 'fort', pt: 'point', pk: 'peak',
  lk: 'lake', is: 'island', isl: 'island', cr: 'creek', ck: 'creek', r: 'river', chan: 'channel', hbr: 'harbor',
  nwr: 'national wildlife refuge', np: 'national park', nf: 'national forest', n: 'north', s: 'south', e: 'east',
  w: 'west', nw: 'northwest', ne: 'northeast', sw: 'southwest', se: 'southeast', rd: 'road', blvd: 'boulevard',
  ln: 'lane', hwy: 'highway', pkwy: 'parkway', ct: 'court', trl: 'trail', daybcn: 'daybeacon', lt: 'light' };
const MARINE = new Set(['sea', 'island', 'aid', 'wreck', 'access']);

// Kinds whose rows can be drawn whole (highlight.js, decision 0062).
export const LINES = new Set(['highway', 'road', 'track', 'trail']);

// Edit distance with adjacent swaps counted as one edit ("rokc" -> "rock"), giving up above max.
export function within(a, b, max) {
  if (Math.abs(a.length - b.length) > max) return false;
  let pp = null;
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    let best = i;
    for (let j = 1; j <= b.length; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (pp && i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) cur[j] = Math.min(cur[j], pp[j - 2] + 1);
      if (cur[j] < best) best = cur[j];
    }
    if (best > max) return false;
    pp = prev;
    prev = cur;
  }
  return prev[b.length] <= max;
}
// The letters and digits of a text as bits: a word with more letters an entry lacks than typos allowed cannot match it.
function letters(s) {
  let m = 0;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c > 96) m |= 1 << (c - 97); else if (c > 47) m |= 1 << (26 + c % 6);
  }
  return m;
}
function bits(m) { let n = 0; for (; m; m &= m - 1) n++; return n; }
const typos = (w) => (w.length >= 8 ? 2 : w.length >= 4 ? 1 : 0);

// json: the pack's search/names.json. extra: the line rows of a pack built before 0062 (viewer/lines/), which take the
// place of the pack's own trails.
export function makeIndex(json, extra = null) {
  const entries = [];
  const take = (j, skip) => {
    const kinds = j.kinds || [], tiles = j.tiles || null, towns = j.towns || [];
    for (const r of j.names || []) {
      const [kindId, kindLabel] = kinds[r[1]] || ['', ''];
      if (skip && kindId === 'trail') continue;
      const at = r.length > 8 && Array.isArray(r[8]) ? 8 : Array.isArray(r[4]) ? 4 : -1;      // tile positions of a line
      const own = at > 0 ? r[at] : null;
      const norm = normalize(r[0]);
      entries.push({ name: r[0], norm, has: letters(norm), kindId, kindLabel, rank: RANK.get(kindId) ?? RANK.size,
                     lon: r[2], lat: r[3], bbox: r.length >= 8 ? r.slice(4, 8) : null, own, table: own ? tiles : null,
                     town: own ? towns[r[at + 1]] || null : null });
    }
  };
  take(json || {}, !!extra);
  if (extra) take(extra, false);
  return { entries, lines: !!(extra || (json && json.tiles)) };
}
// Order of the kinds among equally good matches (gisnav.search.KINDS): roads after everything that has a place.
const RANK = new Map(['place', 'highway', 'peak', 'lake', 'sea', 'island', 'river', 'protected', 'trail', 'track', 'trailhead',
  'campsite', 'access', 'feature', 'aid', 'wreck', 'structure', 'bridge', 'poi', 'road'].map((k, i) => [k, i]));

const LINE_WORD = / (trail|path|track|road|street|avenue|drive|lane|boulevard|highway|parkway)$/;

// The tiles of a line, [[x, y], ...], from its delta-coded positions.
export function tilesOf(e) {
  const out = [];
  let p = 0;
  for (const d of e.own) { p += d; out.push([e.table[2 * p], e.table[2 * p + 1]]); }
  return out;
}

// What highlight.readLine needs for an entry, and the box to show while it loads. Lines of the same name or number
// that share a tile are told apart there; a trail of an old index has only its box.
export function lineOf(index, e) {
  const key = rowKey(e.name, e.kindId), id = ([x, y]) => x * 8192 + y;
  if (!e.own) return { line: { key, lon: e.lon, lat: e.lat, whole: false, shared: new Set() }, box: e.bbox };
  const tiles = tilesOf(e), mine = new Set(tiles.map(id)), shared = new Set();
  for (const o of linesWithKey(index, key)) {
    if (o !== e) for (const t of tilesOf(o)) if (mine.has(id(t))) shared.add(id(t));
  }
  return { line: { key, lon: e.lon, lat: e.lat, whole: true, tiles, shared }, box: boxOf(tiles) };
}
function boxOf(tiles) {
  const lon = (x) => x / 8192 * 360 - 180, lat = (y) => Math.atan(Math.sinh(Math.PI * (1 - y / 4096))) * 180 / Math.PI;
  const xs = tiles.map((t) => t[0]), ys = tiles.map((t) => t[1]);
  return [lon(Math.min(...xs)), lat(Math.max(...ys) + 1), lon(Math.max(...xs) + 1), lat(Math.min(...ys))];
}
export function linesWithKey(index, key) {
  const [fam, first] = key.split(' ');
  // cheap tests first: the start of the number, or the first word of the name (SW for southwest)
  const num = first.slice(0, 2), short = /^(north|south)?(east|west)?$/.test(first) ? first.replace(/(north|south|east|west)/g, (w) => w[0]) + ' ' : null;
  const may = fam === '=' ? (n) => n.startsWith(first) || (short && n.startsWith(short)) : (n) => n.includes(num);
  return index.entries.filter((e) => e.own && may(e.norm) && rowKey(e.name, e.kindId) === key);
}
// The line with this key through a tapped point: the one that lists its tile, else the nearest.
export function lineAt(index, key, lon, lat) {
  const x = Math.floor((lon + 180) / 360 * 8192), y = Math.floor((1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) * 4096);
  let best = null, bd = Infinity;
  for (const e of linesWithKey(index, key)) {
    const near = Math.min(...tilesOf(e).map((t) => Math.max(Math.abs(t[0] - x), Math.abs(t[1] - y))));
    const d = near * 1e8 + distanceM(lat, lon, e.lat, e.lon);
    if (d < bd) { bd = d; best = e; }
  }
  return best;
}
const EMPTY = [];
// 0 whole name, 1 name prefix, 2 every word a prefix, 3 with typos (fuzzy only); -1 no match.
function score(e, q, qwords, fuzzy) {
  if (e.norm === q) return 0;
  if (e.norm.startsWith(q)) return 1;
  let words = EMPTY, typo = false;
  for (const w of qwords) {
    let hit = false;
    for (const a of w.alts) if (e.norm.startsWith(a) || e.norm.includes(' ' + a)) { hit = true; break; }
    if (hit) continue;
    if (!fuzzy) return -1;
    for (let k = 0; k < w.alts.length && !hit; k++) {
      const a = w.alts[k], t = typos(a);
      if (!t || bits(w.has[k] & ~e.has) > t) continue;
      if (words === EMPTY) words = e.norm.split(' ');
      hit = words.some((x) => within(a, x, t) || within(a, x.slice(0, a.length), t));
    }
    if (!hit) return -1;
    typo = true;
  }
  return typo ? 3 : 2;
}

export function distanceM(lat1, lon1, lat2, lon2) {
  const r = Math.PI / 180;
  const a = Math.sin((lat2 - lat1) * r / 2) ** 2 +
    Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin((lon2 - lon1) * r / 2) ** 2;
  return 2 * 6371008.8 * Math.asin(Math.min(1, Math.sqrt(a)));
}
export function bearing(lat1, lon1, lat2, lon2) {
  const r = Math.PI / 180;
  const y = Math.sin((lon2 - lon1) * r) * Math.cos(lat2 * r);
  const x = Math.cos(lat1 * r) * Math.sin(lat2 * r) - Math.sin(lat1 * r) * Math.cos(lat2 * r) * Math.cos((lon2 - lon1) * r);
  return ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round(((Math.atan2(y, x) / r + 360) % 360) / 45) % 8];
}

export function query(index, text, center, limit = 40) {
  let q = normalize(text);
  if (!q || !index) return [];
  if (Object.prototype.hasOwnProperty.call(TRAIL_ALIAS, q)) q = TRAIL_ALIAS[q];        // PCT, CDT
  const qwords = q.split(' ').map((w) => (ABBR[w] ? [w, ...normalize(ABBR[w]).split(' ').slice(0, 1)] : [w]))
    .map((alts) => ({ alts, has: alts.map(letters) }));
  const whole = nameKey(text), route = refKey(text), bare = bareHighway(text), num = ((route || '').split(' ')[1] || bare || '').slice(0, 2);
  const stem = whole && whole.slice(2);
  const out = [];
  const add = (e, s) => {
    // Lines and areas: distance to the nearest point of their bbox (a long river is near wherever it passes).
    let to = [e.lat, e.lon];
    const box = center && (e.bbox || (e.own && e.own.length > 1 ? boxOf(tilesOf(e)) : null));
    if (box) to = [Math.min(Math.max(center.lat, box[1]), box[3]), Math.min(Math.max(center.lng, box[0]), box[2])];
    out.push({ e, s, d: center ? distanceM(center.lat, center.lng, to[0], to[1]) : 0, to });
  };
  const rest = [];
  for (const e of index.entries) {
    let s = score(e, q, qwords, false);
    if (s > 0 && e.own && rowKey(e.name, e.kindId) === whole) s = 0;         // SW 7th St: Southwest 7th Street
    if (s < 0 && e.own && e.norm === stem) s = 0;                           // Highline Trail: the map says Highline
    if (num && e.own && s !== 0 && e.norm.includes(num)) {                  // the number, however either is written
      const k = rowKey(e.name, e.kindId);
      if (k === route || (bare && e.kindId === 'highway' && k.split(' ')[1] === bare)) s = 0;
    }
    if (s >= 0) add(e, s); else rest.push(e);
  }
  // Typos rank after every exact match: look for them only when those are few.
  if (out.length < Math.min(limit, 12)) for (const e of rest) { const s = score(e, q, qwords, true); if (s >= 0) add(e, s); }
  // The whole name: the nearest of trail, track and road first. Otherwise roads come after everything else.
  // "overseas heritage trail" asks for a line: those come before the parks and places that carry the same words.
  const line = LINE_WORD.test(' ' + normalize(text)) ? (h) => (h.e.own ? 0 : 1) : () => 0;
  const rank = (h) => (h.s === 0 && h.e.own && h.e.kindId !== 'highway' ? RANK.get('trail') : h.e.rank);
  // A long trail comes before a stray piece of its name that happens to be nearer.
  const far = (h) => (h.e.own && (h.e.kindId === 'trail' || h.e.kindId === 'highway') ? h.d / h.e.own.length : h.d);
  out.sort((a, b) => a.s - b.s || line(a) - line(b) || rank(a) - rank(b) || far(a) - far(b) || (b.e.own || EMPTY).length - (a.e.own || EMPTY).length);
  return out.slice(0, limit);
}

// town: say which town a road is near (a highway only when the list has two of its number: app.js runSearch).
export function describe(hit, center, town = true) {
  const what = hit.e.kindLabel + (town && hit.e.town ? ` near ${hit.e.town}` : '');
  if (!center) return what;
  const marine = MARINE.has(hit.e.kindId);
  const v = marine ? hit.d / 1852 : hit.d / 1609.344;
  const dist = v < 0.1 ? 'here' : `${v < 10 ? v.toFixed(1) : Math.round(v)} ${marine ? 'nm' : 'mi'} ` +
    bearing(center.lat, center.lng, hit.to[0], hit.to[1]);
  return `${what} · ${dist}`;
}

// Map zoom for a point result, by kind.
export function zoomFor(kindId) {
  return { place: 12, peak: 13, lake: 13, protected: 11, trailhead: 14, campsite: 15, aid: 15, wreck: 15,
           access: 15, structure: 15, bridge: 15 }[kindId] || 14;
}
