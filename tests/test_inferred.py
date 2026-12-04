"""Decision 0049 owner direction: inferred depths only where published readings are missing (no charted sounding,
depth contour or dredged area within 250 m, owner 2026-12-04), held inside a charted band's limits, never changing a published figure."""
import math

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, Point, box

from gisnav import inferred as I

R = 6378137.0
NODATA = -32768


def merc(lon, lat):
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def window(lon, lat, half_m, n):
    """EPSG:3857 bounds of a square window about half_m ground metres either side of (lon, lat)."""
    x, y = merc(lon, lat)
    k = half_m / math.cos(math.radians(lat))
    return (x - k, y - k, x + k, y + k), n


def centres(b, n):
    x0, y0, x1, y1 = b
    c = (x1 - x0) / n
    xs = x0 + (np.arange(n) + 0.5) * c
    ys = y1 - (np.arange(n) + 0.5) * c
    return np.meshgrid(xs, ys)


@pytest.mark.parametrize("lat", [0.0, 25.7, 47.0])
def test_missing_is_missing_m_ground_metres_from_a_sounding(lat):
    b, n = window(-79.3, lat, 3000, 300)                 # 20 m cells
    x, y = merc(-79.3, lat)
    rd = I.Readings([Point(x, y)])
    m = rd.missing(b, n)
    X, Y = centres(b, n)
    ground = np.hypot(X - x, Y - y) * np.cos(np.radians(I._lat(Y)))
    assert not m[ground < I.MISSING_M - 40].any()      # within MISSING_M (less a cell or two): readings are there
    assert m[ground > I.MISSING_M + 40].all()          # beyond: missing
    assert abs((1 - m.mean()) - math.pi * I.MISSING_M ** 2 / 6000 ** 2) < 0.01   # a MISSING_M disc in a 6 km square


