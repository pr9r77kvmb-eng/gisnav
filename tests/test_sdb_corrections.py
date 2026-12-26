"""Listed corrections of the satellite depths (gisnav.sdb.corrections): a rebuild keeps them, they only lower a depth unless they
are a ramp, and the search finds the places a laser track contradicts. No network, no data."""
import json

import numpy as np
import pytest
from pyproj import Transformer
from rasterio.transform import from_origin

from gisnav import paths
from gisnav.sdb import corrections as C, settings

CRS = "EPSG:32617"
TR = from_origin(700000, 2700000, 20, 20)


def _ll(x, y):
    return Transformer.from_crs(CRS, 4326, always_xy=True).transform(x, y)


def _cap(rows, cols, cm, tr=TR):
    return {"type": "Feature", "geometry": C._polygon(np.array(rows), np.array(cols), tr, CRS), "properties": {"kind": "cap", "max_cm": cm}}


def test_a_cap_lowers_exactly_its_pixels_and_never_deepens_or_draws():
    d = np.full((60, 60), 200, np.int16)
    d[20, 21], d[20, 22] = 80, C.NODATA
    r = d.copy()
    r[21, 20] = C.NODATA
    rows, cols = [20, 20, 20, 21, 22, 23], [20, 21, 22, 20, 21, 22]            # with parts that touch at a corner only
    before = d.copy()
    assert C.apply("17XXX", d, r, TR, CRS, [_cap(rows, cols, 100)]) == 4
    m = np.zeros(d.shape, bool)
    m[rows, cols] = True
    assert (d[~m] == before[~m]).all()
    assert d[20, 20] == 100 and d[20, 21] == 80 and d[20, 22] == C.NODATA                      # shallower and blank stay
    assert r[20, 20] == 100 and r[21, 20] == C.NODATA


def test_a_cap_holds_at_10_m_and_in_the_next_utm_zone():
    f = [_cap([20, 21], [20, 20], 100)]
    d = np.full((120, 120), 200, np.int16)
    assert C.apply("17XXX", d, d.copy(), from_origin(700000, 2700000, 10, 10), CRS, f) == 8
    lon, lat = _ll(700410, 2699580)
    x, y = Transformer.from_crs(4326, "EPSG:32618", always_xy=True).transform(lon, lat)
    d = np.full((40, 40), 200, np.int16)
    C.apply("18XXX", d, d.copy(), from_origin(x - 400, y + 400, 20, 20), "EPSG:32618", f)
    assert d[19:21, 19:21].max() == 100 and 2 <= (d == 100).sum() <= 12


def test_a_ramp_fades_out_on_its_side_only():
    (x0, y0), (x1, y1) = _ll(700600, 2698900), _ll(700600, 2699900)
    f = {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[x0, y0], [x1, y1]]},
         "properties": {"kind": "ramp", "tiles": ["17XXX"], "side": "west", "raise_cm": 40, "width_m": 400, "from_cm": 300}}
    d = np.full((60, 60), 500, np.int16)
    d[30, 28] = 250
    e = d.copy()
    assert C.apply("18XXX", e, e.copy(), TR, CRS, [f]) == 0 and (e == d).all()                     # another tile
    C.apply("17XXX", d, d.copy(), TR, CRS, [f])
    row = d[31]
    assert 538 <= row[29] <= 540 and 519 <= row[20] <= 522 and row[8] == 500 and (row[31:] == 500).all()
    assert d[30, 28] == 250                                                                     # shallower than from_cm: kept
    assert d[0, 29] == 500 or d[0, 29] < 540                                                   # past the end it fades


def test_a_blank_takes_the_depth_away_and_wins():
    d, r = _layer(200)
    d[5, 5], d[21, 20] = C.NODATA, 0
    r[5, 5] = C.NODATA
    b = _cap([20, 21, 5], [20, 20, 5], 0)
    b["properties"] = {"kind": "blank"}
    before = d.copy()
    assert C.apply("17XXX", d, r, TR, CRS, [b, _cap([20, 30], [20, 30], 100)]) == 4          # the capped pixel counts twice
    assert (d[[20, 21, 5], [20, 20, 5]] == C.NODATA).all() and (r[[20, 21, 5], [20, 20, 5]] == C.NODATA).all()
    before[[20, 21], [20, 20]], before[30, 30] = C.NODATA, 100
    assert (d == before).all()


def test_caps_win_over_ramps_and_an_unknown_kind_stops():
    with pytest.raises(ValueError):
        C.apply("17XXX", np.zeros((2, 2), np.int16), np.zeros((2, 2), np.int16), TR, CRS,
                [{"properties": {"kind": "lift"}, "geometry": None}])


def _layer(v):
    return np.full((60, 60), v, np.int16), np.full((60, 60), v, np.int16)


