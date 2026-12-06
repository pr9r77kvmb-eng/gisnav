"""Water-search fixes of the router review (2026-12-05; reports router-verify-opus / -fable, fix batch B): the viewer's
water router (src/gisnav/viewer/waterrouting.js) in Playwright Chromium on the reviews' procedural worlds. Each world
is a function of the fine cell, relative to an origin that straddles z14 and z11 tile edges; the coarse level is the
deepest of each 8 x 8 block, as the pipeline builds it. Every route is audited cell by cell under the drawn line."""
import mimetypes

import pytest

from gisnav import paths

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
const ORG0 = (lat) => { const o = WR.globalCell(-78.5, lat, 14).map((v) => (v >> 11) << 11); o[0] += 1000; o[1] += 700; return o; };
// fine(x, y) -> value, origin-relative; uniform: every 8 x 8 block holds one value (the coarse tile reads one cell)
function makeDepth(fine, ORG, uniform) {
  const val = (gx, gy) => fine(gx - ORG[0], gy - ORG[1]);
  return new WR.Depth(async (z, x, y) => {
    const t = new Uint8Array(2 * 65536);
    for (let j = 0; j < 256; j++) for (let i = 0; i < 256; i++) {
      const k = j * 256 + i;
      if (z === 14) { t[k] = val(x * 256 + i, y * 256 + j); continue; }
      const X = (x * 256 + i) * 8, Y = (y * 256 + j) * 8;
      if (uniform) { t[k] = val(X, Y); continue; }
      let m = -1;
      for (let b = 0; b < 8; b++) for (let a = 0; a < 8; a++) { const v = val(X + a, Y + b); if (v !== 255 && v > m) m = v; }
      t[k] = m < 0 ? 255 : m;
    }
    return t;
  });
}
const blocks = (f) => (x, y) => f(x >> 3, y >> 3);     // a world given per coarse block
// name: {fine, a, b (fine cells), d (ft), uniform, lat}
const WORLDS = {
  // Fable e2: a 124.5 km leg; the end sits in a deep pocket behind a shallow ring 2 coarse cells wide
  cap_ring: { uniform: true, a: [804, 804], b: [12804, 8804], d: 4, fine: blocks((X, Y) => {
    if (X < 0 || X > 1700 || Y < 0 || Y > 1200) return 0;
    const r = Math.max(Math.abs(X - 1600), Math.abs(Y - 1100)); return r >= 6 && r < 8 ? 5 : 30; }) },
  // Opus exp_cap_trace: a 128 km leg; a big deep basin round the start that does not reach the deep end pocket
  cap_basin: { uniform: true, a: [804, 804], b: [11284, 11284], d: 4, fine: blocks((X, Y) => {
    if (Math.abs(X - 1410) < 20 && Math.abs(Y - 1410) < 20) return 100;
    return X >= 50 && X < 1050 && Y >= 50 && Y < 1050 ? 100 : 5; }) },
  // two deep basins with land between them: the coarse search ends inside its first window
  island: { a: [100, 100], b: [500, 100], d: 4, fine: (x, y) => (y >= 50 && y <= 150 && ((x >= 50 && x <= 150) || (x >= 450 && x <= 550)) ? 60 : 0) },
  // 6 m water everywhere; the start sits inside a one-cell ring of land (36 cells across) that the coarse level
  // cannot see
  ring: { a: [100, 100], b: [500, 100], d: 4, fine: (x, y) => (Math.max(Math.abs(x - 100), Math.abs(y - 100)) === 18 ? 0 : 60) },
  // Opus exp_snap, with a spit that ends: the tap is on a 3 ft flat; 20 cells east, across a land spit 2 coarse
  // cells wide and 500 cells long, lies 12 ft water; the flat joins it round the spit's ends
  spit_snap: { a: [4, 300], b: [300, 300], d: 4, fine: (x, y) => (x >= 24 ? 37 : x >= 8 && Math.abs(y - 300) <= 250 ? 0 : 10) },
  // the same spit in 12 ft water; the tap is in a 3 ft pocket against it, whose 12 ft edge is 40 cells west (farther
  // than the water across the spit)
  spit_near: { a: [4, 300], b: [300, 300], d: 4, fine: (x, y) => (x >= 8 && x < 24 && Math.abs(y - 300) <= 250 ? 0
    : x > -36 && x < 8 && Math.abs(y - 300) <= 100 ? 10 : 37) },
  // a tap on land: the plain nearest cell
  land_tap: { a: [10, 300], b: [300, 300], d: 4, fine: (x, y) => (x >= 24 ? 37 : x >= 8 && Math.abs(y - 300) <= 250 ? 0 : 10) },
  // Opus exp_window2 / exp_bar: 12 m water, a wall one cell wide (land, or a bar charted 1.6 ft) across the line,
  // 5.5 and 11.1 km long, the end points 40 cells either side; wall3_*: the same land wall in 3 ft water
  wall_5: { a: [364, 1000], b: [444, 1000], d: 4, fine: (x, y) => (x === 404 && Math.abs(y - 1000) <= 320 ? 0 : 120) },
  wall_11: { a: [364, 1000], b: [444, 1000], d: 4, fine: (x, y) => (x === 404 && Math.abs(y - 1000) <= 640 ? 0 : 120) },
  bar_5: { a: [364, 1000], b: [444, 1000], d: 4, fine: (x, y) => (x === 404 && Math.abs(y - 1000) <= 320 ? 5 : 120) },
  bar_11: { a: [364, 1000], b: [444, 1000], d: 4, fine: (x, y) => (x === 404 && Math.abs(y - 1000) <= 640 ? 5 : 120) },
  wall3_5: { a: [364, 1000], b: [444, 1000], d: 4, fine: (x, y) => (x === 404 && Math.abs(y - 1000) <= 320 ? 0 : 10) },
  // Fable e1 / e1b: two deep basins; between them a flat of 5 dm cells with one 30 dm cell per 8 x 8 block (open on
  // the coarse level), and a deep channel 300 cells south of the line (Fable: 200; 300 is beyond the widest
  // corridor step), without and with a 2-cell bar
  speck: { a: [100, 300], b: [1100, 300], d: 4, fine: (x, y) => speck(x, y, false) },
  speck_bar: { a: [100, 300], b: [1100, 300], d: 4, fine: (x, y) => speck(x, y, true) },
  // Fable e4: two points 2.07 km apart across a spit 3 coarse cells wide that ends 17.3 km east of them
  spit_17: { uniform: true, a: [2404, 1604], b: [2404, 1844], d: 4, fine: blocks((X, Y) => (X < 0 || X > 900 || Y < 0 || Y > 500 ? 0
    : Y >= 214 && Y <= 216 && X < 550 ? 0 : 30)) },
  // Opus exp_window2: a land wall 2 coarse cells thick reaching 14.6 km either side of the line
  wall_thick: { uniform: true, a: [360, 4000], b: [456, 4000], d: 4, fine: (x, y) => (x >= 400 && x < 416 && y >= 4000 - 1680 && y < 4000 + 1680 ? 0 : 120) },
  // a tap on land, water from W cells east of it: at lat 48.5 (salish-cascades) a cell is 6.33 m, at 25.5 8.62 m
  lat48_in: { lat: 48.5, a: [0, 300], b: [300, 300], d: 4, fine: (x) => (x >= 70 ? 60 : 0) },
  lat48_out: { lat: 48.5, a: [0, 300], b: [300, 300], d: 4, fine: (x) => (x >= 85 ? 60 : 0) },
  lat25_in: { a: [0, 300], b: [300, 300], d: 4, fine: (x) => (x >= 60 ? 60 : 0) },
  lat25_out: { a: [0, 300], b: [300, 300], d: 4, fine: (x) => (x >= 62 ? 60 : 0) },
};
window.latCells = (lat) => WR.latCells(lat);
function speck(x, y, bar) {
  if (x < 0 || x > 1200 || y < 0 || y > 700) return 0;
  if (x < 300 || x > 900) return 30;
  if (y >= 600 && y <= 640) return bar && (x === 600 || x === 601) ? 5 : 30;
  if (y > 640 || (y > 540 && y < 600)) return 0;
  return (x & 7) === 3 && (y & 7) === 3 ? 30 : 5;
}
window.nearest = (cells, r) => WR.nearest((x, y) => cells.some(([a, b]) => a === x && b === y), [0, 0], r);
window.leg = async (name, opt) => {
  const w = WORLDS[name], ORG = ORG0(w.lat ?? 25.5), depth = makeDepth(w.fine, ORG, w.uniform);
  const ll = ([x, y]) => WR.cellLonLat(ORG[0] + x + 0.5, ORG[1] + y + 0.5, 14);
  const rel = (c) => { const g = WR.globalCell(c[0], c[1], 14); return [g[0] - ORG[0], g[1] - ORG[1]]; };
  const a = ll(w.a), b = ll(w.b), nd = WR.need(w.d);
  const r = await WR.routeLeg(depth, a, b, w.d, opt || {});
  // audit: every cell under the drawn pieces (deep pieces: >= need; red pieces: charted water)
  let bad = 0, red = 0;
  for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++) {
    WR.walk((x, y) => { const v = w.fine(x, y); if (v === 255 || v < 1 || (!p.shallow && v < nd)) bad++; if (v < nd) red++; return true; },
            rel(p.coords[i - 1]), rel(p.coords[i]));
  }
  const st = {}; for (const [k, v] of Object.entries(r.stats)) if (typeof v !== 'object' || k === 'coarse_caps' || k === 'snap_cells') st[k] = v;
  return { found: !!r.coords, reason: r.reason ?? null, limit: r.limit ?? null, fallback: !!r.stats.fallback, km: r.coords ? WR.lineKm(r.coords) : 0,
           straight_km: WR.lineKm([a, b]), shallow_km: r.shallow_km, bad, red_cells: red, stats: st,
           first: r.coords ? rel(r.coords[0]) : null, last: r.coords ? rel(r.coords[r.coords.length - 1]) : null,
           cap: WR.coarseCap(WR.lineKm([a, b])), cap_first: WR.coarseCapFirst(WR.lineKm([a, b])), cap_long: WR.COARSE_EXP_LONG };
};
// Random small worlds (900 x 600 cells: blobs of land, 2 ft and deep water, one-cell walls with and without a gap,
// speckled shoals) against a flood fill of the whole world with the search's moves. Counts what the router got wrong.
window.fuzz = async (seed0, n, opt) => {
  let seed = seed0; const rnd = () => (seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296;
  const W = 900, H = 600, ORG = ORG0(25.5);
  const c = { legs: 0, deep: 0, red: 0, none: 0, bad: 0, deep_missed: 0, deep_false: 0, deep_unproved: 0, false_proof: 0,
              water_missed: 0, red_false: 0, none_unproved: 0, flood: 0, met: 0 };
  for (let it = 0; it < n; it++) {
    const g = new Uint8Array(W * H).fill(it % 4 === 3 ? 10 : 40);
    for (let k = 20 + (rnd() * 60 | 0); k > 0; k--) {
      const bx = rnd() * W, by = rnd() * H, br = 10 + rnd() * 70, bv = rnd() < 0.3 ? 0 : rnd() < 0.7 ? 6 : 40;
      for (let y = Math.max(0, by - br | 0); y < Math.min(H, by + br); y++) for (let x = Math.max(0, bx - br | 0); x < Math.min(W, bx + br); x++)
        if ((x - bx) ** 2 + (y - by) ** 2 < br * br) g[y * W + x] = bv;
    }
    for (let k = 0; k < 6; k++) {
      const vert = rnd() < 0.5, p = (rnd() * (vert ? W : H)) | 0, a0 = (rnd() * 300) | 0, len = 100 + (rnd() * 500 | 0);
      const v = rnd() < 0.6 ? 0 : 6, gap = rnd() < 0.3 ? a0 + (rnd() * len | 0) : -9;
      for (let q = a0; q < a0 + len; q++) { if (Math.abs(q - gap) < 2) continue; const x = vert ? p : q, y = vert ? q : p; if (x < W && y < H) g[y * W + x] = v; }
    }
    if (it % 3 === 0) for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (g[y * W + x] === 6 && ((x * 73856093) ^ (y * 19349663)) % 13 === 0) g[y * W + x] = 30;
    const fine = (x, y) => (x < 0 || x >= W || y < 0 || y >= H ? 255 : g[y * W + x]);
    const d = [3, 4, 6][it % 3], nd = WR.need(d);
    const pa = [20 + (rnd() * 300 | 0), 20 + (rnd() * 560 | 0)], pb = [580 + (rnd() * 300 | 0), 20 + (rnd() * 560 | 0)];
    const ll = ([x, y]) => WR.cellLonLat(ORG[0] + x + 0.5, ORG[1] + y + 0.5, 14);
    const rel = (q) => { const o = WR.globalCell(q[0], q[1], 14); return [o[0] - ORG[0], o[1] - ORG[1]]; };
    const r = await WR.routeLeg(makeDepth(fine, ORG, false), ll(pa), ll(pb), d, opt || {});
    const deep = (x, y) => { const v = fine(x, y); return v !== 255 && v >= nd; }, water = (x, y) => { const v = fine(x, y); return v !== 255 && v >= 1; };
    const joined = (ok, s, t) => {                 // the truth: a flood fill of the whole world
      const seen = new Uint8Array(W * H), q = [s[0], s[1]]; seen[s[1] * W + s[0]] = 1;
      while (q.length) {
        const y = q.pop(), x = q.pop(); if (x === t[0] && y === t[1]) return true;
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          if (!dx && !dy) continue; const nx = x + dx, ny = y + dy;
          if (!ok(nx, ny) || seen[ny * W + nx]) continue; if (dx && dy && !(ok(nx, y) && ok(x, ny))) continue;
          seen[ny * W + nx] = 1; q.push(nx, ny);
        }
      }
      return false;
    };
    const sn = WR.latCells(25.5).sn;
    const fa = WR.snap(deep, water, pa, sn), fb = WR.snap(deep, water, pb, sn), sa = WR.snap(water, water, pa, sn), sb = WR.snap(water, water, pb, sn);
    const tDeep = !!(fa && fb) && joined(deep, fa, fb), tWater = !!(sa && sb) && joined(water, sa, sb), st = r.stats;
    c.legs++; if (st.flood) c.flood++; if (st.flood === 'met') c.met++;
    for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++) {
      WR.walk((x, y) => { const v = fine(x, y); if (v === 255 || v < 1 || (!p.shallow && v < nd)) c.bad++; return true; }, rel(p.coords[i - 1]), rel(p.coords[i]));
    }
    if (r.coords && !st.fallback) { c.deep++; if (!tDeep) c.deep_false++; continue; }
    if (tDeep) c.deep_missed++;
    if (fa && fb) { if (tDeep && st.deep_proof) c.false_proof++; if (!tDeep && !st.deep_proof) c.deep_unproved++; }
    if (r.coords) { c.red++; if (!tWater) c.red_false++; continue; }
    c.none++;
    if (tWater) { c.water_missed++; if (!r.limit) c.false_proof++; } else if (sa && sb && r.limit) c.none_unproved++;
  }
  return c;
};
window.ready = true;
</script></body></html>"""


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://ws.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://ws.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://ws.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg, errors
        br.close()


def _leg(page, name, opt=None):
    pg, errors = page
    r = pg.evaluate("([n, o]) => window.leg(n, o)", [name, opt or {}])
    assert errors == []
    assert r["bad"] == 0
    return r


# 1. Cap state per search mode (Opus 5, Fable 2)

def test_least_shallow_search_keeps_the_scaled_cap_after_a_capped_deep_search(page):
    """Fable e2: 124.5 km, scaled cap 726 k. The deep coarse search hits its cap in both windows; the least-shallow
    coarse search needs 672 k. With one cap counter for the leg it got 500 k and the leg was 'no passage through
    charted water'; with a counter per mode it is found (131.1 km, 0.15 km red)."""
    r = _leg(page, "cap_ring")
    assert 124 < r["straight_km"] < 125 and 7.2e5 < r["cap"] < 7.3e5
    assert r["found"] and r["fallback"]
    assert 130 < r["km"] < 133 and 0 < r["shallow_km"] < 0.3
    # the deep search hits its cap in the first window and stops there (a capped search is not repeated in a wider
    # window, item 4); the least-shallow search starts at the scaled cap again and finds the route. Each mode's first
    # search may run on to the first-search cap (owner item 26: 858 k at 124.5 km)
    assert r["cap_first"] > r["cap"]
    assert r["stats"]["coarse_caps"] == [r["cap_first"], r["cap_first"]] and r["stats"]["coarse_capped"] == 1
    r = _leg(page, "cap_ring", {"capSkip": False})
    assert r["found"] and r["stats"]["coarse_caps"] == [r["cap_first"], r["cap_long"], r["cap_first"]]


