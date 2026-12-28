"""Decision 0051, amendment 2026-12-05 (owner: "Open along owner lines"): the gap between a bank and GEBCO deep water
opens along the owner's vetted lines only (gisnav.deepwater.bridge). One synthetic z14 tile: a bank (satellite depth,
4.0 m) in the north, 80 rows (about 690 m) of no data, a GEBCO deep basin in the south; the owner line runs north -
south down column 128."""
import base64
import json

import numpy as np
import pytest

from gisnav import deepwater as DW
from gisnav import depthconf as D
from gisnav import waterroute as W

TX, TY = 4500, 7000
COL = 128                       # the owner line: the centres of this column
BANK, GAP0, GAP1 = 40, 81, 161  # bank value; the gap is rows GAP0 .. GAP1 - 1
CORR = (COL - 1, COL, COL + 1)  # cell centres within OWNER_BUF_M (15 m; a cell is about 8.7 m here)


def _ll(row, col):
    return list(W.cell_lonlat(TX * W.TILE + col + 0.5, TY * W.TILE + row + 0.5, W.Z_FINE))


def _world():
    dep = np.full((W.TILE, W.TILE), W.NODATA, np.uint8)
    zoc = np.zeros_like(dep)
    dep[:GAP0], zoc[:GAP0] = BANK, D.CONF_SDB
    dep[GAP1:], zoc[GAP1:] = W.DEEP, DW.CONF_GEBCO
    return dep, zoc


def _owner(depth_ft=None, rows=(40, 200), col=COL, kind="owner-channel"):
    return {"features": [{"type": "Feature", "properties": {"id": "cut", "kind": kind, "name": "Test Cut",
                                                            "depth_ft": depth_ft,
                                                            "depth_m": None if depth_ft is None else depth_ft * 0.3048},
                          "geometry": {"type": "LineString", "coordinates": [_ll(rows[0], col), _ll(rows[1], col)]}}],
            "imports": []}


def _inp(hazards=(), land=None):
    import geopandas as gpd
    from shapely.geometry import Point
    hz = gpd.GeoDataFrame({"cls": ["obstrn"] * len(hazards), "v": [W.LAND] * len(hazards)},
                          geometry=[Point(*_ll(r, c)) for r, c in hazards], crs=4326).to_crs(3857)
    snd = gpd.GeoDataFrame({"v": []}, geometry=[], crs=3857)
    return {"hazards": hz, "soundg": snd, "osm_land": land}


def _bridge(owner, tmp_path, **kw):
    dep, zoc = _world()
    tiles = {(W.Z_FINE, TX, TY): W.pack_tile(dep, zoc)}
    changed = set()
    bbox = (*_ll(255, 0), *_ll(0, 255))
    lines = D.bridge_lines(bbox, owner=owner, passages=kw.pop("passages", tmp_path / "none.geojson"))
    st = DW.bridge(tiles, changed, lines, _inp(**kw), log=lambda *_: None)
    assert set(tiles) == {(W.Z_FINE, TX, TY)}
    d1, z1, _ = D._unpack(tiles[(W.Z_FINE, TX, TY)])
    return dep, zoc, d1, z1, st, changed


def test_bridge_opens_only_the_corridor_between_bank_and_deep(tmp_path):
    dep, zoc, d1, z1, st, changed = _bridge(_owner(), tmp_path)
    ch = (dep != d1) | (zoc != z1)
    want = np.zeros_like(ch)
    want[GAP0:GAP1, CORR[0]:CORR[-1] + 1] = True
    assert (ch == want).all()                                    # the whole corridor of the gap, no other cell
    assert (d1[ch] == BANK).all() and (z1[ch] == DW.CONF_BRIDGE).all()     # the shoaler end's value, "bridged, inferred"
    assert changed == {(TX, TY)}
    assert st["bridge_runs"] == 1 and st["bridge_cells"] == int(want.sum()) and st["bridge_blocked"] == []
    cell_m = W.WORLD / 2 ** W.Z_FINE / W.TILE * np.cos(np.radians(_ll(120, COL)[1]))
    assert st["bridges"][0]["id"] == "cut" and abs(st["bridges"][0]["m"] - (GAP1 - GAP0 + 1) * cell_m) < 2 * cell_m


def test_bridge_is_no_deeper_than_the_lines_own_depth(tmp_path):
    dep, zoc, d1, z1, st, _ = _bridge(_owner(depth_ft=4), tmp_path)
    ch = dep != d1
    assert ch.any() and (d1[ch] == W.enc_ft(4)).all() and W.enc_ft(4) < BANK
    # a line deeper than the bank end: the bank end's value holds
    d1 = _bridge(_owner(depth_ft=30), tmp_path)[2]
    assert (d1[GAP0:GAP1, COL] == BANK).all()


