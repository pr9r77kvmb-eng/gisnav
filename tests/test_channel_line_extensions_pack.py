"""The 14 channel lines out to deep water (owner item 90) on a built Bahamas pack, 0.1.30 or later: the gaps the build opened,
the three it must not have opened, and the viewer's own router (headless Chromium) along them. The cases that need no pack are
in test_channel_line_extensions.py (a file of their own: one Playwright at a time)."""
import json

import pytest

from gisnav import deepwater as DW
from gisnav import paths
from gisnav import waterroute as W

from test_channel_line_extensions import APPROVED, PROPOSAL, _ends, _line

RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
# Pilot on a scratch pack, 2026-12-28 (0.1.29 with these lines, connectors traced again), 3 and 5 ft: every cut found, 2.5 to
# 8.2 km from its bank end to the end of the extension (Tilloo at 5 ft 18.9 km, round by another cut), no red.
FROM_TO = {"George Town": ((-75.77, 23.52), (-75.65, 23.62), 25.0), "Highborne": ((-76.8338, 24.6992), (-76.70, 24.78), 18.5),
           "Nassau": ((-77.3523, 25.0840), (-77.5, 25.35), 40.0), "Little Harbour": ((-76.998, 26.3403), (-76.85, 26.33), 16.7)}


def _built():
    man = paths.PACKS / "bahamas" / "manifest.json"
    if not (RASTER.exists() and man.exists()):
        pytest.skip("Bahamas pack not built")
    if tuple(int(v) for v in json.loads(man.read_text(encoding="utf-8"))["pack_version"].split(".")) < (0, 1, 30):
        pytest.skip("this pack was built before the lines were extended")


def _along(r, no):
    """(value, code) of the raster cells the proposed extension of line `no` passes."""
    import geopandas as gpd
    import shapely
    line = gpd.GeoSeries([shapely.LineString(_ends(no))], crs=4326).to_crs(3857).iloc[0]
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
            v = _along(r, no)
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
