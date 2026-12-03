import geopandas as gpd
import shapely
from shapely.geometry import Point, box

from gisnav import priority as P
from gisnav.mask import area_km2


def test_s2_area_is_classes_plus_outside(tmp_path, monkeypatch):
    """Owner ruling 2026-11-30: Sentinel-2 also on the water outside coverage, so the S2 layer is all imagery water."""
    land = box(-77.00, 25.00, -76.98, 25.02)
    layers = {"land": land, "inland_water": shapely.Polygon(), "seam": shapely.Polygon(),
              "shallow": box(-78.0, 24.5, -76.0, 25.5).difference(land),
              "marine": box(-78.5, 24.0, -75.5, 26.0).difference(land)}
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


def _layers():
    land = box(-77.00, 25.00, -76.98, 25.02)
    return {"land": land, "inland_water": shapely.Polygon(), "seam": shapely.Polygon(),
            "shallow": box(-77.2, 24.9, -76.8, 25.1).difference(land),
            "marine": box(-78.0, 24.5, -76.0, 25.5).difference(land)}


def test_imagery_water_shelf_margin(monkeypatch):
    """0045: imagery water grows by the margin into deeper water only, never onto land or out of the marine area."""
    layers = _layers()
    monkeypatch.setattr(P, "read_layer", lambda region, name: layers[name])
    c = P.crs()
    base = P.imagery_water(margin=0)
    assert base.equals(layers["shallow"])
    grown = P.imagery_water(margin=800)
    band = grown.difference(base)
    assert band.difference(layers["marine"]).is_empty or area_km2(band.difference(layers["marine"]), c) < 1e-6
    # 0.4 x 0.2 deg at 25 N is about 40.4 x 22.2 km: perimeter about 125 km, band about 0.8 x 125 + corners = 102 km2
    assert 95 < area_km2(band, c) < 105


def test_imagery_water_margin_from_rules(monkeypatch):
    layers = _layers()
    monkeypatch.setattr(P, "read_layer", lambda region, name: layers[name])
    assert P.margin_m() == 800.0
    assert P.imagery_water().equals(P.imagery_water(margin=800))
