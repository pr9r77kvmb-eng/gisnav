"""Decision 0044: water routes keep off coral and rock and prefer sand.

- the hard-bottom plane of the routing raster (gisnav.bottom: encoding, build, ship, manifest entry);
- the router (viewer/waterrouting.js) on synthetic tiles in Playwright Chromium: a pack without the plane routes exactly
  as before; hard bottom near the slider depth is avoided, also in the least-shallow fallback; a deep cut over rock is
  not; what counts as deep enough (red) never changes;
- the owner's cases on the built Bahamas raster: tests/test_waterroute_bottom_cases.py.
"""
import base64
import gzip
import json
import math
import mimetypes

import numpy as np
import pytest

from gisnav import bottom as BT
from gisnav import paths
from gisnav import waterroute as W

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
TX, TY = 4500, 7000                                   # fine tile (z14) of each synthetic fixture
DEEP = 100                                            # 10.0 m
NONE = BT.NONE


# ---------------------------------------------------------------- plane encoding and build (no browser)

def test_fine_plane_codes_distance_rubble_and_rock():
    n, pad = 40, BT.NEAR + 1
    hard = np.zeros((n, n), bool)
    rock = np.zeros((n, n), bool)
    rub = np.zeros((n, n), bool)
    hard[20, 20] = True                               # one coral cell
    hard[20, 30] = rock[20, 30] = True                # one rock cell
    rub[25:27, 10:12] = True                          # rubble far from both
    rub[20, 21] = True                                # rubble next to the coral: keeps its distance and the bit
    p = BT.fine_plane(hard, rock, rub, pad)
    at = lambda r, c: int(p[r - pad, c - pad])
    assert at(20, 20) == 0                            # coral: distance 0, no bits
    assert at(20, 30) == BT.ROCK_BIT                  # rock: distance 0 + rock bit
    assert at(20, 21) == 1 | BT.RUBBLE_BIT
    hd = np.zeros((n, n), bool)
    hd[20, 20] = True                                 # the coral cell is a marked head (0064): its distance in bits 5-7
    q = BT.fine_plane(hard, rock, rub, pad, hd)
    assert ((q & 31) == p).all() and int(q[20 - pad, 22 - pad]) >> 5 == 3 and int(q[20 - pad, 30 - pad]) >> 5 == 0
    assert at(20, 22) == 2 and at(23, 20) == 3 and at(22, 22) == 2   # Euclidean, rounded down
    assert at(25, 10) == NONE | BT.RUBBLE_BIT        # 7 or more cells from coral and rock
    assert at(10, 10) == NONE


def test_coarse_planes_count_hard_and_rubble_cells():
    t = np.full((256, 256), NONE, np.uint8)
    t[0:8, 0:8] = 0                                   # one whole 8 x 8 block of coral
    t[8, 8] = BT.ROCK_BIT                             # one rock cell in the next block
    t[16:18, 16:20] = NONE | BT.RUBBLE_BIT            # 8 rubble cells
    t[16, 24] = 0 | BT.RUBBLE_BIT                     # rubble bit on a hard cell is not counted as rubble (never written)
    c = BT.coarse_planes({(8 * 3, 8 * 5): t}, 3, 5)
    assert c.shape == (2, 256, 256)
    assert c[0, 0, 0] == 64 and c[0, 1, 1] == 1 and c[1, 2, 2] == 8 and c[0, 2, 3] == 1 and c[1, 2, 3] == 0
    assert BT.coarse_planes({(24, 40): np.full((256, 256), NONE, np.uint8)}, 3, 5) is None
    assert BT.coarse_planes({}, 3, 5) is None


def _depth_archive(path, tiles):
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    with path.open("wb") as fh:
        w = Writer(fh)
        for (z, x, y), raw in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(z, x, y), gzip.compress(raw, mtime=0))
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP, "min_zoom": 11,
                    "max_zoom": 14, "min_lon_e7": -800000000, "min_lat_e7": 240000000, "max_lon_e7": -790000000,
                    "max_lat_e7": 250000000, "center_zoom": 11, "center_lon_e7": -795000000,
                    "center_lat_e7": 245000000}, {"name": "test", "format": W.FORMAT})


