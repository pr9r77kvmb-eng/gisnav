// Water routing with a minimum charted depth (decision 0027; owner item O7). Pure functions over the pack's
// routing/depth.pmtiles (gisnav.waterroute): z14 fine cells (8.7 m at lat 25) and z11 coarse cells (deepest of 8 x 8).
// Tile = two 256 x 256 uint8 planes (depth, catzoc). Depth 0 blocked, 1-250 = ceil(charted ft x 3.048) dm,
// 251 deeper than 25 m, 255 no coverage. Open at slider d ft: v >= need(d) and v != 255.
// Search per leg: A* on the coarse level (optimistic corridor), then A* on the fine level inside the coarse path
// widened by 3 coarse cells; a corridor the fine level cannot cross is repaired (the coarse cells it proved
// unreachable are closed and the coarse search runs again), then widened in steps (9, 27); no full-window search.
// Distances (end point snap, clearance, channel band) are ground distances at the leg's latitude (latCells).
// Where the coarse level misleads (a wall or shoal thinner than a block, a flat of scattered deep cells), a capped
// flood fill on the fine level proves there is no route or finds that one exists (findPath, router review 2026-12-05).
// Cost (decision 0039): each cell costs its step length x (1 + depth term + clearance term): water within BAND dm of
// the slider minimum costs up to 1 + A, a cell next to a closed cell up to 1 + B (fading over R cells), so routes keep
// to channels, troughs and the middle of a passage. Smoothing keeps a shortcut only if it is clear of closed cells
// and costs no more than the path it replaces, so it never pulls the route back onto the shoal edge.
// No route at d (0027 amendment 1, owner 2026-12-01): the least-shallow route through any charted water (cells
// 1..need-1 cost K = 20 x their length on both levels, plus the 0039 clearance term), returned as pieces; pieces
// below d are shallow (drawn red).
// opt.legacy = true gives the 0027 search (length only, plain string-pulling, full-window fallback) for benches.
// Hard bottom (decision 0044; tiles of packs built with it carry a third plane, gisnav.bottom): a cell in Allen Coral
// Atlas Coral/Algae or Rock costs H more, its margin up to M cells fades from H, Rubble costs HR more; the term counts
// in full where the water is charted at most FULL dm deeper than the slider minimum and fades out at FADE dm deeper, so
// a deep cut over rock is not avoided. The coarse level uses the Coral/Algae-or-Rock and Rubble shares of its 8 x 8
// cells. A pack without the plane routes exactly as before. What may be routed (the slider) does not change.
// Known channels (decision 0047; plane 4 of tiles near a channel, gisnav.channels): an open cell within CR fine cells
// of a channel cell but not in one costs (1 + C) x its 0039 / 0044 cost, fading to x 1 at 2 CR cells; the coarse
// level does the same by its blocks' distance to a block holding a channel cell. Every cost stays >= 1, so the
// heuristic is unchanged; channel cells are never opened or closed by it. A pack without the plane routes as before.
// Inside a channel cell (fine plane 0; coarse: a block holding one) the 0044 hard-bottom term is off (task
// owner-depth-over-satellite, decision 0050 amendment): every channel cell (charted, NCF, OSM, AIS track or owner line) is where boats go, and the
// coral atlas under it (east Andros: 5.8 km of the owner's 18 km line inside the reef) sent routes outside the reef.
// Coral and rock beside the channel still cost. opt.channels === false turns both off.
// Satellite depths (decision 0050, owner 2026-12-03: "The router should flag starting at 1.5ft from sat estimates and
// route up to 1ft tolerance"): a plane-1 code-7 cell holds the displayed estimate less 1.0 ft (gisnav.sdb.layers
// SAT_OPEN_MARGIN_FT), so it opens as any cell does; an open code-7 cell with v < (d + FLAG_FT) x 3.048 (estimate -
// 1.5 ft < d) is flagged: its fine cost carries + COST.f (a clearer path wins when one is close) and the leg returns
// the flagged stretches (thin, thin_km) for the thin-margin warning on the drawn route. What may be routed does not
// change.
// Satellite estimates outside the model's routable mask (decision 0051, owner 2026-12-04): plane-1 code 9 cells hold
// the estimate less 2.0 ft (gisnav.sdb.layers SAT_LOOSE_MARGIN_FT); every open code-9 cell is flagged, whatever the
// slider.

export const ZF = 14, ZC = 11, T = 256, NODATA = 255, F = 1 << (ZF - ZC);
export const need = (dft) => Math.ceil(Math.round(dft * 3.048 * 1e6) / 1e6);
// 0050: satellite cells (plane-1 code CONF_SDB) hold estimate - SAT_OPEN_FT; flagged while estimate - SAT_FLAG_FT < d
export const CONF_SDB_LOOSE = 9;
export const CONF_SDB = 7, SAT_OPEN_FT = 1.0, SAT_FLAG_FT = 1.5, FLAG_FT = SAT_FLAG_FT - SAT_OPEN_FT;
// Route marking by plane-1 code: CATZOC C (4), D (5), U (6) and GEBCO deep water (10, decision 0051) draw the amber
// casing (0027 item 3); satellite estimates (7, 9) the orange inferred casing (0049 question B); 8 (owner) neither.
export const ZOC_LOW = 4, ZOC_AMBER_MAX = 6, CONF_GEBCO = 10;
export const zocLow = (z) => (z >= ZOC_LOW && z <= ZOC_AMBER_MAX) || z === CONF_GEBCO;
// A code above 10 is one this viewer version does not know (a newer pack): treated as inferred, never as charted
// (critique 2026-12-05 finding 7).
export const KNOWN_MAX = CONF_GEBCO;
export const inferredCode = (z) => z === CONF_SDB || z === CONF_SDB_LOOSE || z > KNOWN_MAX;
export const flagMax = (dft) => (dft + FLAG_FT) * 3.048;     // an open code-7 cell with v < flagMax(d) is flagged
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

