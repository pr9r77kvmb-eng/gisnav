"""Owner route cases on the built Bahamas pack (the raster the app loads, packs/bahamas/routing/depth.pmtiles), run with
the viewer's own router (gisnav.routebench, headless Chromium) at the app's defaults.

Bimini - Chub Cay (owner, 2026-12-04, docs/screenshots/owner/2026-12-04-bimini-chub-route-redline.png): the route ran
east along the north of the Great Bahama Bank, turned south, ran due east along 25.5 N to the ENC US3FL1CH cell edge
(-78.1667) and then north-east into the Northwest Channel: the owner channel line rt-bimini-chub-bank it followed was a
2026-12-03 router candidate built through a fixed via point (-78.55, 25.5) on the raster before decision 0051, where
the wide chart bands of US3FL1CH read 0.1 m or their 5.4 m floor (docs/bimini-chub-dog-leg.md). The reference is the
owner's red line, georeferenced on the screenshot's ENC sounding figures
(tests/fixtures/bimini-chub-owner-redline.geojson, residual in its properties)."""
import json
import math
import subprocess

import pytest

from gisnav import paths

pytest.importorskip("playwright.sync_api")

RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
MARINE = paths.work("bahamas", "marine") / "marine-full.gpkg"     # packs no longer carry features/marine.gpkg: with it these cases skipped unseen
REDLINE = paths.REPO / "tests" / "fixtures" / "bimini-chub-owner-redline.geojson"
built = pytest.mark.skipif(not (RASTER.exists() and MARINE.exists()), reason="Bahamas pack not built")

# End points: the owner line's own ends (Bimini, bank side, as the channel_review leg and the Cat Cay case; Chub Cay
# cut, bank side). At the app's 4 ft default.
BIMINI_CHUB = [(-79.230008, 25.689994), (-77.925038, 25.41502)]
DFT = 4
# Criteria (set 2026-12-04 from the georeferencing residual, RMS 39 m / max 123 m on 43 soundings, and the owner's
# stroke, about 2 px = 100 m wide):
MAX_OFFSET_M = 500        # the route within 500 m of the red line along the red line's whole span, and back
LEN_RATIO = (0.95, 1.05)  # route length over the red line's span / red line length
AXIS_DEG = 1.5            # a straight leg within 1.5 deg of due N-S or E-W ...
AXIS_MAX_KM = 5.0         # ... and longer than 5 km inside the red line's longitudes is a grid artifact
COVR_M = 250              # route length within 250 m of an ENC cell coverage edge (M_COVR) ...
COVR_MAX_KM = 2.0         # ... at most 2 km (crossings only, no leg along one)
KM_MAX = 141.0            # 138.2 km after the fix (+2 %); the dog-leg route was 139.9 km
OLD_LINE_REV = "55e4c16"  # curated/bahamas-channels-owner.geojson with the 2026-12-03 router line


def _utm(coords):
    import geopandas as gpd
    import shapely
    return gpd.GeoSeries([shapely.LineString(coords)], crs=4326).to_crs(32617).iloc[0]


def _red():
    f = json.loads(REDLINE.read_text(encoding="utf-8"))["features"][0]
    return f["geometry"]["coordinates"], f["properties"]


def offsets(coords, red_ll):
    """(max offset red -> route, max offset route -> red over the red line's span, length ratio over that span), m."""
    import numpy as np
    import shapely
    from shapely.ops import substring
    r, red = _utm(coords), _utm(red_ll)
    off = max(r.distance(red.interpolate(t)) for t in np.linspace(0, red.length, 400))
    a, b = sorted((r.project(shapely.Point(red.coords[0])), r.project(shapely.Point(red.coords[-1]))))
    seg = substring(r, a, b)
    back = max(red.distance(seg.interpolate(t)) for t in np.linspace(0, seg.length, 400))
    return off, back, seg.length / red.length