def test_routing_build_adds_planes_only_where_there_is_hard_bottom_and_ship_takes_it(tmp_path, monkeypatch):
    import geopandas as gpd
    import pyogrio
    import shapely
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    lon, lat = -79.5, 24.5
    gx, gy = W.global_cell(lon, lat, 14)
    tx, ty = gx // 256, gy // 256
    other = (tx + 9, ty)                                     # a z14 tile in another z11 tile, no hard bottom
    two = lambda v: np.full(65536, v, np.uint8).tobytes() + np.full(65536, 4, np.uint8).tobytes()
    tiles = {(14, tx, ty): two(DEEP), (14, *other): two(DEEP), (11, tx >> 3, ty >> 3): two(DEEP),
             (11, other[0] >> 3, other[1] >> 3): two(DEEP)}
    wd = paths.work("bahamas", "waterroute")
    _depth_archive(wd / "depth-merged.pmtiles", tiles)
    _depth_archive(wd / "depth.pmtiles", tiles)
    (wd / "depth-report.json").write_text(json.dumps({"cells": {}, "non_mllw": []}), encoding="utf-8")
    import os
    os.utime(wd / "depth.pmtiles", (1, 1))                   # older than the merged raster
    c = W.cell_lonlat(gx + 0.5, gy + 0.5, 14)
    s = 4e-5
    g = gpd.GeoDataFrame({"bottom": ["Coral/Algae", "Rock", "Rubble"]},
                         geometry=[shapely.box(c[0] - s, c[1] - s, c[0] + s, c[1] + s),
                                   shapely.box(c[0] + 10 * s, c[1] - s, c[0] + 12 * s, c[1] + s),
                                   shapely.box(c[0] - 40 * s, c[1] - 20 * s, c[0] - 30 * s, c[1] - 10 * s)], crs=4326)
    pyogrio.write_dataframe(g, BT.workdir() / "bottom-hard.gpkg", layer=BT.SOURCE_LAYER)
    rep = BT.routing_build(log=lambda *_: None, jobs=1)
    assert rep["fine_tiles"] == 2 and rep["fine_tiles_with_bottom"] == 1 and rep["coarse_tiles_with_bottom"] == 1
    r = W.Raster(wd / BT.ROUTING_RASTER)
    assert r.cell(lon, lat) == (DEEP, 4)                     # depth and CATZOC unchanged
    assert r.bottom(*c) == 0
    assert r.bottom(c[0] + 11 * s, c[1]) == BT.ROCK_BIT
    assert r.bottom(c[0] - 35 * s, c[1] - 15 * s) & BT.RUBBLE_BIT
    assert r.tile(14, *other)[2] is None                     # no plane where there is no hard bottom
    r.close()
    pack = tmp_path / "pack"
    pack.mkdir()
    e = W.ship("bahamas", pack)
    assert (pack / W.PACK_PATH).read_bytes() == (wd / BT.ROUTING_RASTER).read_bytes()
    assert e["bottom"] == W.BOTTOM_NOTE and "sdb" in e
    schema = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    import jsonschema
    jsonschema.validate({"depth": e}, schema["properties"]["routing"])
    os.utime(wd / BT.ROUTING_RASTER, (1, 1))                 # stale: the merged raster is newer again
    e = W.ship("bahamas", pack)
    assert "bottom" not in e and (pack / W.PACK_PATH).read_bytes() == (wd / "depth-merged.pmtiles").read_bytes()
    # an ENC raster newer than the merge: the planes are built on it, and it ships with them (no stale SDB)
    enc = {k: (two(DEEP - 1) if k[0] == 14 else v) for k, v in tiles.items()}
    _depth_archive(wd / "depth.pmtiles", enc)
    os.utime(wd / "depth-merged.pmtiles", (2, 2))
    assert W.depth_source("bahamas") == (wd / "depth.pmtiles", False)
    BT.routing_build(log=lambda *_: None, jobs=1)
    e = W.ship("bahamas", pack)
    assert e["bottom"] == W.BOTTOM_NOTE and "sdb" not in e
    r = W.Raster(pack / W.PACK_PATH)
    assert r.cell(lon, lat) == (DEEP - 1, 4) and r.bottom(*c) == 0
    r.close()


# ---------------------------------------------------------------- router on synthetic tiles (Chromium)