// Tile cache over an async getter: getTile(z, x, y) -> Uint8Array(2 x 65536, or more planes) decompressed, or null.
export const HARD_NONE = 7;                        // fine bottom code of a cell with no hard bottom within 7 cells
export const CH_FAR = 255;                         // channel plane value of a tile without plane 4 (decision 0047)
// Bounded (critique 2026-12-05 finding 15: 437 tiles, 105 MB after eight legs): at most `cap` tiles are kept, least
// recently loaded first out. A leg pins the cache (pin / unpin around routeLeg), so no tile it has loaded is dropped
// while it runs, however many it needs; the cache is trimmed back to `cap` when the last running leg ends.
export const DEPTH_CAP = 150;
export class Depth {
  constructor(getTile, cap = DEPTH_CAP) { this.get = getTile; this.cap = cap; this.pins = 0; this.c = new Map(); this.lk = -1; this.lt = null; this.bk = -1; this.bt = null; this.hk = -1; this.ht = null; this.zk = -1; this.zt = null; }
  key(z, x, y) { return `${z}/${x}/${y}`; }
  async load(z, tiles) {
    await Promise.all(tiles.map(async ([x, y]) => {
      const k = this.key(z, x, y);
      if (this.c.has(k)) { const t = this.c.get(k); this.c.delete(k); this.c.set(k, t); return; }   // most recent last
      const t = await this.get(z, x, y);
      this.c.delete(k); this.c.set(k, t);
    }));
    this.lk = -1; this.bk = -1; this.hk = -1; this.zk = -1;
    if (!this.pins) this.trim();
  }
  pin() { this.pins++; }
  unpin() { this.pins = Math.max(0, this.pins - 1); if (!this.pins) this.trim(); }
  trim() {
    if (this.c.size <= this.cap) return;
    for (const k of this.c.keys()) { if (this.c.size <= this.cap) break; this.c.delete(k); }
    this.lk = -1; this.bk = -1; this.hk = -1; this.zk = -1; this.lt = this.bt = this.ht = this.zt = null;
  }
  clear() { this.c.clear(); this.lk = -1; this.bk = -1; this.hk = -1; this.zk = -1; this.lt = this.bt = this.ht = this.zt = null; }
  // value at global cell (gx, gy) of zoom z; NODATA when the tile is absent or not loaded. The last tile read is kept
  // (most reads fall in the tile of the previous one).
  v(z, gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = (tx * 16384 + ty) * 32 + z;
    if (k !== this.lk) { this.lk = k; this.lt = this.c.get(this.key(z, tx, ty)) ?? null; }
    const t = this.lt;
    return t ? t[(gy & 255) * T + (gx & 255)] : NODATA;
  }
  // Bottom plane (0044) at global cell (gx, gy): fine (z14) the cell code (bits 0-2 cells to the nearest Coral/Algae or
  // Rock cell, 0 in one, 7 none within 7; bit 3 Rubble; bit 4 Rock), HARD_NONE where the tile has no plane; coarse
  // (z11) plane p = 2 (Coral/Algae-or-Rock cells of 64) or 3 (Rubble cells), 0 where absent.
  b(z, gx, gy, p = 2) {
    const tx = gx >> 8, ty = gy >> 8, k = (tx * 16384 + ty) * 32 + z;
    if (k !== this.bk) { this.bk = k; this.bt = this.c.get(this.key(z, tx, ty)) ?? null; }
    const t = this.bt, i = p * T * T + (gy & 255) * T + (gx & 255);
    return t && t.length > i ? t[i] : (z === ZF ? HARD_NONE : 0);
  }
  // Channel plane (0047) at global cell (gx, gy): fine, cells to the nearest channel cell (0 in one); coarse, coarse
  // cells to the nearest block holding one; CH_FAR where the tile has no plane.
  ch(z, gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = (tx * 16384 + ty) * 32 + z;
    if (k !== this.hk) { this.hk = k; this.ht = this.c.get(this.key(z, tx, ty)) ?? null; }
    const t = this.ht, i = 4 * T * T + (gy & 255) * T + (gx & 255);
    return t && t.length > i ? t[i] : CH_FAR;
  }
  // Plane-1 code of a loaded fine cell: 1-6 = CATZOC A1, A2, B, C, D, U; 7 satellite-derived (inferred) depth, inside
  // a wide chart band or where no chart covers (rasters merged before 0049 carry 4 or 5 there); 8 the owner's depth
  // (decision 0049); 0 none or not loaded
  zoc(gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = tx * 16384 + ty;
    if (k !== this.zk) { this.zk = k; this.zt = this.c.get(this.key(ZF, tx, ty)) ?? null; }
    const t = this.zt;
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
// length into a cell (default 1; cached per cell). Returns {path: [[gx, gy]...] | null, exp, closed, capped, leak}:
// closed marks every expanded cell (a failed search that was not capped has expanded all it can reach); leak is set
// when the search met a cell outside the space for which out(x, y) is true (could be open), so a failed search with
// out given and no leak proves that s cannot reach t at all.
export function astar(open, sp, s, t, maxExp = 2e6, cost = null, out = null) {
  const g = astarSteps(open, sp, s, t, maxExp, cost, out);
  for (;;) { const r = g.next(); if (r.done) return r.value; }
}

// The same search, giving the screen back every SLICE_MS (critique finding 15: a 2-3 s leg froze the page); opt.cancelled()
// true at a pause stops it with an AbortError (a newer route request superseded this one, finding 17). The pause is a
// timer task, so drawing, taps and other timers all get their turn (a message-channel pause starved the timers).
export const SLICE_MS = 50;
const pause = () => new Promise((r) => setTimeout(r, 0));
export async function astarAsync(opt, ...args) {
  const g = astarSteps(...args);
  let t0 = performance.now();
  for (;;) {
    const r = g.next();
    if (r.done) return r.value;
    if (performance.now() - t0 < SLICE_MS) continue;
    await pause();
    if (opt.cancelled && opt.cancelled()) throw Object.assign(new Error('superseded'), { name: 'AbortError' });
    t0 = performance.now();
  }
}

function* astarSteps(open, sp, s, t, maxExp = 2e6, cost = null, out = null) {
  const N = sp.N, g = new Float32Array(N).fill(Infinity), came = new Int32Array(N).fill(-1);
  const closed = new Uint8Array(N), op = new Uint8Array(N);       // 0 unknown, 1 open, 2 blocked
  const cc = cost ? new Float32Array(N) : null;                    // 0 = not computed
  const cof = (j, x, y) => { if (!cc) return 1; if (!cc[j]) cc[j] = cost(x, y); return cc[j]; };
  let leak = false;
  const ok = (x, y) => {
    const i = sp.idx(x, y); if (i < 0) { if (out && !leak && out(x, y)) leak = true; return false; }
    if (!op[i]) op[i] = open(x, y) ? 1 : 2; return op[i] === 1;
  };
  if (!ok(s[0], s[1]) || !ok(t[0], t[1])) return { path: null, exp: 0, closed, capped: false, leak: true };
  const hf = (x, y) => { const dx = Math.abs(x - t[0]), dy = Math.abs(y - t[1]); return Math.max(dx, dy) + (SQ2 - 1) * Math.min(dx, dy); };
  const si = sp.idx(s[0], s[1]), ti = sp.idx(t[0], t[1]);
  const heap = new Heap(); g[si] = 0; heap.push(hf(s[0], s[1]), si);
  let exp = 0;
  while (heap.size) {
    const i = heap.pop();
    if (closed[i]) continue;
    if (i === ti) break;
    closed[i] = 1;
    if (++exp > maxExp) return { path: null, exp, closed, capped: true, leak: true };
    if (!(exp & 1023)) yield;
    const [x, y] = sp.xy(i), gi = g[i];
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      if (!dx && !dy) continue;
      const nx = x + dx, ny = y + dy;
      if (!ok(nx, ny)) continue;
      if (dx && dy && !(ok(x + dx, y) && ok(x, y + dy))) continue;
      const j = sp.idx(nx, ny); if (closed[j]) continue;
      const ng = gi + (dx && dy ? SQ2 : 1) * cof(j, nx, ny);
      if (ng < g[j]) { g[j] = ng; came[j] = i; heap.push(ng + hf(nx, ny), j); }
    }
  }
  if (came[ti] < 0 && si !== ti) return { path: null, exp, closed, capped: false, leak };
  const path = []; for (let i = ti; ; i = came[i]) { path.push(sp.xy(i)); if (i === si) break; }
  return { path: path.reverse(), exp, closed, capped: false, leak };
}

// Every cell a segment between cell centres touches (supercover; through a corner, both side cells), visited in order;
// stops and returns false as soon as visit(x, y) returns false.
export function walk(visit, a, b) {
  let x = a[0], y = a[1];
  const dx = Math.abs(b[0] - x), dy = Math.abs(b[1] - y), sx = Math.sign(b[0] - x), sy = Math.sign(b[1] - y);
  let ix = 0, iy = 0;
  if (!visit(x, y)) return false;
  while (ix < dx || iy < dy) {
    const d = (0.5 + ix) / dx - (0.5 + iy) / dy;   // which border the line crosses first
    if (dx && (dy === 0 || d < -1e-12)) { x += sx; ix++; }
    else if (dy && (dx === 0 || d > 1e-12)) { y += sy; iy++; }
    else {                                           // through a corner: both side cells must be open
      if (!visit(x + sx, y) || !visit(x, y + sy)) return false;
      x += sx; y += sy; ix++; iy++;
    }
    if (!visit(x, y)) return false;
  }
  return true;
}

// Every cell the segment touches is open -> true.
export const clear = (open, a, b) => walk(open, a, b);

// Cost of the straight segment a-b: its length (cells) x the mean cost of the cells it touches; Infinity if it
// touches a closed cell.
export function lineCost(open, cost, a, b) {
  let sum = 0, n = 0;
  if (!walk((x, y) => { if (!open(x, y)) return false; sum += cost(x, y); n++; return true; }, a, b)) return Infinity;
  return Math.hypot(b[0] - a[0], b[1] - a[1]) * sum / n;
}

// Greedy string-pulling: from each kept vertex, extend to the farthest later path cell still in clear view. Exponential
// then binary search on the path index (clear() is not monotone along the path, so the result is a good vertex, not
// always the farthest; every kept segment is tested with clear(), so it never crosses a closed cell).
// With cost (decision 0039): a shortcut i -> j is kept only if it also costs no more than the path cells it replaces
// (step length x cost of the cell entered, as A* counts), so smoothing keeps the depth and clearance the search chose.
export function stringPull(open, path, cost = null) {
  if (path.length < 3) return path.slice();
  const n = path.length;
  let ok = (i, j) => clear(open, path[i], path[j]);
  if (cost) {
    const P = new Float64Array(n);                 // path cost prefix
    for (let k = 1; k < n; k++) {
      const [x, y] = path[k], diag = x !== path[k - 1][0] && y !== path[k - 1][1];
      P[k] = P[k - 1] + (diag ? SQ2 : 1) * cost(x, y);
    }
    ok = (i, j) => j === i + 1 || lineCost(open, cost, path[i], path[j]) <= P[j] - P[i] + 1e-6;
  }
  const out = [path[0]]; let i = 0;
  while (i < n - 1) {
    let lo = i + 1, step = 1;
    while (lo + step < n && ok(i, lo + step)) { lo += step; step *= 2; }
    let hi = Math.min(lo + step, n - 1);
    while (hi > lo + 1) { const m = (lo + hi) >> 1; if (ok(i, m)) lo = m; else hi = m; }
    if (hi !== lo && ok(i, hi)) lo = hi;
    out.push(path[lo]); i = lo;
  }
  return out;
}

// Clearance (decision 0039): distance in cells from an open cell to the nearest closed one (adjacent 1, half steps), capped at
// r + 1 (r <= 7). Computed per 8 x 8 fine block with a 2-3 chamfer over the block and its 8 neighbours (24 x 24), from
// the loaded tiles (cells of tiles not loaded count as closed). ok(v) is the open test on a cell value.
export class Clearance {
  constructor(depth, ok, r) { this.depth = depth; this.ok = ok; this.r = Math.max(1, Math.min(7, r)); this.d = new Map(); this.m = new Map(); this.w = new Uint8Array(576); }
  mask(bx, by) {                                   // 64 open flags of a block
    const k = bx * 4194304 + by;
    let a = this.m.get(k);
    if (a) return a;
    a = new Uint8Array(64);
    const t = this.depth.c.get(this.depth.key(ZF, bx >> 5, by >> 5));
    if (t) {
      const ox = (bx & 31) * 8, oy = (by & 31) * 8;
      for (let v = 0; v < 8; v++) for (let u = 0; u < 8; u++) a[v * 8 + u] = this.ok(t[(oy + v) * T + ox + u]) ? 1 : 0;
    }
    this.m.set(k, a);
    return a;
  }
  block(bx, by) {
    const k = bx * 4194304 + by;
    let o = this.d.get(k);
    if (o) return o;
    const cap = 2 * (this.r + 1), w = this.w;
    let any = false;
    for (let j = 0; j < 3; j++) for (let i = 0; i < 3; i++) {
      const a = this.mask(bx - 1 + i, by - 1 + j);
      for (let v = 0; v < 8; v++) for (let u = 0; u < 8; u++) {
        const c = a[v * 8 + u]; w[(j * 8 + v) * 24 + i * 8 + u] = c ? cap : 0; if (!c) any = true;
      }
    }
    o = new Uint8Array(64);
    if (!any) o.fill(cap);
    else {
      for (let y = 0; y < 24; y++) for (let x = 0; x < 24; x++) {
        const i = y * 24 + x; let m = w[i]; if (!m) continue;
        if (x > 0) m = Math.min(m, w[i - 1] + 2);
        if (y > 0) { m = Math.min(m, w[i - 24] + 2); if (x > 0) m = Math.min(m, w[i - 25] + 3); if (x < 23) m = Math.min(m, w[i - 23] + 3); }
        w[i] = m;
      }
      for (let y = 23; y >= 0; y--) for (let x = 23; x >= 0; x--) {
        const i = y * 24 + x; let m = w[i]; if (!m) continue;
        if (x < 23) m = Math.min(m, w[i + 1] + 2);
        if (y < 23) { m = Math.min(m, w[i + 24] + 2); if (x < 23) m = Math.min(m, w[i + 25] + 3); if (x > 0) m = Math.min(m, w[i + 23] + 3); }
        w[i] = m;
      }
      for (let v = 0; v < 8; v++) for (let u = 0; u < 8; u++) o[v * 8 + u] = Math.min(cap, w[(8 + v) * 24 + 8 + u]);
    }
    this.d.set(k, o);
    return o;
  }
  dist(x, y) { return this.block(x >> 3, y >> 3)[(y & 7) * 8 + (x & 7)] / 2; }
}

// Nearest open cell to c within r cells (straight-line distance, a disc), or null. Ring by ring, and on until no
// farther ring can hold a nearer cell (router review 2026-12-05: the first square ring with an open cell could
// give a cell up to 41 % farther than the nearest one).
export function nearest(open, c, r) {
  let best = null, bd = r * r + 1e-9;
  const see = (dx, dy) => { const d = dx * dx + dy * dy; if (d <= bd && (d < bd || !best) && open(c[0] + dx, c[1] + dy)) { bd = d; best = [c[0] + dx, c[1] + dy]; } };
  for (let k = 0; k <= r && k * k <= bd; k++) {
    if (!k) { see(0, 0); continue; }
    for (let i = -k; i <= k; i++) { see(i, -k); see(i, k); }
    for (let i = 1 - k; i < k; i++) { see(-k, i); see(k, i); }
  }
  return best;
}

// End point snap (router review 2026-12-05, Opus finding 6): the cell a leg starts or ends on for a tap on cell c.
// A tap on charted water (water(x, y)) stays in its own water body: the nearest open cell among those a boat can
// reach from the tap through charted water inside the disc of r cells (flood fill with the search's moves: 8
// neighbours, no corner cutting). The plain nearest open cell only for a tap on land or outside coverage. null:
// no such cell (the least-shallow search then starts from the tap's own water).
export function snap(open, water, c, r) {
  if (!water(c[0], c[1])) return nearest(open, c, r);
  if (open(c[0], c[1])) return c;
  const w = 2 * r + 1, seen = new Uint8Array(w * w), q = new Int32Array(w * w), r2 = r * r + 1e-9;
  const ok = (dx, dy) => dx * dx + dy * dy <= r2 && water(c[0] + dx, c[1] + dy);
  let h = 0, t = 0, best = null, bd = Infinity;
  seen[r * w + r] = 1; q[t++] = r * w + r;
  while (h < t) {
    const i = q[h++], dx = i % w - r, dy = ((i / w) | 0) - r;
    for (let ey = -1; ey <= 1; ey++) for (let ex = -1; ex <= 1; ex++) {
      if (!ex && !ey) continue;
      const nx = dx + ex, ny = dy + ey, j = (ny + r) * w + nx + r;
      if (Math.abs(nx) > r || Math.abs(ny) > r || seen[j] || !ok(nx, ny)) continue;
      if (ex && ey && !(ok(dx + ex, dy) && ok(dx, dy + ey))) continue;
      seen[j] = 1; q[t++] = j;
      const d = nx * nx + ny * ny;
      if (d < bd && open(c[0] + nx, c[1] + ny)) { bd = d; best = [c[0] + nx, c[1] + ny]; }
    }
  }
  return best;
}

const tilesOf = (cells) => { const s = new Map(); for (const [x, y] of cells) s.set(`${x >> 8},${y >> 8}`, [x >> 8, y >> 8]); return [...s.values()]; };
export const K_SHALLOW = 20;
// Distances on the ground (router review 2026-12-05, Fable finding 9): a fine cell is 8.66 m at lat 25 and 6.33 m at
// lat 48.5, so cell counts shrink with latitude (the "500 m" snap was 380 m there). The end point snap is SNAP_M
// (520 m: the 60 cells it has always been at lat 25, so no leg there changes; the texts round it to 500 m);
// the clearance radius (COST.r) and the channel band (CHANNEL.cr) are cell counts at REF_LAT, where the decisions
// measured them (0039: 4 cells, about 35 m; 0047: 32 cells, about 280 m), scaled to the leg's latitude and rounded
// to whole cells (both planes count whole cells). Limits of the tile format: the clearance radius is at most 7
// cells (35 m up to lat 58) and the channel plane stops at CH_RANGE cells, so the band's fade ends there (at lat
// 48.5: full to 44 cells, 280 m; fading out at 64 cells, 405 m, not 560 m).
export const SNAP_M = 520, REF_LAT = 25, CH_RANGE = 64;
export const cellM = (lat) => 40075016.686 * Math.cos(lat * Math.PI / 180) / (T * 2 ** ZF);
export function latCells(lat, cm = COST) {
  const k = cellM(REF_LAT) / cellM(lat);
  return { sn: Math.max(1, Math.round(SNAP_M / cellM(lat))),
           r: Math.max(1, Math.min(7, Math.round((cm?.r ?? COST.r) * k))),
           cr: Math.max(1, Math.min(CH_RANGE, Math.round((cm?.cr ?? CHANNEL.cr) * k))) };
}

// Coarse window: bbox of the endpoints + pad coarse cells (48 = about 3.3 km).
function coarseWindow(fa, fb, pad) {
  const a = [fa[0] >> 3, fa[1] >> 3], b = [fb[0] >> 3, fb[1] >> 3];
  return { cx0: Math.min(a[0], b[0]) - pad, cy0: Math.min(a[1], b[1]) - pad,
           cw: Math.abs(a[0] - b[0]) + 2 * pad + 1, ch: Math.abs(a[1] - b[1]) + 2 * pad + 1 };
}

// Hard-bottom defaults (decision 0044 pilot): extra cost in Coral/Algae or Rock (h), fading over m margin cells, in
// Rubble (hr); full where the water is at most full dm deeper than the slider minimum, none from fade dm deeper.
// h = K_SHALLOW: coral or rock read near the slider depth costs as much again as water charted shallower than it
// (satellite depths over hard bottom read up to 1.7 m too deep at p90, decision 0032; heads are smaller than a cell).
export const HARD = { h: K_SHALLOW, hr: 4, m: 3, full: 20, fade: 40 };

// Defaults (decision 0039 pilot, docs/water-routing-pilot.md): depth term A over BAND dm above the slider minimum,
// clearance term B fading over R cells, corridor repairs, widening steps.
// Channels (decision 0047 pilot): penalty c in the CHANNEL.cr fine cells around a channel (fading out at 2 cr).
export const CHANNEL = { c: 1, cr: 32 };
// Thin margin on satellite depths (decision 0050): + f on the fine cost of a flagged cell (about 1.2 -> 1.7 x its
// length), so a path through clearer water wins when it is up to about 40 % longer.
export const FLAG = { f: 0.5 };
export const COST = { a: 0.25, band: 10, b: 1, r: 4, ...HARD, ...CHANNEL, ...FLAG };
export const REPAIRS = 4, REPAIRS_SHALLOW = 4, WIDEN_STEPS = [3, 9, 27];
// Expansion caps: fine search per corridor (0039); coarse search (decision 0047): COARSE_EXP on legs up to COARSE_KM
// straight-line km (Miami - Florida Bay needs about 600 k); beyond, in proportion to the leg's length, at most
// COARSE_EXP_MAX (2026-12-05: Bimini - Chub Cay, 134 km, needs about 615 k without the owner line and gets 784 k). Once
// a long leg's coarse search hits its cap, its later coarse searches in the same mode get COARSE_EXP_LONG (0039's
// 500 k). The deep search and the least-shallow search each count their own caps (router review 2026-12-05: a capped
// deep search left the least-shallow one 500 k, and a 124.5 km leg that needs 672 k found no route), so a hopeless
// long bank crossing costs two scaled searches more than with a flat 500 k (docs/bimini-chub-dog-leg.md).
// First search (owner item 26, 2026-12-06; decision 0047 note 2): each mode's first coarse search (first window,
// nothing closed) may run on to coarseCapFirst: + COARSE_EXP_KM per km beyond COARSE_KM, up to COARSE_EXP_FIRST
// (Bimini - Morgan's Bluff, 141 km, needs 1.11 M in each mode), never under coarseCap. Wider windows and repairs keep
// coarseCap, and a first search that ran past coarseCap and left its window without a path counts as capped. A search
// that finishes under coarseCap runs as before. A first search that finds a coarse path past coarseCap opens the fine
// steps (corridors, flood, repairs at coarseCap) that a capped mode skipped; on the bench that is where the extra time
// on long legs goes (no-route legs + 0.57 M coarse expansions at most there; the fine steps are not bounded by it).
export const FINE_EXP = 2e6, COARSE_EXP = 7e5, COARSE_EXP_LONG = 5e5, COARSE_KM = 120, COARSE_EXP_MAX = 2e6;
export const coarseCap = (km) => Math.min(COARSE_EXP_MAX, COARSE_EXP * Math.max(1, km / COARSE_KM));
export const COARSE_EXP_KM = 35e3, COARSE_EXP_FIRST = 1.4e6;
export const coarseCapFirst = (km, top = COARSE_EXP_FIRST) =>
  Math.max(coarseCap(km), Math.min(top, COARSE_EXP + COARSE_EXP_KM * Math.max(0, km - COARSE_KM)));
const LEGACY = { cost: null, repairs: 0, widenSteps: [3, 9, 27], window: true, pull: 'plain', coarseMaxExp: 5e5 };

const tilesAround = (coarse) => {                  // fine tiles of a set of coarse cells and their 8 neighbours
  const s = new Map();
  for (const [x, y] of coarse) for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
    const tx = ((x + dx) * F) >> 8, ty = ((y + dy) * F) >> 8; s.set(`${tx},${ty}`, [tx, ty]);
  }
  return [...s.values()];
};

