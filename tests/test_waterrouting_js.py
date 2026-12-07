"""Decision 0027 step 3: viewer water routing (src/gisnav/viewer/waterrouting.js) on synthetic depth tiles, in
Playwright Chromium. Two deep basins (10 m) joined by a 4-cell channel charted 6 ft, and an isolated basin."""
import base64
import json
import mimetypes

import numpy as np
import pytest

from gisnav import paths
from gisnav import waterroute as W

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
TX, TY = 4500, 7000                                   # fine tile (z14) holding the fixture


def _tiles():
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)    # land
    d[100:161, 20:101] = 100                          # west basin, 10.0 m
    d[100:161, 160:241] = 100                         # east basin
    d[128:132, 101:160] = W.enc_ft(6)                 # channel charted 6 ft (19)
    d[20:60, 20:60] = 100                             # isolated basin
    z = np.zeros_like(d)
    c = W.coarse_from_fine({(TX, TY): d}, TX >> 3, TY >> 3)
    enc = lambda a, b: base64.b64encode(a.tobytes() + b.tobytes()).decode()
    return {f"14/{TX}/{TY}": enc(d, z), f"11/{TX >> 3}/{TY >> 3}": enc(c, z)}


def _ll(row, col):
    return list(W.cell_lonlat(TX * W.TILE + col + 0.5, TY * W.TILE + row + 0.5, W.Z_FINE))


PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
window.run = async (tiles, a, b, d, opt) => {
  const dec = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  const depth = new WR.Depth(async (z, x, y) => (tiles[`${z}/${x}/${y}`] ? dec(tiles[`${z}/${x}/${y}`]) : null));
  const r = await WR.routeLeg(depth, a, b, d, opt);
  const nd = WR.need(d);
  const deep = (x, y) => { const v = depth.v(14, x, y); return v !== 255 && v >= nd; };
  const water = (x, y) => { const v = depth.v(14, x, y); return v !== 255 && v >= 1; };
  // every segment of every piece: deep pieces cross only cells >= need, shallow pieces only charted water
  const cell = ([lon, lat]) => WR.globalCell(lon, lat, 14);
  const bad = [];
  for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++)
    if (!WR.clear(p.shallow ? water : deep, cell(p.coords[i - 1]), cell(p.coords[i]))) bad.push([p.shallow, i]);
  const shallowCells = r.raw ? r.raw.filter(([x, y]) => !deep(x, y)).length : 0;
  return { found: !!r.coords, reason: r.reason ?? null, fallback: !!r.stats.fallback, shallow_km: r.shallow_km,
           pieces: r.pieces.map((p) => [p.shallow, p.coords.length]), bad, shallowCells,
           km: r.coords ? WR.lineKm(r.coords) : 0, thin_km: r.thin_km ?? null, thin: (r.thin || []).length,
           cells: r.raw || [], hard_km: r.hard_km ?? null };
};
window.piecesOf = (path, grid, nd) => {
  const v = (x, y) => (grid[y] && grid[y][x] !== undefined ? grid[y][x] : 0);
  return WR.pieces(path, (x, y) => v(x, y) >= nd, (x, y) => v(x, y) >= 1).map((p) => [p.shallow, p.cells]);
};
window.WR = WR;
window.ready = true;
</script></body></html>"""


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


def _run(page, a, b, d, opt=None, tiles=None):
    pg, errors = page
    r = pg.evaluate("([t, a, b, d, o]) => window.run(t, a, b, d, o)", [tiles or _tiles(), a, b, d, opt or {}])
    assert errors == []
    return r


WEST, EAST, ISLE = _ll(130, 50), _ll(130, 210), _ll(40, 40)


def test_channel_route_found_at_4_ft(page):
    r = _run(page, WEST, EAST, 4)
    assert r["found"] and not r["fallback"] and r["bad"] == []
    assert all(not s for s, _ in r["pieces"]) and r["shallow_km"] == 0


def test_channel_refused_at_16_ft_without_fallback(page):
    r = _run(page, WEST, EAST, 16, {"fallback": False})
    assert not r["found"] and r["reason"] == "no passage at 16 ft"


def test_least_shallow_route_at_16_ft(page):
    """0027 amendment 1: the channel is the only charted water; it is returned red, the basins stay deep."""
    r = _run(page, WEST, EAST, 16)
    assert r["found"] and r["fallback"] and r["bad"] == []
    kinds = [s for s, _ in r["pieces"]]
    assert kinds == [False, True, False]
    cell_km = 2 * np.pi * W.R * np.cos(np.radians(WEST[1])) / 2 ** W.Z_FINE / W.TILE / 1000
    assert r["shallowCells"] == 59                     # the channel's length in cells, nothing more
    assert 59 * cell_km <= r["shallow_km"] <= 61 * cell_km


def test_no_charted_water_connection(page):
    r = _run(page, ISLE, EAST, 4)
    assert not r["found"] and r["reason"] == "no passage through charted water"


def test_diagonal_past_a_shallow_corner_is_shallow(page):
    """A step between two deep cells whose corner touches shallow water is drawn red, never in a deep piece."""
    pg, errors = page
    grid = [[100, 1, 100], [100, 100, 100]]          # (1, 0) is charted 0 ft
    path = [[0, 0], [1, 1], [2, 1]]                  # (0,0)->(1,1) passes the shallow corner (1,0)
    r = pg.evaluate("([p, g, n]) => window.piecesOf(p, g, n)", [path, grid, 13])
    assert errors == []
    assert r == [[True, [[0, 0], [1, 1]]], [False, [[1, 1], [2, 1]]]]


def _sat_tiles(south: bool):
    """Decision 0050 fixture: two deep basins joined by a north channel of satellite depth (plane-1 code 7) whose
    value 13 is open at 4 ft (need 13) but flagged (13 < 4.5 x 3.048), and, if south, a charted (code 3) channel of
    the same value and length."""
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
    z = np.zeros_like(d)
    d[100:161, 20:101] = 100
    d[100:161, 160:241] = 100
    z[d > 0] = 3
    d[108:112, 101:160] = 13
    z[108:112, 101:160] = 7
    if south:
        d[148:152, 101:160] = 13
        z[148:152, 101:160] = 3
    c = W.coarse_from_fine({(TX, TY): d}, TX >> 3, TY >> 3)
    enc = lambda a, b: base64.b64encode(a.tobytes() + b.tobytes()).decode()
    return {f"14/{TX}/{TY}": enc(d, z), f"11/{TX >> 3}/{TY >> 3}": enc(c, np.zeros_like(c))}


def test_satellite_thin_margin_is_flagged_never_closed(page):
    """0050: an open satellite cell within 0.5 ft of the open margin is routed (route up to 1 ft) and its stretch is
    returned as thin; at 3 ft the same water is not flagged."""
    cell_km = 2 * np.pi * W.R * np.cos(np.radians(WEST[1])) / 2 ** W.Z_FINE / W.TILE / 1000
    a, b = _ll(110, 50), _ll(110, 210)
    r = _run(page, a, b, 4, tiles=_sat_tiles(False))
    assert r["found"] and not r["fallback"] and r["shallow_km"] == 0
    assert 55 * cell_km <= r["thin_km"] <= 62 * cell_km and r["thin"] >= 1
    r3 = _run(page, a, b, 3, tiles=_sat_tiles(False))
    assert r3["found"] and r3["thin_km"] == 0
    r5 = _run(page, a, b, 5, {"fallback": False}, tiles=_sat_tiles(False))
    assert not r5["found"]                              # under the 1 ft margin: closed, as any shallow cell


def test_satellite_thin_margin_costs_more(page):
    """0050: with a charted channel of the same depth and length beside it, the flag's cost penalty sends the route
    through the charted one."""
    a, b = _ll(130, 50), _ll(130, 210)
    r = _run(page, a, b, 4, tiles=_sat_tiles(True))
    assert r["found"] and r["thin_km"] == 0
    assert all(not (108 <= y - TY * W.TILE < 112 and 101 <= x - TX * W.TILE < 160) for x, y in r["cells"])


def test_flag_constants_match_the_pipeline(page):
    from gisnav.sdb import layers as L
    js = (VIEWER / "waterrouting.js").read_text(encoding="utf-8")
    assert f"SAT_OPEN_FT = {L.SAT_OPEN_MARGIN_FT}," in js and f"SAT_FLAG_FT = {L.SAT_FLAG_MARGIN_FT}," in js
    from gisnav import depthconf as D
    assert f"CONF_SDB = {D.CONF_SDB}" in js
    assert f"CONF_SDB_LOOSE = {D.CONF_SDB_LOOSE}" in js and D.CONF_SDB_LOOSE == L.CONF_SDB_LOOSE


def test_loose_satellite_cells_flagged_only_under_need_plus_1_5_ft(page):
    """0051 and owner item 42 (2026-12-07, "Flag under need + 1.5 ft"): a channel of code-9 cells (estimate less 2 ft)
    open at the slider is routed at every slider it opens at, and flagged only where its routed depth is under the
    need + 1.5 ft: 40 dm (13.1 ft) is flagged at 12 ft (under 13.5 ft), not at 11 ft (12.5 ft) nor at 3 ft."""
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
    z = np.zeros_like(d)
    d[100:161, 20:101] = 100
    d[100:161, 160:241] = 100
    z[d > 0] = 3
    d[108:112, 101:160] = 40                       # 13 ft counted: open at 3 ft with a wide margin
    z[108:112, 101:160] = 9
    c = W.coarse_from_fine({(TX, TY): d}, TX >> 3, TY >> 3)
    enc = lambda a, b: base64.b64encode(a.tobytes() + b.tobytes()).decode()
    t = {f"14/{TX}/{TY}": enc(d, z), f"11/{TX >> 3}/{TY >> 3}": enc(c, np.zeros_like(c))}
    cell_km = 2 * np.pi * W.R * np.cos(np.radians(WEST[1])) / 2 ** W.Z_FINE / W.TILE / 1000
    for dft, flagged in ((3, False), (11, False), (12, True)):
        r = _run(page, _ll(110, 50), _ll(110, 210), dft, tiles=t)
        assert r["found"] and r["shallow_km"] == 0, (dft, r)
        assert (r["thin_km"] > 0) == flagged, (dft, r["thin_km"])
    assert 55 * cell_km <= r["thin_km"] <= 62 * cell_km, r["thin_km"]      # the whole 59-cell channel


def _coral_tiles():
    """A shallow basin (value 20) with a coral patch (bottom plane 0) across its middle; a channel band (plane 4 = 0)
    runs straight through the coral. Coarse tiles carry the coral count (plane 2) and the channel distance (plane 4)."""
    n = W.TILE
    d = np.zeros((n, n), np.uint8)
    d[60:201, 20:241] = 20
    z = np.where(d > 0, 3, 0).astype(np.uint8)
    b = np.full((n, n), 7, np.uint8)
    b[100:161, 60:201] = 0
    ch = np.full((n, n), 64, np.uint8)
    ch[128:132, 20:241] = 0
    fine = d.tobytes() + z.tobytes() + b.tobytes() + np.zeros((n, n), np.uint8).tobytes() + ch.tobytes()
    c = W.coarse_from_fine({(TX, TY): d}, TX >> 3, TY >> 3)
    cx, cy = (TX * n >> 3) & 255, (TY * n >> 3) & 255
    hard = np.zeros_like(c)
    chc = np.full_like(c, 8)
    blk = (b == 0).reshape(32, 8, 32, 8).sum(axis=(1, 3)).astype(np.uint8)
    hard[cy:cy + 32, cx:cx + 32] = blk
    chc[cy + 16, cx:cx + 32] = 0                      # rows 128-135 hold the channel cells
    coarse = c.tobytes() + np.zeros_like(c).tobytes() + hard.tobytes() + np.zeros_like(c).tobytes() + chc.tobytes()
    enc = lambda raw: base64.b64encode(raw).decode()  # noqa: E731
    return {f"14/{TX}/{TY}": enc(fine), f"11/{TX >> 3}/{TY >> 3}": enc(coarse)}


def test_channel_cells_carry_no_hard_bottom_cost(page):
    """0050 amendment (east Andros): inside a channel cell the 0044 coral term is off, so the route keeps the channel
    straight through the coral; with channels off it goes round the patch."""
    a, b = _ll(129, 30), _ll(129, 230)
    on = _run(page, a, b, 4, tiles=_coral_tiles())
    off = _run(page, a, b, 4, {"channels": False}, tiles=_coral_tiles())
    rows = lambda r: [y - TY * W.TILE for _, y in r["cells"]]   # noqa: E731
    assert on["found"] and off["found"]
    assert all(127 <= y <= 132 for y in rows(on))
    # 0044 item 3: the readout counts the cells where the term applies, so not the channel cells (as hF)
    assert on["hard_km"] == 0
    assert min(rows(off)) < 100 or max(rows(off)) > 160


def test_coarse_cap_scales_with_leg_length(page):
    """Coarse expansion cap (decision 0047 amendment, 2026-12-05): 700 k up to COARSE_KM (120 km straight line), then
    in proportion to the leg's length, at most 2 M; a long leg whose coarse search hit that cap gets 500 k for its later
    coarse searches (COARSE_EXP_LONG), so a hopeless long crossing costs one scaled search more than before."""
    pg, errors = page
    r = pg.evaluate("""async () => { const m = await import('./waterrouting.js');
      return [m.coarseCap(10), m.coarseCap(120), m.coarseCap(134.4), m.coarseCap(240), m.coarseCap(1000),
              m.COARSE_EXP_LONG]; }""")
    assert errors == []
    assert r[0] == r[1] == 7e5
    assert r[2] == pytest.approx(7e5 * 134.4 / 120)
    assert r[3] == 1.4e6 and r[4] == 2e6 and r[5] == 5e5


def test_first_coarse_search_cap_for_long_legs(page):
    """Owner item 26 (2026-12-06): a mode's first coarse search gets coarseCapFirst: 700 k up to COARSE_KM, then
    + 35 k per km up to 1.4 M (reached at 140 km; Bimini - Morgan's Bluff, 141 km, needs about 1.11 M in each mode),
    never under coarseCap, at most 2 M."""
    pg, errors = page
    r = pg.evaluate("""async () => { const m = await import('./waterrouting.js');
      return [10, 120, 124.5, 134.4, 141, 200, 300, 1000].map((k) => [m.coarseCapFirst(k), m.coarseCap(k)]); }""")
    assert errors == []
    f = [a for a, _ in r]
    assert f[0] == f[1] == 7e5
    assert f[2] == pytest.approx(7e5 + 35e3 * 4.5) and f[3] == pytest.approx(7e5 + 35e3 * 14.4)
    assert f[4] == f[5] == 1.4e6
    assert f[6] == pytest.approx(7e5 * 300 / 120) and f[7] == 2e6
    assert all(a >= b for a, b in r)


def test_least_shallow_search_takes_no_diagonal_past_a_shallow_corner(page):
    """pg-run #259 (red on deep, #246 finding 1): with cost.corner (the least-shallow fine search), a diagonal step
    past a corner cell under the slider costs as a step into a shallow cell, so the search takes the two straight steps
    through deep cells; without it (the old search) it cuts the corner, which pieces() then draws red."""
    pg, errors = page
    r = pg.evaluate("""() => {
      // 3 x 3 cells, all charted water; (1, 0) is under the slider, every other cell deep
      const v = (x, y) => (x === 1 && y === 0 ? 5 : 100), open = (x, y) => v(x, y) >= 1, deep = (x, y) => v(x, y) >= 13;
      const cost = (x, y) => (deep(x, y) ? 1 : 20);
      const withc = (x, y) => cost(x, y); withc.corner = deep; withc.cornerK = 20;
      const sp = () => WR.windowSpace(0, 0, 3, 3);
      const old = WR.astar(open, sp(), [0, 0], [2, 1], 1e4, cost).path;
      const now = WR.astar(open, sp(), [0, 0], [2, 1], 1e4, withc).path;
      const red = (p) => WR.pieces(p, deep, open).filter((q) => q.shallow).length;
      return { old, now, redOld: red(old), redNow: red(now) };
    }""")
    assert errors == []
    assert r["old"] == [[0, 0], [1, 1], [2, 1]] and r["redOld"] == 1, r
    assert r["now"] == [[0, 0], [0, 1], [1, 1], [2, 1]], r
    assert r["redNow"] == 0, r
