// Water routing with a minimum charted depth (decision 0027; owner item O7). Pure functions over the pack's
// routing/depth.pmtiles (gisnav.waterroute): z14 fine cells (8.7 m at lat 25) and z11 coarse cells (deepest of 8 x 8).
// Tile = two 256 x 256 uint8 planes (depth, catzoc). Depth 0 blocked, 1-250 = ceil(charted ft x 3.048) dm,
// 251 deeper than 25 m, 255 no coverage. Open at slider d ft: v >= need(d) and v != 255.
// Search per leg: A* on the coarse level (optimistic corridor), then A* on the fine level inside the coarse path
// widened by WIDEN coarse cells (once more if that fails), then greedy string-pulling with a supercover line test.
// No route at d (0027 amendment 1, owner 2026-12-01): the least-shallow route through any charted water (cells
// 1..need-1 cost K = 20 x their length on both levels), returned as pieces; pieces below d are shallow (drawn red).
// The UI (step 6) is not wired yet.

export const ZF = 14, ZC = 11, T = 256, NODATA = 255, F = 1 << (ZF - ZC);
export const need = (dft) => Math.ceil(Math.round(dft * 3.048 * 1e6) / 1e6);
const SQ2 = Math.SQRT2;

export function globalCell(lon, lat, z) {
  const n = T * 2 ** z;
  const s = Math.sin(lat * Math.PI / 180);
  return [Math.floor((lon + 180) / 360 * n), Math.floor((0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n)];
}

export function cellLonLat(gx, gy, z) {
  const n = T * 2 ** z;
  return [gx / n * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - 2 * gy / n))) * 180 / Math.PI];
}

// Tile cache over an async getter: getTile(z, x, y) -> Uint8Array(2 x 65536) decompressed, or null.
export class Depth {
  constructor(getTile) { this.get = getTile; this.c = new Map(); }
  key(z, x, y) { return `${z}/${x}/${y}`; }
  async load(z, tiles) {
    await Promise.all(tiles.map(async ([x, y]) => {
      const k = this.key(z, x, y);
      if (!this.c.has(k)) this.c.set(k, await this.get(z, x, y));
    }));
  }
  // value at global cell (gx, gy) of zoom z; NODATA when the tile is absent or not loaded
  v(z, gx, gy) {
    const t = this.c.get(this.key(z, gx >> 8, gy >> 8));
    return t ? t[(gy & 255) * T + (gx & 255)] : NODATA;
  }
  // CATZOC code of a loaded fine cell (plane 1: 1-6 = A1, A2, B, C, D, U; 0 none or not loaded)
  zoc(gx, gy) {
    const t = this.c.get(this.key(ZF, gx >> 8, gy >> 8));
    return t && t.length > T * T ? t[T * T + (gy & 255) * T + (gx & 255)] : 0;
  }
}

class Heap {   // binary min-heap of (key, id)
  constructor() { this.k = []; this.i = []; }
  get size() { return this.k.length; }
  push(key, id) {
    const k = this.k, ii = this.i; let n = k.length; k.push(key); ii.push(id);
    while (n > 0) { const p = (n - 1) >> 1; if (k[p] <= key) break; k[n] = k[p]; ii[n] = ii[p]; n = p; }
    k[n] = key; ii[n] = id;
  }
  pop() {
    const k = this.k, ii = this.i, top = ii[0], lk = k.pop(), li = ii.pop(), m = k.length;
    if (m) {
      let n = 0;
      for (;;) {
        let c = 2 * n + 1; if (c >= m) break;
        if (c + 1 < m && k[c + 1] < k[c]) c++;
        if (k[c] >= lk) break;
        k[n] = k[c]; ii[n] = ii[c]; n = c;
      }
      k[n] = lk; ii[n] = li;
    }
    return top;
  }
}