// Last resort on the fine level (router review 2026-12-05, fix batch B item 4): a flood fill from both end cells at
// once over the cells where okv(value) holds, with the search's own moves (8 neighbours, no corner cutting), the
// smaller side growing first. It needs no window: fine tiles are loaded as the water reaches them. It ends when
// - one side has no cell left to grow from: that side's whole water body is known and does not hold the other end,
//   so there is no route (proof: 1 = start side, 2 = end side);
// - the two sides touch (met): a route exists; cells lists the coarse cells either side reached;
// - cells flooded reach opt.floodCells or tiles loaded opt.floodTiles (capped): nothing is known.
// Cost: a byte per cell of each tile touched and no heap, so about a tenth of an A* expansion per cell.
export const FLOOD_CELLS = 2e6, FLOOD_TILES = 128;
async function flood(depth, okv, fa, fb, opt, st) {
  const t0 = performance.now(), cap = opt.floodCells ?? FLOOD_CELLS, maxTiles = opt.floodTiles ?? FLOOD_TILES;
  const recs = new Map();                          // fine tile -> {t: depth plane or null, L: labels, tx, ty}
  let lk = -1, lr = null, loads = 0, met = false, proof = 0, capped = false, tslice = performance.now(), mx = [], my = [];
  const rec = (tx, ty) => {
    const k = tx * 16384 + ty; if (k === lk) return lr;
    let r = recs.get(k);
    if (!r) {
      const sk = depth.key(ZF, tx, ty);
      r = depth.c.has(sk) ? { t: depth.c.get(sk), L: new Uint8Array(T * T), tx, ty } : null;
      if (r) recs.set(k, r);
    }
    lk = k; lr = r; return r;
  };
  // cell state: 1 / 2 flooded from the start / end, 3 closed, 4 open and not flooded yet, 5 in a tile not loaded
  const state = (x, y) => {
    const r = rec(x >> 8, y >> 8); if (!r) return 5;
    const i = (y & 255) * T + (x & 255); let c = r.L[i];
    if (!c) c = r.L[i] = okv(r.t ? r.t[i] : NODATA) ? 4 : 3;
    return c;
  };
  const need = new Map(), want = (x, y) => need.set((x >> 8) * 16384 + (y >> 8), [x >> 8, y >> 8]);
  const n = [0, 1, 1], fx = [null, [fa[0]], [fb[0]]], fy = [null, [fa[1]], [fb[1]]], px = [null, [], []], py = [null, [], []];
  if (state(fa[0], fa[1]) === 5 || state(fb[0], fb[1]) === 5) await depth.load(ZF, tilesOf([fa, fb]));
  lk = -1;
  if (fa[0] === fb[0] && fa[1] === fb[1]) met = true;
  else if (state(fa[0], fa[1]) !== 4 || state(fb[0], fb[1]) !== 4) capped = true;      // an end is not open: no claim
  else { rec(fa[0] >> 8, fa[1] >> 8).L[(fa[1] & 255) * T + (fa[0] & 255)] = 1; rec(fb[0] >> 8, fb[1] >> 8).L[(fb[1] & 255) * T + (fb[0] & 255)] = 2; }
  while (!met && !capped) {
    let load = false;
    for (let s = 1; s <= 2 && !proof; s++) if (!fx[s].length) { if (px[s].length) load = true; else proof = s; }
    if (proof) break;
    if (load) {                                    // a side waits at tiles not loaded: load them, grow from there again
      if (loads + need.size > maxTiles) { capped = true; break; }
      loads += need.size;
      await depth.load(ZF, [...need.values()]);
      need.clear(); lk = -1;
      for (let s = 1; s <= 2; s++) { for (let i = 0; i < px[s].length; i++) { fx[s].push(px[s][i]); fy[s].push(py[s][i]); } px[s] = []; py[s] = []; }
    }
    const s = n[1] <= n[2] ? 1 : 2, o = 3 - s, X = fx[s], Y = fy[s], nx_ = [], ny_ = [];
    for (let q = 0; q < X.length && !met; q++) {
      const x = X[q], y = Y[q]; let wait = false;
      for (let ey = -1; ey <= 1 && !met; ey++) for (let ex = -1; ex <= 1; ex++) {
        if (!ex && !ey) continue;
        const nx = x + ex, ny = y + ey, c = state(nx, ny);
        if (c === 5) { wait = true; want(nx, ny); continue; }
        if (c === 3 || c === s) continue;
        if (ex && ey) {
          const a = state(nx, y), b = state(x, ny);
          if (a === 5 || b === 5) { wait = true; if (a === 5) want(nx, y); if (b === 5) want(x, ny); continue; }
          if (a === 3 || b === 3) continue;
        }
        if (c === o) { met = true; mx = [x, nx]; my = [y, ny]; break; }
        lr = rec(nx >> 8, ny >> 8); lr.L[(ny & 255) * T + (nx & 255)] = s;
        nx_.push(nx); ny_.push(ny); n[s]++;
      }
      if (wait) { px[s].push(x); py[s].push(y); }
    }
    fx[s] = nx_; fy[s] = ny_;
    if (n[1] + n[2] >= cap) capped = !met;
    if (performance.now() - tslice >= SLICE_MS) {
      await pause();
      if (opt.cancelled && opt.cancelled()) throw Object.assign(new Error('superseded'), { name: 'AbortError' });
      tslice = performance.now();
    }
  }
  const out = { met, proof: met ? 0 : proof, capped: !met && !proof, cells: null };
  if (met) {                                       // coarse cells holding a flooded cell
    out.cells = [];
    for (const r of recs.values()) for (let by = 0; by < 32; by++) for (let bx = 0; bx < 32; bx++) {
      let any = false;
      for (let v = 0; v < 8 && !any; v++) { const o = (by * 8 + v) * T + bx * 8; for (let u = 0; u < 8; u++) { const c = r.L[o + u]; if (c === 1 || c === 2) { any = true; break; } } }
      if (any) out.cells.push([r.tx * 32 + bx, r.ty * 32 + by]);
    }
    // the two cells that met and their neighbours: a diagonal meeting needs its two side cells, which may lie in
    // blocks neither side has flooded yet (independent review 2026-12-06)
    for (let i = 0; i < mx.length; i++) for (let ey = -1; ey <= 1; ey++) for (let ex = -1; ex <= 1; ex++) out.cells.push([(mx[i] + ex) >> 3, (my[i] + ey) >> 3]);
  }
  st.flood = met ? 'met' : proof ? 'proof' : 'capped';
  st.flood_cells = (st.flood_cells ?? 0) + n[1] + n[2]; st.flood_tiles = (st.flood_tiles ?? 0) + loads;
  st.flood_ms = (st.flood_ms ?? 0) + performance.now() - t0;
  return out;
}

