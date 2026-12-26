// The whole of a trail, road or forest track, drawn over the map (owner, 2026-12-25; decision 0062).
//
// The search index says which z13 tiles a line runs through (lineindex.py). This module reads those tiles from the
// pack's own land.pmtiles, keeps the pieces that carry the line's key (linenames.js), cuts off the tile buffer, joins
// them and draws one line. Not queryRenderedFeatures: that sees only the screen. Pieces without the name or number are
// not guessed: they stay a gap.
//
// Limits (iPhone): tiles are read TILES_AT_ONCE at a time and dropped after their pieces are taken; a line stops at
// MAX_POINTS points (16 bytes each, under 5 MB), a row without a tile list at MAX_TILES tiles.
import { lineKeys, gapM } from './linenames.js';

export const ZOOM = 13;
const EXTENT = 4096, WORLD = 2 ** ZOOM * EXTENT;
export const LIMITS = { TILES_AT_ONCE: 4, MAX_POINTS: 300000, MAX_TILES: 1600 };
const M_PER_MI = 1609.344;

// ------------------------------------------------------------------------------------------------ vector tiles

// The lines of the layers `transportation` and `trails` of one vector tile (MVT 2.1 protobuf) that want(layer, props)
// accepts: [{layer, props, lines: [[x, y, x, y, ...], ...]}] in tile units. Only the four attributes a key needs are
// read; everything else in the tile (land cover, points) is skipped unread.
const ATTRS = new Set(['class', 'subclass', 'name', 'ref']);
const utf8 = new TextDecoder();
export function tileLines(buf, want) {
  const b = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  let i = 0;
  const varint = () => {
    let x = 0, m = 1, c;
    do { c = b[i++]; x += (c & 0x7f) * m; m *= 128; } while (c >= 128);
    return x;
  };
  const skip = (wt) => { if (wt === 0) varint(); else if (wt === 2) { const n = varint(); i += n; } else i += wt === 5 ? 4 : 8; };
  const out = [];
  while (i < b.length) {
    const tag = varint();
    if (tag !== 26) { skip(tag & 7); continue; }             // Tile.layers = 3
    const end = varint() + i, feats = [], keys = [], values = [];
    let name = '';
    while (i < end) {
      const t = varint(), f = t >> 3;
      if ((t & 7) !== 2) { skip(t & 7); continue; }
      const n = varint(), at = i;
      if (f === 1) name = utf8.decode(b.subarray(at, at + n));
      else if (f === 2) feats.push(at, at + n);
      else if (f === 3) keys.push(utf8.decode(b.subarray(at, at + n)));
      else if (f === 4) values.push(at, at + n);
      i = at + n;
    }
    if (name === 'transportation' || name === 'trails') {
      const text = new Map();
      const value = (k) => {                                  // string values only; the four attributes are strings
        if (!text.has(k)) {
          const keep = i;
          i = values[2 * k];
          text.set(k, varint() === 10 ? utf8.decode(b.subarray(i + 1 + (b[i] > 127), values[2 * k + 1])) : '');
          i = keep;
        }
        return text.get(k);
      };
      for (let k = 0; k < feats.length; k += 2) {
        i = feats[k];
        const stop = feats[k + 1], props = {};
        let type = 0, geom = -1, geomEnd = 0;
        while (i < stop) {
          const t = varint();
          if (t === 24) type = varint();
          else if (t === 18) { const e = varint() + i; while (i < e) { const a = keys[varint()], v = varint(); if (ATTRS.has(a)) props[a] = value(v); } }
          else if (t === 34) { geomEnd = varint() + i; geom = i; i = geomEnd; }
          else skip(t & 7);
        }
        if (type !== 2 || geom < 0 || !want(name, props)) continue;
        const lines = [];
        let x = 0, y = 0, line = null;
        i = geom;
        while (i < geomEnd) {
          const c = varint(), op = c & 7;
          for (let n = c >> 3; n > 0 && op !== 7; n--) {
            const dx = varint(), dy = varint();
            x += dx % 2 ? -(dx + 1) / 2 : dx / 2;
            y += dy % 2 ? -(dy + 1) / 2 : dy / 2;
            if (op === 1) lines.push(line = [x, y]); else line.push(x, y);
          }
        }
        out.push({ layer: name, props, lines });
      }
    }
    i = end;
  }
  return out;
}

