"""The channel lines out to deep water (owner item 90, 2026-12-28, "Agreed on recs": extend 1, 2, 3 and 5 to 15; leave out
4 Nassau east, 16 Egg Island, 17 Harbour Island). The curated lines carry exactly the approved ends of the proposal, and the
router reaches the deep water along the 14 and along none of the 3.

The routing cases need no pack: each line gets a small synthetic raster of its own, 13 ft of water along the line as it was
drawn, GEBCO deep water at the end the proposal gives it, no data between the two."""
import base64
import json
import math

import numpy as np
import pytest

from gisnav import channels as C
from gisnav import deepwater as DW
from gisnav import depthconf as D
from gisnav import paths
from gisnav import waterroute as W

PROPOSAL = {f["properties"]["no"]: f for f in json.loads(
    (paths.REPO / "docs/research/2026-12-28-channel-line-extensions-proposal.geojson").read_text(encoding="utf-8"))["features"]}
OWNER = json.loads((paths.REPO / "curated/bahamas-channels-owner.geojson").read_text(encoding="utf-8"))
LINES = {f["id"]: f for f in OWNER["features"]}
APPROVED = (1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15)
REFUSED = (4, 16, 17)
CORAL = (1, 6)
BANK = 40                                                        # 13 ft


def _line(no):
    return LINES[PROPOSAL[no]["properties"]["extends"]]


def _ends(no):
    return PROPOSAL[no]["geometry"]["coordinates"]


def test_the_approved_ends_and_no_others():
    assert sorted(APPROVED + REFUSED) == sorted(PROPOSAL)
    for no in APPROVED:
        cs, (old, new) = _line(no)["geometry"]["coordinates"], _ends(no)
        cs = cs[::-1] if no == 6 else cs                         # Warderick Wells is drawn from the sea inwards
        assert cs[-2:] == [old, new], no
    for no in REFUSED:
        cs, (old, new) = _line(no)["geometry"]["coordinates"], _ends(no)
        assert cs[-1] == old and new not in cs, no
    news = [_ends(no)[1] for no in REFUSED]                      # nor does any other line run out there
    assert not [f["id"] for f in OWNER["features"] if f["geometry"]["type"] == "LineString"
                for q in f["geometry"]["coordinates"] for p in news
                if math.hypot((q[0] - p[0]) * 100_000, (q[1] - p[1]) * 110_700) < 500]


def test_what_the_lines_say():
    for no in APPROVED:
        p = _line(no)["properties"]
        assert p["caution"].startswith("outer end bridged, inferred") and "bridged, inferred" in p["note"]
        assert "Agreed on recs" in p["note"] and p["depth_ft"] is None and p["depth_m"] is None
        assert ("coral heads, go by eye" in p["caution"]) == (no in CORAL) == ("Coral heads, go by eye" in p["note"])
    for no in REFUSED:
        assert "caution" not in _line(no)["properties"] and _line(no)["properties"]["note"] is None
    rows = {r["owner_id"]: r for r in C.owner_rows((-80.75, 20.8, -72.6, 27.6), OWNER)[0]}
    assert rows["cut-highborne-cut"]["caution"] == "outer end bridged, inferred; coral heads, go by eye"
    assert rows["cut-egg-island-cut"]["caution"] is None