def test_each_mode_starts_at_the_scaled_cap(page):
    """Opus exp_cap_trace: 128 km, every coarse search hits its cap. The caps used were scaled, 500 k, 500 k, 500 k;
    now each mode gets the scaled cap once, then 500 k. With the defaults a capped search is not repeated in a wider
    window (item 4): one scaled search per mode."""
    r = _leg(page, "cap_basin", {"capSkip": False})
    assert 127 < r["straight_km"] < 129
    assert not r["found"]
    assert r["stats"]["coarse_caps"] == [r["cap_first"], r["cap_long"], r["cap_first"], r["cap_long"]]
    assert r["stats"]["coarse_capped"] == 4
    r = _leg(page, "cap_basin")
    assert not r["found"] and r["stats"]["coarse_caps"] == [r["cap_first"], r["cap_first"]]


def test_first_search_runs_on_to_the_first_search_cap(page):
    """Owner item 26 (2026-12-06): each mode's first coarse search (first window, nothing closed) may run on to
    coarseMaxExpFirst; the other coarse searches keep coarseMaxExp. cap_ring's least-shallow coarse search needs
    672 k: with 500 k it gives up, with 500 k and 800 k for the first search it finds the route."""
    r = _leg(page, "cap_ring", {"coarseMaxExp": 5e5})
    assert not r["found"] and r["reason"] == "search limit reached"
    r = _leg(page, "cap_ring", {"coarseMaxExp": 5e5, "coarseMaxExpFirst": 8e5})
    assert r["found"] and r["fallback"] and 130 < r["km"] < 133
    assert r["stats"]["coarse_caps"] == [8e5, 8e5] and r["stats"]["coarse_capped"] == 1


