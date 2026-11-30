// Offline name search (owner item O2): reads the pack's search/names.json (docs/pack-format.md section 1) and
// matches names on the device, no network. It finds named features of the pack only: places, peaks, lakes, rivers,
// bays and channels, islands, parks, trails, campsites, ramps and marinas, markers and lights. No street addresses.
//
// Matching, best first: whole name; name starts with the query; every query word starts a word of the name (any
// order); the same allowing one typo per word (two in words of 8+ letters). Common abbreviations are expanded
// (mt, st, ft, pt, ...). Ties: kind (places and peaks before markers), then distance from the map centre.

const ABBR = { mt: 'mount', mtn: 'mountain', st: 'saint', ste: 'sainte', ft: 'fort', pt: 'point', pk: 'peak',
  lk: 'lake', is: 'island', isl: 'island', cr: 'creek', ck: 'creek', r: 'river', chan: 'channel', hbr: 'harbor',
  nwr: 'national wildlife refuge', np: 'national park', nf: 'national forest', n: 'north', s: 'south', e: 'east',
  w: 'west', daybcn: 'daybeacon', lt: 'light' };
const MARINE = new Set(['sea', 'island', 'aid', 'wreck', 'access']);

export function normalize(s) {
  return String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/[\u2019'`]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
}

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
const typos = (w) => (w.length >= 8 ? 2 : w.length >= 4 ? 1 : 0);

export function makeIndex(json) {
  const kinds = json.kinds || [];
  const entries = (json.names || []).map((r) => {
    const norm = normalize(r[0]);
    return { name: r[0], norm, words: norm.split(' '), kind: r[1], kindId: (kinds[r[1]] || [])[0] || '',
             kindLabel: (kinds[r[1]] || [])[1] || '', lon: r[2], lat: r[3], bbox: r.length >= 8 ? r.slice(4, 8) : null };
  });
  return { kinds, entries };
}

// 0 whole name, 1 name prefix, 2 every word a prefix, 3 with typos; -1 no match.
function score(e, q, qwords) {
  if (e.norm === q) return 0;
  if (e.norm.startsWith(q)) return 1;
  let fuzzy = false;
  for (const alts of qwords) {
    let hit = false;
    for (const w of e.words) if (alts.some((a) => w.startsWith(a))) { hit = true; break; }
    if (hit) continue;
    for (const w of e.words) {
      if (alts.some((a) => { const t = typos(a); return t && (within(a, w, t) || within(a, w.slice(0, a.length), t)); })) {
        hit = true; break;
      }
    }
    if (!hit) return -1;
    fuzzy = true;
  }
  return fuzzy ? 3 : 2;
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
  const q = normalize(text);
  if (!q || !index) return [];
  const qwords = q.split(' ').map((w) => (ABBR[w] ? [w, ...normalize(ABBR[w]).split(' ').slice(0, 1)] : [w]));
  const out = [];
  for (const e of index.entries) {
    const s = score(e, q, qwords);
    if (s < 0) continue;
    // Lines and areas: distance to the nearest point of their bbox (a long river is near wherever it passes).
    let to = [e.lat, e.lon];
    if (center && e.bbox) {
      to = [Math.min(Math.max(center.lat, e.bbox[1]), e.bbox[3]), Math.min(Math.max(center.lng, e.bbox[0]), e.bbox[2])];
    }
    const d = center ? distanceM(center.lat, center.lng, to[0], to[1]) : 0;
    out.push({ e, s, d, to });
  }
  out.sort((a, b) => a.s - b.s || a.e.kind - b.e.kind || a.d - b.d);
  return out.slice(0, limit);
}

export function describe(hit, center) {
  if (!center) return hit.e.kindLabel;
  const marine = MARINE.has(hit.e.kindId);
  const v = marine ? hit.d / 1852 : hit.d / 1609.344;
  const dist = v < 0.1 ? 'here' : `${v < 10 ? v.toFixed(1) : Math.round(v)} ${marine ? 'nm' : 'mi'} ` +
    bearing(center.lat, center.lng, hit.to[0], hit.to[1]);
  return `${hit.e.kindLabel} · ${dist}`;
}

// Map zoom for a point result, by kind.
export function zoomFor(kindId) {
  return { place: 12, peak: 13, lake: 13, protected: 11, trailhead: 14, campsite: 15, aid: 15, wreck: 15,
           access: 15, structure: 15, bridge: 15 }[kindId] || 14;
}