def _enc(d, bottom=None):
    """Fixture tiles: depth plane d (and CATZOC 0); bottom = fine plane-2 array, or None for a pack without it."""
    z = np.zeros_like(d)
    c = W.coarse_from_fine({(TX, TY): d}, TX >> 3, TY >> 3)
    e = lambda *a: base64.b64encode(b"".join(x.tobytes() for x in a)).decode()
    if bottom is None:
        return {f"14/{TX}/{TY}": e(d, z), f"11/{TX >> 3}/{TY >> 3}": e(c, z)}
    cb = BT.coarse_planes({(TX, TY): bottom}, TX >> 3, TY >> 3)
    cz = e(c, z) if cb is None else e(c, z, cb[0], cb[1])
    return {f"14/{TX}/{TY}": e(d, z, bottom), f"11/{TX >> 3}/{TY >> 3}": cz}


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
  const bad = [], touched = [];
  for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++) {
    if (!WR.clear(p.shallow ? water : deep, cell(p.coords[i - 1]), cell(p.coords[i]))) bad.push([p.shallow, i]);
    WR.walk((x, y) => { touched.push([y - __TY__ * 256, x - __TX__ * 256]); return true; }, cell(p.coords[i - 1]), cell(p.coords[i]));
  }
  return { found: !!r.coords, coords: r.coords, fallback: !!r.stats.fallback, bad, touched, km: r.coords ? WR.lineKm(r.coords) : 0,
           shallow_km: r.shallow_km, hard_km: r.hard_km ?? null, hard_max_dm: r.hard_max_dm ?? null,
           pieces: r.pieces.map((p) => ({ shallow: p.shallow, coords: p.coords })) };
};
window.ready = true;
</script></body></html>""".replace("__TX__", str(TX)).replace("__TY__", str(TY))


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://wrb.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://wrb.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://wrb.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg, errors
        br.close()


def _run(page, d_arr, a, b, d, opt=None, bottom=None):
    pg, errors = page
    r = pg.evaluate("([t, a, b, d, o]) => window.run(t, a, b, d, o)", [_enc(d_arr, bottom), a, b, d, opt or {}])
    assert errors == []
    return r


def _plane(hard_box=None, rock=False, rubble_box=None, head=False):
    """Fine bottom plane from boxes (r0, r1, c0, c1) through the same encoder as the build."""
    n, pad = 256 + 2 * (BT.NEAR + 1), BT.NEAR + 1
    h = np.zeros((n, n), bool)
    rb = np.zeros((n, n), bool)
    if hard_box:
        r0, r1, c0, c1 = hard_box
        h[r0 + pad:r1 + pad, c0 + pad:c1 + pad] = True
    if rubble_box:
        r0, r1, c0, c1 = rubble_box
        rb[r0 + pad:r1 + pad, c0 + pad:c1 + pad] = True
    return BT.fine_plane(h, h if rock else np.zeros_like(h), rb, pad, h if head else None)


def _two_passages(north_v=DEEP, south_v=DEEP):
    """West and east basins joined by a north passage (the straight line, rows 120-131) and a longer south one."""
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
    d[100:200, 10:60] = DEEP
    d[100:200, 196:246] = DEEP
    d[120:132, 60:196] = north_v
    d[176:188, 60:196] = south_v
    return d, _ll(126, 30), _ll(126, 226)


def test_pack_without_the_plane_routes_exactly_as_before(page):
    """SF and every pack without hard bottom: the plane absent, or present with nothing in it, or the term switched off,
    give the same route, cell for cell."""
    d, a, b = _two_passages()
    base = _run(page, d, a, b, 4, {"hard": False})
    assert base["found"] and not base["fallback"]
    for opt, bottom in (({}, None), ({}, np.full((256, 256), NONE, np.uint8)), ({"hard": False}, _plane((120, 132, 60, 196)))):
        r = _run(page, d, a, b, 4, opt, bottom)
        assert r["coords"] == base["coords"] and r["hard_km"] == 0


def test_coral_near_the_slider_depth_is_avoided(page):
    """Both passages 2 ft deeper than the 4 ft slider; coral over the straight one. The route takes the other and
    reports no length over hard bottom; without the plane it goes straight over the coral."""
    v = W.enc_ft(6)
    d, a, b = _two_passages(v, v)
    coral = _plane((118, 134, 80, 176))
    old = _run(page, d, a, b, 4, {"hard": False}, coral)
    new = _run(page, d, a, b, 4, {}, coral)
    for r in (old, new):
        assert r["found"] and not r["fallback"] and r["bad"] == []
    mid = lambda r: {row for row, col in r["touched"] if col == 128}
    assert mid(old) <= set(range(120, 132)) and old["hard_km"] > 0.5
    assert mid(new) <= set(range(176, 188)) and new["hard_km"] == 0
    assert new["hard_max_dm"] == W.need(4) + 39 == W.enc_ft(17)     # the panel: "charted 17 ft or less" at 4 ft


def test_deep_cut_over_rock_is_not_avoided(page):
    """The same passages 10 m deep (more than fade = 4 m beyond the slider minimum): rock in the straight one costs
    nothing, so the route still takes it."""
    d, a, b = _two_passages()
    rock = _plane((118, 134, 80, 176), rock=True)
    r = _run(page, d, a, b, 4, {}, rock)
    assert r["found"] and {row for row, col in r["touched"] if col == 128} <= set(range(120, 132))
    assert r["hard_km"] == 0                          # not counted: deeper than the panel's "under N ft"


def test_a_marked_head_asks_one_foot_more_water(page):
    """0064, owner 2026-12-26 ("just increase the clearance a bit, 1ft?"): one patch of coral, 10 cells across, on the straight
    line over an open flat, in water where the ordinary term has just ended (need(4) + 4 m). As ordinary bottom it is crossed;
    as a marked head it still counts for 1 ft more, then no longer. In shallower water the route goes round both. What is
    found, red or reported does not change."""
    box = (121, 131, 123, 133)
    plain, head = _plane(box), _plane(box, head=True)
    over = lambda r: any(box[0] <= row < box[1] and box[2] <= col < box[3] for row, col in r["touched"])
    n = W.need(4)
    for v, p_over, h_over in ((n + 20, False, False), (n + 40, True, False), (n + 44, True, True)):
        d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
        d[60:200, 10:246] = v
        p, h = (_run(page, d, _ll(126, 30), _ll(126, 226), 4, {}, q) for q in (plain, head))
        assert (over(p), over(h)) == (p_over, h_over), v
        assert p["found"] and h["found"] and p["shallow_km"] == h["shallow_km"] == 0 and p["hard_max_dm"] == h["hard_max_dm"]
        assert h["km"] < 1.02 * p["km"]
    # the distances of the ordinary bottom stay bit for bit; only bits 5-7 are new
    assert (head & 31 == plain).all() and (plain >> BT.HEAD_SHIFT == 0).all() and int(head[126, 128]) >> BT.HEAD_SHIFT == 1


def test_rubble_costs_less_than_coral(page):
    """Rubble over the straight passage, slightly shallow water: a short rubble crossing is still taken where the detour
    is long (hr = h / 5), coral is not."""
    v = W.enc_ft(6)
    d, a, b = _two_passages(v, v)
    rub = _plane(rubble_box=(118, 134, 120, 136))         # 16 cells of rubble
    cor = _plane((118, 134, 120, 136))
    mid = lambda r: {row for row, col in r["touched"] if col == 128}
    assert mid(_run(page, d, a, b, 4, {}, rub)) <= set(range(120, 132))
    assert mid(_run(page, d, a, b, 4, {}, cor)) <= set(range(176, 188))


def test_least_shallow_route_prefers_shallow_sand_to_coral(page):
    """Calabash Cay in small: no passage at 4 ft. West: a straight sand flat charted 2 ft (all red). East: a longer way
    through a coral field charted 3-5 ft, with less red. Without the plane the least-shallow route goes east through
    the coral; with it, over the sand. The red length is still reported as it is charted (more of it, honestly)."""
    d = np.zeros((W.TILE, W.TILE), dtype=np.uint8)
    d[20:40, 40:220] = DEEP                           # north basin
    d[200:220, 40:220] = DEEP                         # south basin
    d[40:200, 60:90] = W.enc_ft(2)                    # sand flat (red at 4 ft), straight between the ends
    d[40:200, 130:200] = W.enc_ft(5)                  # coral field, deep enough except two bands
    d[90:100, 130:200] = W.enc_ft(3)
    d[150:160, 130:200] = W.enc_ft(3)
    coral = _plane((40, 200, 128, 202))
    a, b = _ll(30, 75), _ll(210, 75)
    old = _run(page, d, a, b, 4, {"hard": False}, coral)
    new = _run(page, d, a, b, 4, {}, coral)
    for r in (old, new):
        assert r["found"] and r["fallback"] and r["bad"] == []
    cols = lambda r: {col for row, col in r["touched"] if row == 120}
    assert min(cols(old)) >= 128 and old["hard_km"] > 1.0
    assert max(cols(new)) < 92 and new["hard_km"] == 0
    assert new["shallow_km"] > old["shallow_km"]      # the sand flat is charted shallower, and the panel says so
    assert new["km"] < old["km"]
