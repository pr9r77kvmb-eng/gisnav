"""Decision 0044 on the real rasters (separate module: routebench starts its own Playwright session): the owner's
cases on the Bahamas routing raster built in data/work (skipped where it is not built): Calabash Cay (owner screenshots
2026-12-03), Sweetings Cay - Moore's Island, Cat Cay - Bimini light by the east side, Andros Town - Nicholl's Town;
and south-florida's routes unchanged."""
import math

import pytest

from gisnav import bottom as BT
from gisnav import paths

pytest.importorskip("playwright.sync_api")

# ---------------------------------------------------------------- the owner's cases on the built Bahamas raster

RASTER = paths.DATA / "work" / "bahamas" / "waterroute" / BT.ROUTING_RASTER
GPKG = paths.DATA / "work" / "bahamas" / "bottom" / "bottom-hard.gpkg"
real = pytest.mark.skipif(not RASTER.exists(), reason="Bahamas routing raster with the bottom plane not built "
                                                       "(python -m gisnav.bottom routing)")
# End points (owner, 2026-12-03), located with the pack's name search and the imagery (decision 0044):
CALABASH = [(-77.9122, 24.9181), (-77.90174, 24.89973)]      # owner screenshots, NE of Calabash Cay (-77.9108, 24.8988)
CALABASH_OWNER = [(-77.9122, 24.9181), (-77.91023, 24.91517), (-77.90852, 24.91186), (-77.90681, 24.90894),
                  (-77.9051, 24.90562), (-77.90339, 24.9025), (-77.90174, 24.89973)]   # the thin red line, traced
SWEETINGS_MOORES = [(-77.8515, 26.6334), (-77.58102, 26.31762)]   # channel N of Sweetings Cay; Hard Bargain harbour
CAT_BIMINI = [(-79.2833, 25.5607), (-79.23, 25.69), (-79.235, 25.775), (-79.30061, 25.72958)]  # 2 via points, east
ANDROS_NICHOLLS = [(-77.7825, 24.7275), (-78.00274, 25.14644)]   # Fresh Creek mouth; off Nicholl's Town


def _km(c):
    return sum(math.hypot((b[0] - a[0]) * 111320 * math.cos(math.radians((a[1] + b[1]) / 2)), (b[1] - a[1]) * 110700)
               for a, b in zip(c, c[1:])) / 1000


def _legs(pts, opt):
    from gisnav import routebench as RB
    return RB.run_legs(list(zip(pts, pts[1:])), 4, RASTER, opt)


def _coral_m(coords):
    import geopandas as gpd
    import pyogrio
    import shapely
    xs, ys = [c[0] for c in coords], [c[1] for c in coords]
    g = pyogrio.read_dataframe(GPKG, bbox=(min(xs), min(ys), max(xs), max(ys)))
    ln = gpd.GeoSeries([shapely.LineString(coords)], crs=4326).to_crs(32617).iloc[0]
    g = g[g["bottom"] == "Coral/Algae"].to_crs(32617)
    return float(sum(ln.intersection(q).length for q in g.geometry if q.intersects(ln)))


@pytest.mark.pack
@real
def test_calabash_cay_routes_over_the_sand_flat():
    """Owner screenshots 2026-12-03 (min depth 4 ft): the route ran 3.10 km through the coral-head field (1.23 km red,
    shoalest 1 ft). Now: over the sand flat, within 21 % of the owner's line (owner, 2026-12-04: +15 % -> +21 %),
    crossing no Coral/Algae polygon. The route with hard bottom switched off ran through the coral field before the
    owner lift (0.1.17); since 0.1.18 it passes when it stays inside the reef line and fits the depth rule (owner,
    2026-12-04): nothing shallower than the 4 ft draft, and no more than 100 m east (reef side) of the owner's line."""
    old, new = _legs(CALABASH, {"hard": False})[0], _legs(CALABASH, {})[0]
    owner = _km(CALABASH_OWNER)
    assert owner == pytest.approx(2.29, abs=0.02)
    assert old["found"] and old["shallow_km"] == 0
    assert max(c[0] for c in old["coords"]) <= max(c[0] for c in CALABASH_OWNER) + 0.001   # ~100 m at 24.9 N
    assert new["found"] and new["km"] <= 1.21 * owner and new["shallow_km"] == 0
    assert _coral_m(CALABASH_OWNER) > 50
    assert _coral_m(new["coords"]) == 0               # a sand path exists, and the route keeps to it
    assert new["hard_km"] < 0.02