def test_first_search_past_the_normal_cap_that_leaves_its_window_counts_as_capped(page):
    """A first search that ran past coarseMaxExp and left its window without a path stops the mode as a capped one
    does (no wider window), so a long leg with no route costs at most the first-search cap per mode. spit_17's route
    lies outside the first two windows: with a 2 k cap and 1 M for the first search, one search per mode, as with 2 k
    alone."""
    r = _leg(page, "spit_17", {"coarseMaxExp": 2e3, "coarseMaxExpFirst": 1e6})
    assert not r["found"] and r["reason"] == "search limit reached"
    assert r["stats"]["coarse_caps"] == [1e6, 1e6] and r["stats"]["coarse_capped"] == 2
    assert 4e3 < r["stats"]["coarse_exp"] < 1e5
    assert _leg(page, "spit_17", {"coarseMaxExp": 2e3})["stats"]["coarse_caps"] == [2e3, 2e3]


# 2. "No passage" only with a proof; otherwise "search limit reached" (Opus 5, Fable 6)

def test_no_passage_is_said_when_the_coarse_search_proves_it(page):
    """Two basins with land between: the coarse level (an optimistic copy of the fine one) has no route and its search
    ended inside the first window, so nothing wider is searched: one coarse search per mode."""
    r = _leg(page, "island")
    assert not r["found"] and r["reason"] == "no passage through charted water" and r["limit"] is False
    assert r["stats"]["proof"] == "coarse" and r["stats"]["deep_proof"] == "coarse"
    assert len(r["stats"]["coarse_caps"]) == 2
    r = _leg(page, "island", {"fallback": False})
    assert r["reason"] == "no passage at 4 ft" and r["limit"] is False