// Cell spaces for A*: idx(x, y) -> 0..N-1 or -1 (outside), xy(i) -> [x, y].
export function windowSpace(x0, y0, w, h) {
  return { N: w * h, idx: (x, y) => (x < x0 || y < y0 || x >= x0 + w || y >= y0 + h) ? -1 : (y - y0) * w + (x - x0),
           xy: (i) => [x0 + i % w, y0 + ((i / w) | 0)] };
}

// Fine cells of a set of coarse cells only (memory ~ corridor size, not its bounding box).
export function corridorSpace(coarse) {
  let mx = Infinity, my = Infinity, Mx = -Infinity, My = -Infinity;
  for (const [x, y] of coarse) { mx = Math.min(mx, x); my = Math.min(my, y); Mx = Math.max(Mx, x); My = Math.max(My, y); }
  const cw = Mx - mx + 1, ch = My - my + 1, cid = new Int32Array(cw * ch).fill(-1), cx = [], cy = [];
  for (const [x, y] of coarse) { const k = (y - my) * cw + (x - mx); if (cid[k] < 0) { cid[k] = cx.length; cx.push(x); cy.push(y); } }
  return { N: cx.length * F * F,
    idx: (x, y) => { const X = x >> 3, Y = y >> 3; if (X < mx || Y < my || X > Mx || Y > My) return -1;
                     const c = cid[(Y - my) * cw + (X - mx)]; return c < 0 ? -1 : c * 64 + (y & 7) * 8 + (x & 7); },
    xy: (i) => { const c = i >> 6, r = i & 63; return [cx[c] * F + (r & 7), cy[c] * F + (r >> 3)]; } };
}

// 8-connected A*, no corner cutting, octile heuristic, over a cell space. cost(x, y) >= 1 multiplies the step
// length into a cell (default 1). Returns {path: [[gx, gy]...] | null, exp}.
export function astar(open, sp, s, t, maxExp = 2e6, cost = null) {
  const N = sp.N, g = new Float32Array(N).fill(Infinity), came = new Int32Array(N).fill(-1);
  const closed = new Uint8Array(N), op = new Uint8Array(N);       // 0 unknown, 1 open, 2 blocked
  const ok = (x, y) => {
    const i = sp.idx(x, y); if (i < 0) return false;
    if (!op[i]) op[i] = open(x, y) ? 1 : 2; return op[i] === 1;
  };
  if (!ok(s[0], s[1]) || !ok(t[0], t[1])) return { path: null, exp: 0 };
  const hf = (x, y) => { const dx = Math.abs(x - t[0]), dy = Math.abs(y - t[1]); return Math.max(dx, dy) + (SQ2 - 1) * Math.min(dx, dy); };
  const si = sp.idx(s[0], s[1]), ti = sp.idx(t[0], t[1]);
  const heap = new Heap(); g[si] = 0; heap.push(hf(s[0], s[1]), si);
  let exp = 0;
  while (heap.size) {
    const i = heap.pop();
    if (closed[i]) continue;
    if (i === ti) break;
    closed[i] = 1;
    if (++exp > maxExp) return { path: null, exp };
    const [x, y] = sp.xy(i), gi = g[i];
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      if (!dx && !dy) continue;
      const nx = x + dx, ny = y + dy;
      if (!ok(nx, ny)) continue;
      if (dx && dy && !(ok(x + dx, y) && ok(x, y + dy))) continue;
      const j = sp.idx(nx, ny); if (closed[j]) continue;
      const ng = gi + (dx && dy ? SQ2 : 1) * (cost ? cost(nx, ny) : 1);
      if (ng < g[j]) { g[j] = ng; came[j] = i; heap.push(ng + hf(nx, ny), j); }
    }
  }
  if (came[ti] < 0 && si !== ti) return { path: null, exp };
  const path = []; for (let i = ti; ; i = came[i]) { path.push(sp.xy(i)); if (i === si) break; }
  return { path: path.reverse(), exp };
}

