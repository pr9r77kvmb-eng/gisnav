"""The 14 channel lines out to deep water (owner item 90) on a built Bahamas pack, 0.1.30 or later: the gaps the build opened,
the three it must not have opened, and the viewer's own router (headless Chromium) along them. The cases that need no pack are
in test_channel_line_extensions.py (a file of their own: one Playwright at a time)."""
import json

import pytest

from gisnav import deepwater as DW
from gisnav import paths
from gisnav import waterroute as W

from test_channel_line_extensions import APPROVED, ISAAC, LINES, PROPOSAL, SHORT, _ends, _line

RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
# Pilot on a scratch pack, 2026-12-28 (0.1.29 with these lines, connectors traced again), 3 and 5 ft: every cut found, 2.5 to
# 8.2 km from its bank end to the end of the extension (Tilloo at 5 ft 18.9 km, round by another cut), no red.
FROM_TO = {"George Town": ((-75.77, 23.52), (-75.65, 23.62), 25.0), "Highborne": ((-76.8338, 24.6992), (-76.70, 24.78), 18.5),
           "Nassau": ((-77.3523, 25.0840), (-77.5, 25.35), 40.0), "Little Harbour": ((-76.998, 26.3403), (-76.85, 26.33), 16.7)}


LIMIT = {"own-andros-town-east": 78.0, "own-chub-cay-southwest": 85.0}      # km, Nassau there or back; pilot 72.5 to 73.7 and 80.6 to 81.0


def _built():
    man = paths.PACKS / "bahamas" / "manifest.json"
    if not (RASTER.exists() and man.exists()):
        pytest.skip("Bahamas pack not built")
    if tuple(int(v) for v in json.loads(man.read_text(encoding="utf-8"))["pack_version"].split(".")) < (0, 1, 30):
        pytest.skip("this pack was built before the lines were extended")