// One search mode (deep, or least-shallow) between two fine cells. m = {openC, openF, okv, costC, costF, floodFirst}
// (cost null = length only; okv: the open test on a cell value). Returns the path or null. Steps:
// 1. Coarse corridor: A* on the coarse level in the endpoints' window, then in one 4 x wider (a passage can leave the
//    first), then in the widest of 16 x and 8 x that holds at most COARSE_WIN_CELLS cells, capped at COARSE_EXP_WIDE
//    (a passage round a long spit or island; router review 2026-12-05). A coarse search that hit its cap is not
//    repeated in a wider window (the wider window has at least as many cells to expand before it reaches the same
//    cost). A coarse search that ended inside its window proves there is no route.
// 2. Fine A* inside the corridor widened by widenSteps[0] coarse cells, capped at opt.maxExp (2 M). A failed fine
//    search that never met a corridor edge cell that could be open (open, or in a tile not loaded) has proved there
//    is no route: stop (checked from the start, then from the end with a small cap).
// 3. Deep mode (m.floodFirst): the fine flood fill (flood(), once) settles what it can: no route at all (stop), or a
//    route exists (used in step 6).
// 4. Repairs: a failed fine search (not capped) has expanded every corridor cell it can reach. The first coarse path
//    cell it never reached and the unreached corridor cells around it are closed on the coarse level and the coarse
//    search runs again (up to `repairs` times, while the failed narrow searches total under maxExp / 4).
// 5. The first corridor widens in steps (9, 27 coarse cells); skipped when step 3 found that a route exists.
//    Least-shallow mode: the flood fill runs after the last step (its corridor steps find better routes than the
//    flood's shortest way, which does not weigh depth).
// 6. A route the flood fill found to exist: the shortest way through the flooded cells (length only, A* over the
//    coarse cells the flood reached) gives a corridor, and the usual fine search runs in it.
// st.proof is set ('coarse', 'start', 'end', 'flood') only when a search proved that no route exists; a null without
// it means the search gave up (a cap, the window's edge, the corridor steps), which routeLeg reports as a search
// limit. opt.flood === false, opt.window3 === false and opt.capSkip === false switch the 2026-12-06 steps off (tests).
export const COARSE_WIN_CELLS = 4e6, COARSE_EXP_WIDE = 3e5;
async function findPath(depth, fa, fb, m, opt, st) {
  const PAD = opt.pad ?? 48, steps = opt.widenSteps ?? WIDEN_STEPS;
  const blocked = new Set(), bk = (x, y) => x * 4194304 + y;
  const openC = (x, y) => m.openC(x, y) && !blocked.has(bk(x, y));
  const A = [fa[0] >> 3, fa[1] >> 3], B = [fb[0] >> 3, fb[1] >> 3];
  let win = null, capped = 0;                       // caps hit by this search mode (router review 2026-12-05)
  const outC = (x, y) => !depth.c.has(depth.key(ZC, x >> 8, y >> 8)) || m.openC(x, y);
  const windows = () => {
    const ws = [coarseWindow(fa, fb, PAD), coarseWindow(fa, fb, 4 * PAD)];
    if (opt.legacy || opt.window3 === false) return ws;
    for (const k of [16, 8]) {
      const w = coarseWindow(fa, fb, k * PAD);
      if (w.cw * w.ch <= (opt.coarseWindowCells ?? COARSE_WIN_CELLS)) { ws.push({ ...w, wide: true }); break; }
    }
    return ws;
  };
  const coarse = async () => {
    const ws = win ? [win] : windows();
    for (const w of ws) {
      const t1 = performance.now();
      const ct = []; for (let tx = w.cx0 >> 8; tx <= (w.cx0 + w.cw - 1) >> 8; tx++) for (let ty = w.cy0 >> 8; ty <= (w.cy0 + w.ch - 1) >> 8; ty++) ct.push([tx, ty]);
      await depth.load(ZC, ct);
      const base = capped ? (opt.coarseMaxExpAfter ?? opt.coarseMaxExp ?? COARSE_EXP) : (opt.coarseMaxExp ?? COARSE_EXP);
      // the mode's first search (first window, nothing closed) may run on to coarseMaxExpFirst (long legs, owner item 26)
      const first = !win && !capped && !blocked.size && w === ws[0];
      let cap = first ? Math.max(base, opt.coarseMaxExpFirst ?? base) : base;
      if (w.wide) cap = Math.min(cap, opt.coarseMaxExpWide ?? COARSE_EXP_WIDE);
      const c = await astarAsync(opt, openC, windowSpace(w.cx0, w.cy0, w.cw, w.ch), A, B, cap, m.costC, outC);
      (st.coarse_caps ??= []).push(cap);
      // a first search that ran past the normal cap and left its window without a path counts as capped (no wider
      // window): with the normal cap it would have stopped there
      if (c.capped || (!c.path && c.leak && first && c.exp > base)) { capped++; st.coarse_capped = (st.coarse_capped ?? 0) + 1; c.capped = true; }
      st.coarse_ms = (st.coarse_ms ?? 0) + performance.now() - t1; st.coarse_exp = (st.coarse_exp ?? 0) + c.exp;
      if (c.path) { win = w; return c.path; }
      // the coarse level is the deepest of each block, so every fine route has a coarse one: a coarse search that
      // ended inside its window (no cap, no open or unloaded cell beyond the edge, nothing closed by a repair) has
      // proved there is no route, and a wider window cannot find one
      if (!c.capped && !c.leak && !blocked.size) { st.proof = 'coarse'; return null; }
      if (c.capped && !opt.legacy && opt.capSkip !== false) return null;
    }
    return null;
  };
  let cpath = await coarse();
  if (!cpath) return null;
  const cpath0 = cpath;
  const maxExp = opt.maxExp ?? FINE_EXP;
  let repairs = opt.repairs ?? REPAIRS, rbudget = maxExp / 4;   // fine expansions allowed for searches that end in repairs
  const out = opt.window ? null : (x, y) => !depth.c.has(depth.key(ZF, x >> 8, y >> 8)) || m.openF(x, y);
  // fine search inside cp widened by `widen` coarse cells
  const corridor = async (cp, widen, cost = m.costF) => {
    const t2 = performance.now();
    const cor = new Map();
    for (const [x, y] of cp) for (let dy = -widen; dy <= widen; dy++) for (let dx = -widen; dx <= widen; dx++) cor.set(bk(x + dx, y + dy), [x + dx, y + dy]);
    const cells = [...cor.values()];
    await depth.load(ZF, cost ? tilesAround(cells) : tilesOf(cells.map(([x, y]) => [x * F, y * F])));
    st.load2_ms = (st.load2_ms ?? 0) + performance.now() - t2;
    const t3 = performance.now();
    const sp = corridorSpace(cells);
    const r = await astarAsync(opt, m.openF, sp, fa, fb, maxExp, cost, out);
    st.fine_ms = (st.fine_ms ?? 0) + performance.now() - t3; st.fine_exp = (st.fine_exp ?? 0) + r.exp; st.corridor_cells = sp.N;
    st.widen = widen;
    return { r, sp, cor };
  };
  let hit = null, flooded = !!opt.window || opt.flood === false || !m.okv;
  for (let si = 0; si < steps.length; si++) {
    if (si > 0 && hit) break;                       // a route is known to exist: its own corridor below, not a wider one
    const widen = steps[si];
    const { r, sp, cor } = await corridor(cpath, widen);
    if (r.path) return r.path;
    if (out) {
      if (!r.leak) { st.proof = 'start'; return null; }
      const t6 = performance.now(), rb = await astarAsync(opt, m.openF, sp, fb, fa, 1e5, null, out);
      st.fine_ms += performance.now() - t6; st.fine_exp += rb.exp;
      if (!rb.path && !rb.capped && !rb.leak) { st.proof = 'end'; return null; }
    }
    if (!flooded && (m.floodFirst || si === steps.length - 1)) {
      flooded = true;
      const f = await flood(depth, m.okv, fa, fb, opt, st);
      if (f.proof) { st.proof = 'flood'; return null; }
      if (f.met) hit = f;
    }
    if (si === 0 && repairs > 0 && !r.capped && r.exp > 0 && (rbudget -= r.exp) > 0) {
      const reached = (X, Y) => { for (let k = 0; k < 64; k++) { const i = sp.idx(X * F + (k & 7), Y * F + (k >> 3)); if (i >= 0 && r.closed[i]) return true; } return false; };
      const kc = cpath.findIndex(([X, Y]) => !reached(X, Y));
      if (kc > 0) {
        const [X0, Y0] = cpath[kc], nb = blocked.size;
        for (let dy = -widen; dy <= widen; dy++) for (let dx = -widen; dx <= widen; dx++) {
          const X = X0 + dx, Y = Y0 + dy;
          if (cor.has(bk(X, Y)) && !reached(X, Y) && !(X === B[0] && Y === B[1])) blocked.add(bk(X, Y));
        }
        repairs--; st.repairs = (st.repairs ?? 0) + 1;
        const c2 = blocked.size > nb && cpath.some(([X, Y]) => blocked.has(bk(X, Y))) ? await coarse() : null;
        if (c2) { cpath = c2; si = -1; continue; }   // retry the narrow corridor on the repaired coarse path
      }
    }
    if (si === 0) cpath = cpath0;                   // repairs did not help: widen around the first corridor
  }
  if (hit) {
    // the shortest way through the cells the flood reached (length only), then the usual search in its corridor
    const t7 = performance.now();
    const r2 = await astarAsync(opt, m.openF, corridorSpace(hit.cells), fa, fb, Number.MAX_SAFE_INTEGER, null);   // bounded by the flooded blocks
    st.flood_exp = r2.exp; st.flood_ms += performance.now() - t7;
    if (r2.path) {
      const cp = [];
      for (const [x, y] of r2.path) { const l = cp[cp.length - 1]; if (!l || l[0] !== x >> 3 || l[1] !== y >> 3) cp.push([x >> 3, y >> 3]); }
      const { r } = await corridor(cp, steps[0]);
      return r.path ?? r2.path;
    }
    return null;
  }
  if (!opt.window) return null;
  // 0027 last resort (legacy only): fine search over the endpoints' window (coarse window x 8), capped at 2 M
  // expansions and maxWindow cells (about 10 bytes per cell)
  const { cx0, cy0, cw, ch } = coarseWindow(fa, fb, PAD);
  const fx0 = cx0 * F, fy0 = cy0 * F, fw = cw * F, fh = ch * F;
  if (fw * fh > (opt.maxWindow ?? 16e6)) return null;
  const t5 = performance.now();
  const tl = []; for (let tx = fx0 >> 8; tx <= (fx0 + fw - 1) >> 8; tx++) for (let ty = fy0 >> 8; ty <= (fy0 + fh - 1) >> 8; ty++) tl.push([tx, ty]);
  await depth.load(ZF, tl);
  const r = await astarAsync(opt, m.openF, windowSpace(fx0, fy0, fw, fh), fa, fb, 2e6, m.costF);
  st.window_ms = (st.window_ms ?? 0) + performance.now() - t5; st.window_exp = (st.window_exp ?? 0) + r.exp; st.window_cells = fw * fh;
  return r.path;
}