def _world(no):
    """{(14, x, y): blob} round line `no`: BANK (satellite code) within 150 m of the line up to its old end, GEBCO deep
    water within 150 m of the proposed end, no data elsewhere."""
    import geopandas as gpd
    import shapely
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    old, new = _ends(no)
    cs = [q for q in _line(no)["geometry"]["coordinates"] if q != new]
    k = 150 / math.cos(math.radians(old[1]))
    bank, deep = [g.buffer(k) for g in gpd.GeoSeries([shapely.LineString(cs), shapely.Point(new)], crs=4326).to_crs(3857)]
    b = shapely.union_all([bank, deep]).bounds
    ts = W.WORLD / 2 ** W.Z_FINE
    x0, x1 = (int((v + W.WORLD / 2) // ts) for v in (b[0], b[2]))
    y0, y1 = (int((W.WORLD / 2 - v) // ts) for v in (b[3], b[1]))
    tiles = {}
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            tr = from_bounds(*W.tile_bounds_m(W.Z_FINE, x, y), W.TILE, W.TILE)
            m = rasterize([(bank, 1), (deep, 2)], out_shape=(W.TILE, W.TILE), transform=tr, fill=0, dtype="uint8")
            dep = np.choose(m, [W.NODATA, BANK, W.DEEP]).astype(np.uint8)
            zoc = np.choose(m, [0, D.CONF_SDB, DW.CONF_GEBCO]).astype(np.uint8)
            tiles[(W.Z_FINE, x, y)] = W.pack_tile(dep, zoc)
    return tiles


def _bridge(no, tmp_path):
    import geopandas as gpd
    tiles, changed = _world(no), set()
    old, new = _ends(no)
    box = (min(old[0], new[0]) - 0.05, min(old[1], new[1]) - 0.05, max(old[0], new[0]) + 0.05, max(old[1], new[1]) + 0.05)
    lines = D.bridge_lines(box, owner=OWNER, passages=tmp_path / "none.geojson")
    assert PROPOSAL[no]["properties"]["extends"] in set(lines["id"])
    none = gpd.GeoDataFrame({"v": [], "cls": []}, geometry=[], crs=3857)
    st = DW.bridge(tiles, changed, lines, {"hazards": none, "soundg": none, "osm_land": None}, log=lambda *_: None)
    return tiles, st


def _js(tiles):
    enc = lambda *a: base64.b64encode(b"".join(q.tobytes() for q in a)).decode()
    fine = {(x, y): D._unpack(t) for (_, x, y), t in tiles.items()}
    out = {f"14/{x}/{y}": enc(d, z) for (x, y), (d, z, _) in fine.items()}
    for cx, cy in {(x >> 3, y >> 3) for x, y in fine}:
        c = W.coarse_from_fine({k: v[0] for k, v in fine.items()}, cx, cy)
        out[f"11/{cx}/{cy}"] = enc(c, np.zeros_like(c))
    return out


pytest.importorskip("playwright.sync_api")
import test_waterrouting_js as J            # noqa: E402  (the Playwright page and harness)

page = J.page


@pytest.mark.parametrize("no", sorted(PROPOSAL))
def test_only_an_approved_line_reaches_the_deep_water(page, no, tmp_path):
    tiles, st = _bridge(no, tmp_path)
    codes = {k: D._unpack(t)[:2] for k, t in tiles.items()}
    opened = {(k[1] * W.TILE + int(c), k[2] * W.TILE + int(r)) for k, (d, z) in codes.items()
              for r, c in zip(*np.nonzero(z == DW.CONF_BRIDGE))}
    assert all((d[z == DW.CONF_BRIDGE] == BANK).all() for d, z in codes.values())
    js, (old, new) = _js(tiles), _ends(no)
    for ft in (3, 5):
        r = J._run(page, old, new, ft, tiles=js)
        if no in REFUSED:
            assert not r["found"] and not opened and st["bridge_runs"] == 0
        else:
            assert r["found"] and not r["fallback"] and r["bad"] == [] and r["shallow_km"] == 0
            assert len({tuple(c) for c in r["cells"]} & opened) > 5          # through the gap, on the "bridged, inferred" cells


# ---------------------------------------------------------------- the short line north of Great Isaac (owner, 2026-12-28)

ISAAC = "own-great-isaac-north"
GAP = (-78.899946, -78.894968)                                   # no depth between these longitudes on pack 0.1.29


def test_great_isaac_line_spans_the_gap_and_says_it_is_inferred():
    f = LINES[ISAAC]
    (x0, y0), (x1, y1) = f["geometry"]["coordinates"]
    m = 111_320 * math.cos(math.radians(26.0947))
    assert y0 == y1 == 26.0947 and x0 < GAP[0] < -78.8975 < GAP[1] < x1
    assert 30 < (GAP[0] - x0) * m < 100 and 30 < (x1 - GAP[1]) * m < 100          # just into the water on either side
    p = f["properties"]
    assert p["kind"] == "owner-channel" and p["depth_ft"] is None and p["depth_m"] is None
    assert p["caution"] == "bridged, inferred" and "Yes to all" in p["note"] and "marked 'inferred'" in p["note"]
    row = {r["owner_id"]: r for r in C.owner_rows((-80.75, 20.8, -72.6, 27.6), OWNER)[0]}[ISAAC]
    assert row["caution"] == "bridged, inferred"


@pytest.mark.parametrize("with_line", [True, False])
def test_great_isaac_line_joins_the_charted_and_the_gebco_deep_water(page, with_line, tmp_path):
    """Charted deep water west of the gap, GEBCO deep water east of it: a route crosses with the line and not without it."""
    import geopandas as gpd
    lat = 26.0947
    cx = [W.global_cell(x, lat, W.Z_FINE) for x in (-78.915, GAP[0], GAP[1], -78.880)]
    gap = (round(cx[1][0]), round(cx[2][0]))
    ty, tiles = int(cx[0][1]) // W.TILE, {}
    for x in range(int(cx[0][0]) // W.TILE, int(cx[3][0]) // W.TILE + 1):
        for y in (ty - 1, ty, ty + 1):
            gx = np.broadcast_to(x * W.TILE + np.arange(W.TILE), (W.TILE, W.TILE))
            dep = np.where((gx >= gap[0]) & (gx < gap[1]), W.NODATA, W.DEEP).astype(np.uint8)
            zoc = np.select([gx < gap[0], gx >= gap[1]], [3, DW.CONF_GEBCO], 0).astype(np.uint8)
            tiles[(W.Z_FINE, x, y)] = W.pack_tile(dep, zoc)
    owner = {**OWNER, "features": [f for f in OWNER["features"] if with_line or f["id"] != ISAAC]}
    lines = D.bridge_lines((-78.95, 26.05, -78.85, 26.14), owner=owner, passages=tmp_path / "none.geojson")
    assert list(lines["id"]) == ([ISAAC] if with_line else [])
    none = gpd.GeoDataFrame({"v": [], "cls": []}, geometry=[], crs=3857)
    st = DW.bridge(tiles, set(), lines, {"hazards": none, "soundg": none, "osm_land": None}, log=lambda *_: None)
    assert st["bridge_runs"] == int(with_line) and all(480 < b["m"] < 530 for b in st["bridges"])
    for a, b in (((-78.912, lat), (-78.883, lat)), ((-78.883, lat), (-78.912, lat))):
        for ft in (3, 5):
            r = J._run(page, a, b, ft, tiles=_js(tiles))
            assert r["found"] == with_line and (not with_line or (r["bad"] == [] and r["shallow_km"] == 0))


# ---------------------------------------------------------------- off Andros Town and off Chub Cay (owner item 92, 2026-12-28)

# id: (from, to: metres along the line without a depth on pack 0.1.29; dm on the bank side)
SHORT = {"own-andros-town-east": (60, 612, 97), "own-chub-cay-southwest": (68, 764, 129)}


def _metres(coords):
    (x0, y0), (x1, y1) = coords
    return math.hypot((x1 - x0) * 111_320 * math.cos(math.radians(y0)), (y1 - y0) * 110_760)


@pytest.mark.parametrize("lid", sorted(SHORT))
def test_short_line_spans_its_strip_and_says_it_is_inferred(lid):
    f, (a, b, _) = LINES[lid], SHORT[lid]
    assert len(f["geometry"]["coordinates"]) == 2
    assert 30 < a < 100 and 30 < _metres(f["geometry"]["coordinates"]) - b < 100         # just into the water on either side
    p = f["properties"]
    assert p["kind"] == "owner-channel" and p["depth_ft"] is None and p["depth_m"] is None
    assert p["caution"] == "bridged, inferred" and "\"Yes\"" in p["note"] and "if they pass those checks" in p["note"]
    row = {r["owner_id"]: r for r in C.owner_rows((-80.75, 20.8, -72.6, 27.6), OWNER)[0]}[lid]
    assert row["caution"] == "bridged, inferred"


@pytest.mark.parametrize("with_line", [True, False])
@pytest.mark.parametrize("lid", sorted(SHORT))
def test_short_line_joins_the_bank_and_the_deep_water(page, lid, with_line, tmp_path):
    """Satellite depths on the bank side, GEBCO deep water outside: a route crosses with the line and not without it."""
    import geopandas as gpd
    coords, (a, b, bank) = LINES[lid]["geometry"]["coordinates"], SHORT[lid]
    (x0, y0), (x1, y1) = coords
    n, (gx0, gy0), (gx1, gy1) = _metres(coords), *(W.global_cell(*q, W.Z_FINE) for q in coords)
    k = n / ((gx1 - gx0) ** 2 + (gy1 - gy0) ** 2)                 # metres along the line per cell, projected on it
    tiles = {}
    for x in range(min(gx0, gx1) // W.TILE - 1, max(gx0, gx1) // W.TILE + 2):
        for y in range(min(gy0, gy1) // W.TILE - 1, max(gy0, gy1) // W.TILE + 2):
            gx, gy = np.meshgrid(x * W.TILE + np.arange(W.TILE), y * W.TILE + np.arange(W.TILE))
            t = ((gx - gx0) * (gx1 - gx0) + (gy - gy0) * (gy1 - gy0)) * k
            tiles[(W.Z_FINE, x, y)] = W.pack_tile(np.select([t < a, t > b], [bank, W.DEEP], W.NODATA).astype(np.uint8),
                                                  np.select([t < a, t > b], [D.CONF_SDB, DW.CONF_GEBCO], 0).astype(np.uint8))
    owner = {**OWNER, "features": [f for f in OWNER["features"] if f["id"] == lid and with_line]}
    box = (min(x0, x1) - 0.01, min(y0, y1) - 0.01, max(x0, x1) + 0.01, max(y0, y1) + 0.01)
    lines = D.bridge_lines(box, owner=owner, passages=tmp_path / "none.geojson")
    none = gpd.GeoDataFrame({"v": [], "cls": []}, geometry=[], crs=3857)
    st = DW.bridge(tiles, set(), lines, {"hazards": none, "soundg": none, "osm_land": None}, log=lambda *_: None)
    assert st["bridge_runs"] == int(with_line) and all(abs(q["m"] - (b - a)) < 25 and q["v"] == bank for q in st["bridges"])
    at = lambda q: (x0 + (x1 - x0) * q, y0 + (y1 - y0) * q)
    for p, q in ((at(-0.4), at(1.4)), (at(1.4), at(-0.4))):
        for ft in (3, 5):
            r = J._run(page, p, q, ft, tiles=_js(tiles))
            assert r["found"] == with_line and (not with_line or (r["bad"] == [] and r["shallow_km"] == 0))
