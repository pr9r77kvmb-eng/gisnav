"""bottom-hard layer (decision 0035): selection, simplification, manifest entries, style. Synthetic data only."""
import json

import geopandas as gpd
import jsonschema
import pytest
import shapely

from gisnav import bottom as BT
from gisnav import paths


def _sq(x, y, s=0.001):
    return shapely.box(x, y, x + s, y + s)


def test_select_keeps_whole_hard_polygons_touching_the_water_and_drops_the_rest():
    mask = shapely.box(-78.0, 24.0, -77.5, 24.5)
    atlas = gpd.GeoDataFrame({"class": ["Coral/Algae", "Rock", "Rubble", "Sand", "Seagrass", "Coral/Algae", "Rock",
                                        "Coral/Algae"]},
                             geometry=[_sq(-77.9, 24.1), _sq(-77.8, 24.2), _sq(-77.7, 24.3), _sq(-77.9, 24.2),
                                       _sq(-77.8, 24.1),
                                       shapely.box(-78.0005, 24.1, -77.9995, 24.101),    # straddles the mask edge
                                       _sq(-80.2, 25.6),                                 # Florida: outside
                                       _sq(-78.005, 24.3)],                              # reef edge 0.5 km out
                             crs=4326)
    g = BT.select(atlas, mask)
    assert sorted(g["bottom"]) == ["Coral/Algae", "Coral/Algae", "Coral/Algae", "Rock", "Rubble"]
    minx = g.geometry.bounds["minx"]
    edge = g[(minx > -78.001) & (minx < -78.0)]
    assert len(edge) == 1 and edge.geometry.iloc[0].area == pytest.approx(0.001 * 0.001)  # kept whole, not clipped
    assert list(g.columns) == ["bottom", "geometry"]


def test_select_spans_several_grid_cells_of_the_mask():
    mask = shapely.box(-78.0, 24.0, -77.0, 25.0)            # four by four cells of GRID_DEG
    pts = [(-77.95, 24.05), (-77.3, 24.9), (-77.6, 24.4)]
    atlas = gpd.GeoDataFrame({"class": ["Rock"] * 3}, geometry=[_sq(x, y) for x, y in pts], crs=4326)
    assert len(BT.select(atlas, mask)) == 3


def test_merge_joins_touching_polygons_of_one_class_only():
    left, right = shapely.box(0, 0, 1, 1), shapely.box(1, 0, 2, 1)          # one patch cut by the atlas grid
    other = shapely.box(2, 0, 3, 1)                                          # touches, but another class
    alone = shapely.box(5, 5, 6, 6)
    g = gpd.GeoDataFrame({"bottom": ["Rock", "Rock", "Coral/Algae", "Rock"]},
                         geometry=[left, right, other, alone], crs=4326)
    m = BT.merge(g)
    assert sorted(m["bottom"]) == ["Coral/Algae", "Rock", "Rock"]
    rock = m[m["bottom"] == "Rock"]
    assert any(p.equals(shapely.box(0, 0, 2, 1)) for p in rock.geometry)    # the cut line is gone
    assert m.geometry.area.sum() == pytest.approx(g.geometry.area.sum())


def test_simplify_by_metres_keeps_small_heads_and_shape():
    import numpy as np
    t = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    lat = 24.5
    r = 30 / 111_000                                        # a 30 m coral head, dense ring
    ring = [(-77.5 + r * np.cos(a) / np.cos(np.radians(lat)), lat + r * np.sin(a)) for a in t]
    g = gpd.GeoDataFrame({"bottom": ["Coral/Algae"]}, geometry=[shapely.Polygon(ring)], crs=4326)
    s = BT.simplify(g)
    assert len(s) == 1
    n0, n1 = len(g.geometry.iloc[0].exterior.coords), len(s.geometry.iloc[0].exterior.coords)
    assert n1 < n0 / 5                                      # far fewer vertices
    a0, a1 = g.to_crs(6933).area.iloc[0], s.to_crs(6933).area.iloc[0]
    assert a1 == pytest.approx(a0, rel=0.1)                 # 3 m on a 30 m radius: area within 10 %


def test_entries_fit_the_schema_and_carry_the_cc_by_attribution():
    schema = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    rep = {"polygons": 1000, "km2_by_class": {"Coral/Algae": 10.0, "Rock": 20.0, "Rubble": 5.0}}
    lyr = BT.layer_entry(rep, [-80.5, 20.9, -72.6, 27.4])
    jsonschema.validate({**lyr, "size_bytes": 1, "sha256": "0" * 64},
                        {**schema["properties"]["layers"]["items"], "$defs": schema["$defs"]})
    assert "optional" not in lyr and lyr["vector_layers"] == [BT.SOURCE_LAYER]
    src = BT.source_entry()
    jsonschema.validate(src, {**schema["properties"]["sources"]["items"], "$defs": schema["$defs"]})
    assert "CC BY 4.0" in src["licence"] and lyr["sources"] == [src["id"]]


def test_style_draws_hard_bottom_over_imagery_and_bands_and_under_contours():
    from gisnav.style import compose
    st = compose("bahamas", "day", {"bottom-hard", "imagery-composite", "imagery-s2", "depth-sdb"})
    ids = [lyr["id"] for lyr in st["layers"]]
    for b in ("bottom-hard-fill", "bottom-hard-line", "bottom-hard-rubble-line"):
        assert ids.index("imagery-composite") < ids.index(b) < ids.index("sdb-contour")
        assert ids.index("sdb-area") < ids.index(b)
    assert st["sources"]["bottom-hard"]["attribution"] == BT.ATTRIBUTION
    assert (st["sources"]["bottom-hard"]["minzoom"], st["sources"]["bottom-hard"]["maxzoom"]) == (BT.ZMIN, BT.ZMAX)
    pre = {p["id"]: p["groups"] for p in st["metadata"]["gisnav:presets"]}
    assert "Bottom type" in pre["boating"] and "Bottom type" in pre["imagery"]
    for lyr in st["layers"]:
        if lyr["id"].startswith("bottom-hard"):
            assert lyr["metadata"]["gisnav:group"] == "Bottom type"
            assert lyr["type"] != "fill" or lyr["paint"]["fill-opacity"][-1] <= 0.25   # a faint fill, never solid
