"""Memory ceiling of one water leg (decision 0053; pg-run #245): the viewer's water router
(src/gisnav/viewer/waterrouting.js) in Playwright Chromium on procedural worlds.

- The search with paged state (pagedWindowSpace, corridorSpace) and with state arrays kept from search to search
  expands the same cells in the same order as the 2026-12-05 router's search, whose text is REF below: same path,
  same expansion count, same closed cells.
- A leg within the ceiling comes out the same whatever the paging; a leg over it fails safe and says why.
- The bytes a leg holds (tiles, search state, heap, labels) never pass the ceiling."""
import mimetypes

import pytest

from gisnav import paths

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"

# The search of the router as of e40a65e (2026-12-06), unchanged: the reference for the order of expansions.
REF = r"""
const SQ2 = Math.SQRT2;
class RefHeap {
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
const refWindow = (x0, y0, w, h) => ({ N: w * h,
  idx: (x, y) => (x < x0 || y < y0 || x >= x0 + w || y >= y0 + h) ? -1 : (y - y0) * w + (x - x0),
  xy: (i) => [x0 + i % w, y0 + ((i / w) | 0)] });
function refCorridor(coarse) {
  let mx = Infinity, my = Infinity, Mx = -Infinity, My = -Infinity;
  for (const [x, y] of coarse) { mx = Math.min(mx, x); my = Math.min(my, y); Mx = Math.max(Mx, x); My = Math.max(My, y); }
  const cw = Mx - mx + 1, ch = My - my + 1, cid = new Int32Array(cw * ch).fill(-1), cx = [], cy = [];
  for (const [x, y] of coarse) { const k = (y - my) * cw + (x - mx); if (cid[k] < 0) { cid[k] = cx.length; cx.push(x); cy.push(y); } }
  return { N: cx.length * 64,
    idx: (x, y) => { const X = x >> 3, Y = y >> 3; if (X < mx || Y < my || X > Mx || Y > My) return -1;
                     const c = cid[(Y - my) * cw + (X - mx)]; return c < 0 ? -1 : c * 64 + (y & 7) * 8 + (x & 7); },
    xy: (i) => { const c = i >> 6, r = i & 63; return [cx[c] * 8 + (r & 7), cy[c] * 8 + (r >> 3)]; } };
}
function refAstar(open, sp, s, t, maxExp = 2e6, cost = null, out = null) {
  const N = sp.N, g = new Float32Array(N).fill(Infinity), came = new Int32Array(N).fill(-1);
  const closed = new Uint8Array(N), op = new Uint8Array(N);
  const cc = cost ? new Float32Array(N) : null;
  const cof = (j, x, y) => { if (!cc) return 1; if (!cc[j]) cc[j] = cost(x, y); return cc[j]; };
  let leak = false;
  const ok = (x, y) => {
    const i = sp.idx(x, y); if (i < 0) { if (out && !leak && out(x, y)) leak = true; return false; }
    if (!op[i]) op[i] = open(x, y) ? 1 : 2; return op[i] === 1;
  };
  if (!ok(s[0], s[1]) || !ok(t[0], t[1])) return { path: null, exp: 0, closed, capped: false, leak: true, sp };
  const hf = (x, y) => { const dx = Math.abs(x - t[0]), dy = Math.abs(y - t[1]); return Math.max(dx, dy) + (SQ2 - 1) * Math.min(dx, dy); };
  const si = sp.idx(s[0], s[1]), ti = sp.idx(t[0], t[1]);
  const heap = new RefHeap(); g[si] = 0; heap.push(hf(s[0], s[1]), si);
  let exp = 0;
  while (heap.size) {
    const i = heap.pop();
    if (closed[i]) continue;
    if (i === ti) break;
    closed[i] = 1;
    if (++exp > maxExp) return { path: null, exp, closed, capped: true, leak: true, sp };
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
  if (came[ti] < 0 && si !== ti) return { path: null, exp, closed, capped: false, leak, sp };
  const path = []; for (let i = ti; ; i = came[i]) { path.push(sp.xy(i)); if (i === si) break; }
  return { path: path.reverse(), exp, closed, capped: false, leak, sp };
}
"""

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
window.WR = WR;
""" + REF + r"""
// ---- one search: reference against the router's, over the same cells
// a random world W x H at (X0, Y0): blobs and walls of closed cells; cost 1 .. 21 in steps that do not fit a Float32
function world(seed, W, H) {
  let s = seed; const rnd = () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
  const g = new Uint8Array(W * H).fill(1);
  for (let k = 8 + (rnd() * 30 | 0); k > 0; k--) {
    const bx = rnd() * W, by = rnd() * H, br = 3 + rnd() * W / 8;
    for (let y = Math.max(0, by - br | 0); y < Math.min(H, by + br); y++) for (let x = Math.max(0, bx - br | 0); x < Math.min(W, bx + br); x++)
      if ((x - bx) ** 2 + (y - by) ** 2 < br * br) g[y * W + x] = 0;
  }
  for (let k = 0; k < 5; k++) {
    const vert = rnd() < 0.5, p = (rnd() * (vert ? W : H)) | 0, a0 = (rnd() * W / 3) | 0, len = (rnd() * W) | 0, gap = a0 + (rnd() * len | 0);
    for (let q = a0; q < a0 + len; q++) { if (Math.abs(q - gap) < 2) continue; const x = vert ? p : q, y = vert ? q : p; if (x < W && y < H) g[y * W + x] = 0; }
  }
  const pick = () => { for (;;) { const x = (rnd() * W) | 0, y = (rnd() * H) | 0; if (g[y * W + x]) return [x, y]; } };
  return { g, a: pick(), b: pick(), rnd };
}
const X0 = 70001, Y0 = 30003;
const same = (r, q, cells) => {
  if (JSON.stringify(r.path) !== JSON.stringify(q.path) || r.exp !== q.exp || r.capped !== q.capped || r.leak !== q.leak) return false;
  for (const [x, y] of cells) {                    // the same cells closed (the repair step reads them)
    const i = r.sp.idx(x, y), j = q.sp.peek ? q.sp.peek(x, y) : q.sp.idx(x, y);
    if ((i >= 0 && r.closed[i] ? 1 : 0) !== (j >= 0 && q.closed[j] ? 1 : 0)) return false;
  }
  return true;
};
// n random searches over a window: the reference, the router's flat window, its paged window (state for `cells`
// cells), each with the leg's arrays kept from the search before (mem). Returns counts.
window.searches = (seed, n, cells) => {
  const c = { n: 0, found: 0, none: 0, capped: 0, leak: 0, flat_diff: 0, paged_diff: 0, kept_diff: 0, grown: 0, mem: 0 };
  const mem = new WR.Mem(null, 1e9, cells), pagedMem = new WR.Mem(null, 1e9, cells);
  for (let it = 0; it < n; it++) {
    const W = 60 + ((it * 37) % 240), H = 50 + ((it * 53) % 200), w = world(seed + it, W, H);
    const open = (x, y) => w.g[(y - Y0) * W + (x - X0)] === 1;
    const cost = it % 3 === 0 ? null : (x, y) => 1 + (((x * 7 + y * 13) % 41) / 2.05) * (it % 3 === 1 ? 1 : ((x ^ y) & 1));
    // a window smaller than the world on odd runs: cells outside it may be open (leak)
    const m = it % 2 ? 9 : 0, wx = X0 + m, wy = Y0 + m, ww = W - 2 * m, wh = H - 2 * m;
    const inW = ([x, y]) => x >= m && y >= m && x < W - m && y < H - m;
    if (!inW(w.a) || !inW(w.b)) continue;
    const s = [X0 + w.a[0], Y0 + w.a[1]], t = [X0 + w.b[0], Y0 + w.b[1]];
    const out = (x, y) => x >= X0 && y >= Y0 && x < X0 + W && y < Y0 + H && open(x, y);
    const cap = it % 7 === 6 ? 300 : 2e6;
    const ref = refAstar(open, refWindow(wx, wy, ww, wh), s, t, cap, cost, out);
    const all = []; for (let y = wy; y < wy + wh; y += 3) for (let x = wx; x < wx + ww; x += 3) all.push([x, y]);
    const run = (sp, mm) => { const g = WR.astarSteps(open, sp, s, t, cap, cost, out, mm); for (;;) { const r = g.next(); if (r.done) return { ...r.value, sp }; } };
    const peekable = (sp) => Object.assign(sp, { peek: sp.idx });
    c.n++; if (ref.path) c.found++; else if (ref.capped) c.capped++; else c.none++; if (ref.leak) c.leak++;
    if (!same(ref, { ...WR.astar(open, WR.windowSpace(wx, wy, ww, wh), s, t, cap, cost, out), sp: WR.windowSpace(wx, wy, ww, wh) }, all)) c.flat_diff++;
    if (!same(ref, run(WR.windowSpace(wx, wy, ww, wh), mem), all)) c.kept_diff++;
    const pg = WR.pagedWindowSpace(wx, wy, ww, wh, 1e9), before = pagedMem.n, q = run(pg, pagedMem);
    if (pagedMem.n > before && before) c.grown++;
    // peek: closed cells without giving out pages
    if (!same(ref, { ...q, sp: { idx: pg.idx, peek: (x, y) => pg.idx(x, y) } }, all)) c.paged_diff++;
    // a paged window with too little state: the search says so, it never returns a path it did not finish
    const tiny = run(WR.pagedWindowSpace(wx, wy, ww, wh, 512), null);
    if (tiny.mem) { c.mem++; if (tiny.path || !tiny.capped) c.paged_diff++; }
    else if (!same(ref, { ...tiny, sp: tiny.sp }, [])) c.paged_diff++;
  }
  return c;
};
// the corridor space (blocks of 8 x 8 given out as the search reaches them) against the reference's
window.corridors = (seed, n) => {
  const c = { n: 0, found: 0, diff: 0, blocks_used: 0, blocks_all: 0, grid_diff: 0 };
  for (let it = 0; it < n; it++) {
    const W = 160 + ((it * 37) % 240), H = 120 + ((it * 53) % 200), w = world(seed + it, W, H);
    const open = (x, y) => x >= X0 && y >= Y0 && x < X0 + W && y < Y0 + H && w.g[(y - Y0) * W + (x - X0)] === 1;
    // a coarse path: the blocks under the straight line a - b, widened by 1 or 2 blocks
    const s = [X0 + w.a[0], Y0 + w.a[1]], t = [X0 + w.b[0], Y0 + w.b[1]], cp = [], widen = 1 + (it % 2);
    WR.walk((x, y) => { const l = cp[cp.length - 1]; if (!l || l[0] !== x >> 3 || l[1] !== y >> 3) cp.push([x >> 3, y >> 3]); return true; }, s, t);
    const list = new Map();
    for (const [x, y] of cp) for (let dy = -widen; dy <= widen; dy++) for (let dx = -widen; dx <= widen; dx++) list.set(`${x + dx},${y + dy}`, [x + dx, y + dy]);
    const cells = [...list.values()], G = WR.corridorGrid(cp, widen);
    let inG = 0; for (let k = 0; k < G.cid.length; k++) if (G.cid[k] !== -1) inG++;
    const sg = WR.corridorSpace(G);
    if (inG !== cells.length || G.count !== cells.length || !cells.every(([x, y]) => sg.has(x, y))) c.grid_diff++;
    const cost = it % 2 ? (x, y) => 1 + ((x * 7 + y * 13) % 41) / 2.05 : null, out = (x, y) => open(x, y);
    const ref = refAstar(open, refCorridor(cells), s, t, 2e6, cost, out);
    const q = WR.astar(open, sg, s, t, 2e6, cost, out), q2 = WR.astar(open, WR.corridorSpace(cells), s, t, 2e6, cost, out);
    c.n++; if (ref.path) c.found++;
    for (const r of [q, q2]) if (JSON.stringify(r.path) !== JSON.stringify(ref.path) || r.exp !== ref.exp || r.leak !== ref.leak) c.diff++;
    // the repair step's question, block by block: did the search expand a cell of this coarse cell?
    for (const [X, Y] of cells) {
      let a = false, b = false; const blk = sg.block(X, Y);
      for (let k = 0; k < 64; k++) { const i = ref.sp.idx(X * 8 + (k & 7), Y * 8 + (k >> 3)); if (ref.closed[i]) a = true; if (blk >= 0 && q.closed[blk * 64 + k]) b = true; }
      if (a !== b) c.diff++;
    }
    c.blocks_used += sg.pages(); c.blocks_all += cells.length;
  }
  return c;
};

