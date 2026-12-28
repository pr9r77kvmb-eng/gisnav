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