def test_no_passage_is_said_when_the_fine_search_proves_it(page):
    """A one-cell ring of land round the start, invisible on the coarse level: the fine search fills the ring without
    meeting the corridor's edge."""
    r = _leg(page, "ring")
    assert not r["found"] and r["reason"] == "no passage through charted water" and r["limit"] is False
    assert r["stats"]["proof"] == "start" and r["stats"]["deep_proof"] == "start"


def test_a_search_that_gave_up_says_search_limit_reached(page):
    """Opus exp_cap_trace again: every coarse search hits its cap, nothing is proved. The reason was 'no passage
    through charted water', the same words as a proof."""
    r = _leg(page, "cap_basin")
    assert not r["found"] and r["reason"] == "search limit reached" and r["limit"] is True
    assert r["stats"].get("proof") is None
    r = _leg(page, "cap_basin", {"fallback": False})
    assert r["reason"] == "search limit reached at 4 ft" and r["limit"] is True


# 3. End point snap by connectivity; the true nearest cell (Opus 6, both reports)

def test_snap_stays_in_the_taps_own_water(page):
    """Opus exp_snap: a tap on a 3 ft flat, 4 ft water 20 cells away across a land spit. The route started across the
    spit (found, no red, a connector over land). Now the 4 ft search has no start within reach of the tap and the leg
    is the least-shallow route from the tap itself: red round the end of the spit (250 cells, about 2.2 km)."""
    r = _leg(page, "spit_snap")
    assert r["found"] and r["fallback"]
    assert r["first"] == [4, 300]
    assert 2.0 < r["shallow_km"] < 2.6
    r = _leg(page, "spit_snap", {"fallback": False})
    assert not r["found"] and r["reason"] == "no water at 4 ft within 500 m of start" and r["limit"] is False


