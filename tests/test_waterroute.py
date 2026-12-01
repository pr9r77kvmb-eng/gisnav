"""Decision 0027: depth raster encoding and conservative rasterisation (synthetic data, no pack needed)."""
import geopandas as gpd
import numpy as np
import pyogrio
import pytest
import shapely
from shapely.geometry import Point, box

from gisnav import waterroute as W


def test_encoding_uses_charted_feet():
    """NOAA stores 3 ft as 0.9 m (below 3 x 0.3048): the test is in charted feet, so 3 ft passes d = 3."""
    assert W.enc_ft(W.charted_ft(0.9)) == 10 and W.need(3) == 10
    assert W.enc_ft(W.charted_ft(1.8)) == 19 and W.need(4) == 13 and W.need(6) == 19
    assert W.enc_ft(W.charted_ft(3.6)) >= W.need(12) and W.enc_ft(W.charted_ft(3.6)) < W.need(13)
    assert W.enc_ft(W.charted_ft(5.4)) >= W.need(16)
    # NOAA truncates to 0.1 m: these are 12, 18, 15, 21, 36, 60 ft; a metric 2.0 m rounds down to 6 ft
    assert [W.charted_ft(m) for m in (3.6, 5.4, 4.5, 6.4, 10.9, 18.2, 2.0)] == [12, 18, 15, 21, 36, 60, 6]
    assert W.charted_ft(None) is None and W.charted_ft(0.0) == 0
    assert W.enc_ft(None) == W.LAND and W.enc_ft(W.charted_ft(-0.7)) == W.LAND
    assert W.enc_ft(W.charted_ft(30.0)) == W.DEEP
    for d in range(3, 17):                       # a 3 ft area blocks every d above 3
        assert (W.enc_ft(3) >= W.need(d)) == (d == 3)


def _gpkg(tmp_path, lon0, lat0):
    """One tile-sized patch: 12 ft water, a 3 ft shoal, a channel 1 cell wide, an unknown-depth wreck."""
    d = 0.02
    p = tmp_path / "full.gpkg"
    cov = box(lon0 - d, lat0 - d, lon0 + d, lat0 + d)
    deep = cov.difference(box(lon0, lat0, lon0 + d, lat0 + d))
    shoal = box(lon0, lat0, lon0 + d, lat0 + d)
    lay = {
        "m_covr": gpd.GeoDataFrame({"band": [5]}, geometry=[cov], crs=4326),
        "depare": gpd.GeoDataFrame({"drval1_m": [3.6, 0.9]}, geometry=[deep, shoal], crs=4326),
        "drgare": gpd.GeoDataFrame({"drval1_m": [3.6]}, geometry=[box(lon0 + 0.005, lat0 + 0.005, lon0 + 0.005 + 4e-5,
                                                                      lat0 + 0.015)], crs=4326),
        "wrecks": gpd.GeoDataFrame({"valsou_m": [None], "watlev": ["3"]},
                                   geometry=[Point(lon0 - 0.01, lat0 - 0.01)], crs=4326),
        "obstrn": gpd.GeoDataFrame({"valsou_m": [2.1], "watlev": ["3"]},
                                   geometry=[Point(lon0 - 0.01, lat0 + 0.01)], crs=4326),
        "soundg": gpd.GeoDataFrame({"depth_m": [2.4]}, geometry=[Point(lon0 - 0.015, lat0 - 0.015)], crs=4326),
        "m_qual": gpd.GeoDataFrame({"catzoc": [4]}, geometry=[cov], crs=4326),
    }
    for k, g in lay.items():
        pyogrio.write_dataframe(g, p, layer=k)
    return p, cov


def test_render_conservative_and_hazards(tmp_path):
    lon0, lat0 = -80.2, 25.5
    p, cov = _gpkg(tmp_path, lon0, lat0)
    bbox = list(cov.bounds)
    out = tmp_path / "d.pmtiles"
    st = W.build(p, bbox, out, log=lambda *_: None)
    assert st["fine_tiles"] >= 1 and st["coarse_tiles"] >= 1
    r = W.Raster(out)
    v12 = W.enc_ft(12)
    assert r.cell(lon0 - 0.005, lat0 - 0.005) == (v12, 4)
    assert r.cell(lon0 + 0.01, lat0 + 0.01)[0] == W.enc_ft(3)
    # the 4e-5 deg (about 4 m) dredged channel inside the 3 ft shoal: no cell may read deeper than 3 ft there
    assert r.cell(lon0 + 0.005 + 2e-5, lat0 + 0.01)[0] == W.enc_ft(3)
    # shared edge of 12 ft and 3 ft areas: the shoaler value wins (all-touched)
    gx, gy = W.global_cell(lon0 + 1e-7, lat0 - 0.005, W.Z_FINE)
    lon_e, lat_e = W.cell_lonlat(gx + 0.5, gy + 0.5, W.Z_FINE)
    assert r.cell(lon_e - 1e-5 * 9, lat_e)[0] in (v12, W.enc_ft(3))
    # unknown-depth wreck: its cell and the 8 neighbours are blocked
    gx, gy = W.global_cell(lon0 - 0.01, lat0 - 0.01, W.Z_FINE)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            lo, la = W.cell_lonlat(gx + dx + 0.5, gy + dy + 0.5, W.Z_FINE)
            assert r.cell(lo, la)[0] == W.LAND
    lo, la = W.cell_lonlat(gx + 2.5, gy + 0.5, W.Z_FINE)
    assert r.cell(lo, la)[0] == v12
    # obstruction with VALSOU 2.1 m (7 ft) caps its neighbourhood at 7 ft
    assert r.cell(lon0 - 0.01, lat0 + 0.01)[0] == W.enc_ft(7)
    # a sounding of 8 ft in 12 ft water caps its own cell
    assert r.cell(lon0 - 0.015, lat0 - 0.015)[0] == W.enc_ft(8)
    # outside coverage
    assert r.cell(lon0 + 0.5, lat0)[0] == W.NODATA
    r.close()


def test_coarse_is_deepest_of_block():
    f = 2 ** (W.Z_FINE - W.Z_COARSE)
    t = np.full((W.TILE, W.TILE), 10, dtype=np.uint8)
    t[0:8, 0:8] = 0
    t[0, 8] = 200
    t[8:16, 0:8] = W.NODATA
    c = W.coarse_from_fine({(0, 0): t}, 0, 0)
    assert c[0, 0] == 0 and c[0, 1] == 200 and c[1, 0] == W.NODATA and c[1, 1] == 10
    assert c[W.TILE // f, 0] == W.NODATA            # cells from absent fine tiles


def test_astar_no_corner_cutting():
    ok = np.ones((5, 5), dtype=bool)
    ok[1, 2] = ok[2, 1] = False
    p = W.astar(ok, (1, 1), (2, 2))
    assert p is None or all(not (abs(a[0] - b[0]) == 1 and abs(a[1] - b[1]) == 1 and
                                 not (ok[b[0], a[1]] and ok[a[0], b[1]])) for a, b in zip(p, p[1:]))
    ok[1, 1] = True
    assert W.astar(ok, (0, 0), (4, 4)) is not None
