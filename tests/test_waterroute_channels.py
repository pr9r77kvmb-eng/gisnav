"""Decision 0039: channel-following water routes (src/gisnav/viewer/waterrouting.js) on synthetic depth tiles, in
Playwright Chromium: clearance cost keeps routes off the shoal edge, the depth cost prefers the deeper of two equal
passages, smoothing never cuts a closed cell, a blocked corridor is repaired without a full-window search, and an
enclosed start is proved unreachable."""
import base64
import mimetypes

import numpy as np
import pytest

from gisnav import paths
from gisnav import waterroute as W

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
TX, TY = 4500, 7000                                   # fine tile (z14) holding each fixture
DEEP = 100                                            # 10.0 m


def _enc(d):
    z = np.zeros_like(d)
    c = W.coarse_from_fine({(TX, TY): d}, TX >> 3, TY >> 3)
    e = lambda a, b: base64.b64encode(a.tobytes() + b.tobytes()).decode()
    return {f"14/{TX}/{TY}": e(d, z), f"11/{TX >> 3}/{TY >> 3}": e(c, z)}


def _ll(row, col):
    return list(W.cell_lonlat(TX * W.TILE + col + 0.5, TY * W.TILE + row + 0.5, W.Z_FINE))


PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
const dec = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
window.run = async (tiles, a, b, d, opt) => {
  const depth = new WR.Depth(async (z, x, y) => (tiles[`${z}/${x}/${y}`] ? dec(tiles[`${z}/${x}/${y}`]) : null));
  const r = await WR.routeLeg(depth, a, b, d, opt);
  const nd = WR.need(d);
  const deep = (x, y) => { const v = depth.v(14, x, y); return v !== 255 && v >= nd; };
  const water = (x, y) => { const v = depth.v(14, x, y); return v !== 255 && v >= 1; };
  const cell = ([lon, lat]) => WR.globalCell(lon, lat, 14);
  const bad = [];
  for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++)
    if (!WR.clear(p.shallow ? water : deep, cell(p.coords[i - 1]), cell(p.coords[i]))) bad.push([p.shallow, i]);
  // every cell the drawn route touches, as [row, col] in the fixture tile
  const touched = [];
  for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++)
    WR.walk((x, y) => { touched.push([y - __TY__ * 256, x - __TX__ * 256]); return true; }, cell(p.coords[i - 1]), cell(p.coords[i]));
  return { found: !!r.coords, reason: r.reason ?? null, fallback: !!r.stats.fallback, bad, touched,
           km: r.coords ? WR.lineKm(r.coords) : 0, stats: r.stats };
};
window.clearance = (grid, r) => {                 // grid rows of 0/1 (closed/open) at cell (100, 100), open around
  const t = new Uint8Array(2 * 65536).fill(100, 0, 65536);
  grid.forEach((row, y) => row.forEach((v, x) => { t[(100 + y) * 256 + 100 + x] = v ? 100 : 0; }));
  const depth = new WR.Depth(null); depth.c.set(depth.key(14, __TX__, __TY__), t);
  const c = new WR.Clearance(depth, (v) => v >= 13 && v !== 255, r);
  return grid.map((row, y) => row.map((v, x) => (v ? c.dist(__TX__ * 256 + 100 + x, __TY__ * 256 + 100 + y) : 0)));
};
window.pull = (path, grid, costGrid) => {         // stringPull on a small grid with a cell cost
  const open = (x, y) => !!(grid[y] && grid[y][x]);
  const cost = (x, y) => costGrid[y][x];
  return [WR.stringPull(open, path), WR.stringPull(open, path, cost)];
};
window.ready = true;
</script></body></html>""".replace("__TX__", str(TX)).replace("__TY__", str(TY))


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://wr.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://wr.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://wr.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg, errors
        br.close()


def _run(page, d_arr, a, b, d, opt=None):
    pg, errors = page
    r = pg.evaluate("([t, a, b, d, o]) => window.run(t, a, b, d, o)", [_enc(d_arr), a, b, d, opt or {}])
    assert errors == []
    return r


def test_clearance_distances(page):
    pg, errors = page
    g = [[1] * 9 for _ in range(9)]
    g[4][4] = 0                                       # one closed cell in the middle
    d = pg.evaluate("([g, r]) => window.clearance(g, r)", [g, 4])
    assert errors == []
    assert d[4][5] == 1 and d[3][4] == 1               # side neighbours
    assert d[3][3] == 1.5                              # diagonal (2-3 chamfer)
    assert d[4][6] == 2 and d[4][7] == 3
    assert d[0][0] == 5                                # 4 diagonal steps = 6, capped at r + 1


def test_route_keeps_off_the_shoal_edge(page):
    """A 30-cell wide channel; both ends 1 cell off its north bank. 0027 hugs the bank; 0039 moves to the middle."""
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
    d[110:140, 10:246] = DEEP
    a, b = _ll(110, 20), _ll(110, 236)
    old = _run(page, d, a, b, 4, {"legacy": True})
    new = _run(page, d, a, b, 4, {"cost": {"a": 0, "band": 10, "b": 1, "r": 4}})
    for r in (old, new):
        assert r["found"] and not r["fallback"] and r["bad"] == []
    mid = lambda r: [row for row, col in r["touched"] if 100 <= col <= 156]
    assert max(mid(old)) == 110                        # along the bank row
    assert min(mid(new)) >= 114                        # r = 4 cells or more off the bank
    assert new["km"] < old["km"] * 1.05


def test_depth_cost_prefers_the_deeper_passage(page):
    """Two parallel passages of equal length: north charted 6 ft, south 10 m. At 4 ft both are open; the straight
    line is through the 6 ft one. With the depth term the route takes the deep one."""
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
    d[100:180, 10:60] = DEEP                           # west basin
    d[100:180, 196:246] = DEEP                         # east basin
    d[120:132, 60:196] = W.enc_ft(6)                   # north passage, 6 ft (19)
    d[148:160, 60:196] = DEEP                          # south passage, 10 m
    a, b = _ll(126, 30), _ll(126, 226)
    old = _run(page, d, a, b, 4, {"legacy": True})
    new = _run(page, d, a, b, 4, {"cost": {"a": 1, "band": 10, "b": 1, "r": 4}})
    for r in (old, new):
        assert r["found"] and not r["fallback"] and r["bad"] == []
    mid = lambda r: {row for row, col in r["touched"] if col == 128}
    assert mid(old) <= set(range(120, 132))
    assert mid(new) <= set(range(148, 160))


def test_cost_aware_pull_keeps_the_cheap_cells(page):
    """Plain string-pulling cuts straight across a costly band; with the cost it keeps the path's detour."""
    pg, errors = page
    g = [[1] * 12 for _ in range(6)]
    cost = [[1] * 12 for _ in range(6)]
    for x in range(2, 10):
        cost[0][x] = 5                                  # costly row 0 between the ends
    path = [[0, 0], [1, 1], [2, 2], [3, 2], [4, 2], [5, 2], [6, 2], [7, 2], [8, 2], [9, 2], [10, 1], [11, 0]]
    plain, costed = pg.evaluate("([p, g, c]) => window.pull(p, g, c)", [path, g, cost])
    assert errors == []
    assert plain == [[0, 0], [11, 0]]
    assert costed[0] == [0, 0] and costed[-1] == [11, 0] and len(costed) > 2
    assert all(y >= 1 for x, y in costed[1:-1])


