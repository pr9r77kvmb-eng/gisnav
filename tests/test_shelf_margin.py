"""Decision 0045: the seaward imagery margin past the depth-cap line is a per-region rule; only the Bahamas sets it."""
import geopandas as gpd
import shapely
from shapely.geometry import box

from gisnav.mask import area_km2, shelf_band, shelf_margin_m
from gisnav.regions import get, load

AEA = "+proj=aea +lat_1=21.5 +lat_2=26.5 +lat_0=24 +lon_0=-77 +datum=WGS84 +units=m +no_defs"


def test_only_bahamas_has_a_margin():
    ids = list(load())
    assert "bahamas" in ids and len(ids) > 1
    for rid in ids:
        want = 800.0 if rid == "bahamas" else 0.0
        assert shelf_margin_m(get(rid).rules) == want, rid


def test_zero_margin_is_no_band():
    sh, water = box(0, 0, 1, 1), box(-1, -1, 2, 2)
    assert shelf_band(sh, water, 0).is_empty
    assert shelf_band(shapely.Polygon(), water, 800).is_empty


def test_band_is_water_past_the_line_within_the_margin():
    shallow = box(-77.1, 23.9, -76.9, 24.1)
    land = box(-77.0, 23.95, -76.85, 24.05)                 # land reaches past the shallow edge on the east
    water = box(-78, 23, -76, 25).difference(land)
    sh = shallow.difference(land)
    band = shelf_band(sh, water, 800, crs=AEA, simplify_m=0)
    assert not band.is_empty
    assert area_km2(band.intersection(sh), AEA) < 1e-6      # outside the shallow polygon
    assert area_km2(band.intersection(land), AEA) < 1e-6    # never on land
    # nothing farther than 800 m (+ 5 m: lon/lat chords between buffer vertices) from the shallow polygon
    b, s = gpd.GeoSeries([band, sh], crs=4326).to_crs(AEA)
    assert b.difference(s.buffer(805)).area < 1.0
    assert b.area > 0.5 * s.buffer(800).difference(s).area   # the land side takes part of the ring away