// A line cut to the tile's own square [0, EXTENT]: the parts in the buffer are in the neighbour tile too.
export function clipLine(l, size = EXTENT) {
  const out = [];
  let cur = null;
  for (let i = 0; i + 3 < l.length; i += 2) {
    const x0 = l[i], y0 = l[i + 1], dx = l[i + 2] - x0, dy = l[i + 3] - y0;
    let a = 0, b = 1;
    for (const [p, q] of [[-dx, x0], [dx, size - x0], [-dy, y0], [dy, size - y0]]) {
      if (p === 0) { if (q < 0) b = -1; } else if (p < 0) a = Math.max(a, q / p); else b = Math.min(b, q / p);
    }
    if (a > b || (a === b && (dx || dy))) { cur = null; continue; }
    if (!cur || a > 0) out.push(cur = [x0 + a * dx, y0 + a * dy]);
    cur.push(x0 + b * dx, y0 + b * dy);
    if (b < 1) cur = null;
  }
  return out;
}

// ------------------------------------------------------------------------------------------------ geometry

const lonOf = (x) => x / WORLD * 360 - 180;
const latOf = (y) => Math.atan(Math.sinh(Math.PI * (1 - 2 * y / WORLD))) * 180 / Math.PI;
const xOf = (lon) => (lon + 180) / 360 * WORLD;
const yOf = (lat) => (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * WORLD;
const metresPerUnit = (y) => 40075016.686 * Math.cos(latOf(y) * Math.PI / 180) / WORLD;

// Pieces joined end to end where exactly two ends meet (within `near` units: the two tiles of a crossing round it apart).
// Where three or more meet (a fork, two carriageways parting) the lines stay separate.
export function joinLines(lines, near = 3) {
  const ends = [];                                            // 2k = start of line k, 2k + 1 = its end
  for (const l of lines) ends.push([l[0], l[1]], [l[l.length - 2], l[l.length - 1]]);
  const cell = new Map(), id = (x, y) => `${x},${y}`;
  ends.forEach(([x, y], e) => {
    const c = id(Math.floor(x / near), Math.floor(y / near));
    if (cell.has(c)) cell.get(c).push(e); else cell.set(c, [e]);
  });
  const mate = ends.map(([x, y], e) => {
    const cx = Math.floor(x / near), cy = Math.floor(y / near), hits = [];
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
      for (const o of cell.get(id(cx + i, cy + j)) || []) {
        if (o !== e && Math.hypot(ends[o][0] - x, ends[o][1] - y) <= near) hits.push(o);
      }
    }
    return hits.length === 1 ? hits[0] : -1;
  });
  mate.forEach((m, e) => { if (m >= 0 && (mate[m] !== e || m === (e ^ 1))) mate[e] = -1; });
  const used = new Uint8Array(lines.length), out = [];
  const walk = (e) => {                                       // start at end e of its line and follow the mates
    const pts = [];
    while (e >= 0 && !used[e >> 1]) {
      const l = lines[e >> 1];
      used[e >> 1] = 1;
      if (e & 1) for (let i = l.length - 2; i >= 0; i -= 2) pts.push(l[i], l[i + 1]);
      else for (let i = 0; i < l.length; i++) pts.push(l[i]);
      e = mate[e ^ 1];
    }
    out.push(pts);
  };
  for (let e = 0; e < ends.length; e++) if (!used[e >> 1] && mate[e] < 0) walk(e);
  for (let k = 0; k < lines.length; k++) if (!used[k]) walk(2 * k);        // closed loops
  return out;
}