// Every cell a segment between cell centres touches (supercover), all open -> true.
export function clear(open, a, b) {
  let x = a[0], y = a[1];
  const dx = Math.abs(b[0] - x), dy = Math.abs(b[1] - y), sx = Math.sign(b[0] - x), sy = Math.sign(b[1] - y);
  let ix = 0, iy = 0;
  if (!open(x, y)) return false;
  while (ix < dx || iy < dy) {
    const d = (0.5 + ix) / dx - (0.5 + iy) / dy;   // which border the line crosses first
    if (dx && (dy === 0 || d < -1e-12)) { x += sx; ix++; }
    else if (dy && (dx === 0 || d > 1e-12)) { y += sy; iy++; }
    else {                                           // through a corner: both side cells must be open
      if (!open(x + sx, y) || !open(x, y + sy)) return false;
      x += sx; y += sy; ix++; iy++;
    }
    if (!open(x, y)) return false;
  }
  return true;
}

// Greedy string-pulling: from each kept vertex, extend to the farthest later path cell still in clear view. Exponential
// then binary search on the path index (clear() is not monotone along the path, so the result is a good vertex, not
// always the farthest; every kept segment is tested with clear(), so it never crosses a closed cell).
export function stringPull(open, path) {
  if (path.length < 3) return path.slice();
  const out = [path[0]], n = path.length; let i = 0;
  while (i < n - 1) {
    let lo = i + 1, step = 1;
    while (lo + step < n && clear(open, path[i], path[lo + step])) { lo += step; step *= 2; }
    let hi = Math.min(lo + step, n - 1);
    while (hi > lo + 1) { const m = (lo + hi) >> 1; if (clear(open, path[i], path[m])) lo = m; else hi = m; }
    if (hi !== lo && clear(open, path[i], path[hi])) lo = hi;
    out.push(path[lo]); i = lo;
  }
  return out;
}

function snap(open, c, maxCells = 60) {
  for (let r = 0; r <= maxCells; r++) {
    let best = null, bd = Infinity;
    for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) {
      if (Math.max(Math.abs(dx), Math.abs(dy)) !== r) continue;
      if (open(c[0] + dx, c[1] + dy)) { const d = dx * dx + dy * dy; if (d < bd) { bd = d; best = [c[0] + dx, c[1] + dy]; } }
    }
    if (best) return best;
  }
  return null;
}

const tilesOf = (cells) => { const s = new Map(); for (const [x, y] of cells) s.set(`${x >> 8},${y >> 8}`, [x >> 8, y >> 8]); return [...s.values()]; };
export const K_SHALLOW = 20;
const SN = 60;                                     // endpoint snap radius in fine cells (about 500 m)

// Coarse window: bbox of the endpoints + pad coarse cells (48 = about 3.3 km).
function coarseWindow(fa, fb, pad) {
  const a = [fa[0] >> 3, fa[1] >> 3], b = [fb[0] >> 3, fb[1] >> 3];
  return { cx0: Math.min(a[0], b[0]) - pad, cy0: Math.min(a[1], b[1]) - pad,
           cw: Math.abs(a[0] - b[0]) + 2 * pad + 1, ch: Math.abs(a[1] - b[1]) + 2 * pad + 1 };
}