def test_blocked_corridor_is_repaired(page):
    """A land wall across the tile with one gap far from the straight line. The coarse level (deepest of 8 x 8) sees
    the wall as open, so the first corridor is blocked; repair finds the gap with no full-window search."""
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
    d[4:252, 4:252] = DEEP
    d[4:252, 127:129] = 0                              # wall (2 cells, inside coarse blocks 15 and 16)
    d[20:30, 127:129] = DEEP                           # the gap, about 110 cells north of the line
    a, b = _ll(140, 60), _ll(140, 196)
    r = _run(page, d, a, b, 4, {"cost": {"a": 0.25, "band": 10, "b": 1, "r": 4}})
    assert r["found"] and not r["fallback"] and r["bad"] == []
    assert r["stats"].get("repairs", 0) >= 1 and "window_ms" not in r["stats"]
    assert any(20 <= row < 30 and 126 <= col <= 129 for row, col in r["touched"])


def test_enclosed_start_is_proved_unreachable(page):
    """Start inside a ring of land in open water: the coarse level sees open water, the fine search proves no route."""
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
    d[4:252, 4:252] = DEEP
    d[60:100, 60:100] = 0
    d[62:98, 62:98] = DEEP                             # basin inside a 2-cell ring
    r = _run(page, d, _ll(80, 80), _ll(200, 200), 4, {"fallback": False})
    assert not r["found"] and r["reason"] == "no passage at 4 ft"
    assert r["stats"].get("proof") in ("start", "end")
