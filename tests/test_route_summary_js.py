"""Route summary figures against the drawn line (router review 2026-12-05, Opus findings 3-4, Fable 4-5), and the land
router's loop edges and heuristic (Fable 7-8). The viewer modules (waterrouting.js, routing.js) run in Playwright
Chromium on procedural worlds; every expected figure is recomputed here by walking the drawn segments cell by cell.

Cases follow the review's experiments: e3 (ridge across the line, deep and red), exp_shoalest2 (a 6 ft patch the pull
cuts across), exp_midpoint and e5 (satellite and CATZOC C runs the segment midpoint misses or over-counts)."""
import mimetypes

import pytest

from gisnav import paths

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
import * as RT from './routing.js';
const ORG = WR.globalCell(-78.5, 25.5, 14).map((v) => (v >> 11) << 11);
ORG[0] += 1000; ORG[1] += 700;                      // the worlds straddle z14 and z11 tile edges
// fine(x, y) -> [value, code], origin-relative; the coarse level is the deepest of each 8 x 8 block
function makeDepth(fine) {
  const val = (gx, gy) => fine(gx - ORG[0], gy - ORG[1]);
  return new WR.Depth(async (z, x, y) => {
    const t = new Uint8Array(2 * 65536);
    for (let j = 0; j < 256; j++) for (let i = 0; i < 256; i++) {
      const k = j * 256 + i;
      if (z === 14) { const r = val(x * 256 + i, y * 256 + j); t[k] = r[0]; t[65536 + k] = r[1]; continue; }
      let m = -1;
      for (let b = 0; b < 8; b++) for (let a = 0; a < 8; a++) {
        const v = val((x * 256 + i) * 8 + a, (y * 256 + j) * 8 + b)[0]; if (v !== 255 && v > m) m = v;
      }
      t[k] = m < 0 ? 255 : m;
    }
    return t;
  });
}
const ll = (x, y) => WR.cellLonLat(ORG[0] + x + 0.5, ORG[1] + y + 0.5, 14);
const box = (x0, y0, x1, y1, f) => (x, y) => (x < x0 || x > x1 || y < y0 || y > y1 ? [0, 0] : f(x, y));
const WORLDS = {
  // e3: 13 ft water, a 4 ft ridge across the straight line
  ridge_deep: [box(0, 0, 700, 500, (x, y) => [x >= 348 && x <= 352 && y >= 200 && y <= 215 ? 14 : 40, 3]), [100, 150], [600, 260], 4],
  // e3: a 3 ft flat (red at 4 ft) with a strip charted 0 ft
  ridge_red: [box(0, 0, 700, 500, (x, y) => [x >= 348 && x <= 352 && y >= 200 && y <= 215 ? 1 : 10, 3]), [100, 150], [600, 260], 4],
  // exp_shoalest2: 12 ft water, one 6 ft patch (radius 5 cells) on the line
  patch: [(x, y) => [(x - 150) ** 2 + (y - 55) ** 2 <= 25 ? 19 : 37, 3], [0, 0], [300, 110], 4],
  // exp_midpoint: 6 m water, 100 cells of satellite depth (code 7) in CATZOC B
  sat_run: [(x, y) => [60, x >= 40 && x < 140 ? 7 : 3], [0, 0], [400, 0], 4],
  // e5: satellite water at both ends, charted in the middle (one long pulled segment)
  sat_ends: [box(0, 0, 800, 400, (x, y) => [60, x < 300 || x > 500 ? 7 : 3]), [100, 200], [700, 200], 4],
  // e5: a 21-cell satellite strip under the segment midpoint
  sat_mid: [box(0, 0, 800, 400, (x, y) => [60, x >= 390 && x <= 410 ? 7 : 3]), [100, 200], [700, 200], 4],
  // CATZOC D (5) at both ends, A2 in the middle; a strip of loose satellite cells (9) inside the D water
  zoc_ends: [box(0, 0, 800, 400, (x, y) => [60, x >= 150 && x < 170 ? 9 : x < 300 || x > 500 ? 5 : 2]), [100, 200], [700, 200], 4],
};
window.summary = async (name) => {
  const [fine, a, b, d] = WORLDS[name];
  const depth = makeDepth(fine);
  const r = await WR.routeLeg(depth, ll(...a), ll(...b), d, { flag: false });
  // truth: every cell each drawn segment touches; a segment's length shared out over its cells
  let minDrawn = 255, minRaw = 255, inf = 0, zoc = 0, segs = 0;
  for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++) {
    const A = WR.globalCell(...p.coords[i - 1], 14), B = WR.globalCell(...p.coords[i], 14);
    let n = 0, ni = 0, nz = 0;
    WR.walk((x, y) => {
      n++; minDrawn = Math.min(minDrawn, depth.v(14, x, y));
      const z = depth.zoc(x, y); if (WR.inferredCode(z)) ni++; if (WR.zocLow(z)) nz++;
      return true;
    }, A, B);
    const km = WR.lineKm([p.coords[i - 1], p.coords[i]]);
    inf += km * ni / n; zoc += km * nz / n; segs++;
  }
  for (const [x, y] of r.raw) minRaw = Math.min(minRaw, depth.v(14, x, y));
  return { found: !!r.coords, fallback: !!r.stats.fallback, segs, shoalest: r.shoalest, minDrawn, minRaw,
           inf_km: r.inf_km, zoc_km: r.zoc_km, true_inf: inf, true_zoc: zoc, cell_km: WR.lineKm([ll(0, 0), ll(1, 0)]),
           consts: [WR.ZOC_LOW, WR.ZOC_AMBER_MAX, WR.CONF_GEBCO, WR.CONF_SDB, WR.CONF_SDB_LOOSE] };
};
// land graph from {nodes: [[lon, lat]], edges: [{u, v, len, via?}]}, as gisnav.routing writes trails.json
function graph(nodes, edges) {
  const S = 1e5, q = ([lon, lat]) => [Math.round(lon * S), Math.round(lat * S)];
  const E = { u: [], v: [], len: [], cls: [], name: [], diff: [], up: [], down: [], geom: [], ele: [] };
  for (const e of edges) {
    E.u.push(e.u); E.v.push(e.v); E.len.push(e.len); E.cls.push(0); E.name.push(-1); E.diff.push(0); E.up.push(0); E.down.push(0);
    const pts = [nodes[e.u], ...(e.via ?? []), nodes[e.v]].map(q), g = [];
    for (let i = 1; i < pts.length; i++) g.push(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    E.geom.push(g); E.ele.push(pts.map(() => null));
  }
  return RT.makeGraph({ version: 1, scale: S, classes: ['trail', 'track', 'road', 'connector', 'major'], names: [],
                        nodes: nodes.map(q).flat(), edges: E });
}
window.land = (nodes, edges, a, b, maxM) => {
  const g = graph(nodes, edges), sa = RT.snap(g, ...a, maxM), sb = RT.snap(g, ...b, maxM);
  const r = RT.route(g, sa, sb), back = RT.route(g, sb, sa);
  const drawn = (c) => c.slice(1).reduce((s, p, i) => s + RT.hav(c[i][0], c[i][1], p[0], p[1]), 0);
  return { a_along: sa.along, b_along: sb.along, dist: r.dist_m, back: back.dist_m, edges: r.edges,
           drawn: drawn(r.coords), drawn_back: drawn(back.coords), h_scale: RT.H_SCALE };
};
window.ready = true;
</script></body></html>"""


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://rs.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://rs.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://rs.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg, errors
        br.close()


def _summary(page, name):
    pg, errors = page
    r = pg.evaluate("(n) => window.summary(n)", name)
    assert errors == []
    assert r["found"]
    return r


def test_shoalest_is_read_under_the_drawn_line(page):
    """Opus 3 / Fable 4: the summary's shoalest depth is the minimum over the cells the drawn (pulled) segments touch,
    not over the search path. At least one case shows the two differ (the pull cut across water the path avoided)."""
    rs = {n: _summary(page, n) for n in ("ridge_deep", "ridge_red", "patch")}
    for n, r in rs.items():
        assert r["shoalest"] == r["minDrawn"], n
        assert r["minDrawn"] <= r["minRaw"], n
    assert rs["ridge_red"]["fallback"] and rs["ridge_red"]["shoalest"] >= 1
    assert any(r["minDrawn"] < r["minRaw"] for r in rs.values())


@pytest.mark.parametrize("name", ["sat_run", "sat_ends", "sat_mid", "zoc_ends"])
def test_marking_lengths_follow_the_cells_crossed(page, name):
    """Opus 4 / Fable 5 (0027 item 3, 0050 item 2): the inferred (codes 7, 9) and survey-quality (CATZOC C, D, U and
    GEBCO) lengths are the runs of cells the drawn line crosses, not the whole segment around one midpoint cell.
    Tolerance: one cell at each end of every run (thinRuns covers each run cell's share of the segment), plus 2 %."""
    r = _summary(page, name)
    tol = lambda t: 4 * r["cell_km"] + 0.02 * t   # noqa: E731
    assert abs(r["inf_km"] - r["true_inf"]) <= tol(r["true_inf"]), r
    assert abs(r["zoc_km"] - r["true_zoc"]) <= tol(r["true_zoc"]), r
    if name == "sat_ends":                          # the midpoint rule gave 0 here
        assert r["true_inf"] > 3.0 and r["inf_km"] > 3.0
    if name == "sat_mid":                           # the midpoint rule gave the whole 5 km segment
        assert r["inf_km"] < 0.3


def test_marking_codes_match_the_pipeline(page):
    from gisnav import deepwater as DW
    r = _summary(page, "sat_run")
    assert r["consts"] == [4, 6, DW.CONF_GEBCO, 7, 9]


def _lollipop():
    """A 500 m stem T -> J and a 2,000 m loop edge J -> J (u = v), about 500 m a side (Fable land.mjs)."""
    J, T = [-110.5, 44.5], [-110.5063, 44.5]
    via = [[-110.4937, 44.5], [-110.4937, 44.5045], [-110.5, 44.5045]]
    return [J, T], [{"u": 1, "v": 0, "len": 500}, {"u": 0, "v": 0, "len": 2000, "via": via}]


@pytest.mark.parametrize("target", [[-110.5, 44.50225], [-110.49685, 44.5]], ids=["near-v-end", "near-u-end"])
def test_land_loop_edge_entered_from_the_cheaper_end(page, target):
    """Fable 7: a loop edge (u = v, a closed trail with one junction) is entered by whichever end is shorter, and the
    geometry runs that way. Before: always the u side, a 2,226 m route where about 730 m exists."""
    pg, errors = page
    nodes, edges = _lollipop()
    r = pg.evaluate("([n, e, a, b]) => window.land(n, e, a, b, 60)", [nodes, edges, [-110.506, 44.5], target])
    assert errors == []
    stem = 500 - r["a_along"]
    loop = min(r["b_along"], 2000 - r["b_along"])
    assert loop < 400                               # the target is near one end of the loop
    assert r["dist"] == pytest.approx(stem + loop, abs=1.0)
    assert r["back"] == pytest.approx(stem + loop, abs=1.0)
    # the drawn line takes the same side: its length agrees with the reported distance (stored lengths are scaled
    # from the drawn vertices, so within 1 %)
    assert r["drawn"] == pytest.approx(r["dist"], rel=0.01) and r["drawn_back"] == pytest.approx(r["back"], rel=0.01)


def test_land_heuristic_never_overestimates(page):
    """Fable 8: stored lengths are UTM metres, the heuristic a haversine on a sphere, about 0.4 % longer at lat 25.
    Two ways S -> G: a straight trail of two 11,072.93 m edges (UTM zone 17N, 0.1 deg at lon -81) and a trail 0.1 %
    longer; the router must return the straight one."""
    pg, errors = page
    L = 11072.93
    nodes = [[-81, 25.0], [-81, 25.1], [-81, 25.2], [-81, 24.999], [-81, 25.201]]
    edges = [{"u": 0, "v": 1, "len": L}, {"u": 1, "v": 2, "len": L},
             {"u": 0, "v": 2, "len": 2 * L * 1.001, "via": [[-80.99, 25.1]]},
             {"u": 3, "v": 0, "len": 110.7}, {"u": 2, "v": 4, "len": 110.7}]
    r = pg.evaluate("([n, e, a, b]) => window.land(n, e, a, b, 50)", [nodes, edges, [-81, 24.9995], [-81, 25.20105]])
    assert errors == []
    assert r["h_scale"] < 1 / 1.0061                # covers the sphere / ellipsoid gap at the equator (0.56 %) + UTM
    assert r["dist"] == pytest.approx((110.7 - r["a_along"]) + 2 * L + r["b_along"], abs=1.0)
    assert 2 not in r["edges"]