// Coarse corridor (in the endpoints' window, then once in a window 4 x wider: a passage can leave the first), then
// fine A* inside the corridor widened by 3, 9 and 27 coarse cells, then a capped fine search over the first window.
// m = {openC, openF, costC, costF} (cost null = length only). Returns the cell path or null.
async function findPath(depth, fa, fb, m, opt, st) {
  const PAD = opt.pad ?? 48, WIDEN = opt.widen ?? 3, win = coarseWindow(fa, fb, PAD);
  let c = { path: null };
  for (const w of [win, coarseWindow(fa, fb, 4 * PAD)]) {
    const t1 = performance.now();
    const ct = []; for (let tx = w.cx0 >> 8; tx <= (w.cx0 + w.cw - 1) >> 8; tx++) for (let ty = w.cy0 >> 8; ty <= (w.cy0 + w.ch - 1) >> 8; ty++) ct.push([tx, ty]);
    await depth.load(ZC, ct);
    c = astar(m.openC, windowSpace(w.cx0, w.cy0, w.cw, w.ch), [fa[0] >> 3, fa[1] >> 3], [fb[0] >> 3, fb[1] >> 3], 5e5, m.costC);
    st.coarse_ms = (st.coarse_ms ?? 0) + performance.now() - t1; st.coarse_exp = (st.coarse_exp ?? 0) + c.exp;
    if (c.path) break;
  }
  if (!c.path) return null;
  const { cx0, cy0, cw, ch } = win;
  for (const widen of [WIDEN, WIDEN * 3, WIDEN * 9]) {
    const t2 = performance.now();
    const cor = new Map();
    for (const [x, y] of c.path) for (let dy = -widen; dy <= widen; dy++) for (let dx = -widen; dx <= widen; dx++) cor.set(`${x + dx},${y + dy}`, [x + dx, y + dy]);
    const coarse = [...cor.values()];
    await depth.load(ZF, tilesOf(coarse.map(([x, y]) => [x * F, y * F])));
    st.load2_ms = (st.load2_ms ?? 0) + performance.now() - t2;
    const t3 = performance.now();
    const sp = corridorSpace(coarse);
    const r = astar(m.openF, sp, fa, fb, opt.maxExp ?? 2e6, m.costF);
    st.fine_ms = (st.fine_ms ?? 0) + performance.now() - t3; st.fine_exp = (st.fine_exp ?? 0) + r.exp; st.corridor_cells = sp.N;
    if (r.path) return r.path;
  }
  // last resort (0027): fine search over the endpoints' window (coarse window x 8), capped at 2 M expansions and
  // maxWindow cells (about 10 bytes per cell)
  const fx0 = cx0 * F, fy0 = cy0 * F, fw = cw * F, fh = ch * F;
  if (fw * fh > (opt.maxWindow ?? 16e6)) return null;
  const t5 = performance.now();
  const tl = []; for (let tx = fx0 >> 8; tx <= (fx0 + fw - 1) >> 8; tx++) for (let ty = fy0 >> 8; ty <= (fy0 + fh - 1) >> 8; ty++) tl.push([tx, ty]);
  await depth.load(ZF, tl);
  const r = astar(m.openF, windowSpace(fx0, fy0, fw, fh), fa, fb, 2e6, m.costF);
  st.window_ms = (st.window_ms ?? 0) + performance.now() - t5; st.window_exp = (st.window_exp ?? 0) + r.exp; st.window_cells = fw * fh;
  return r.path;
}

// Split a cell path into pieces by step: a step is deep when its segment crosses only cells >= need (clear(), so a
// diagonal past a shallow corner cell counts as shallow), else shallow. Each run of steps is pulled with its own open
// test (deep, or any charted water), so a deep piece never touches water below need. Pieces share their end cells.
export function pieces(path, deep, water) {
  const out = [], n = path.length;
  if (n < 2) return n ? [{ shallow: !deep(path[0][0], path[0][1]), cells: path.slice() }] : out;
  const sh = []; for (let k = 1; k < n; k++) sh.push(!clear(deep, path[k - 1], path[k]));
  let a = 0;
  while (a < sh.length) {
    let b = a; while (b + 1 < sh.length && sh[b + 1] === sh[a]) b++;
    out.push({ shallow: sh[a], cells: stringPull(sh[a] ? water : deep, path.slice(a, b + 2)) });
    a = b + 1;
  }
  return out;
}

const hav = (a, b) => { const r = Math.PI / 180, s = Math.sin((b[1] - a[1]) * r / 2) ** 2 + Math.cos(a[1] * r) * Math.cos(b[1] * r) * Math.sin((b[0] - a[0]) * r / 2) ** 2; return 2 * 6371008.8 * Math.asin(Math.sqrt(s)); };
export const lineKm = (c) => c.slice(1).reduce((s, p, i) => s + hav(c[i], p), 0) / 1000;