// Split a cell path into pieces by step: a step is deep when its segment crosses only cells >= need (clear(), so a
// diagonal past a shallow corner cell counts as shallow), else shallow. Each run of steps is pulled with its own open
// test (deep, or any charted water), so a deep piece never touches water below need. Pieces share their end cells.
// cost (optional): the search's cell cost, for the cost-aware pull (stringPull).
export function pieces(path, deep, water, cost = null) {
  const out = [], n = path.length;
  if (n < 2) return n ? [{ shallow: !deep(path[0][0], path[0][1]), cells: path.slice() }] : out;
  const sh = []; for (let k = 1; k < n; k++) sh.push(!clear(deep, path[k - 1], path[k]));
  let a = 0;
  while (a < sh.length) {
    let b = a; while (b + 1 < sh.length && sh[b + 1] === sh[a]) b++;
    out.push({ shallow: sh[a], cells: stringPull(sh[a] ? water : deep, path.slice(a, b + 2), cost) });
    a = b + 1;
  }
  return out;
}

// Length (km) of the drawn route over cells where at(x, y) holds (0044: Coral/Algae or Rock read shallower than the
// slider minimum + fade): each segment's length times the share of the cells it touches where it holds. 0 for packs
// without the bottom plane.
export function hardKm(ps, at) {
  let km = 0;
  for (const p of ps) for (let i = 1; i < p.cells.length; i++) {
    let n = 0, h = 0;
    walk((x, y) => { n++; if (at(x, y)) h++; return true; }, p.cells[i - 1], p.cells[i]);
    if (h) { const [a, b] = [cellLonLat(p.cells[i - 1][0] + 0.5, p.cells[i - 1][1] + 0.5, ZF), cellLonLat(p.cells[i][0] + 0.5, p.cells[i][1] + 0.5, ZF)]; km += lineKm([a, b]) * h / n; }
  }
  return km;
}