// ---- whole legs on a procedural world: open water with walls every 300 cells, each with a gap at its top
const ORG = WR.globalCell(-78.5, 25.5, 14).map((v) => (v >> 11) << 11);
window.Wd = 3000; window.Hd = 1500;
const fine = (x, y) => { if (x < 0 || y < 0 || x > window.Wd || y > window.Hd) return 0;
  if (x % 300 > 280 && y % 600 > 60) return 0; return 40 + ((x * 7 + y * 13) % 40); };
function tile(z, x, y) {
  const t = new Uint8Array(2 * 65536);
  for (let j = 0; j < 256; j++) for (let i = 0; i < 256; i++) {
    const k = j * 256 + i, gx = x * 256 + i - (z === 14 ? ORG[0] : ORG[0] / 8), gy = y * 256 + j - (z === 14 ? ORG[1] : ORG[1] / 8);
    if (z === 14) { t[k] = fine(gx, gy); t[65536 + k] = 3; continue; }
    let m = 0; for (let b = 0; b < 8; b += 2) for (let a = 0; a < 8; a += 2) m = Math.max(m, fine(gx * 8 + a, gy * 8 + b));
    t[k] = m;
  }
  if (z === 14 || !window.CH) return t;
  // a channel plane (plane 4): 0 on the coarse cells of the lines window.CH (fine cells), far everywhere else
  const c = new Uint8Array(5 * 65536); c.set(t); c.fill(WR.CH_FAR, 4 * 65536);
  for (const [p, q] of window.CH) WR.walk((fx, fy) => {
    const i = (fx >> 3) + ORG[0] / 8 - x * 256, j = (fy >> 3) + ORG[1] / 8 - y * 256;
    if (i >= 0 && j >= 0 && i < 256 && j < 256) c[4 * 65536 + j * 256 + i] = 0; return true; }, p, q);
  return c;
}
const ll = (x, y) => WR.cellLonLat(ORG[0] + x + 0.5, ORG[1] + y + 0.5, 14);
// connector tiles (decision 0054): value v on the coarse cells of the lines window.CN = [lines, v] (fine cells)
// [lines, v, 1]: v on plane 1 (decision 0055 pilot, the imagery-traced pieces), plane 0 empty
function ctile(x, y) {
  if (!window.CN) return null;
  const [lines, v, pl] = window.CN, off = pl ? 65536 : 0, t = new Uint8Array(off + 65536); let any = false;
  for (const [p, q] of lines) WR.walk((fx, fy) => {
    const i = (fx >> 3) + ORG[0] / 8 - x * 256, j = (fy >> 3) + ORG[1] / 8 - y * 256;
    if (i >= 0 && j >= 0 && i < 256 && j < 256) { t[off + j * 256 + i] = v; any = true; } return true; }, p, q);
  return any ? t : null;
}
window.leg = async (a, b, opt, before, dims, lines, conn) => {
  [window.Wd, window.Hd] = dims || [3000, 1500]; window.CH = lines || null; window.CN = conn || null;
  const depth = new WR.Depth(async (z, x, y) => tile(z, x, y));
  if (conn) depth.connectors(async (z, x, y) => ctile(x, y));
  if (opt && 'pilot' in opt) depth.pilot = opt.pilot;          // the viewer's pilot switch (plan.setChannelnet)
  if (before) await WR.routeLeg(depth, ll(...before[0]), ll(...before[1]), 4, {});
  const held = depth.bytes;
  let err = null, r = null;
  try { r = await WR.routeLeg(depth, ll(...a), ll(...b), 4, opt || {}); } catch (e) { err = String(e); }
  if (!r) return { err };
  return { err, found: !!r.coords, coords: JSON.stringify(r.coords), reason: r.reason ?? null, limit: !!r.limit, mem: !!r.mem,
           pieces: r.pieces.length, peak: r.stats.mem_peak, conn: r.stats.conn ?? null, conn_exp: r.stats.conn_exp ?? 0,
           fallback: !!r.stats.fallback, red: r.shallow_km, cold: !!r.stats.cold_retry, band: !!r.stats.band, band_exp: r.stats.band_exp ?? 0, paged: r.stats.paged ?? 0, exp: [r.stats.coarse_exp, r.stats.fine_exp],
           pins: depth.pins, held, bytes: depth.bytes, tiles: depth.c.size, max: WR.MEM_MAX, cells: WR.SEARCH_CELLS, text: WR.MEM_REASON };
};
window.ready = true;
</script></body></html>"""


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))

        def handler(route):
            name = route.request.url.split("http://mem.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            return route.fulfill(status=404)

        pg.route("http://mem.local/**", handler)
        pg.goto("http://mem.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=30000)
        assert errors == [], errors
        yield pg, errors
        br.close()


# 1. The order of expansions is the reference's

def test_search_expands_as_the_reference_search_flat_paged_and_with_kept_arrays(page):
    """300 random windows (blobs, walls, costs that round in a Float32, capped searches, cells that leak out of the
    window): the reference search, the router's search over the flat window, over a paged window, and with the
    leg's arrays kept from the search before, give the same path, expansion count, capped and leak flags and the
    same closed cells. A paged window without enough state stops and says so."""
    pg, errors = page
    c = pg.evaluate("window.searches(2026, 300, 1 << 20)")
    assert errors == []
    assert c["flat_diff"] == 0 and c["paged_diff"] == 0 and c["kept_diff"] == 0, c
    assert c["n"] > 200 and c["found"] > 60 and c["none"] > 20 and c["capped"] > 5 and c["leak"] > 20, c
    assert c["mem"] > 50, c                           # the 512-cell paged windows ran out in many worlds


def test_corridor_space_gives_blocks_as_reached_and_searches_as_the_reference(page):
    """150 corridors round a straight coarse path: corridorGrid holds exactly the cells of the squares round the
    path cells; the search in the corridor space (from the grid, and from the list of cells) matches the reference
    (path, expansions, leak, and which coarse cells it expanded a cell of); it gives state only to the blocks it
    reached."""
    pg, errors = page
    c = pg.evaluate("window.corridors(77, 150)")
    assert errors == []
    assert c["grid_diff"] == 0 and c["diff"] == 0, c
    assert c["found"] > 30 and c["blocks_used"] < c["blocks_all"], c


# 2. Legs: the same route whatever the paging; over the ceiling a leg fails safe and says why

A, B = (20, 30), (2950, 1400)


def test_leg_is_the_same_with_paged_state(page):
    """A 73 km diagonal leg through 20 walls, its coarse window (717 k cells) searched through pages with state for
    600 k cells: the same route and the same expansions as with flat arrays under the ceiling, and as with no
    ceiling at all (opt.mem false), in less memory."""
    pg, errors = page
    a, b, dims = (20, 30), (5950, 5900), [6000, 6000]
    flat = pg.evaluate("([a, b, d]) => window.leg(a, b, { mem: false }, null, d)", [a, b, dims])
    std = pg.evaluate("([a, b, d]) => window.leg(a, b, {}, null, d)", [a, b, dims])
    paged = pg.evaluate("([a, b, d]) => window.leg(a, b, { searchCells: 600000 }, null, d)", [a, b, dims])
    assert errors == []
    assert flat["found"] and std["found"] and paged["found"], (flat, std, paged)
    assert std["coords"] == flat["coords"] == paged["coords"]
    assert std["exp"] == flat["exp"] == paged["exp"]
    assert std["paged"] == 0 and paged["paged"] >= 1, (std["paged"], paged["paged"])
    assert std["peak"] <= std["max"] and paged["peak"] < std["peak"], (std["peak"], paged["peak"])


def test_leg_over_the_ceiling_fails_safe_and_says_why(page):
    """With a ceiling below what the leg needs (its tiles alone are more), the leg returns no route, no part of
    one, limit and mem set and the text the planner shows; nothing is thrown, the tile cache is unpinned, and the
    bytes it held never passed the ceiling."""
    pg, errors = page
    for max_ in (1e6, 4e6, 8e6):
        r = pg.evaluate("([a, b, m]) => window.leg(a, b, { memMax: m })", [A, B, max_])
        assert errors == [] and r["err"] is None, r
        assert not r["found"] and r["coords"] == "null" and r["pieces"] == 0, r
        assert r["mem"] and r["limit"] and r["reason"] == r["text"] == "leg too long for this device: add a point between", r
        assert r["peak"] <= max_ and r["bytes"] <= max_ and r["pins"] == 0, r
    ok = pg.evaluate("([a, b]) => window.leg(a, b, {})", [A, B])
    assert ok["found"] and not ok["mem"] and ok["peak"] <= ok["max"], ok


def test_search_state_that_runs_out_fails_the_leg_safe(page):
    """State for too few cells (20 k a search): the paged search runs out, and the leg ends the same safe way."""
    pg, errors = page
    r = pg.evaluate("([a, b]) => window.leg(a, b, { searchCells: 20000 })", [A, B])
    assert errors == [] and r["err"] is None, r
    assert not r["found"] and r["mem"] and r["limit"] and r["pieces"] == 0 and r["pins"] == 0, r


def test_tiles_of_earlier_legs_go_before_a_leg_is_refused(page):
    """A leg that fits the ceiling on a cold cache also fits after another leg has left its tiles in the cache:
    over the ceiling with those tiles held, the leg runs once more from an empty cache, and the route is the cold
    one."""
    pg, errors = page
    cold = pg.evaluate("([a, b]) => window.leg(a, b, {})", [(20, 30), (1400, 700)])
    room = cold["peak"] + 5e5                           # less than the 1.7 MB the other leg leaves behind
    warm = pg.evaluate("([a, b, m, o]) => window.leg(a, b, { memMax: m }, o)",
                       [(20, 30), (1400, 700), room, [(1600, 800), (2950, 1400)]])
    assert errors == []
    assert cold["found"] and warm["found"] and warm["coords"] == cold["coords"], (cold, warm)
    assert warm["held"] > 1e6 and warm["cold"] and not cold["cold"] and warm["peak"] <= room, warm


# 4. Known-channel search (owner, 2026-12-06)
BAND_JS = """([gap, end]) => {
  // 40 x 20 coarse cells, all open but a wall at X = 20 with one hole at Y = 10; channel blocks on the row Y = 5,
  // X = 2 .. 14 and X = 26 .. 38 (two lines, one each side of the wall)
  const w = { cx0: 1000, cy0: 2000, cw: 40, ch: 20 };
  const open = (x, y) => !(x - 1000 === 20 && y - 2000 !== 10);
  const depth = { ch: (z, x, y) => (y - 2000 === 5 && ((x - 1000 >= 2 && x - 1000 <= 14) || (x - 1000 >= 26 && x - 1000 <= 38)) ? 0 : 9) };
  const m = WR.bandMask(depth, w, open, [1001, 2018], [1038, 2001], gap, end);
  const rows = []; for (let Y = 0; Y < 20; Y++) rows.push(Array.from(m.subarray(Y * 40, Y * 40 + 40), (v) => (v === 1 ? '#' : '.')).join(''));
  return rows;
}"""


def test_band_mask_is_the_water_round_channel_blocks_and_the_ends(page):
    """bandMask: open cells within `gap` steps of a channel block, counted through open cells only (a wall is not
    crossed), and the cells within `end` cells of either end point (the search asks open itself)."""
    pg, _ = page
    rows = pg.evaluate(BAND_JS, [3, 2])
    assert rows[5][2:15] == "#" * 13 and rows[5][26:39] == "#" * 13          # the channel blocks
    assert rows[2][0:18] == "#" * 18 and rows[8][0:18] == "#" * 18 and rows[1][5] == "." and rows[9][5] == "."
    assert rows[5][18] == "." and rows[5][20] == "." and rows[5][22] == "."  # 4 steps away; the wall; beyond it
    assert rows[18][1] == "#" and rows[16][1] == "#" and rows[18][3] == "#" and rows[15][1] == "."   # round a
    assert rows[1][38] == "#" and rows[12][38] == "."
    # a wider gap: the two lines join only through the hole in the wall at Y = 10, never across the wall
    rows = pg.evaluate(BAND_JS, [8, 0])
    assert rows[10][20] == "#" and all(rows[y][20] == "." for y in range(20) if y != 10)


# the walls' gaps lie at y % 600 <= 60: a line along y = 30 to the last column, then down it to the end point
LINE = [[[20, 30], [2950, 30]], [[2950, 30], [2950, 1400]]]
SMALL = {"coarseMaxExp": 4000, "bandGap": 2, "bandEnd": 3}


def test_known_channels_find_a_leg_the_open_search_gives_up_on(page):
    """A leg whose open coarse search hits its cap in both modes: with no channel cells in the pack it still ends
    "search limit reached" (the channel search finds nothing to follow); with a chain of channel lines between the
    ends it is found along them; opt.band = false gives the answer of before. No path over closed cells."""
    pg, errors = page
    a, b = (20, 30), (2950, 1400)
    js = "([a, b, o, l]) => window.leg(a, b, o, null, null, l)"
    none = pg.evaluate(js, [a, b, SMALL, None])
    off = pg.evaluate(js, [a, b, {**SMALL, "band": False}, LINE])
    on = pg.evaluate(js, [a, b, SMALL, LINE])
    assert errors == []
    assert not none["found"] and none["limit"] and none["band"] and "search limit" in none["reason"], none
    assert not off["found"] and off["limit"] and not off["band"] and off["reason"] == none["reason"], off
    assert on["found"] and on["band"] and 0 < on["band_exp"] <= 2 * 4000, on
    xs = pg.evaluate("""(c) => JSON.parse(c).map(([lo, la]) => { const g = WR.globalCell(lo, la, 14);
        const o = WR.globalCell(-78.5, 25.5, 14).map((v) => (v >> 11) << 11); return [g[0] - o[0], g[1] - o[1]]; })""",
                     on["coords"])
    for (x0, y0), (x1, y1) in zip(xs, xs[1:]):       # every drawn segment over open cells only
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        for k in range(n + 1):
            x, y = round(x0 + (x1 - x0) * k / n), round(y0 + (y1 - y0) * k / n)
            assert not (x % 300 > 280 and y % 600 > 60), (x, y)
            assert y < 70 or not 400 < x < 2800, (x, y)   # it ran along the line, through the gaps at the top


def test_a_leg_the_open_search_finds_is_not_searched_along_channels(page):
    """Channel lines in the pack change no leg the open search finds: the known-channel search does not run."""
    pg, errors = page
    r = pg.evaluate("([a, b, l]) => window.leg(a, b, {}, null, null, l)", [(20, 30), (2950, 1400), LINE])
    assert errors == [] and r["found"] and not r["band"] and r["band_exp"] == 0, r


def test_ceiling_constants():
    """The documented figures (decision 0053; owner item 27, 2026-12-06: "200 MB now"): 200 MB a leg, state for 6 M
    cells a search at 14 bytes a cell."""
    src = (VIEWER / "waterrouting.js").read_text(encoding="utf-8")
    assert "export const MEM_MAX = 200e6, SEARCH_CELLS = 6e6, SEARCH_BYTES = 14, PAGED_START = 1 << 20;" in src


# 5. Connectors (decision 0054, owner items 28 and 30)
CONN_JS = """() => {
  // 30 x 12 coarse cells; connector cells (value 20) on row 3 from X = 2 to 27 and (value 9) on row 8
  const w = { cx0: 1000, cy0: 2000, cw: 30, ch: 12 };
  const depth = { cn: (x, y) => { const X = x - 1000, Y = y - 2000; return Y === 3 && X >= 2 && X <= 27 ? 20 : Y === 8 ? 9 : 0; } };
  const rows = (m) => { const r = []; for (let Y = 0; Y < 12; Y++) r.push(Array.from(m.subarray(Y * 30, Y * 30 + 30), (v) => (v ? '#' : '.')).join('')); return r; };
  return { at13: rows(WR.connMask(depth, w, 13, [1001, 2010], [1028, 2001], 1)), at7: rows(WR.connMask(depth, w, 7, [1001, 2010], [1028, 2001], 0)) };
}"""


def test_connector_mask_is_the_connectors_at_the_slider_and_the_ends(page):
    """connMask: the coarse cells whose connector least depth is at least the slider's need, and the end discs; a
    connector shallower than the slider is not in it."""
    pg, errors = page
    r = pg.evaluate(CONN_JS)
    assert errors == []
    a = r["at13"]
    assert a[3][2:28] == "#" * 26 and a[3][1] == "." and a[3][28] == "."
    assert a[8] == "." * 30                                   # the 9 dm connector is out
    assert a[10][1] == "#" and a[9][1] == "#" and a[10][2] == "#" and a[11][1] == "#" and a[10][3] == "."
    assert r["at7"][8] == "#" * 30 and r["at7"][3][2:28] == "#" * 26


def test_connectors_find_a_leg_the_open_search_gives_up_on(page):
    """A leg whose open search hits its caps: with a connector line between the ends (value over the slider) it is
    found along it, deep, before any least-shallow or channel search; with the connector under the slider, or with
    opt.connectors = false, the answer is the one of before. Never over closed cells."""
    pg, errors = page
    a, b = (20, 30), (2950, 1400)
    js = "([a, b, o, c]) => window.leg(a, b, o, null, null, null, c)"
    small = {"coarseMaxExp": 4000, "bandGap": 2, "bandEnd": 3, "connEnd": 3}
    none = pg.evaluate(js, [a, b, small, None])
    deep = pg.evaluate(js, [a, b, small, [LINE, 40]])
    under = pg.evaluate(js, [a, b, small, [LINE, 12]])
    off = pg.evaluate(js, [a, b, {**small, "connectors": False}, [LINE, 40]])
    assert errors == []
    assert not none["found"] and none["limit"] and none["conn"] is None, none
    assert deep["found"] and deep["conn"] == "found" and not deep["fallback"] and not deep["band"], deep
    assert deep["red"] == 0 and 0 < deep["conn_exp"] <= 2 * 4000, deep
    for r in (under, off):
        assert {k: r[k] for k in ("found", "reason", "limit", "coords")} == {k: none[k] for k in ("found", "reason", "limit", "coords")}, r
    assert under["conn"] == "tried" and off["conn"] is None
    xs = pg.evaluate("""(c) => JSON.parse(c).map(([lo, la]) => { const g = WR.globalCell(lo, la, 14);
        const o = WR.globalCell(-78.5, 25.5, 14).map((v) => (v >> 11) << 11); return [g[0] - o[0], g[1] - o[1]]; })""",
                     deep["coords"])
    for (x0, y0), (x1, y1) in zip(xs, xs[1:]):
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        for k in range(n + 1):
            x, y = round(x0 + (x1 - x0) * k / n), round(y0 + (y1 - y0) * k / n)
            assert not (x % 300 > 280 and y % 600 > 60), (x, y)


def test_a_failed_connector_search_leaves_the_leg_as_before(page):
    """The connector phase is kept apart: a connector search that passes the ceiling or finds nothing drops what it
    loaded, and the leg then comes out exactly as without connectors (same route or answer, same tiles held)."""
    pg, errors = page
    a, b = (20, 30), (2950, 1400)
    js = "([a, b, o, c]) => window.leg(a, b, o, null, null, null, c)"
    small = {"coarseMaxExp": 4000, "bandGap": 2, "bandEnd": 3, "connEnd": 3}
    base = pg.evaluate(js, [a, b, {**small, "connectors": False}, [LINE, 40]])
    # a connector that leads nowhere near b: the coarse search along it cannot reach b's disc. Zones off: with them on
    # the open search reads the connector tiles for their zone plane (0055 amendment), which is not the phase's residue
    lost = pg.evaluate(js, [a, b, {**small, "zones": False}, [[[[20, 30], [900, 30]]], 40]])
    assert errors == []
    assert lost["conn"] == "tried"
    assert {k: lost[k] for k in ("found", "reason", "coords", "tiles", "bytes")} == {k: base[k] for k in ("found", "reason", "coords", "tiles", "bytes")}, (lost, base)


def test_connector_search_over_the_ceiling_with_earlier_tiles_held_routes_as_cold(page):
    """A connector search that passes the ceiling only because tiles of an earlier leg are held: the leg is searched
    once more from an empty cache (as decision 0053 does for the other searches), so it comes out as it does cold.
    Before (pg-run #259 bench, Bimini -> Andros Town at 3 ft after a Bimini - Chub Cay leg) it fell back to the old
    route with red, while the same leg cold went along the connectors with none."""
    pg, errors = page
    a, b = (20, 30), (2950, 1400)
    js = "([a, b, o, c, before]) => window.leg(a, b, o, before, null, null, c)"
    small = {"coarseMaxExp": 4000, "bandGap": 2, "bandEnd": 3, "connEnd": 3, "memKeep": 1e12}
    before = [[20, 1400], [900, 1400]]
    cold = pg.evaluate(js, [a, b, small, [LINE, 40], None])
    warm = pg.evaluate(js, [a, b, small, [LINE, 40], before])
    assert cold["found"] and cold["conn"] == "found" and warm["held"] > 0, (cold, warm)
    # a ceiling the leg fits cold, but not with the earlier leg's tiles on top
    tight = pg.evaluate(js, [a, b, {**small, "memMax": cold["peak"] + warm["held"] / 4}, [LINE, 40], before])
    assert errors == []
    assert tight["cold"] and tight["conn"] == "found" and tight["coords"] == cold["coords"], tight


def test_tiles_of_earlier_legs_are_trimmed_to_mem_keep_before_a_leg(page):
    """MEM_KEEP (pg-run #259): before a leg the cache drops its least recently loaded tiles until at most MEM_KEEP
    bytes are held (they count against the leg's ceiling); the route is the one it is cold."""
    pg, errors = page
    r = pg.evaluate("""async () => {
      const d = new WR.Depth(async (z, x, y) => new Uint8Array(65536));
      await d.load(14, [[1, 1], [2, 1], [3, 1], [4, 1]]);
      const before = d.bytes; d.trimBytes(2 * 65536);
      return { keep: WR.MEM_KEEP, before, after: d.bytes, keys: [...d.c.keys()] };
    }""")
    assert errors == []
    assert r["keep"] == 40e6 and r["before"] == 4 * 65536 and r["after"] == 2 * 65536
    assert r["keys"] == ["14/3/1", "14/4/1"]                      # the most recently loaded stay
    a, b = (20, 30), (2950, 1400)
    js = "([a, b, o, before]) => window.leg(a, b, o, before)"
    cold = pg.evaluate(js, [a, b, {}, None])
    warm = pg.evaluate(js, [a, b, {"memKeep": 1e6}, [[20, 1400], [900, 1400]]])
    assert warm["held"] > 1e6 and warm["coords"] == cold["coords"] and warm["found"] == cold["found"], (warm, cold)


# 6. Imagery-traced pieces (decision 0055, PILOT LIVE 2026-12-07): connectors plane 1, read only with the pilot on
def test_depth_cn_reads_plane_1_only_with_the_pilot_on(page):
    """Depth.cn: a one-plane tile gives plane 0 whatever the switch; a two-plane tile gives the larger of the two
    planes with the pilot on (the default) and plane 0 alone with it off."""
    pg, errors = page
    r = pg.evaluate("""() => {
      const d = new WR.Depth(async () => null), T = 256;
      const one = new Uint8Array(T * T), two = new Uint8Array(2 * T * T);
      one[5] = 13; two[5] = 13; two[T * T + 5] = 31; two[T * T + 6] = 19;
      d.c.set('c/0/0', one); d.c.set('c/1/0', two);
      const read = () => [d.cn(5, 0), d.cn(256 + 5, 0), d.cn(256 + 6, 0), d.cn(256 + 7, 0)];
      const on = read(); const dflt = d.pilot; d.pilot = false; d.ck = -1; const off = read();
      return { on, off, dflt };
    }""")
    assert errors == []
    assert r["dflt"] is True
    assert r["on"] == [13, 31, 19, 0], r
    assert r["off"] == [13, 13, 0, 0], r


def test_traced_pieces_route_with_the_pilot_on_and_not_off(page):
    """The leg of test_connectors_find_a_leg_the_open_search_gives_up_on with the line on plane 1 only: found along it
    (deep, no red) with the pilot on; with it off the answer is the one without connectors."""
    pg, errors = page
    a, b = (20, 30), (2950, 1400)
    js = "([a, b, o, c]) => window.leg(a, b, o, null, null, null, c)"
    small = {"coarseMaxExp": 4000, "bandGap": 2, "bandEnd": 3, "connEnd": 3}
    none = pg.evaluate(js, [a, b, small, None])
    on = pg.evaluate(js, [a, b, small, [LINE, 40, 1]])
    off = pg.evaluate(js, [a, b, {**small, "pilot": False}, [LINE, 40, 1]])
    assert errors == []
    assert on["found"] and on["conn"] == "found" and on["red"] == 0 and not on["fallback"], on
    keys = ("found", "reason", "limit", "coords")
    assert {k: off[k] for k in keys} == {k: none[k] for k in keys}, off
    assert off["conn"] == "tried"