// Length along the road in metres. A divided road is drawn as two lines and a one-way pair runs on two streets: where
// n lines of a road run side by side within SIDE_M, each counts 1/n. Trails, tracks and small roads have switchbacks that
// run side by side too: there only another line within TWICE_M counts, the same trail as a second agency surveyed it.
const TWICE_M = 100, SIDE_M = { motorway: 150, trunk: 150, primary: 150, secondary: 100, tertiary: 60 };
export function lengthM(pieces) {
  const STEP = 25, S = [];                                    // metres; positions stay in tile units (u)
  let sum = 0, kMin = Infinity;
  const wide = (p) => (p.layer === 'trails' ? 0 : SIDE_M[p.cls] || 0), small = pieces.filter((p) => !wide(p));
  let chain = 0;
  for (const p of [...pieces.filter(wide), { lines: joinLines(small.flatMap((q) => q.lines)) }]) {
    const own = wide(p), side = own || TWICE_M;
    for (const l of p.lines) {
      chain++;
      const k = metresPerUnit(l[1]), step = STEP / k;
      let left = step / 2;                                    // to the next sample
      if (k < kMin) kMin = k;
      for (let i = 0; i + 3 < l.length; i += 2) {
        const dx = l[i + 2] - l[i], dy = l[i + 3] - l[i + 1], d = Math.hypot(dx, dy);
        if (!d) continue;
        for (; left <= d; left += step) {
          S.push({ x: l[i] + dx * left / d, y: l[i + 1] + dy * left / d, ux: dx / d, uy: dy / d, side, k, chain: own ? 0 : chain });
        }
        left -= d;
      }
      sum += (step / 2 - left) * k;                 // samples stand for STEP each: what the line's end adds
    }
  }
  const C = 150 / kMin, grid = new Map(), id = (a, b) => a * 1e7 + b;
  for (const s of S) {
    const c = id(Math.floor(s.x / C), Math.floor(s.y / C));
    if (grid.has(c)) grid.get(c).push(s); else grid.set(c, [s]);
  }
  for (const s of S) {
    let n = 1;
    const a = Math.floor(s.x / C), b = Math.floor(s.y / C), half = STEP / 2 / s.k;
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
      for (const o of grid.get(id(a + i, b + j)) || []) {
        const dx = o.x - s.x, dy = o.y - s.y, along = dx * s.ux + dy * s.uy, off = Math.abs(dy * s.ux - dx * s.uy) * s.k;
        if ((s.chain ? s.chain !== o.chain : off > 3) && off <= Math.min(s.side, o.side) && along >= -half && along < half &&
            Math.abs(s.ux * o.ux + s.uy * o.uy) > 0.9) n++;
      }
    }
    sum += STEP / n;
  }
  return sum;
}

// Points of a piece at most `step` units apart, for distances between pieces.
function samples(p, step) {
  const s = [];
  for (const l of p.lines) {
    s.push(l[0], l[1]);
    for (let i = 0; i + 3 < l.length; i += 2) {
      const dx = l[i + 2] - l[i], dy = l[i + 3] - l[i + 1], n = Math.max(1, Math.ceil(Math.hypot(dx, dy) / step));
      for (let k = 1; k <= n; k++) s.push(l[i] + dx * k / n, l[i + 1] + dy * k / n);
    }
  }
  return s;
}

// The pieces of one line among pieces of the same key: groups whose gaps stay within the key's limit (linenames gapM);
// kept: the group nearest to the seed, and every group reaching a tile only this line's row lists (ownTiles).
export function sameLine(pieces, key, seed, ownTiles) {
  if (pieces.length < 2) return pieces;
  const k = metresPerUnit(seed.y), gap = gapM(key, true, true) / k;
  if (gap === Infinity) return pieces;
  const step = 100 / k, pts = pieces.map((p) => samples(p, step));
  const up = pieces.map((_, i) => i), root = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; };
  const cell = new Map(), size = gap;
  pts.forEach((s, n) => {
    for (let i = 0; i < s.length; i += 2) {
      const cx = Math.floor(s[i] / size), cy = Math.floor(s[i + 1] / size);
      for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) {
        for (const [x, y, o] of cell.get(`${cx + a},${cy + b}`) || []) {
          if (root(o) !== root(n) && Math.hypot(x - s[i], y - s[i + 1]) <=
              gapM(key, pieces[o].layer === 'trails', pieces[n].layer === 'trails') / k) up[root(n)] = root(o);
        }
      }
      const c = `${cx},${cy}`, e = [s[i], s[i + 1], n];
      if (cell.has(c)) cell.get(c).push(e); else cell.set(c, [e]);
    }
  });
  const keep = new Set();
  let best = Infinity, near = 0;
  pts.forEach((s, n) => {
    for (let i = 0; i < s.length; i += 2) {
      const d = Math.hypot(s[i] - seed.x, s[i + 1] - seed.y);
      if (d < best) { best = d; near = n; }
    }
    if (ownTiles && ownTiles.has(pieces[n].tile)) keep.add(root(n));
  });
  keep.add(root(near));
  return pieces.filter((_, n) => keep.has(root(n)));
}

// ------------------------------------------------------------------------------------------------ reading a line

export const tileId = (x, y) => x * 2 ** ZOOM + y;
export function tilesIn([w, s, e, n]) {
  const at = (v) => Math.floor(v / EXTENT), out = [];
  for (let x = at(xOf(w)); x <= at(xOf(e)); x++) for (let y = at(yOf(n)); y <= at(yOf(s)); y++) out.push([x, y]);
  return out;
}