// Shoalest cell value under the drawn route: the minimum of v(x, y) over every cell the drawn (pulled) segments touch,
// as hardKm and thinRuns walk them, not over the search path (a pulled shortcut can cross cells off that path).
// NODATA (255) for an empty route.
export function shoalestAlong(ps, v) { return shoalestCell(ps, v)[0]; }
// [value, x, y] of the shoalest cell under the drawn route (the first one met); [NODATA, null, null] when empty
export function shoalestCell(ps, v) {
  let m = NODATA, mx = null, my = null;
  const see = (x, y) => { const c = v(x, y); if (c < m) { m = c; mx = x; my = y; } return true; };
  for (const p of ps) {
    if (p.cells.length === 1) see(p.cells[0][0], p.cells[0][1]);
    for (let i = 1; i < p.cells.length; i++) walk(see, p.cells[i - 1], p.cells[i]);
  }
  return [m, mx, my];
}

// Flagged stretches of the drawn route (decision 0050): for each segment of the deep pieces, the runs of cells it
// touches where at(x, y) holds, as sub-segments [[lon, lat], [lon, lat]] (each cell covers its share of the segment),
// and their length in km. all = true: the shallow (red) pieces too (survey-quality and inferred marking, 0027 item 3,
// 0050 item 2).
export function thinRuns(ps, at, all = false) {
  const segs = [];
  let km = 0;
  const ll = (p) => cellLonLat(p[0] + 0.5, p[1] + 0.5, ZF);
  for (const p of ps) {
    if (p.shallow && !all) continue;
    for (let i = 1; i < p.cells.length; i++) {
      const a = p.cells[i - 1], b = p.cells[i], dx = b[0] - a[0], dy = b[1] - a[1], L2 = dx * dx + dy * dy;
      const h = L2 ? 0.5 / Math.sqrt(L2) : 0.5;
      let run = null;
      const flush = () => {
        if (!run) return;
        const t0 = Math.max(0, run[0] - h), t1 = Math.min(1, run[1] + h);
        const s = [ll([a[0] + dx * t0, a[1] + dy * t0]), ll([a[0] + dx * t1, a[1] + dy * t1])];
        segs.push(s); km += lineKm(s); run = null;
      };
      walk((x, y) => {
        const t = L2 ? Math.min(1, Math.max(0, ((x - a[0]) * dx + (y - a[1]) * dy) / L2)) : 0;
        if (at(x, y)) run = run ? [Math.min(run[0], t), Math.max(run[1], t)] : [t, t];
        else flush();
        return true;
      }, a, b);
      flush();
    }
  }
  return { segs, km };
}