def test_missing_counts_contours_and_readings_outside_the_window():
    b, n = window(-79.3, 25.7, 2000, 200)
    x0, y0, x1, y1 = b
    # a contour half of MISSING_M beyond the window's east edge still covers the cells within MISSING_M of it
    k = I.MISSING_M / 2 / math.cos(math.radians(25.7))
    rd = I.Readings([LineString([(x1 + k, y0 - 5000), (x1 + k, y1 + 5000)])])
    m = rd.missing(b, n)
    inside = int((I.MISSING_M / 2 - 40) / 20)            # 20 m cells covered, less a cell or two
    assert inside >= 3 and not m[:, -inside:].any() and m[:, :n // 2].all()
    assert I.Readings([]).missing(b, n).all()          # no readings at all: everything is missing


def test_rule_keeps_published_figures_and_band_limits():
    """Property test on random windows: an inferred depth never appears where a reading is within MISSING_M, never inside
    chart coverage outside a depth area, never outside its band's DRVAL1-DRVAL2; cells without SDB stay empty."""
    rng = np.random.default_rng(49)
    for _ in range(25):
        n = 64
        d = rng.integers(0, 1500, (n, n)).astype(np.int16)
        d[rng.random((n, n)) < 0.2] = NODATA
        miss = rng.random((n, n)) < 0.6
        covered = rng.random((n, n)) < 0.5
        lo = np.where(rng.random((n, n)) < 0.5, rng.integers(0, 400, (n, n)), -1).astype(np.int32)
        hi = np.where(lo >= 0, lo + rng.integers(0, 600, (n, n)), -1).astype(np.int32)
        out = I.inferred_where(d, miss, covered, lo, hi, NODATA)
        has = out != NODATA
        assert not (has & ~miss).any()
        assert not (has & covered & (lo < 0)).any()
        assert not (has & (d == NODATA)).any()
        inb = has & (lo >= 0)
        assert (out[inb] >= lo[inb]).all() and (out[inb] <= hi[inb]).all()
        free = has & (lo < 0)
        assert (out[free] == d[free]).all()             # outside any band the inferred value is the model's own
        assert (d == I.clamp_to_bands(d, np.full_like(lo, -1), hi, NODATA)).all()


def test_band_limits_take_the_narrowest_where_areas_overlap():
    import geopandas as gpd
    b = (0.0, 0.0, 100.0, 100.0)
    bands = gpd.GeoDataFrame({"lo_cm": [0, 180], "hi_cm": [540, 360]},
                             geometry=[box(0, 0, 100, 100), box(0, 0, 50, 100)], crs=3857)
    lo, hi = I.band_limits(bands, b, 10)
    assert (lo[:, :5] == 180).all() and (hi[:, :5] == 360).all()
    assert (lo[:, 5:] == 0).all() and (hi[:, 5:] == 540).all()
    lo0, _ = I.band_limits(bands.iloc[:0], b, 10)
    assert (lo0 == -1).all()


def test_depthconf_masks_satellite_candidates_near_a_sounding(monkeypatch):
    """The 0049 wide-band fill takes a satellite candidate only where readings are missing (router = switch mask);
    the owner's own depths are not inferences and are not masked."""
    from gisnav import depthconf as D
    from gisnav import waterroute as W
    x, y = 4456, 6972                                     # a z14 tile near Bimini
    x0, y0, x1, y1 = W.tile_bounds_m(W.Z_FINE, x, y)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rd = I.Readings([Point(cx, cy)])
    m = rd.missing((x0, y0, x1, y1), W.TILE)
    assert not m.all() and not m[118:138, 118:138].any()  # a tile is about 2.2 km: its central 170 m are within 250 m
    sv = np.full((256, 256), 60, np.uint8)
    import geopandas as gpd
    # a band charted from 3 ft (lo 10): 0049 holds; from 0 ft (lo 1) the band is no figure and 0051 lifts the rule
    wide = gpd.GeoDataFrame({"lo": [10], "hi": [55]}, geometry=[box(x0 - 50, y0 - 50, x1 + 50, y1 + 50)], crs=3857)
    empty = gpd.GeoDataFrame(geometry=[], crs=3857)
    monkeypatch.setattr(W, "sounding_caps", lambda inp, b, c, n: np.full((n, n), 32767, np.int16))
    monkeypatch.setattr(W, "hazard_caps", lambda inp, b, tr, c, n: np.full((n, n), 32767, np.int16))
    inp = {"drgare": None}
    lo, hi, cand, src, cap, excl = D.tile_inputs(x, y, wide, None, inp, sdb=lambda *_: sv, other=empty, rule=rd)
    assert (cand[~m] == 0).all() and (cand[m] == 60).all() and (src[m] == D.CONF_SDB).all()
    _, _, cand0, _, _, _ = D.tile_inputs(x, y, wide, None, inp, sdb=lambda *_: sv, other=empty)
    assert (cand0 == 60).all()                            # no rule: unchanged behaviour
    floor0 = wide.assign(lo=[1])
    _, _, cand1, src1, _, _ = D.tile_inputs(x, y, floor0, None, inp, sdb=lambda *_: sv, other=empty, rule=rd)
    assert (cand1 == 60).all() and (src1 == D.CONF_SDB).all()   # 0051: charted 0 ft is no figure


def test_clamp_never_wraps_on_deep_bands():
    """Red-team 2026-12-03: a band deeper than the int16 depth grid holds (DRVAL1 500 m) must not wrap to a shoal
    or "not water" value; it gets no inferred depth."""
    d = np.array([[500, 1200, NODATA]], np.int16)
    lo = np.array([[50000, 300, 0]], np.int32)
    hi = np.array([[100000, 1000, 540]], np.int32)
    out = I.clamp_to_bands(d, lo, hi, NODATA)
    assert out.tolist() == [[NODATA, 1000, NODATA]]
    out = I.inferred_where(d, np.ones(d.shape, bool), np.ones(d.shape, bool), lo, hi, NODATA)
    assert out.tolist() == [[NODATA, 1000, NODATA]]


def test_sdb_rule_apply_on_a_block():
    """sdb.layers.InferredRule.apply (what the display layers are traced from): nothing within MISSING_M of a sounding;
    inside chart coverage only in a depth area, held to its limits; outside coverage the model's own depth."""
    import geopandas as gpd
    from gisnav.sdb import layers as L
    b, n = window(-79.0, 25.0, 5000, 250)                  # 40 m cells, 10 km square
    x0, y0, x1, y1 = b
    xm = (x0 + x1) / 2
    rule = object.__new__(L.InferredRule)
    rule.I = I
    rule.rd = I.Readings([Point(x0 + 100, y1 - 100)])     # one sounding in the north-west corner
    rule.bands = gpd.GeoDataFrame({"lo_cm": [100], "hi_cm": [200]},
                                  geometry=[box(xm, y0, x1, (y0 + y1) / 2)], crs=3857)   # south-east quarter
    rule.cover = box(xm, y0, x1, y1)                         # the east half is charted
    d = np.full((n, n), 50, np.int16)
    out = rule.apply(d, b, n)
    near = ~rule.rd.missing(b, n)
    assert near.any() and (out[near] == NODATA).all()
    h = n // 2
    se, ne, w = out[h + 2:, h + 2:], out[:h - 2, h + 2:], out[:, :h - 2][~near[:, :h - 2]]
    assert (se == 100).all()                                 # clamped up to DRVAL1, never shoaler than the chart
    assert (ne == NODATA).all()                              # charted, no depth area: nothing inferred
    assert (w == 50).all()                                   # uncovered and missing: the model's own depth