def axis_legs_km(coords, lon_span):
    """Straight legs (between route vertices) within AXIS_DEG of due N-S or E-W, inside lon_span, in km."""
    out = []
    for (x0, y0), (x1, y1) in zip(coords, coords[1:]):
        if not (lon_span[0] <= (x0 + x1) / 2 <= lon_span[1]):
            continue
        k = math.cos(math.radians((y0 + y1) / 2))
        dx, dy = (x1 - x0) * 111320 * k, (y1 - y0) * 110700
        km = math.hypot(dx, dy) / 1000
        ang = math.degrees(math.atan2(abs(dy), abs(dx)))
        if km > 0.5 and (ang < AXIS_DEG or ang > 90 - AXIS_DEG):
            out.append(km)
    return out


def covr_km(coords):
    """Route length (km) within COVR_M of an ENC M_COVR cell edge on the bank (the pack's marine.gpkg)."""
    import geopandas as gpd
    import pyogrio
    import shapely
    xs, ys = [c[0] for c in coords], [c[1] for c in coords]
    g = pyogrio.read_dataframe(MARINE, layer="m_covr", bbox=(min(xs), min(ys), max(xs), max(ys))).to_crs(32617)
    edges = shapely.union_all([q.boundary for q in g.geometry]).buffer(COVR_M)
    return _utm(coords).intersection(edges).length / 1000


def check(coords, red_ll):
    """The case's criteria on a line; returns the list of failures (empty = pass)."""
    lon_span = (min(c[0] for c in red_ll), max(c[0] for c in red_ll))
    off, back, ratio = offsets(coords, red_ll)
    axis, cov = axis_legs_km(coords, lon_span), covr_km(coords)
    bad = []
    if off > MAX_OFFSET_M or back > MAX_OFFSET_M:
        bad.append(f"offset from the red line {off:.0f} / {back:.0f} m > {MAX_OFFSET_M}")
    if not LEN_RATIO[0] <= ratio <= LEN_RATIO[1]:
        bad.append(f"length ratio {ratio:.3f} outside {LEN_RATIO}")
    if any(km > AXIS_MAX_KM for km in axis):
        bad.append(f"axis-parallel legs {[round(k, 1) for k in axis if k > AXIS_MAX_KM]} km")
    if cov > COVR_MAX_KM:
        bad.append(f"{cov:.1f} km along ENC cell edges")
    return bad


def test_red_line_reference_is_trustworthy():
    """The digitised red line: fitted on enough soundings, residual far under the 300 m limit of the brief."""
    red_ll, p = _red()
    fit = p["residual_ground_m"]
    assert fit["control_points"] >= 20 and fit["rms_m"] < 100 and fit["max_m"] < 300 and fit["loo_max_m"] < 300
    km = _utm(red_ll).length / 1000
    assert km == pytest.approx(45.0, abs=0.5)
    assert -78.60 < red_ll[0][0] < -78.54 and -78.18 < red_ll[-1][0] < -78.14   # the middle of the bank