const hav = (a, b) => { const r = Math.PI / 180, s = Math.sin((b[1] - a[1]) * r / 2) ** 2 + Math.cos(a[1] * r) * Math.cos(b[1] * r) * Math.sin((b[0] - a[0]) * r / 2) ** 2; return 2 * 6371008.8 * Math.asin(Math.sqrt(s)); };
export const lineKm = (c) => c.slice(1).reduce((s, p, i) => s + hav(c[i], p), 0) / 1000;

// One leg a -> b ([lon, lat]) at slider dft. Without a route, reason says why: "no passage ..." only when the search
// proved there is none (stats.proof); "search limit reached" (limit: true) when it gave up, and then a point between
// the two may find a route; "no ... water within 500 m of start / end" when an end point has no water to start from.
// Returns {coords | null, pieces: [{shallow, coords}], shallow_km, thin,
// thin_km (0050 flagged stretches), shoalest (cell value under the drawn line), zoc / zoc_km and inf / inf_km (amber
// and inferred stretches as sub-segments, km), reason, stats}. opt.fallback === false skips the least-shallow route (option A
// only). opt.cost = {a, band, b, r, ...} overrides COST (null: length only); opt.flag === false drops the 0050 thin-
// margin cost; opt.legacy = true is the 0027 search.
// opt.cancelled: () => true when the request is stale (the search stops with an AbortError at its next pause).
export async function routeLeg(depth, a, b, dft, opt = {}) {
  depth.pin();
  try { return await routeLegPinned(depth, a, b, dft, opt); } finally { depth.unpin(); }
}