def _along(r, coords):
    """(value, code) of the raster cells a line passes."""
    import geopandas as gpd
    import shapely
    line = gpd.GeoSeries([shapely.LineString(coords)], crs=4326).to_crs(3857).iloc[0]
    out = []
    for x, y in DW.line_cells(line, W.WORLD / 2 ** W.Z_FINE / W.TILE)[0].tolist():
        t = r.tile(W.Z_FINE, x // W.TILE, y // W.TILE)
        out.append((W.NODATA, 0) if t is None else (int(t[0][y % W.TILE, x % W.TILE]), int(t[1][y % W.TILE, x % W.TILE])))
    return out


@pytest.mark.pack
def test_pack_opens_the_14_gaps_and_leaves_the_3_closed():
    """A refused extension keeps its stretch without data, so no route at any depth can run out along it."""
    _built()
    r = W.Raster(RASTER)
    try:
        for no in sorted(PROPOSAL):
            v = _along(r, _ends(no))
            nodata, bridged = sum(d == W.NODATA for d, _ in v), sum(z == DW.CONF_BRIDGE for _, z in v)
            if no in APPROVED:
                # Rudder Cut (10): 400 m without a depth between two waters of ours, near its bank end, stay closed (a gap
                # between two banks is never bridged, 0051); the route passes 160 m beside it on our own depths
                assert nodata <= (60 if no == 10 else 0) and bridged > 10 and min(d for d, _ in v) >= W.need(10), no
            else:
                assert nodata > 30 and bridged == 0, no
    finally:
        r.close()


@pytest.mark.pack
@pytest.mark.parametrize("ft", [3, 5])
def test_pack_routes_reach_the_deep_water(ft):
    _built()
    from gisnav import routebench as RB
    legs = [(_line(no)["geometry"]["coordinates"][-1 if no == 6 else 0], _ends(no)[1]) for no in APPROVED]
    far = list(FROM_TO.values())
    res = RB.run_legs(legs + [(a, b) for a, b, _ in far], ft, RASTER, {})
    names = [_line(no)["id"] for no in APPROVED] + list(FROM_TO)
    for name, r in zip(names, res):
        assert r["found"], (name, r["reason"])
        assert r["shallow_km"] == 0 and RB.check_route(r, RASTER, ft)["under_not_red"] == 0, name
    assert all(r["km"] < (20 if n == "cut-tilloo-cut" else 9) for n, r in zip(names, res[:len(legs)]))
    assert all(r["km"] < km for r, (_, _, km) in zip(res[len(legs):], far))


def _cells(route):
    """(lon, lat, code) of the raster cells a route passes near Great Isaac."""
    from gisnav import routebench as RB
    f = RB._Fine(RASTER)
    cs = [RB._fine_cell(*c[:2]) for c in route["coords"]]
    seen = {q for a, b in zip(cs, cs[1:]) for q in RB._crossed(a, b)[0]}
    out = [(*W.cell_lonlat(x + 0.5, y + 0.5, W.Z_FINE), x, y) for x, y in seen]
    return [(lo, la, f.val(x, y, 1)) for lo, la, x, y in out if abs(lo + 78.8975) < 0.05 and abs(la - 26.0947) < 0.05]


@pytest.mark.pack
def test_pack_opens_the_gap_north_of_great_isaac():
    """The owner's short line (2026-12-28): deep water all along, the gap on "bridged, inferred" cells."""
    _built()
    r = W.Raster(RASTER)
    try:
        v = _along(r, LINES[ISAAC]["geometry"]["coordinates"])
    finally:
        r.close()
    assert {d for d, _ in v} == {W.DEEP} and v[0][1] == 3 and v[-1][1] == DW.CONF_GEBCO
    assert 50 < sum(z == DW.CONF_BRIDGE for _, z in v) < 65


@pytest.mark.pack
@pytest.mark.parametrize("ft", [3, 5])
def test_pack_nassau_bimini_with_one_point_in_between(ft):
    """Both ways in two legs over a point in the Northwest Providence Channel, across the line north of Great Isaac."""
    _built()
    from gisnav import routebench as RB
    nassau, mid, bimini = (-77.3523, 25.0840), (-78.6, 26.0), (-79.303, 25.722)
    for way in ([nassau, mid, bimini], [bimini, mid, nassau]):
        res = RB.run_legs(list(zip(way[:-1], way[1:])), ft, RASTER, {}, shared=True)
        assert all(r["found"] for r in res), [r["reason"] for r in res]
        assert all(r["shallow_km"] == 0 and RB.check_route(r, RASTER, ft)["under_not_red"] == 0 for r in res)
        assert sum(r["km"] for r in res) < 300                   # pilot 282 km; round West End it is 385
        cross = [r for r in res if any(z == DW.CONF_BRIDGE and abs(x + 78.8975) < 0.005 for x, _, z in _cells(r))]
        assert len(cross) == 1                                   # over the bridged gap, on the leg between the point and Bimini


# ---------------------------------------------------------------- off Andros Town and off Chub Cay (owner item 92, 2026-12-28)

def _with_short_lines():
    _built()
    r = W.Raster(RASTER)
    try:
        return {i: _along(r, LINES[i]["geometry"]["coordinates"]) for i in SHORT}
    finally:
        r.close()


@pytest.mark.pack
def test_pack_opens_the_strips_off_andros_town_and_chub_cay():
    """Water of ours on the bank side, the strip on "bridged, inferred" cells with the bank side's depth, then GEBCO."""
    for i, v in _with_short_lines().items():
        run = [z for _, z in v]
        k = [n for n, z in enumerate(run) if z == DW.CONF_BRIDGE]
        assert len(k) == k[-1] - k[0] + 1 and 50 < len(k) < 120, i                      # one strip, no hole in it
        assert set(run[:k[0]]) <= {7, 9} and set(run[k[-1] + 1:]) == {DW.CONF_GEBCO}, i
        assert min(d for d, _ in v) >= 90 and W.NODATA not in {d for d, _ in v}, i


@pytest.mark.pack
@pytest.mark.parametrize("ft", [3, 5])
def test_pack_nassau_to_andros_town_and_chub_cay_directly(ft):
    """Both ways, each in one leg; the bridged strip is used, no red."""
    _with_short_lines()
    from gisnav import routebench as RB
    nassau = (-77.3523, 25.0840)
    ends = {"own-andros-town-east": ((-77.7816, 24.7268), LIMIT["own-andros-town-east"]),
            "own-chub-cay-southwest": ((-77.9021, 25.4054), LIMIT["own-chub-cay-southwest"])}
    f = RB._Fine(RASTER)
    for i, (q, km) in ends.items():
        (x0, y0), (x1, y1) = LINES[i]["geometry"]["coordinates"]
        for r in RB.run_legs([(nassau, q), (q, nassau)], ft, RASTER, {}):
            assert r["found"], (i, r["reason"])
            assert r["shallow_km"] == 0 and RB.check_route(r, RASTER, ft)["under_not_red"] == 0 and r["km"] < km, (i, r["km"])
            cs = [RB._fine_cell(*c[:2]) for c in r["coords"]]
            hit = {c for a, b in zip(cs, cs[1:]) for c in RB._crossed(a, b)[0] if f.val(*c, 1) == DW.CONF_BRIDGE}
            on = [W.cell_lonlat(x + 0.5, y + 0.5, W.Z_FINE) for x, y in hit]
            assert sum(min(x0, x1) < lo < max(x0, x1) and abs(la - (y0 + y1) / 2) < 0.003 for lo, la in on) > 40, i