@pytest.mark.pack
@built
def test_criteria_reject_the_dog_leg_line():
    """The criteria catch the artifact: the 2026-12-03 router line fails them (due south at -78.55, due east along
    25.5 N, along the US3FL1CH top edge at 25.6667 N)."""
    try:
        old = subprocess.run(["git", "show", f"{OLD_LINE_REV}:curated/bahamas-channels-owner.geojson"],
                             cwd=paths.REPO, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip(f"commit {OLD_LINE_REV} not in this clone")
    line = next(f for f in json.loads(old)["features"] if f["id"] == "rt-bimini-chub-bank")["geometry"]["coordinates"]
    bad = check(line, _red()[0])
    assert any("axis-parallel" in b for b in bad) and any("offset" in b for b in bad)
    assert covr_km(line) > 10


@pytest.mark.pack
@built
def test_owner_bimini_chub_cay_follows_the_red_line():
    """Bimini - Chub Cay at 4 ft on the pack: found, no leg along a grid / coverage edge, within MAX_OFFSET_M of the
    owner's red line and within LEN_RATIO of its length, sane total length, next to nothing drawn red."""
    from gisnav import routebench as RB
    r = RB.run_legs([tuple(BIMINI_CHUB)], DFT, RASTER, {})[0]
    assert r["found"], r["reason"]
    assert check(r["coords"], _red()[0]) == []
    assert r["km"] <= KM_MAX
    assert r["shallow_km"] < 0.5


# ---------------------------------------------------------------- Bimini - Morgan's Bluff (owner, 2026-12-06)
# Owner, 2026-12-06: "add this route to the Bahamas router for Bimini to Morgan's bluff", with the GPX drawn in the web
# viewer (14 points, Morgan's Bluff to Bimini), kept as drawn in tests/fixtures/ and added to the owner channel lines as
# own-bimini-morgans-bluff (scripts/oneoff/owner_route_morgans_bluff_2026_12_06.py). The line reaches the router only
# through the rebuild (channels build + routing, depthconf bridge): the case fails on a pack older than 0.1.23.
# Pilot on the 0.1.22 pack (without the line), 2026-12-06: Morgan's Bluff -> Bimini found, 151.1 km, 0.16 km red, but
# up to 12.0 km off the owner's line; Bimini -> Morgan's Bluff not found ("search limit reached"; found when split at
# Russell Light). Criteria as the Bimini - Chub case, with the owner's line as the reference (positions exact, no
# georeferencing error); the line itself: 148.6 km, 1.6 km within 250 m of an ENC cell edge, no axis leg.
# On the 0.1.23 pack (routing0123, pg-run #190), 2026-12-06: Morgan's Bluff -> Bimini 148.84 km, 0.16 km red, max
# offset 323 / 342 m, ratio 1.003: passes. Bimini -> Morgan's Bluff still "search limit reached": the two coarse searches
# hit their scaled cap (coarseCap(141.0 km) = 822 k each, 1.64 M expansions in all); with coarseMaxExp 1.4 M it finds
# 148.68 km, 0.12 km red, every criterion met (1.0 M: still capped). A router setting, not the pack (owner item 26).
# Since 2026-12-06 each mode's first coarse search may run on to coarseCapFirst (1.4 M at 141 km; the deep and
# least-shallow searches need 1.107 M and 1.113 M): found, 148.68 km, 0.12 km red, both ways pass.
MB_GPX = paths.REPO / "tests" / "fixtures" / "owner-route-morgans-bluff-bimini-20261206.gpx"
MB_ID = "own-bimini-morgans-bluff"
MB_PACK = (0, 1, 23)
MB_KM_MAX = 156.0        # 1.05 x the line's 148.6 km


def _mb_line():
    import re
    gpx = MB_GPX.read_text(encoding="utf-8")
    return [(float(lo), float(la)) for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', gpx)]


def test_morgans_bluff_owner_line_matches_the_gpx():
    """The curated owner line is the owner's GPX as drawn (6 decimals), an owner-channel line with no depth."""
    line = _mb_line()
    f = next(x for x in json.loads((paths.REPO / "curated" / "bahamas-channels-owner.geojson").read_text(
        encoding="utf-8"))["features"] if x["id"] == MB_ID)
    p = f["properties"]
    assert p["kind"] == "owner-channel" and p["source"] == "owner" and p["depth_ft"] is None
    assert len(f["geometry"]["coordinates"]) == len(line) == 14
    for (x, y), (a, b) in zip(f["geometry"]["coordinates"], line):
        assert abs(x - a) < 1e-6 and abs(y - b) < 1e-6
    assert _utm(line).length / 1000 == pytest.approx(148.6, abs=0.2)
    if MARINE.exists():
        assert check(line, line) == []                              # the criteria pass on the line itself


def _pack_version():
    v = json.loads((paths.PACKS / "bahamas" / "manifest.json").read_text(encoding="utf-8"))["pack_version"]
    return tuple(int(x) for x in v.split("."))


@pytest.mark.pack
@built
@pytest.mark.parametrize("way", ["bimini-to-morgans-bluff", "morgans-bluff-to-bimini"])
def test_owner_bimini_morgans_bluff_follows_the_owner_line(way):
    """Bimini - Morgan's Bluff at 4 ft on the pack, both ways (the owner asked Bimini to Morgan's Bluff and drew it the
    other way), between the line's own ends: found, within MAX_OFFSET_M of the owner's line and back, LEN_RATIO of its
    length, no axis leg over AXIS_MAX_KM, at most COVR_MAX_KM along ENC cell edges, at most MB_KM_MAX, under 0.5 km
    drawn red."""
    from gisnav import routebench as RB
    assert _pack_version() >= MB_PACK, "the owner line reaches the router from the 0.1.23 pack on: rebuild the pack"
    line = _mb_line()
    leg = (line[-1], line[0]) if way == "bimini-to-morgans-bluff" else (line[0], line[-1])
    r = RB.run_legs([leg], DFT, RASTER, {})[0]
    assert r["found"], r["reason"]
    assert check(r["coords"], line) == []
    assert r["km"] <= MB_KM_MAX
    assert r["shallow_km"] < 0.5


# ---------------------------------------------------------------- Bimini - Andros Town at 3 ft (owner, 2026-12-06)
# Owner, 2026-12-06, on the 0.1.23 pack (screenshot: Water mode, 3 ft, point 1 at Bimini, point 2 on the east coast of
# north Andros): "No route found on leg 1 (search limit reached)"; "There are multiple owner drawn tracks that
# together allow for easy computation of this route." The tracks: own-bimini-morgans-bluff (148.6 km) and
# rt-andros-town-nicholls (55.9 km), their ends 4.5 km apart round the north of Andros. Before (router e40a65e): both
# modes' coarse searches hit their 1.4 M cap, 2.8 M expansions, 2.5 s, no route. The end points here: Bimini as on the
# screenshot, and the Andros Town end of the owner line (the screenshot's point is not recorded to better than a km).
# Pilot with the known-channel search (decision 0053), headless Chromium, 2026-12-06: found, 210.3 km, 0.75 km red,
# 6.4 s, 182 MB held. Criteria set after that pilot: found along the two lines (at most 1.05 x 209 km = 219.5 km), at
# most 1.5 km red, inside the memory ceiling, under 20 s (three times the pilot: the box's timings vary), within
# 5.5 km of the Bimini - Morgan's Bluff line along that line (pilot 4.5 km).
# Since pack 0.1.24 the connector search (decision 0054) finds the leg before the known-channel search runs, so the case
# accepts a route found by any search (2026-12-28, owner item 38); the limits are unchanged. Pack 0.1.29, 2026-12-28:
# 213.7 km, no red, 3.1 km off the line at most, 188 MB, 4.4-5.0 s on a loaded box.
BA_LEG = ((-79.300, 25.722), (-77.782, 24.727))
BA_DFT = 3
BA_KM_MAX = 219.5
BA_RED_KM_MAX = 1.5
BA_MS_MAX = 20000
BA_OFF_M = 5500


@pytest.mark.pack
@built
def test_owner_bimini_andros_town_routes_along_the_owner_lines():
    """Bimini - Andros Town at 3 ft: found, by whichever search, along the owner's two lines, within the leg's memory
    ceiling. The open search alone (no connectors, no known-channel search) still runs out."""
    import re
    from gisnav import routebench as RB
    assert _pack_version() >= MB_PACK, "the owner line reaches the router from the 0.1.23 pack on: rebuild the pack"
    r = RB.run_legs([BA_LEG], BA_DFT, RASTER, {})[0]
    st = r["stats"]
    assert r["found"], r["reason"]
    assert r["km"] <= BA_KM_MAX and r["shallow_km"] <= BA_RED_KM_MAX
    src = (paths.REPO / "src" / "gisnav" / "viewer" / "waterrouting.js").read_text(encoding="utf-8")
    assert st["mem_peak"] <= float(re.search(r"MEM_MAX = (\w+)", src).group(1))
    assert st["total_ms"] < BA_MS_MAX
    # the route stays in the water searched round the Bimini - Morgan's Bluff line: 48 coarse cells of 69 m, counted
    # with diagonal steps (4.7 km), and the corridor of the fine search; pilot 4.5 km at most, cutting the line's bends
    import numpy as np
    line, route = _utm(_mb_line()), _utm(r["coords"])
    assert max(route.distance(line.interpolate(t)) for t in np.linspace(0, line.length, 60)) < BA_OFF_M
    off = RB.run_legs([BA_LEG], BA_DFT, RASTER, {"band": False}, connectors=None)[0]
    assert not off["found"] and off["reason"] == "search limit reached"      # the answer of before, kept for the record


# ---------------------------------------------------- Bimini - Andros crossing (owner GPX, 2026-12-06 evening, item 30)
# Offered a check of "the crossing you use" after the one red spot on the 4 ft Bimini -> Andros Town route (the 0.1 m
# chart-edge column at 78.1667 W, CATZOC D, ENC US3FL1CH), the owner sent a GPX drawn in the web viewer, no text:
# own-bimini-andros-crossing, 34.8 km, 25.4745 N 78.4259 W to 25.3638 N 78.1163 W. Its ends lie 54 m and 360 m from
# the Bimini - Morgan's Bluff line; between them it runs up to 3.2 km north of that line (33.2 km there).
# Measured 2026-12-06, router on main (headless Chromium), between the crossing's own ends, 3 and 4 ft, both ways:
#   pack 0.1.23 (the crossing not in its channel plane): 33.5 km along the Bimini - Morgan's Bluff line (358 m from
#     it at most), 3.2 km from the crossing; 0.017 km red, the column at 25.3853 N.
#   what-if, 0.1.23 with the crossing added to plane 4: the same (33.5 km along the Morgan's Bluff line, the shorter of
#     two owner lines).
#   what-if, also without the Morgan's Bluff line in plane 4: 34.7 km within 62 m of the crossing, the case's
#     criteria pass; 0.017 km red, the column at 25.4095 N.
# Which line wins: the owner, 2026-12-28 (item 33): "route along your Bimini to Andros crossing". Since then the router takes
# the crossing between its ends (decision 0069: manifest routing.prefer, waterrouting.js preferLines; on a pack built before
# it the case runs with the entry the next build writes, routebench.prefer_for), but a Bimini - Morgan's Bluff trip keeps
# that line. Pack 0.1.29, 3 and 4 ft, both ways: 34.7-34.8 km within 63 m of the crossing, no red (before: 33.5 km along the
# Morgan's Bluff line).
AC_GPX = paths.REPO / "tests" / "fixtures" / "owner-route-bimini-andros-crossing-20261207.gpx"
AC_ID = "own-bimini-andros-crossing"
AC_KM_MAX = 36.6           # 1.05 x the line's 34.8 km
AC_RED_KM_MAX = 0.05       # one chart-edge cell, crossed obliquely (router 0.017 km)
AC_COLUMN = (-78.1668, -78.1665)   # the 0.1 m column (z14 cell -78.166695 .. -78.166609), one cell either side


def _ac_line():
    import re
    gpx = AC_GPX.read_text(encoding="utf-8")
    return [(float(lo), float(la)) for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', gpx)]


def _owner_line(fid):
    return next(x for x in json.loads((paths.REPO / "curated" / "bahamas-channels-owner.geojson").read_text(
        encoding="utf-8"))["features"] if x["id"] == fid)


def _under(coords, need, step=1.0):
    """(lon, lat) of the samples every `step` m along a line whose routing-raster depth is under `need` dm."""
    import geopandas as gpd
    import numpy as np
    from gisnav.waterroute import Raster
    u = _utm(coords)
    pts = gpd.GeoSeries([u.interpolate(d) for d in np.arange(0, u.length, step)], crs=32617).to_crs(4326)
    r = Raster(RASTER)
    try:
        return [(p.x, p.y) for p in pts if r.cell(p.x, p.y)[0] < need]
    finally:
        r.close()


def test_crossing_owner_line_matches_the_gpx():
    """The curated line is the owner's GPX as drawn (6 decimals): owner-channel, no depth, dated from the GPX name."""
    line = _ac_line()
    f = _owner_line(AC_ID)
    p = f["properties"]
    assert p["kind"] == "owner-channel" and p["source"] == "owner" and p["depth_ft"] is None and p["edited"]
    assert p["updated"] == p["imported"] == "2026-12-07"
    assert len(f["geometry"]["coordinates"]) == len(line) == 11
    for (x, y), (a, b) in zip(f["geometry"]["coordinates"], line):
        assert abs(x - a) < 1e-6 and abs(y - b) < 1e-6
    assert _utm(line).length / 1000 == pytest.approx(34.8, abs=0.1)


@pytest.mark.pack
@built
def test_crossing_owner_line_depths_on_the_pack():
    """Along the line (1 m samples) the only water under 4 ft (13 dm) is the chart-edge column at 78.1667 W (0.1 m,
    published, not opened here: task #308); on 0.1.23 a 10 m crossing at 25.4090 N, the rest 19 dm or more."""
    bad = _under(_ac_line(), 13)
    assert len(bad) <= 15
    assert all(AC_COLUMN[0] <= x <= AC_COLUMN[1] for x, _ in bad), bad


@pytest.mark.pack
@built
@pytest.mark.parametrize("dft", [3, 4])
@pytest.mark.parametrize("way", ["west-to-east", "east-to-west"])
def test_owner_bimini_andros_crossing_routes_along_an_owner_line(dft, way):
    """Between the crossing's ends at 3 and 4 ft, both ways: found, at most AC_KM_MAX, red only in the chart-edge
    column, and along one of the owner's two lines there (within MAX_OFFSET_M of it along the whole route)."""
    import numpy as np
    from gisnav import routebench as RB
    line = _ac_line()
    leg = (line[0], line[-1]) if way == "west-to-east" else (line[-1], line[0])
    r = RB.run_legs([leg], dft, RASTER, {})[0]
    assert r["found"], r["reason"]
    assert r["km"] <= AC_KM_MAX and r["shallow_km"] <= AC_RED_KM_MAX
    bad = _under(r["coords"], math.ceil(dft * 3.048))
    assert all(AC_COLUMN[0] <= x <= AC_COLUMN[1] for x, _ in bad), bad
    route = _utm(r["coords"])
    off = {fid: max(_utm(_owner_line(fid)["geometry"]["coordinates"]).distance(route.interpolate(t))
                    for t in np.linspace(0, route.length, 200)) for fid in (AC_ID, MB_ID)}
    assert min(off.values()) <= MAX_OFFSET_M, off


@pytest.mark.pack
@built
def test_owner_bimini_andros_crossing_follows_the_crossing():
    """The route between the crossing's ends follows the owner's crossing (the case's criteria against it)."""
    from gisnav import routebench as RB
    line = _ac_line()
    r = RB.run_legs([(line[0], line[-1])], DFT, RASTER, {})[0]
    assert r["found"] and check(r["coords"], line) == []


@pytest.mark.pack
@built
@pytest.mark.parametrize("dft", [3, 4])
def test_owner_andros_town_bimini_takes_the_crossing(dft):
    """Andros Town -> Bimini passes both ends of the crossing: it follows it too, both ways (0069; before, this way ran
    3.2 km south of it on the Morgan's Bluff line), without red."""
    import numpy as np
    from gisnav import routebench as RB
    line = _utm(_ac_line())
    for leg in (BA_LEG[::-1], BA_LEG):
        r = RB.run_legs([leg], dft, RASTER, {})[0]
        assert r["found"], r["reason"]
        assert r["km"] <= BA_KM_MAX and r["shallow_km"] <= AC_RED_KM_MAX
        route = _utm(r["coords"])
        assert max(route.distance(line.interpolate(t)) for t in np.linspace(0, line.length, 100)) <= MAX_OFFSET_M