async function routeLegPinned(depth, a, b, dft, opt) {
  if (opt.legacy) opt = { ...LEGACY, ...opt };
  const nd = need(dft), K = opt.k ?? K_SHALLOW, cm = opt.cost === undefined ? COST : opt.cost;
  const t0 = performance.now(), st = {};
  if (opt.coarseMaxExp === undefined) {
    const km = lineKm([a, b]);
    opt = { ...opt, coarseMaxExp: coarseCap(km), coarseMaxExpFirst: coarseCapFirst(km), coarseMaxExpAfter: km > COARSE_KM ? COARSE_EXP_LONG : undefined };
  }
  const vC = (x, y) => depth.v(ZC, x, y), vF = (x, y) => depth.v(ZF, x, y);
  const deepC = (x, y) => { const v = vC(x, y); return v !== NODATA && v >= nd; };
  const deepF = (x, y) => { const v = vF(x, y); return v !== NODATA && v >= nd; };
  const waterC = (x, y) => { const v = vC(x, y); return v !== NODATA && v >= 1; };
  const waterF = (x, y) => { const v = vF(x, y); return v !== NODATA && v >= 1; };
  const fa0 = globalCell(a[0], a[1], ZF), fb0 = globalCell(b[0], b[1], ZF);
  const LA = latCells(a[1], cm), LB = latCells(b[1], cm), LM = latCells((a[1] + b[1]) / 2, cm);
  st.snap_cells = [LA.sn, LB.sn]; st.clear_cells = LM.r; st.channel_cells = LM.cr;
  await depth.load(ZF, tilesOf([[fa0, LA.sn], [fb0, LB.sn]].flatMap(([[x, y], n]) => [[x - n, y - n], [x + n, y - n], [x - n, y + n], [x + n, y + n]])));
  st.load1_ms = performance.now() - t0;
  // cell costs (0039): depth term on both levels (coarse value = deepest of its block), clearance on the fine level
  const dterm = (v) => (v >= nd ? 1 + (cm ? cm.a * Math.min(1, Math.max(0, (nd + cm.band - v) / cm.band)) : 0) : K);
  // hard bottom (0044): weight by how close the water is to the slider minimum, then the class and margin term
  const H = cm && opt.hard !== false ? (cm.h ?? 0) : 0, HR = H ? (cm.hr ?? 0) : 0, M = cm?.m ?? 0;
  const hFull = cm?.full ?? HARD.full, hFade = Math.max(hFull + 1, cm?.fade ?? HARD.fade);
  const hw = (v) => (v < nd ? 1 : Math.min(1, Math.max(0, (nd + hFade - v) / (hFade - hFull))));
  const C = cm && opt.channels !== false ? (cm.c ?? 0) : 0, CR = LM.cr, CRC = Math.max(1, CR / F);
  const hF = (x, y, v) => {
    const c = depth.b(ZF, x, y); if (c === HARD_NONE) return 0;
    if (C && depth.ch(ZF, x, y) === 0) return 0;      // in a known channel (0050 amendment)
    const d = c & 7; let h = d === 0 ? H : d <= M ? H * (M + 1 - d) / (M + 1) : 0;
    if (c & 8) h = Math.max(h, HR);
    return h ? h * hw(v) : 0;
  };
  // where the term applies (0044 item 3): coral or rock, shallower than the fade, and not in a known channel (as hF)
  const hardAt = (x, y) => (depth.b(ZF, x, y) & 7) === 0 && vF(x, y) < nd + hFade && !(C && depth.ch(ZF, x, y) === 0);
  const hC = (x, y, v) => {
    if (C && depth.ch(ZC, x, y) === 0) return 0;      // a block holding a channel cell (0050 amendment)
    const n = depth.b(ZC, x, y, 2), r = depth.b(ZC, x, y, 3); return n || r ? (H * n + HR * r) / 64 * hw(v) : 0;
  };
  // channels (0047): factor 1 + C x w, w = 1 within CR cells of a channel (0 in one), fading to 0 at 2 CR
  // (e: where the fade ends, 2 r or the plane's range)
  const chw = (d, r, e) => (d === 0 || d >= e ? 0 : Math.min(1, (e - d) / Math.max(e - r, 1e-9)));
  const CE = Math.min(2 * CR, CH_RANGE), CEC = Math.min(2 * CRC, CH_RANGE / F);
  const chF = C ? (x, y) => 1 + C * chw(depth.ch(ZF, x, y), CR, CE) : () => 1;
  const chC = C ? (x, y) => 1 + C * chw(depth.ch(ZC, x, y), CRC, CEC) : () => 1;
  // thin margin on satellite depths (0050): open, code 7, estimate - 1.5 ft < d
  const fMax = flagMax(dft), FP = cm && opt.flag !== false ? (cm.f ?? 0) : 0;
  const flagged = (x, y) => {
    const v = vF(x, y);
    if (v === NODATA || v < nd) return false;
    const z = depth.zoc(x, y);
    return z === CONF_SDB_LOOSE || (z === CONF_SDB && v < fMax);
  };
  const fF = FP ? (x, y) => (flagged(x, y) ? FP : 0) : () => 0;
  const model = (okv) => {
    if (!cm) return { costC: null, costF: null };
    const clr = cm.b > 0 ? new Clearance(depth, okv, LM.r) : null, R = clr ? clr.r : 1;
    if (!H) return { costC: (x, y) => dterm(vC(x, y)) * chC(x, y),
                     costF: (x, y) => (dterm(vF(x, y)) + fF(x, y) + (clr ? cm.b * Math.max(0, (R + 1 - clr.dist(x, y)) / R) : 0)) * chF(x, y) };
    return { costC: (x, y) => { const v = vC(x, y); return (dterm(v) + hC(x, y, v)) * chC(x, y); },
             costF: (x, y) => { const v = vF(x, y); return (dterm(v) + hF(x, y, v) + fF(x, y) + (clr ? cm.b * Math.max(0, (R + 1 - clr.dist(x, y)) / R) : 0)) * chF(x, y); } };
  };
  let costF = null;
  const done = (path, shallowMode) => {
    const t4 = performance.now(), pc = opt.pull === 'plain' ? null : costF;
    const ps = shallowMode ? pieces(path, deepF, waterF, pc) : [{ shallow: false, cells: stringPull(deepF, path, pc) }];
    st.pull_ms = performance.now() - t4; st.cells = path.length;
    const toLL = ([x, y]) => cellLonLat(x + 0.5, y + 0.5, ZF);
    const out = ps.map((p) => ({ shallow: p.shallow, coords: p.cells.map(toLL) }));
    const coords = [];
    for (const p of out) for (const c of p.coords) { const l = coords[coords.length - 1]; if (!l || l[0] !== c[0] || l[1] !== c[1]) coords.push(c); }
    st.vertices = coords.length; st.total_ms = performance.now() - t0;
    const shallow_km = out.filter((p) => p.shallow).reduce((s, p) => s + lineKm(p.coords), 0);
    // flagged stretches by cause (critique finding 10): code 7 with under 1.5 ft below the keel by the estimate
    // (thin7), code 9 at any depth (loose: outside the model's checked range); drawn alike (yellow dashes)
    const z7 = (x, y) => depth.zoc(x, y) === CONF_SDB;
    const th7 = thinRuns(ps, (x, y) => flagged(x, y) && z7(x, y)), th9 = thinRuns(ps, (x, y) => flagged(x, y) && !z7(x, y));
    // survey quality (0027 item 3: CATZOC C, D, U and GEBCO, amber) and inferred depths (0049/0050: codes 7, 9,
    // orange), per run of cells the drawn line crosses; GEBCO (code 10) also on its own for the route note
    const isInf = (x, y) => inferredCode(depth.zoc(x, y));
    const zr = thinRuns(ps, (x, y) => zocLow(depth.zoc(x, y)), true), ir = thinRuns(ps, isInf, true);
    const gr = thinRuns(ps, (x, y) => depth.zoc(x, y) === CONF_GEBCO, true);
    // the red stretches over inferred (satellite) depths: their source is not the chart (critique finding 5)
    const sir = thinRuns(ps.filter((p) => p.shallow), (x, y) => vF(x, y) < nd && isInf(x, y), true);
    const [sh, sx, sy] = shoalestCell(ps, vF);
    return { coords, pieces: out, shallow_km, shallow_inf_km: sir.km, hard_km: hardKm(ps, hardAt), hard_max_dm: nd + hFade - 1,
             thin: th7.segs.concat(th9.segs), thin_km: th7.km + th9.km, thin7_km: th7.km, loose_km: th9.km,
             shoalest: sh, shoalest_code: sx == null ? null : depth.zoc(sx, sy),
             zoc: zr.segs, zoc_km: zr.km, gebco_km: gr.km, inf: ir.segs, inf_km: ir.km, raw: path, stats: st };
  };
  // A: water at least d all the way
  const fa = snap(deepF, waterF, fa0, LA.sn), fb = snap(deepF, waterF, fb0, LB.sn);
  let reason, limit = false;                       // limit: no route found and none ruled out (router review 2026-12-05)
  if (fa && fb) {
    const mc = model((v) => v !== NODATA && v >= nd); costF = mc.costF;
    const p = await findPath(depth, fa, fb, { openC: deepC, openF: deepF, okv: (v) => v !== NODATA && v >= nd, floodFirst: true, ...mc }, opt, st);
    if (p) return done(p, false);
    reason = st.proof ? `no passage at ${dft} ft` : `search limit reached at ${dft} ft`;
    limit = !st.proof;
  } else reason = `no water at ${dft} ft within 500 m of ${!fa ? 'start' : 'end'}`;
  if (opt.fallback === false) { st.total_ms = performance.now() - t0; return { coords: null, pieces: [], shallow_km: 0, reason, limit, stats: st }; }
  // B (0027 amendment 1): least-shallow route through any charted water
  st.fallback = true; st.deep_fine_exp = st.fine_exp ?? 0; st.deep_fine_ms = st.fine_ms ?? 0; st.deep_proof = st.proof;
  st.proof = undefined; limit = false;
  const sa = snap(waterF, waterF, fa0, LA.sn), sb = snap(waterF, waterF, fb0, LB.sn);
  if (sa && sb) {
    const mc = cm ? model((v) => v !== NODATA && v >= 1)
      : { costC: (x, y) => dterm(vC(x, y)), costF: (x, y) => dterm(vF(x, y)) };
    costF = mc.costF;
    const p = await findPath(depth, sa, sb, { openC: waterC, openF: waterF, okv: (v) => v !== NODATA && v >= 1, ...mc },
                             { ...opt, repairs: opt.repairsShallow ?? (opt.legacy ? 0 : REPAIRS_SHALLOW),
                               maxExp: opt.maxExpShallow ?? opt.maxExp }, st);
    if (p) return done(p, true);
    reason = st.proof ? 'no passage through charted water' : 'search limit reached';
    limit = !st.proof;
  } else reason = `no charted water within 500 m of ${!sa ? 'start' : 'end'}`;
  st.total_ms = performance.now() - t0;
  return { coords: null, pieces: [], shallow_km: 0, reason, limit, stats: st };
}