def test_snap_takes_the_nearest_deep_cell_the_tap_can_reach(page):
    """4 ft water 40 cells west on the tap's own side and 20 cells east across the spit: the start is the west one,
    and the route goes round the spit in 4 ft water."""
    r = _leg(page, "spit_near", {"fallback": False})
    assert r["found"] and r["first"] == [-36, 300] and r["red_cells"] == 0


def test_a_tap_on_land_snaps_to_the_plain_nearest_cell(page):
    r = _leg(page, "land_tap", {"fallback": False})
    assert r["found"] and r["first"] == [24, 300]


def test_nearest_cell_is_the_nearest_within_a_disc(page):
    """Both reports: the first square ring with an open cell gave (5, 5), 7.07 cells away, although (0, 6) is at 6.
    The radius is a distance, not a square: (45, 45) is 63.6 cells away, outside 58."""
    pg, _ = page
    assert pg.evaluate("window.nearest([[5, 5], [0, 6]], 58)") == [0, 6]
    assert pg.evaluate("window.nearest([[45, 45]], 58)") is None
    assert pg.evaluate("window.nearest([[41, 41]], 58)") == [41, 41]


# 4. Coarse-level blind spots (Opus 1-2, Fable 1 and 6)

CELL_KM = 0.00863                                     # fine cell at the worlds' latitude (25.4)


