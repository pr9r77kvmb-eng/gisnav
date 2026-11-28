"""Mask tests. Fast tests are synthetic; slow tests read data/work/<region>/mask/mask.gpkg (skip if absent)."""
import json

import geopandas as gpd
import pyogrio
import pytest
import shapely
from shapely.geometry import Point, box

from gisnav import mask, paths, regions


def test_best_band_regions_prefer_largest_scale():
    covr = gpd.GeoDataFrame({"band": [3, 5], "CATCOV": [1, 1]},
                            geometry=[box(0, 0, 10, 10), box(2, 2, 4, 4)], crs="EPSG:4326")
    best = mask.best_band_regions(covr, box(0, 0, 10, 10))
    assert best[5].area == pytest.approx(4)
    assert best[3].area == pytest.approx(96)
    assert best[3].intersection(best[5]).area == pytest.approx(0)


def test_buffer_is_metres():
    p = Point(-80.2, 25.6)
    b = mask.buffer_m(p.buffer(1e-9), 200, simplify_m=0)
    assert mask.area_km2(b) == pytest.approx(3.14159 * 0.04, rel=0.05)


def test_write_mask_has_all_layers(tmp_path):
    out = tmp_path / "mask.gpkg"
    mask.write_mask(out, {"land": [("box", box(0, 0, 1, 1))]})
    names = [n for n, _ in pyogrio.list_layers(out)]
    assert names == mask.LAYERS
    assert len(pyogrio.read_dataframe(out, layer="marine")) == 0


SF = paths.mask_gpkg("south-florida")
GY = paths.mask_gpkg("greater-yellowstone")


@pytest.mark.slow
@pytest.mark.skipif(not SF.exists(), reason="south-florida mask not built")
def test_south_florida_classes_disjoint_and_islands_are_land():
    L = {k: mask.read_layer("south-florida", k) for k in ("land", "marine", "inland_water")}
    for a, b in (("land", "marine"), ("land", "inland_water"), ("marine", "inland_water")):
        assert mask.area_km2(L[a].intersection(L[b])) < 0.5, (a, b)
    for name, (x, y) in {"Fort Jefferson": (-82.8732, 24.6286), "Loggerhead Key": (-82.9212, 24.6320),
                         "Key West": (-81.8021, 24.5548)}.items():
        assert L["land"].intersects(Point(x, y)), name
    assert L["marine"].intersects(Point(-80.25, 25.55))      # Biscayne Bay
    clip = mask.read_layer("south-florida", "land_clip")
    assert clip.within(box(*regions.get("south-florida").box.bbox).buffer(1e-9))
    stats = json.loads((SF.parent / "mask-stats.json").read_text(encoding="utf-8"))
    assert abs(stats["crosscheck"]["total"]["diff_pct_vs_tiger"]) < 5


@pytest.mark.slow
@pytest.mark.skipif(not GY.exists(), reason="greater-yellowstone mask not built")
def test_yellowstone_land_is_box():
    land = mask.read_layer("greater-yellowstone", "land")
    b = box(*regions.get("greater-yellowstone").box.bbox)
    assert shapely.equals_exact(shapely.normalize(land), shapely.normalize(b), 1e-9) or \
        land.symmetric_difference(b).area < 1e-12
    assert mask.read_layer("greater-yellowstone", "marine").is_empty
