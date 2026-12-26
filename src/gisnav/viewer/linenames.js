// Which pieces of road, track and trail belong to one named or numbered line (decision 0062). The same rules as
// src/gisnav/linenames.py, which builds the index; tests/fixtures/line-keys.json pins both.
// A key is "<family> <number>[ <suffix>]" for a route number, "= <name>" for a name.

const GAP_ROUTE_M = 25000, ROUTE = /^= (?:\S+ ){2,}(?:heritage|historic|historical|national|recreation|recreational)$/;
const GAP_TRAIL_M = 5000, GAP_NAME_M = 2000, GAP_NUMBER_M = 5000;
const GAP_M = { i: Infinity, us: Infinity, tch: Infinity, st: 25000, bc: 25000 };

const NUM = '([a-z]{0,2}\\d+[a-z]{0,2}(?:\\d+[a-z]{0,2})?)';
const TAIL = '((?: (?:toll|express|expr|exp|business|bus|historic|hist|spur|alternate|alt|truck|loop|scenic|' +
  'north|south|east|west|northeast|northwest|southeast|southwest|n|s|e|w|ne|nw|se|sw))*)$';
const ROUTES = [
  ['i', '(?:i|interstate|interstate highway)'],
  ['us', '(?:us|u s|us highway|us hwy|us route|us rte|united states highway|united states route)'],
  ['st', '(?:sr|sh|state road|state rd|state route|state rte|state highway|state hwy|ca|nv|wy|id|mt|ut|az|nm|wa|or|fl)'],
  ['bc', '(?:bc|bc highway|british columbia highway)'],
  ['tch', '(?:tch|trans canada highway)'],
  ['cr', '(?:cr|c r|co|co rd|county road|county rd|county route|county highway)'],
  ['blm', '(?:blm|blm road|blm rd|blm route)'],
  ['bia', '(?:bia|bia road|bia route|bureau of indian affairs road)'],
  ['nav', '(?:n|navajo route|nav route)'],
  ['tr', '(?:tr|trail|trail no|trail number|forest trail|fs trail)'],
].map(([f, p]) => [f, new RegExp(`^${p} ?${NUM}${TAIL}`)]);
const FS = new RegExp('^(?:us |u s )?(?:fs|fr|fsr|nf|nfr|nfs|nfsr|nfd|nfdr|nfh|usfs|forest|forest service|forest development|' +
  'national forest|national forest system|national forest development)' +
  '(?: (?:service|system|development|road|rd|route|rt|highway))* ?(\\d[0-9a-z]*(?: \\d?[0-9a-z]{1,3})?)$');
const FS_TOWNSHIP = /^(\d{1,2}[ns]\d{1,3}[a-z]{0,2})$/;
const GENERIC = new RegExp(`^(?:highway|hwy|route|rte|road|rd) (\\d+[a-z]?)${TAIL}`);
const SUFFIX = { expr: 'express', exp: 'express', bus: 'business', hist: 'historic', alternate: 'alt' };
const KEEP = new Set(['express', 'business', 'historic', 'spur', 'alt', 'truck', 'loop', 'scenic']);
const LAST = { rd: 'road', st: 'street', ave: 'avenue', av: 'avenue', dr: 'drive', ln: 'lane', blvd: 'boulevard', ct: 'court',
  pl: 'place', hwy: 'highway', pkwy: 'parkway', cir: 'circle', ter: 'terrace', trl: 'trail', tr: 'trail' };
const DIR = { n: 'north', s: 'south', e: 'east', w: 'west', ne: 'northeast', nw: 'northwest', se: 'southeast', sw: 'southwest' };
const DIRS = new Set(Object.values(DIR));
const own = (o, k) => (Object.prototype.hasOwnProperty.call(o, k) ? o[k] : undefined);
export const TRAIL_ALIAS = { pct: 'pacific crest trail', cdt: 'continental divide trail', 'nst cdt': 'continental divide trail',
  trt: 'tahoe rim trail', jmt: 'john muir trail', azt: 'arizona trail', 'nst azt': 'arizona trail',
  pnt: 'pacific northwest trail', 'nst pnt': 'pacific northwest trail', 'nst pct': 'pacific crest trail',
  'continental divide': 'continental divide trail' };
const NO_NAME = new Set(['', 'no name', 'noname', 'unnamed', 'un named', 'unknown', 'none', 'n a', 'name']);