@pytest.mark.parametrize("name, wall_km", [("wall_5", 5.5), ("wall_11", 11.1)])
def test_thin_land_wall_is_rounded(page, name, wall_km):
    """Opus finding 1: a land wall one cell wide is invisible on the coarse level; 4 repairs and widening to 27
    coarse cells reach about 2 km, so 5.5 and 11.1 km walls gave 'no passage through charted water'. The two-ended
    fine flood fill finds that the ends connect and the route goes round the wall's end in deep water."""
    r = _leg(page, name)
    assert r["found"] and not r["fallback"] and r["red_cells"] == 0
    assert wall_km - 0.1 < r["km"] < wall_km + 0.4
    assert r["stats"]["flood"] == "met"
    old = _leg(page, name, {"flood": False})
    assert not old["found"] and old["reason"] == "search limit reached"


@pytest.mark.parametrize("name, bar_km", [("bar_5", 5.5), ("bar_11", 11.1)])
def test_thin_shoal_bar_is_rounded_in_deep_water(page, name, bar_km):
    """Opus finding 1: the same wall as a bar charted 1.6 ft. The leg was the least-shallow route straight across the
    bar (0.69 km, drawn red) although a deep route round it exists; 0027 puts the deep route first."""
    r = _leg(page, name)
    assert r["found"] and not r["fallback"] and r["shallow_km"] == 0 and r["red_cells"] == 0
    assert bar_km - 0.1 < r["km"] < bar_km + 0.4
    old = _leg(page, name, {"flood": False})
    assert old["found"] and old["fallback"] and old["red_cells"] > 0 and old["km"] < 0.8