// line: {key, lon, lat, tiles: [[x, y], ...], shared: Set of tileId another line of the same key also lists, whole:
// the tile list is the index's (false: guessed from a bbox)}. Returns {lines (lon/lat), bounds, length_m, points, tiles}
// or null when no piece was found. signal aborts between tiles; onProgress(done, total).
export async function readLine(archive, line, { signal, onProgress = () => {} } = {}) {
  const seen = new Map(), pieces = [];
  const want = (layer, p) => {
    const id = `${layer}|${p.class}|${p.subclass}|${p.name}|${p.ref}`;
    let v = seen.get(id);
    if (v === undefined) seen.set(id, v = lineKeys(layer, p).includes(line.key));
    return v;
  };
  const stop = () => { if (signal && signal.aborted) throw Object.assign(new Error('cancelled'), { name: 'AbortError' }); };
  if (line.tiles.length > LIMITS.MAX_TILES && !line.whole) throw new Error('too large an area to read');
  let points = 0, done = 0, next = 0;
  const reader = async () => {
    while (next < line.tiles.length) {
      stop();
      const [x, y] = line.tiles[next++];
      const t = await archive.getZxy(ZOOM, x, y, signal);
      stop();
      if (t && t.data) {
        for (const f of tileLines(t.data, want)) {
          const lines = f.lines.flatMap((l) => clipLine(l));
          for (const l of lines) {
            for (let i = 0; i < l.length; i += 2) { l[i] += x * EXTENT; l[i + 1] += y * EXTENT; }
            points += l.length / 2;
          }
          if (points > LIMITS.MAX_POINTS) throw new Error('the line is too long to draw');
          if (lines.length) pieces.push({ layer: f.layer, cls: f.props.class, tile: tileId(x, y), lines });
        }
      }
      onProgress(++done, line.tiles.length);
    }
  };
  await Promise.all(Array.from({ length: LIMITS.TILES_AT_ONCE }, reader));
  stop();
  let mine = pieces;
  if (!line.whole || line.shared.size) {
    const own = line.whole ? new Set(line.tiles.map(([x, y]) => tileId(x, y)).filter((t) => !line.shared.has(t))) : null;
    mine = sameLine(pieces, line.key, { x: xOf(line.lon), y: yOf(line.lat) }, own);
  }
  if (!mine.length) return null;
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity;
  const length_m = lengthM(mine);
  const lines = joinLines(mine.flatMap((p) => p.lines)).map((l) => {
    const c = [];
    for (let i = 0; i < l.length; i += 2) {
      const lon = lonOf(l[i]), lat = latOf(l[i + 1]);
      if (lon < w) w = lon;
      if (lon > e) e = lon;
      if (lat < s) s = lat;
      if (lat > n) n = lat;
      c.push([lon, lat]);
    }
    return c;
  });
  return { lines, bounds: [w, s, e, n], length_m, points, tiles: done };
}

// ------------------------------------------------------------------------------------------------ on the map

const SRC = 'gisnav-highlight', LAYERS = ['gisnav-highlight-halo', 'gisnav-highlight-line'];
// Zoomed out, wreck and hazard symbols can bury a road (US 1 in the Keys): a thin line over them, under the place names.
const OVER = 'gisnav-highlight-over', OVER_MAXZOOM = 11;
const EMPTY = { type: 'FeatureCollection', features: [] };
let ctx = null;                       // {map, status, archive(), labelBand(map)}
let cur = null;                       // {name, kind, ctl, result?, moved}

export const active = () => !!cur;
export const current = () => cur;

export function miles(m) {
  const mi = m / M_PER_MI;
  return `${mi < 10 ? mi.toFixed(1) : Math.round(mi).toLocaleString('en-US')} mi`;
}

export function init(c) {
  ctx = c;
  const el = document.createElement('div');
  el.id = 'highlight';
  el.hidden = true;
  el.setAttribute('role', 'status');
  el.innerHTML = '<div><b></b><span class="small"></span></div>' +
    '<button type="button" aria-label="Clear the highlighted line">&times;</button>';
  el.querySelector('button').addEventListener('click', clear);
  document.body.appendChild(el);
  ctx.el = el;
  ctx.map.on('style.load', ensure);
  for (const ev of ['dragstart', 'zoomstart']) ctx.map.on(ev, (e) => { if (cur && e.originalEvent) cur.moved = true; });
}

