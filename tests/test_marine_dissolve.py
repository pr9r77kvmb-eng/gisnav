"""Owner item 6: RESARE dissolved across ENC cell edges (gisnav.marine.dissolve)."""
import geopandas as gpd
import pytest
import shapely
from shapely.geometry import box

from gisnav import regions
from gisnav.marine import dissolve

ATTRS = ["objnam", "catrea", "restrn", "inform"]


def frame(rows):
    """rows: (cell, band, geometry, inform) -> shaped-RESARE-like frame."""
    return gpd.GeoDataFrame(
        {"cell": [r[0] for r in rows], "band": [r[1] for r in rows], "lnam": [f"L{i}" for i in range(len(rows))],
         "objnam": [None] * len(rows), "catrea": [None] * len(rows), "restrn": ["16"] * len(rows),
         "inform": [r[3] for r in rows]},
        geometry=[r[2] for r in rows], crs="EPSG:4326")


def n_edges_inside(g, line):
    return g.boundary.intersection(line).length


def test_two_adjacent_cells_merge_into_one_polygon_without_the_seam():
    west, east = box(0, 0, 1, 1), box(1, 0, 2, 1)       # share the cell edge x = 1
    seam = shapely.LineString([(1, 0.1), (1, 0.9)])
    g = frame([("US4AA", 4, west, "40 CFR 140"), ("US4BB", 4, east, "40 CFR 140")])
    assert n_edges_inside(g.geometry.iloc[0], seam) > 0       # the outlines the style draws include the seam
    out = dissolve.dissolve_seams(g, ATTRS)
    assert len(out) == 1
    m = out.geometry.iloc[0]
    assert m.geom_type == "Polygon" and m.equals(box(0, 0, 2, 1))
    assert n_edges_inside(m, seam) == 0                       # no outline left along x = 1
    assert out["restrn"].iloc[0] == "16" and out["inform"].iloc[0] == "40 CFR 140"
    assert out.crs == g.crs


def test_merged_feature_takes_the_finest_band_cell_attributes():
    g = frame([("US3ZZ", 3, box(0, 0, 1, 1), "x"), ("US5AA", 5, box(1, 0, 2, 1), "x"),
               ("US5AB", 5, box(2, 0, 3, 1), "x")])
    out = dissolve.dissolve_seams(g, ATTRS)
    assert len(out) == 1 and out["band"].iloc[0] == 5 and out["cell"].iloc[0] == "US5AA"


def test_different_attributes_are_not_merged():
    g = frame([("US4AA", 4, box(0, 0, 1, 1), "40 CFR 140"), ("US4BB", 4, box(1, 0, 2, 1), "33 CFR 162.210")])
    out = dissolve.dissolve_seams(g, ATTRS)
    assert len(out) == 2 and all(a.equals(b) for a, b in zip(out.geometry, g.geometry))


def test_features_with_no_seam_are_returned_untouched():
    g = frame([("US4AA", 4, box(0, 0, 1, 1), "x"), ("US4BB", 4, box(5, 5, 6, 6), "x"),   # same attrs, apart
               ("US4CC", 4, shapely.Point(9, 9), "x")])                                   # not areal
    out = dissolve.dissolve_seams(g, ATTRS)
    assert out is g or (len(out) == 3 and out.equals(g))


def test_only_the_touching_group_changes_in_a_mixed_frame():
    g = frame([("US4AA", 4, box(0, 0, 1, 1), "x"), ("US4BB", 4, box(1, 0, 2, 1), "x"),
               ("US4CC", 4, box(5, 5, 6, 6), "x"), ("US4DD", 4, box(0, 3, 1, 4), "y")])
    out = dissolve.dissolve_seams(g, ATTRS)
    assert len(out) == 3
    geoms = sorted(out.geometry, key=lambda x: x.bounds)
    assert [x.bounds for x in geoms] == [(0, 0, 2, 1), (0, 3, 1, 4), (5, 5, 6, 6)]


def test_four_cells_meeting_at_a_corner_chain_through_the_edges():
    cells = [box(0, 0, 1, 1), box(1, 0, 2, 1), box(0, 1, 1, 2), box(1, 1, 2, 2)]
    g = frame([(f"US4{i}", 4, c, "40 CFR 140") for i, c in enumerate(cells)])
    out = dissolve.dissolve_seams(g, ATTRS)
    assert len(out) == 1 and out.geometry.iloc[0].equals(box(0, 0, 2, 2))


def test_empty_and_single_inputs_pass_through():
    g = frame([("US4AA", 4, box(0, 0, 1, 1), "x")])
    assert dissolve.dissolve_seams(g, ATTRS) is g
    e = g.iloc[0:0]
    assert dissolve.dissolve_seams(e, ATTRS) is e


def test_dissolve_is_opt_in_so_sf_and_bahamas_are_unchanged():
    R = regions.load()
    assert dissolve.classes_for(R["south-florida"]) == ()
    assert dissolve.classes_for(R["bahamas"]) == ()
    assert dissolve.classes_for(R["sierra-tahoe"]) == ("RESARE",)


def test_prepare_leaves_the_class_alone_by_default():
    import inspect

    from gisnav.marine import build
    assert inspect.signature(build.prepare).parameters["dissolve_classes"].default == ()


@pytest.mark.slow
def test_lake_tahoe_no_discharge_zone_is_one_polygon_in_every_range(tmp_path):
    """Built marine inputs for sierra-tahoe (skip if absent): 40 CFR 140 is four cell pieces, one after dissolve."""
    import json

    import pyogrio

    from gisnav import paths
    from gisnav.marine import build
    R = regions.get("sierra-tahoe")
    w = paths.DATA / "work" / "sierra-tahoe" / "marine"
    if not (w / "s57_all.gpkg").exists() or not (w / "cells.json").exists():
        pytest.skip("no sierra-tahoe marine inputs")
    cells = json.loads((w / "cells.json").read_text(encoding="utf-8"))
    counts = {}
    for tag, dc in (("off", ()), ("on", dissolve.classes_for(R))):
        t = tmp_path / tag
        t.mkdir()
        build.prepare(w / "s57_all.gpkg", R.box.bbox, cells, t / "tiling.gpkg", t / "marine.gpkg", log=lambda *_: None,
                      tile_exclude=set(R.rules.get("marine_tile_exclude", [])), dissolve_classes=dc)
        counts[tag] = {}
        for name, _ in pyogrio.list_layers(t / "tiling.gpkg"):
            if name.startswith("resare__"):
                g = pyogrio.read_dataframe(t / "tiling.gpkg", layer=name, read_geometry=False)
                counts[tag][name] = int((g["inform"] == "40 CFR 140").sum())
    assert counts["off"] and all(v == 4 for v in counts["off"].values())
    assert all(v == 1 for v in counts["on"].values())