def test_thin_land_wall_in_shallow_water_is_rounded_by_the_least_shallow_search(page):
    """The wall in 3 ft water: no 4 ft cell anywhere, so the leg is the least-shallow search's. Its flood fill runs
    last, after the corridor steps: the route goes round the wall, all red."""
    r = _leg(page, "wall3_5")
    assert r["found"] and r["fallback"] and r["stats"]["flood"] == "met"
    assert 5.5 < r["km"] < 5.9 and r["shallow_km"] == pytest.approx(r["km"], rel=0.01)
    old = _leg(page, "wall3_5", {"flood": False})
    assert not old["found"] and old["reason"] == "search limit reached"


def test_speckled_flat_does_not_hide_the_deep_channel(page):
    """Fable finding 1, first world: the flat reads open on the coarse level, the deep channel lies 2.6 km south. The
    leg was 8.61 km with 5.18 km red; the deep route (through the channel, 11.4 km) is now found."""
    r = _leg(page, "speck")
    assert r["found"] and not r["fallback"] and r["red_cells"] == 0 and r["shallow_km"] == 0
    assert 11.2 < r["km"] < 12.0
    old = _leg(page, "speck", {"flood": False})
    assert old["found"] and old["fallback"] and old["shallow_km"] > 5


def test_speckled_flat_with_a_barred_channel_is_proved_to_have_no_deep_route(page):
    """Fable finding 1, second world: the channel has a 2-cell bar, so no route keeps 4 ft. The flood fill proves it
    (the start's deep water is the west basin and half the channel) before the corridor is widened."""
    r = _leg(page, "speck_bar")
    assert r["found"] and r["fallback"] and r["stats"]["deep_proof"] == "flood"
    old = _leg(page, "speck_bar", {"flood": False})
    assert old["stats"]["deep_fine_exp"] > 3 * r["stats"]["deep_fine_exp"]


@pytest.mark.xfail(strict=True, reason="not fixed: the least-shallow search is least-shallow inside its coarse corridor "
                   "only. The flat reads deep on the coarse level (deepest of 8 x 8), so the corridor crosses it "
                   "(5.18 km red) and never tries the channel (2 red cells). Needs a coarse value that tells a "
                   "mostly-shallow block from a deep one (a pack format change); decision 0039 amendment 2026-12-06")
def test_least_shallow_route_takes_the_barred_channel(page):
    r = _leg(page, "speck_bar")
    assert r["found"] and r["shallow_km"] < 0.1


def test_spit_longer_than_the_second_window_is_rounded(page):
    """Fable finding 6 / e4: two points 2.07 km apart across a spit that ends 17.3 km away, outside the second coarse
    window (about 13 km): 'no passage through charted water'. A third, wider window finds the 34.7 km route."""
    r = _leg(page, "spit_17")
    assert 2.0 < r["straight_km"] < 2.2
    assert r["found"] and not r["fallback"] and r["red_cells"] == 0
    assert 34 < r["km"] < 36
    assert len(r["stats"]["coarse_caps"]) == 3
    old = _leg(page, "spit_17", {"window3": False})
    assert not old["found"] and old["reason"] == "search limit reached"


def test_thick_wall_longer_than_the_second_window_is_rounded(page):
    """Opus finding 2: a coarse-visible land wall reaching 14.6 km either side of a 0.8 km leg."""
    r = _leg(page, "wall_thick")
    assert r["found"] and not r["fallback"] and r["red_cells"] == 0
    assert 29 < r["km"] < 30.5
    assert not _leg(page, "wall_thick", {"window3": False})["found"]