@pytest.mark.pack
@real
def test_owner_bahamas_cases():
    """(a) Sweetings Cay - Moore's Island across the Little Bahama Bank; (b) Cat Cay - Bimini light by the east (bank)
    side, two via points; (c) Andros Town - Nicholl's Town. Every leg is found, the length is sane, the route keeps off
    hard bottom at least as well as before, and (b) stays east of Bimini and rounds its north end."""
    # route length against the straight line through the points; Cat Cay - Bimini against the owner's own line instead
    # (owner, 2026-12-04: on the 0051 satellite depths the 4 ft route has nothing shallow and swings east of a cay and
    # 2.5-3 ft flats, 46.8 km; a length-only search gives 46.5 km; the owner line is 49.2 km, the AIS 2023 track 51.3)
    import json
    owner = {f["id"]: f for f in json.loads((paths.REPO / "curated" / "bahamas-channels-owner.geojson")
                                            .read_text(encoding="utf-8"))["features"]}
    cat_line_km = _km(owner["rt-cat-cay-bimini-east"]["geometry"]["coordinates"])
    assert cat_line_km == pytest.approx(49.2, abs=0.3)
    for pts, max_km in ((SWEETINGS_MOORES, 1.2 * _km(SWEETINGS_MOORES)), (CAT_BIMINI, cat_line_km),
                        (ANDROS_NICHOLLS, 1.3 * _km(ANDROS_NICHOLLS))):
        old, new = _legs(pts, {"hard": False}), _legs(pts, {})
        assert all(o["found"] and n["found"] for o, n in zip(old, new))
        assert sum(n["km"] for n in new) <= max_km
        for o, n in zip(old, new):
            assert n["km"] <= 1.1 * o["km"] and n["hard_km"] <= o["hard_km"] + 1e-9
    sw = _legs(SWEETINGS_MOORES, {})[0]
    assert 40 < sw["km"] < 52
    bim = _legs(CAT_BIMINI, {})
    assert sum(leg["shallow_km"] or 0 for leg in bim) == 0                  # nothing drawn red at 4 ft (0.1.20: 31.6 km)
    east = [c for leg in bim[:2] for c in leg["coords"]]
    assert all(lon > -79.29 for lon, lat in east if 25.68 < lat < 25.77)   # east of South and North Bimini
    assert max(lat for lon, lat in bim[2]["coords"]) > 25.76                 # round the north end to the light
    an_old, an_new = _legs(ANDROS_NICHOLLS, {"hard": False})[0], _legs(ANDROS_NICHOLLS, {})[0]
    assert an_new["hard_km"] < 0.5 * an_old["hard_km"]


SF = paths.PACKS / "south-florida" / "routing" / "depth.pmtiles"
BS = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
BEFORE = "9eb1196"                       # main before decision 0044: the router as the packs were built for
# 0039 search limits: decision 0047 changed them on purpose (least-shallow repairs, coarse cap)
LIMITS_BEFORE = {"repairsShallow": 0, "coarseMaxExp": 5e5}


def _router_before():
    import subprocess
    try:
        return subprocess.run(["git", "show", f"{BEFORE}:src/gisnav/viewer/waterrouting.js"], cwd=paths.REPO,
                              capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip(f"commit {BEFORE} not in this clone")


@pytest.mark.pack
@pytest.mark.parametrize("raster, legs", [
    (SF, [((-80.2310, 25.7255), (-80.3290, 25.5370)), ((-80.0850, 25.7650), (-80.1870, 25.7700)),
          ((-80.2310, 25.7255), (-80.1720, 25.6530))]),
    (BS, [CALABASH, (CALABASH_OWNER[2], ANDROS_NICHOLLS[0])])], ids=["south-florida", "bahamas-0.1.14"])
def test_packs_without_the_plane_route_as_before_this_decision(raster, legs):
    """A routing raster without the plane (south-florida; the Bahamas pack as released): the new router's default routes
    equal the router of commit BEFORE, cell for cell, at 4 and 12 ft."""
    if not raster.exists():
        pytest.skip(f"{raster} not built")
    import json
    man = raster.parent.parent / "manifest.json"
    planes = set(json.loads(man.read_text(encoding="utf-8")).get("routing", {}).get("depth", {})) if man.exists() else set()
    if planes & {"bottom", "channels"}:
        pytest.skip(f"{raster} carries the hard-bottom (0044) or channel (0047) plane: not a pack without it")
    from gisnav import routebench as RB
    old_js = _router_before()
    for d in (4, 12):
        a, b = RB.run_legs(legs, d, raster, LIMITS_BEFORE), RB.run_legs(legs, d, raster, {}, module=old_js)
        assert [r["coords"] for r in a] == [r["coords"] for r in b]
        assert [r["pieces"] for r in a] == [r["pieces"] for r in b] and all(not r["hard_km"] for r in a)