export function normalize(s) {
  return String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/[\u2019'`]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
}

// Leading zeros mean nothing: 082 = 82, 05N02 = 5N2.
function number(n) {
  n = n.replace(/ /g, '');
  const m = /^0*(\d+)([nsew])0*(\d.*)$/.exec(n);
  return m ? m[1] + m[2] + m[3] : n.replace(/^0+(?=\d)/, '');
}

export function refKey(text) {
  const n = normalize(text);
  if (!/\d/.test(n)) return null;
  const f = FS.exec(n) || FS_TOWNSHIP.exec(n);
  if (f) return 'fs ' + number(f[1]);
  for (const [fam, rx] of ROUTES) {
    const m = rx.exec(n);
    if (m) {
      const tail = m[2].split(' ').filter(Boolean).map((w) => own(SUFFIX, w) || w).filter((w) => KEEP.has(w));
      return [fam, number(m[1]), ...tail].join(' ');
    }
  }
  return null;
}

// "Highway 89", "Route 89", "89", "A1A" as typed in Find: the number of a highway whose prefix is not said.
export function bareHighway(text) {
  const n = normalize(text), g = GENERIC.exec(n);
  if (g) return number(g[1]);
  return /^(\d{1,3}[a-z]?|[a-z]\d{1,2}[a-z])$/.test(n) ? number(n) : null;
}

export function nameKey(text, trail = false) {
  let n = normalize(text);
  if (NO_NAME.has(n)) return null;
  const w = n.split(' '), z = w.length - 1;
  if (z > 1) {                                              // SW 7th St = Southwest 7th Street
    w[0] = own(DIR, w[0]) || w[0];
    w[z] = own(DIR, w[z]) || w[z];
  }
  const last = z > 1 && DIRS.has(w[z]) ? z - 1 : z;
  if (last > 0) w[last] = own(LAST, w[last]) || w[last];
  n = w.join(' ');
  if (trail) n = own(TRAIL_ALIAS, n) || n.replace(/(.) national scenic trail$/, '$1 trail');
  // Teton Crest = Teton Crest Trail (agencies drop the word); Airport Road Trail stays a trail along Airport Road.
  if (/[a-z]{3}.* trail$/.test(n) && !/(^| )(road|street|avenue|drive|lane|boulevard|highway|parkway) trail$/.test(n)) n = n.slice(0, -6);
  return '= ' + n;
}

// A route number's key, else the name's. A section named after a trail is the trail: Tahoe Rim Trail (Marlette Peak).
export function anyKey(text, trail = false) {
  const t = trail ? String(text).replace(/\([^)]*\)\s*$/, '') : text;
  return refKey(t) || nameKey(t, trail);
}
// The key an index row stands for, from the name it shows.
export const rowKey = (name, kindId) => anyKey(name, kindId === 'trail');

// Every key a piece carries (linenames.line_keys): p has class, subclass, name, ref.
export function lineKeys(layer, p) {
  if (p.class === 'rail' || String(p.subclass || '').endsWith('_link')) return [];
  const trail = layer === 'trails', out = [];
  const put = (k) => { if (k && !out.includes(k)) out.push(k); };
  for (const r of String(p.ref || '').split(';')) {
    const n = normalize(r);
    if (!n) continue;
    let k = refKey(r);
    if (/^\d+( \d+)?[a-z]?$/.test(n)) {
      k = trail ? 'tr ' + number(n) : p.class === 'track' || p.subclass === 'nfs_road' ? 'fs ' + number(n) : null;
    } else if (trail && own(TRAIL_ALIAS, n)) k = nameKey(r, true);
    else if (!k && n.length <= 12 && /\d/.test(n)) k = nameKey(r);
    put(k);
  }
  for (const part of String(p.name || '').split(trail ? /[;/]/ : ';')) {
    const n = normalize(part);
    if (NO_NAME.has(n)) continue;
    const g = GENERIC.exec(n);
    if (g && out.some((k) => k[0] !== '=' && k.split(' ')[1] === number(g[1]))) continue;
    if (out.length && /^\d+[a-z]?$/.test(n)) continue;
    put(anyKey(part, trail));
  }
  return out;
}

export function gapM(key, trailA, trailB) {
  const fam = key.split(' ')[0];
  if (fam === '=') return trailA && trailB ? (ROUTE.test(key) ? GAP_ROUTE_M : GAP_TRAIL_M) : GAP_NAME_M;
  return GAP_M[fam] || GAP_NUMBER_M;
}