// One leg a -> b ([lon, lat]) at slider dft. Returns {coords | null, pieces: [{shallow, coords}], shallow_km, reason,
// stats}. opt.fallback === false skips the least-shallow route (option A only).
export async function routeLeg(depth, a, b, dft, opt = {}) {
  const nd = need(dft), K = opt.k ?? K_SHALLOW;
  const t0 = performance.now(), st = {};
  const vC = (x, y) => depth.v(ZC, x, y), vF = (x, y) => depth.v(ZF, x, y);
  const deepC = (x, y) => { const v = vC(x, y); return v !== NODATA && v >= nd; };
  const deepF = (x, y) => { const v = vF(x, y); return v !== NODATA && v >= nd; };
  const waterC = (x, y) => { const v = vC(x, y); return v !== NODATA && v >= 1; };
  const waterF = (x, y) => { const v = vF(x, y); return v !== NODATA && v >= 1; };
  const fa0 = globalCell(a[0], a[1], ZF), fb0 = globalCell(b[0], b[1], ZF);
  await depth.load(ZF, tilesOf([fa0, fb0].flatMap(([x, y]) => [[x - SN, y - SN], [x + SN, y - SN], [x - SN, y + SN], [x + SN, y + SN]])));
  st.load1_ms = performance.now() - t0;
  const done = (path, shallowMode) => {
    const t4 = performance.now();
    const ps = shallowMode ? pieces(path, deepF, waterF) : [{ shallow: false, cells: stringPull(deepF, path) }];
    st.pull_ms = performance.now() - t4; st.cells = path.length;
    const toLL = ([x, y]) => cellLonLat(x + 0.5, y + 0.5, ZF);
    const out = ps.map((p) => ({ shallow: p.shallow, coords: p.cells.map(toLL) }));
    const coords = [];
    for (const p of out) for (const c of p.coords) { const l = coords[coords.length - 1]; if (!l || l[0] !== c[0] || l[1] !== c[1]) coords.push(c); }
    st.vertices = coords.length; st.total_ms = performance.now() - t0;
    const shallow_km = out.filter((p) => p.shallow).reduce((s, p) => s + lineKm(p.coords), 0);
    return { coords, pieces: out, shallow_km, raw: path, stats: st };
  };
  // A: water at least d all the way
  const fa = snap(deepF, fa0, SN), fb = snap(deepF, fb0, SN);
  let reason;
  if (fa && fb) {
    const p = await findPath(depth, fa, fb, { openC: deepC, openF: deepF, costC: null, costF: null }, opt, st);
    if (p) return done(p, false);
    reason = `no passage at ${dft} ft`;
  } else reason = `no water at ${dft} ft within 500 m of ${!fa ? 'start' : 'end'}`;
  if (opt.fallback === false) { st.total_ms = performance.now() - t0; return { coords: null, pieces: [], shallow_km: 0, reason, stats: st }; }
  // B (0027 amendment 1): least-shallow route through any charted water
  st.fallback = true;
  const sa = snap(waterF, fa0, SN), sb = snap(waterF, fb0, SN);
  if (sa && sb) {
    const cost = (v) => (v >= nd ? 1 : K);
    const p = await findPath(depth, sa, sb, { openC: waterC, openF: waterF, costC: (x, y) => cost(vC(x, y)),
                                                   costF: (x, y) => cost(vF(x, y)) }, opt, st);
    if (p) return done(p, true);
    reason = 'no passage through charted water';
  } else reason = `no charted water within 500 m of ${!sa ? 'start' : 'end'}`;
  st.total_ms = performance.now() - t0;
  return { coords: null, pieces: [], shallow_km: 0, reason, stats: st };
}
