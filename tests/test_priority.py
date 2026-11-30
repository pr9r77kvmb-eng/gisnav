import geopandas as gpd
import shapely
from shapely.geometry import Point, box

from gisnav import priority as P
from gisnav.mask import area_km2


def test_s2_area_is_classes_plus_outside(tmp_path, monkeypatch):
    """Owner ruling 2026-11-30: Sentinel-2 also on the water outside coverage, so the S2 layer is all imagery water."""
    land = box(-77.00, 25.00, -76.98, 25.02)
    layers = {"land": land, "inland_water": shapely.Polygon(), "seam": shapely.Polygon(),
              "shallow": box(-78.0, 24.5, -76.0, 25.5).difference(land)}
    monkeypatch.setattr(P, "read_layer", lambda region, name: layers[name])
    monkeypatch.setattr(P, "out_path", lambda: tmp_path / "classes.gpkg")
    poi = gpd.GeoDataFrame({"kind": ["harbour"], "confidence": ["high"], "depth_min_m": [None]},
                           geometry=[Point(-76.97, 25.01)], crs=4326)
    stats = P.build(poi, log=lambda *_: None)
    c = P.crs()
    assert stats["P1"] > 0 and stats["outside"] > 1000          # 30 mi coverage leaves most of the 2 x 1 deg box out
    assert area_km2(P.read("outside").intersection(P.read("coverage")), c) < 1e-3
    water = area_km2(P.imagery_water(), c)
    assert abs(area_km2(P.s2_area(), c) - water) < 1e-6 * water
    assert abs(area_km2(P.outside(), c) - area_km2(P.imagery_water().difference(P.read("coverage")), c)) < 1e-3