function say(name, text, busy) {
  const el = ctx.el;
  el.hidden = false;
  el.classList.toggle('busy', !!busy);
  el.querySelector('b').textContent = name;
  el.querySelector('span').textContent = text;
}

const data = () => (cur && cur.result ? { type: 'FeatureCollection', features: [{ type: 'Feature', properties: {},
  geometry: { type: 'MultiLineString', coordinates: cur.result.lines } }] } : EMPTY);

// Above the pack's lines, below its symbols and labels, and below the owner's tracks and route (raise() of those runs
// after this one).
function before() {
  const map = ctx.map, t = map.getLayer('gisnav-track-casing') ? 'gisnav-track-casing' : null, b = ctx.labelBand(map);
  return t || (b ? b.id : undefined);
}
const places = () => (ctx.map.getLayer('land-place') ? 'land-place' : undefined);
export function raise() {
  if (!ctx || !ctx.map.getLayer(LAYERS[0])) return;
  const b = before();
  for (const id of LAYERS) ctx.map.moveLayer(id, b);
  if (ctx.map.getLayer(OVER)) ctx.map.moveLayer(OVER, places());
}
function ensure() {
  const map = ctx.map;
  if (!cur || !cur.result) return;
  if (!map.getSource(SRC)) map.addSource(SRC, { type: 'geojson', data: data(), tolerance: 0.5 });
  const add = (id, color, width, opacity, below = before(), more = {}) => {
    if (map.getLayer(id)) return;
    map.addLayer({ id, type: 'line', source: SRC, ...more, metadata: { 'gisnav:group': 'highlight' },
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-color': color, 'line-opacity': opacity,
               'line-width': ['interpolate', ['linear'], ['zoom'], ...width] } }, below);
  };
  add(LAYERS[0], '#ffffff', [7, 6, 12, 9, 16, 15], 0.9);
  add(LAYERS[1], '#e6007e', [7, 3, 12, 5, 16, 9], 1);
  add(OVER, '#e6007e', [7, 2, 11, 2.5], ['interpolate', ['linear'], ['zoom'], 10, 0.9, OVER_MAXZOOM, 0], places(),
    { maxzoom: OVER_MAXZOOM });
}
function draw() {
  const s = ctx.map.getSource(SRC);
  if (s) s.setData(data());
  else try { ensure(); } catch (e) { /* the style is still loading; style.load calls again */ }
}

export function clear() {
  if (cur) cur.ctl.abort();
  cur = null;
  if (!ctx) return;
  ctx.el.hidden = true;
  for (const id of [...LAYERS, OVER]) if (ctx.map.getLayer(id)) ctx.map.removeLayer(id);
  if (ctx.map.getSource(SRC)) ctx.map.removeSource(SRC);
}

function fit([w, s, e, n]) {
  const narrow = window.innerWidth <= 600;
  const box = ctx.map.getContainer().getBoundingClientRect();
  const pad = narrow ? { top: Math.min(150, box.height / 4), bottom: Math.min(90, box.height / 6), left: 40, right: 40 }
    : { top: 90, bottom: 70, left: Math.min(330, box.width / 3), right: 90 };
  ctx.map.fitBounds([[w, s], [e, n]], { padding: pad, maxZoom: 15, animate: false });
}

// Draw a line of the pack: name and kind as shown, line as for readLine, box to show while a long one loads.
export async function show(name, kind, line, box) {
  clear();
  const me = cur = { name, kind, ctl: new AbortController(), result: null, moved: false };
  say(name, `${kind} · loading ...`, true);
  const slow = setTimeout(() => { if (cur === me) fit(box); }, 250);      // a long line: show where it is meanwhile
  try {
    const archive = ctx.archive();
    if (!archive) throw new Error('this pack has no roads or trails');
    const r = await readLine(archive, line, { signal: me.ctl.signal, onProgress: (d, t) => {
      if (cur === me && t > 12) say(name, `${kind} · loading ${Math.round(100 * d / t)} %`, true);
    } });
    if (cur !== me) return null;
    if (!r) throw new Error('its line was not found in this pack');
    me.result = r;
    draw();
    say(name, `${kind} · ${miles(r.length_m)}`);
    if (!me.moved) fit(r.bounds);
    return r;
  } catch (e) {
    if (cur !== me) return null;                                            // cancelled, or a newer line
    clear();
    if (e.name !== 'AbortError') ctx.status(`${name}: ${e.message}.`, 6000);
    return null;
  } finally {
    clearTimeout(slow);
  }
}