def test_open_means_the_estimate_less_one_foot_or_two_outside_the_routable_mask():
    est = np.array([183, 182, 212, 213, 300], np.int16)                                         # 6 ft = 183 cm, 7 ft = 213 cm
    r = np.array([150, 150, C.NODATA, C.NODATA, 0], np.int16)
    assert C.is_open(est, r, 5).tolist() == [True, False, False, True, False]


def test_search_gives_back_a_small_patch_and_only_a_spot_of_new_water():
    old = _layer(180)
    est, route = _layer(180)
    est[30, 25:35] = 190                                                                        # half an inch of new water
    xy = np.column_stack([700000 + np.arange(505, 700, 15.0), np.full(13, 2700000 - 30 * 20 - 10.0)])
    laser = np.full(13, 90.0)
    p = C.opened(est, route, old, xy, laser, TR, 20)
    assert [q["ft"] for q in p] == [5] and p[0]["how"] == "patch" and len(p[0]["rows"]) == 10
    assert not C.opened(est, route, old, xy, laser + 100, TR, 20)                                  # the laser agrees with the map
    assert not C.opened(est, route, old, xy[:4], laser[:4], TR, 20)                                # too few readings
    blank = (np.full((60, 60), C.NODATA, np.int16),) * 2
    est, route = _layer(400)
    p = [q for q in C.opened(est, route, blank, xy, laser, TR, 20) if q["ft"] == 5]
    assert len(p) == 1 and p[0]["how"] == "spot" and 50 < len(p[0]["rows"]) < 400


def test_merge_joins_overlaps_with_the_least_depth():
    a, b, c = _cap([10, 11], [10, 10], 120), _cap([11, 12], [10, 10], 90), _cap([40], [40], 50)
    for f, ft in ((a, 5), (b, 6), (c, 6)):
        f["properties"].update(km2=0.0008, boat_ft=ft, against="today", passes=["1:2020-01-01"], laser_ft=3.0, laser_n=6, lat=24.4)
    m = C.merge([a, b, c])
    assert len(m) == 2 and m[0]["properties"]["max_cm"] == 90 and m[0]["properties"]["boat_ft"] == [5, 6]
    assert m[0]["properties"]["km2"] == pytest.approx(0.0012, rel=0.02)


def test_the_support_is_a_depth_most_readings_reach():
    assert C.support_cm(np.array([100.0, 110, 120, 130, 140])) == 110 and C.support_cm(np.array([-20.0] * 5)) == 1


def test_the_bahamas_list_is_complete():
    s = settings("bahamas")
    f = C.load(s.depth_corrections)
    assert f and (paths.REPO / "curated" / s.depth_corrections).exists()
    for q in f:
        p = q["properties"]
        assert p["reason"] and p["kind"] in ("cap", "ramp", "blank")
        if p["kind"] == "cap":
            assert 0 < p["max_cm"] < 7 * 30.48 and (p.get("passes") or p.get("rule") == "0063") and -80.75 < p["lon"] < -72.6 and 20.8 < p["lat"] < 27.6
    nine = json.dumps([q["properties"].get("place") for q in f])
    assert all(str(k) in nine for k in range(1, 10))
    assert settings("south-florida").depth_corrections == "" and C.load("") == []


def test_router_rule_is_the_routers_own():
    """search() must see what the router sees: whole dm, rounded to the safe side (a 5 ft boat needs 6.25 ft on the map, not 6.0)."""
    import math

    from gisnav.sdb import layers as L
    e = np.arange(1, 1200, dtype=np.int16)
    for ft in C.DRAFTS:
        need = math.ceil(round(3.048 * ft, 6))
        for band3 in (5, C.NODATA):
            rt = np.full(e.shape, band3, np.int16)
            v = L.route_values(L.route_pixels(e, rt, True)[0])
            assert ((v != 255) & (v >= need) == C.is_open(e, rt, ft, "router")).all()
        assert not C.is_open(np.int16([185]), np.int16([5]), 5, "router")[0] and C.is_open(np.int16([185]), np.int16([5]), 5)[0]


def test_the_pass_west_of_andros_is_out_of_the_check_there_only():
    """Owner, 2026-12-26 (0063 item 9): the named stretch of the named date leaves the check; everything else stays, the fit's list too."""
    import pandas as pd
    p = pd.DataFrame([(1315, "2018-12-23", 24.36), (1315, "2018-12-23", 24.45), (1315, "2018-12-23", 24.82), (1315, "2019-03-24", 24.45),
                      (606, "2018-12-23", 24.45)], columns=["track", "date", "lat"])
    assert C.check_laser(p, "bahamas").index.tolist() == [0, 2, 3, 4] and len(C.check_laser(p, "south-florida")) == 5
    assert not any("1315" in s for s in settings("bahamas").dropped_passes)
    places = [q["properties"].get("place") for q in C.load(settings("bahamas").depth_corrections)]
    assert [1] in places and any(8 in (k or []) for k in places)                              # places 1 and 8 stay closed
