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
           km: r.coords ? WR.lineKm(r.coords) : 0 };
};
window.piecesOf = (path, grid, nd) => {
  const v = (x, y) => (grid[y] && grid[y][x] !== undefined ? grid[y][x] : 0);
  return WR.pieces(path, (x, y) => v(x, y) >= nd, (x, y) => v(x, y) >= 1).map((p) => [p.shallow, p.cells]);
};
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


def _run(page, a, b, d, opt=None):
    pg, errors = page
    r = pg.evaluate("([t, a, b, d, o]) => window.run(t, a, b, d, o)", [_tiles(), a, b, d, opt or {}])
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
