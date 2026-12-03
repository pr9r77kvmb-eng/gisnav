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


def test_extend_matches_a_full_build_with_the_margin(tmp_path, monkeypatch):
    """0045: adding the band to built classes gives the classes a full build with the margin gives."""
    land = box(-77.00, 25.00, -76.98, 25.02)
    layers = {"land": land, "inland_water": shapely.Polygon(), "seam": shapely.Polygon(),
              "shallow": box(-77.3, 24.9, -76.7, 25.1).difference(land),
              "marine": box(-78.5, 24.0, -75.5, 26.0).difference(land)}
    monkeypatch.setattr(P, "read_layer", lambda region, name: layers[name])
    poi = gpd.GeoDataFrame({"kind": ["harbour", "dive_site"], "confidence": ["high", "low"], "depth_min_m": [None, 5]},
                           geometry=[Point(-76.97, 25.01), Point(-77.31, 25.0)], crs=4326)
    quiet = lambda *_: None                                         # noqa: E731
    monkeypatch.setattr(P, "margin_m", lambda: 0.0)
    monkeypatch.setattr(P, "out_path", lambda: tmp_path / "a" / "classes.gpkg")
    P.build(poi, log=quiet)
    res = P.extend(poi, margin=800, log=quiet)
    got = {k: P.read(k) for k in ("P1", "P2", "P3", "P4", "outside")}
    monkeypatch.setattr(P, "margin_m", lambda: 800.0)
    monkeypatch.setattr(P, "out_path", lambda: tmp_path / "b" / "classes.gpkg")
    P.build(poi, log=quiet)
    want = {k: P.read(k) for k in got}
    c = P.crs()
    assert res["band_km2"] > 50 and res["by_class"]["P2"] > 0
    for k in got:
        diff = area_km2(shapely.symmetric_difference(got[k], want[k]), c)
        assert diff < 0.02 * max(1.0, area_km2(want[k], c)), (k, diff)    # coast line drawn to 250 m pieces
    monkeypatch.setattr(P, "out_path", lambda: tmp_path / "a" / "classes.gpkg")
    assert P.extend(poi, margin=800, log=quiet)["band_km2"] < 0.01          # idempotent


def test_extend_clip_keeps_a_backup_and_adds_only_inside(tmp_path, monkeypatch):
    layers = _layers()
    monkeypatch.setattr(P, "read_layer", lambda region, name: layers[name])
    poi = gpd.GeoDataFrame({"kind": ["harbour"], "confidence": ["high"], "depth_min_m": [None]},
                           geometry=[Point(-76.97, 25.01)], crs=4326)
    monkeypatch.setattr(P, "margin_m", lambda: 0.0)
    monkeypatch.setattr(P, "out_path", lambda: tmp_path / "classes.gpkg")
    P.build(poi, log=lambda *_: None)
    before = {k: P.read(k) for k in ("P1", "P2", "P3", "P4", "outside")}
    west = box(-78.0, 24.5, -77.0, 25.5)
    res = P.extend(poi, margin=800, clip=west, log=lambda *_: None)
    assert (tmp_path / "classes.pre-margin.gpkg").exists()
    c = P.crs()
    added = shapely.union_all([P.read(k) for k in before]).difference(shapely.union_all(list(before.values())))
    # west side 22 km + half of north and south (2 x 20 km), 0.8 km wide: about 50 km2
    assert 45 < res["band_km2"] < 56 and area_km2(added.difference(west), c) < 1e-3