def test_random_worlds_against_a_flood_fill_of_the_whole_world(page):
    """40 random worlds smaller than the flood fill's limit, so the router must be exact in them: a deep route
    whenever the whole-world fill joins the snapped end cells at the slider depth (and never otherwise), a proof
    whenever it does not, a route whenever charted water joins them, and no drawn cell that is not open. With the
    item 4 steps off, the same worlds miss deep and red routes (800 worlds in node, seeds 4242, 99, 31337: nothing
    wrong with the steps on; 200 worlds with them off: 7 deep routes and 2 red routes missed, 17 unproved)."""
    pg, errors = page
    c = pg.evaluate("window.fuzz(4242, 40)")
    assert errors == []
    wrong = {k: c[k] for k in ("bad", "deep_missed", "deep_false", "deep_unproved", "false_proof", "water_missed",
                               "red_false", "none_unproved")}
    assert not any(wrong.values()), c
    assert c["deep"] > 10 and c["red"] > 10 and c["met"] > 5, c
    old = pg.evaluate("window.fuzz(4242, 40, { flood: false, window3: false })")
    assert old["bad"] == 0 and old["deep_false"] == 0 and old["false_proof"] == 0 and old["red_false"] == 0
    assert old["deep_missed"] + old["water_missed"] > 0 and old["deep_unproved"] > 0, old


# 5. Ground distances at the leg's latitude (Fable 9)

def test_cell_counts_follow_the_latitude(page):
    """A fine cell is 8.66 m at lat 25 and 6.33 m at lat 48.5. Snap, clearance and channel band keep the ground
    distances they have at lat 25 (60, 4 and 32 cells: 520 m, 34.6 m, 277 m): 82 / 5 / 44 cells at lat 48.5 (they
    were 60 / 4 / 32 everywhere: 380 m, 25 m and 203 m at 48.5). Limits of the tile format: clearance at most 7
    cells, channel band at most the plane's 64."""
    pg, _ = page
    assert pg.evaluate("window.latCells(25)") == {"sn": 60, "r": 4, "cr": 32}
    assert pg.evaluate("window.latCells(27)") == {"sn": 61, "r": 4, "cr": 33}
    assert pg.evaluate("window.latCells(48.5)") == {"sn": 82, "r": 5, "cr": 44}
    assert pg.evaluate("window.latCells(0)") == {"sn": 54, "r": 4, "cr": 29}
    assert pg.evaluate("window.latCells(65)") == {"sn": 129, "r": 7, "cr": 64}


def test_snap_radius_is_a_ground_distance(page):
    """At lat 48.5 water 70 cells (443 m) from the tap is in reach (60 cells, 380 m, was the limit) and water 85
    cells away (538 m) is not; at lat 25.5 the limit stays 60 cells."""
    r = _leg(page, "lat48_in")
    assert r["found"] and r["first"] == [70, 300]
    assert r["stats"]["snap_cells"] == [82, 82] and r["stats"]["clear_cells"] == 5 and r["stats"]["channel_cells"] == 44
    r = _leg(page, "lat48_out")
    assert not r["found"] and r["reason"] == "no charted water within 500 m of start" and r["limit"] is False
    r = _leg(page, "lat25_in")
    assert r["found"] and r["first"] == [60, 300] and r["stats"]["snap_cells"] == [60, 60]
    assert r["stats"]["clear_cells"] == 4 and r["stats"]["channel_cells"] == 32
    assert not _leg(page, "lat25_out")["found"]


def test_python_pilot_snap_is_the_nearest_within_a_disc():
    """gisnav.waterroute._snap (pilot report only) had the same square-ring rule."""
    import numpy as np
    from gisnav import waterroute as W
    gx, gy = W.global_cell(-80.2, 25.5, W.Z_FINE)
    ok = np.zeros((200, 200), bool)
    ok[105, 105] = ok[106, 100] = True
    assert W._snap(ok, (-80.2, 25.5), gx - 100, gy - 100)[0] == (106, 100)
    ok[:] = False
    ok[145, 145] = True                                  # 63.6 cells away
    assert W._snap(ok, (-80.2, 25.5), gx - 100, gy - 100) == (None, None)