def test_no_owner_line_no_bridge(tmp_path):
    """Without a line, with a caution line or a waypoint only, and where the line stops inside the gap, between two
    banks or inside the basin: no cell changes."""
    for owner in ({"features": [], "imports": []}, _owner(kind="owner-caution"), _owner(rows=(40, 150)),
                  _owner(rows=(10, 70)), _owner(rows=(170, 240)), _owner(rows=(100, 240))):
        dep, zoc, d1, z1, st, changed = _bridge(owner, tmp_path)
        assert (dep == d1).all() and (zoc == z1).all() and not changed and st["bridge_cells"] == 0


def test_passage_lines_bridge_too(tmp_path):
    p = tmp_path / "passages.geojson"
    f = _owner()["features"][0]
    f["properties"] = {"id": "passage-x", "kind": "passage", "name": "Bank - basin"}
    p.write_text(json.dumps({"type": "FeatureCollection", "features": [f]}), encoding="utf-8")
    dep, zoc, d1, z1, st, _ = _bridge({"features": [], "imports": []}, tmp_path, passages=p)
    assert st["bridge_runs"] == 1 and (d1[GAP0:GAP1, COL] == BANK).all()


def test_hazard_beside_the_line_stays_blocked(tmp_path):
    """A charted hazard 2 cells east of the line: its cell and 8 neighbours stay no data; the bridge passes west of
    it. OSM land in the corridor stays closed too."""
    import geopandas as gpd
    from shapely.geometry import box
    x0, y0 = _ll(141, COL - 1)
    land = gpd.GeoDataFrame(geometry=[box(x0 - 2e-5, y0 - 2e-5, x0 + 2e-5, y0 + 2e-5)], crs=4326).to_crs(3857)
    dep, zoc, d1, z1, st, _ = _bridge(_owner(), tmp_path, hazards=[(120, COL + 2)], land=land)
    assert (d1[119:122, COL + 1:COL + 4] == W.NODATA).all()              # the 3 x 3 hazard rule
    assert d1[141, COL - 1] == W.NODATA                                  # land in the mask
    assert (d1[119:122, COL - 1:COL + 1] == BANK).all() and st["bridge_runs"] == 1
    ch = dep != d1
    assert not ch[:, :COL - 1].any() and not ch[:, COL + 2:].any() and not ch[:GAP0].any() and not ch[GAP1:].any()


def test_hazard_on_the_line_blocks_the_whole_run(tmp_path):
    """A hazard on the line closes the corridor's full width (3 x 3): nothing opens, and the run is reported."""
    dep, zoc, d1, z1, st, changed = _bridge(_owner(), tmp_path, hazards=[(120, COL)])
    assert (dep == d1).all() and (zoc == z1).all() and not changed
    assert st["bridge_runs"] == 0 and [b["id"] for b in st["bridge_blocked"]] == ["cut"]


def test_bridge_runs_rule():
    N, G, B = W.NODATA, W.DEEP, 30
    dep = np.array([B, N, N, G, N, G, B, N, B, 0, N, G, N, 12, W.DEEP, N, G, N], np.uint8)
    zoc = np.where(dep == G, DW.CONF_GEBCO, 0).astype(np.uint8)
    zoc[14] = 3                                         # charted deep water (251, CATZOC B) is routed water
    assert DW.bridge_runs(dep, zoc) == [(1, 3, B), (12, 13, 12), (15, 16, W.DEEP)]


# ---------------------------------------------------------------- the router (viewer/waterrouting.js)

pw = pytest.importorskip("playwright.sync_api")
import test_waterrouting_js as J            # noqa: E402  (the Playwright page and harness)

page = J.page


def _js_tiles(dep, zoc):
    c = W.coarse_from_fine({(TX, TY): dep}, TX >> 3, TY >> 3)
    cz = np.zeros_like(c)
    enc = lambda a, b: base64.b64encode(a.tobytes() + b.tobytes()).decode()
    return {f"14/{TX}/{TY}": enc(dep, zoc), f"11/{TX >> 3}/{TY >> 3}": enc(c, cz)}


def test_route_crosses_only_with_the_line_and_follows_it(page, tmp_path):
    a, b = _ll(40, 40), _ll(220, 215)                       # on the bank; in the basin, both well off the line
    dep, zoc, d1, z1, st, _ = _bridge(_owner(), tmp_path)
    r = J._run(page, a, b, 4, tiles=_js_tiles(dep, zoc))
    assert not r["found"] and r["reason"] == "no passage through charted water"
    r = J._run(page, a, b, 4, tiles=_js_tiles(d1, z1))
    assert r["found"] and not r["fallback"] and r["bad"] == [] and r["shallow_km"] == 0
    gap = [(x - TX * W.TILE, y - TY * W.TILE) for x, y in r["cells"] if GAP0 <= y - TY * W.TILE < GAP1]
    assert len(gap) >= GAP1 - GAP0 and all(x in CORR for x, _ in gap)   # through the gap inside the corridor only
    # a hazard on the line: the bridge is refused, so the leg stays closed
    d2, z2 = _bridge(_owner(), tmp_path, hazards=[(120, COL)])[2:4]
    assert not J._run(page, a, b, 4, tiles=_js_tiles(d2, z2))["found"]
