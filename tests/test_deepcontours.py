"""Deep contours (decision 0057, #1078 plan step 5): split at the source grid, kept off our depths, two styles."""
import geopandas as gpd
import numpy as np
import pytest
import shapely

from gisnav import deepcontours as D
from gisnav import paths, style

CRS = 32618


def test_small_sounded_patches_count_as_predicted():
    t = np.full((30, 30), 40)
    t[2:4, 2:4] = 11                                       # a ship's track: 4 cells
    t[10:20, 10:20] = 17
    m = D.predicted_mask(t)
    assert m[2, 2] and m[0, 0] and not m[15, 15]


def test_split():
    g = gpd.GeoDataFrame({"depth_m": [1000]}, geometry=[shapely.LineString([(0, 0), (20000, 0)])], crs=CRS)
    closed = gpd.GeoSeries([shapely.box(9000, -500, 11000, 500)], crs=CRS)
    out = D.split(g, closed, lambda x, y: x > 15000)
    assert D.inside_m(out, closed) == 0
    assert out.distance(closed.iloc[0]).min() >= D.CLEAR_M - 1
    assert out["predicted"].tolist() == [0, 0, 1]
    assert out.length.sum() == pytest.approx(20000 - 2000 - 2 * D.CLEAR_M, abs=2 * D.STEP_M)
    only = D.split(g, gpd.GeoSeries([shapely.box(500, -500, 20500, 500)], crs=CRS), lambda x, y: x < 0)
    assert len(only) == 0                                  # 350 m left by the clipping: a sliver


def test_contours_of_a_slope():
    x = y = np.arange(50.0)
    e = -np.tile(np.arange(50) * 10.0, (50, 1))
    lv = D.contour_lines(e, x, y, [100, 200])
    assert [a for a, _ in lv] == [100, 200] and lv[0][1].coords[0][0] == pytest.approx(10, abs=.01)


def test_predicted_lines_sit_under_the_inferred_switch():
    from gisnav.marine.style import INFERRED_INK
    from gisnav.sdb.style import INK
    assert INFERRED_INK == INK
    st = style.compose("x", "day", {D.LAYER: {"vector_layers": [D.SOURCE_LAYER, D.LABEL_LAYER]}})
    lyr = {x["id"]: x for x in st["layers"]}
    for x in ("marine-deep-predicted", "marine-deep-predicted-label"):
        assert lyr[x]["metadata"][style.INFERRED] is True and lyr[x]["layout"]["visibility"] == "none"
    a, b = lyr["marine-deep"], lyr["marine-deep-predicted"]
    assert style.INFERRED not in a["metadata"] and a.get("layout", {}).get("visibility", "visible") == "visible"
    assert "line-dasharray" in b["paint"] and "line-dasharray" not in a["paint"] and a["paint"]["line-color"] != b["paint"]["line-color"]


@pytest.mark.skipif(not (paths.DATA / "work" / "bahamas" / D.LAYER / "build-report.json").exists(), reason="not built here")
def test_build_meets_its_limits():
    import json
    r = json.loads((paths.DATA / "work" / "bahamas" / D.LAYER / "build-report.json").read_text(encoding="utf-8"))
    assert r["inside_our_depths_or_charts_m"] == 0 and r["bytes"] < 1_000_000


def test_label_points():
    g = gpd.GeoDataFrame({"depth_m": [50, 100], "depth_ft": [164, 328], "predicted": [0, 1]},
                         geometry=[shapely.LineString([(0, 0), (120000, 0)]), shapely.LineString([(0, 9), (5000, 9)])], crs=CRS)
    p = D.label_points(g)
    assert p.geometry.x.tolist() == [30000, 90000] and p["depth_ft"].tolist() == [164, 164]
