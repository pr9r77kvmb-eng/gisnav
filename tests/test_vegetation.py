"""Vegetation layer (decision 0030): class rules, geometry, tiling input and style (fast); built-pack checks are marked
`pack` and skipped when the layer is not built."""
import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
from rasterio.transform import from_origin

from gisnav import paths, pipeline, regions
from gisnav import style as gstyle
from gisnav import vegetation
from gisnav.vegetation import build

REPO = Path(__file__).resolve().parents[1]
ICONS = REPO / "src" / "gisnav" / "style" / "icons"
VEG_REGIONS = ["greater-yellowstone", "canyon-country", "sierra-tahoe", "south-florida"]


# ------------------------------------------------------------------------------------------------ rules
@pytest.mark.parametrize("code,expected", [
    ("PEM1C", ("marsh", 0)), ("PEM1F", ("marsh", 1)), ("PEM1/SS1B", ("marsh", 0)),
    ("L2EM2H", ("marsh", 1)), ("E2EM1P", ("marsh", 0)), ("E2EM1N", ("marsh", 0)), ("PML", ("marsh", 0)),
    ("PEM1K", ("marsh", 0)), ("PUB/EM1F", ("marsh", 1)), ("PAB/SS1C", ("wooded_marsh", 0)), ("PFO1/4F", ("wooded_marsh", 1)),
    ("PSS1/EM1C", ("wooded_marsh", 0)), ("PFO1A", ("wooded_marsh", 0)), ("PSS1F", ("wooded_marsh", 1)),
    ("PFO2/3Fh", ("wooded_marsh", 1)),
    ("E2FO3P", ("wooded_marsh", 0)), ("E2SS3N", ("wooded_marsh", 0)), ("E2SS3L", ("wooded_marsh", 1)),
    ("PUBH", (None, 0)), ("PABF", (None, 0)), ("R4SBC", (None, 0)), ("L1UBH", (None, 0)), ("", (None, 0)),
])
def test_nwi_class(code, expected):
    assert build.nwi_class(code) == expected
    assert build.nwi_class(code, region="salish-cascades") == expected


@pytest.mark.parametrize("code,expected", [("E2FO3P", ("mangrove", 0)), ("E2SS3N", ("mangrove", 0)),
                                           ("E2SS3L", ("mangrove", 1)), ("PSS1F", ("wooded_marsh", 1))])
def test_estuarine_woody_is_mangrove_in_south_florida_only(code, expected):
    """Decision 0040 D6: E2FO / E2SS are mangrove only where the region is listed (south-florida keeps its output)."""
    assert build.cfg()["classify"]["nwi"]["mangrove_regions"] == ["south-florida"]
    assert build.nwi_class(code, region="south-florida") == expected


def test_clip_box_repairs_geometry_made_invalid_by_reprojection():
    """pg-run #58: a polygon valid in EPSG:5070 became invalid in EPSG:4326 and the bbox clip raised a GEOS
    TopologyException (side location conflict). clip_box repairs after to_crs and keeps polygon parts only."""
    x, y = -2085690.803075608, 3013889.267540173     # the failing point, -123.8389 47.3482, in EPSG:5070
    pinch = shapely.Polygon([(x - 50, y - 50), (x + 50, y - 50), (x, y), (x + 50, y + 50), (x - 50, y + 50),
                             (x - 1e-9, y), (x - 50, y - 50)])   # two lobes 1 nm apart: valid in metres
    bowtie = shapely.Polygon([(x + 200, y - 50), (x + 300, y + 50), (x + 300, y - 50), (x + 200, y + 50)])
    assert pinch.is_valid and not bowtie.is_valid
    g = gpd.GeoDataFrame({"class": ["woodland", "shrubland"]}, geometry=[pinch, bowtie], crs=build.CRS)
    ll = g.to_crs(4326)
    assert not ll.geometry.iloc[0].is_valid          # reprojection itself breaks the valid polygon
    with pytest.raises(shapely.errors.GEOSException):  # the unrepaired clip fails as in the salish build
        ll.clip(shapely.box(*gpd.GeoSeries([shapely.box(x + 210, y - 60, x + 250, y + 60)], crs=build.CRS)
                            .to_crs(4326).total_bounds))
    b = ll.total_bounds
    bbox = [b[0], b[1], float(ll.geometry.iloc[1].centroid.x), b[3]]   # cuts the bowtie through its crossing
    out = build.clip_box(g, bbox)
    assert len(out) and out.is_valid.all() and (out.geom_type == "Polygon").all()
    assert set(out["class"]) == {"woodland", "shrubland"}
    assert out.total_bounds[2] <= bbox[2] + 1e-12


def test_polygons_only_keeps_a_multipolygon_nested_in_a_collection():
    """make_valid can return GeometryCollection[MultiPolygon, LineString]; one explode leaves the MultiPolygon as a
    row and a Polygon filter dropped it (vegetation silently lost). Both polygons must survive, the line must not."""
    a, b = shapely.box(0, 0, 1, 1), shapely.box(2, 0, 3, 1)
    gc = shapely.GeometryCollection([shapely.MultiPolygon([a, b]), shapely.LineString([(5, 5), (6, 6)])])
    g = gpd.GeoDataFrame({"class": ["woodland"]}, geometry=[gc], crs=4326)
    assert (g.explode(index_parts=False).geom_type == "MultiPolygon").any()   # the old single explode
    out = build.polygons_only(g)
    assert (out.geom_type == "Polygon").all() and len(out) == 2
    assert out.area.sum() == pytest.approx(2.0) and set(out["class"]) == {"woodland"}
    # clip_box's post-clip filter goes through the same path: nested parts kept, clipped to the box
    g5070 = g.to_crs(build.CRS)
    out = build.clip_box(g5070, [-0.5, -0.5, 2.5, 1.5])
    assert (out.geom_type == "Polygon").all() and len(out) == 2
    assert out.area.sum() == pytest.approx(1.5, rel=1e-3)


def test_cover_masks_rules():
    c = build.cfg()["classify"]
    assert c["shrub_min_cover"] == 40 and c["woodland_min_tcc"] == 10
    # canopy 0, 9, 10, 49, 50, 90 over vegetation; water (EVC 11); EVC no-data; developed (22, 13); dense shrub
    # under 20 % canopy; dense shrub under woodland
    cc = np.array([[0, 9, 10, 49, 50, 90, 80, 80, 80, 80, 5, 30]], dtype=np.uint8)
    evc = np.array([[239, 240, 150, 150, 150, 150, 11, build.EVC_NODATA, 22, 13, 260, 260]], dtype=np.int16)
    m = build.cover_masks(evc, cc, c)
    assert m["woodland"].tolist() == [[0, 0, 1, 1, 1, 1, 0, 1, 0, 0, 0, 1]]
    assert m["woodland_closed"].tolist() == [[0, 0, 0, 0, 1, 1, 0, 1, 0, 0, 0, 0]]
    # shrub cover 39 % (EVC 239) is not dense brush, 40 % (240) is; shrubland never overlaps woodland
    assert m["shrubland"].tolist() == [[0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0]]
    assert not (m["woodland_closed"] & ~m["woodland"]).any() and not (m["woodland"] & m["shrubland"]).any()
    # canopy no-data (255) is never woodland
    assert not build.cover_masks(np.array([[150]], np.int16), np.array([[255]], np.uint8), c)["woodland"].any()


def test_no_dense_brush_where_canopy_has_no_data():
    """0040 D6: no dense brush outside CONUS. LANDFIRE EVC answers with real brush codes over Canada (pg-run #79
    finding 3: 0.17 % of Vancouver Island cells in 240-299), so canopy no-data (255) must block shrubland as it blocks
    native woodland; the WorldCover fallback still gives woodland there, never brush or closed woodland."""
    c = build.cfg()["classify"]
    evc = np.array([[260, 260, 150, 299]], dtype=np.int16)
    cc = np.array([[255, 5, 255, 255]], dtype=np.uint8)
    m = build.cover_masks(evc, cc, c, fallback_wood=np.array([[False, False, True, False]]))
    assert m["shrubland"].tolist() == [[0, 1, 0, 0]]
    assert m["woodland"].tolist() == [[0, 0, 1, 0]] and not m["woodland_closed"].any()


# two squares joined by a zero-width corridor: one invalid ring; make_valid -> GeometryCollection[MultiPolygon, LineString]
CORRIDOR = ("POLYGON((-122.50 47.50,-122.49 47.50,-122.49 47.505,-122.48 47.505,-122.48 47.50,-122.47 47.50,"
            "-122.47 47.51,-122.48 47.51,-122.48 47.505,-122.49 47.505,-122.49 47.51,-122.50 47.51,-122.50 47.50))")


def test_polygon_parts_unnests_collections():
    gc = shapely.GeometryCollection([shapely.MultiPolygon([shapely.box(0, 0, 1, 1), shapely.box(2, 0, 3, 1)]),
                                     shapely.GeometryCollection([shapely.box(4, 0, 5, 1), shapely.Point(9, 9)]),
                                     shapely.LineString([(5, 5), (6, 6)])])
    parts, idx = build.polygon_parts([shapely.box(10, 0, 11, 1), None, gc, shapely.Polygon()], return_index=True)
    assert len(parts) == 4 and (shapely.get_type_id(parts) == 3).all() and idx.tolist() == [0, 2, 2, 2]
    assert shapely.area(parts).sum() == pytest.approx(4.0)


def test_tile_input_keeps_a_repair_that_holds_a_multipolygon(tmp_path):
    """pg-run #79 finding 4, case 1: the corridor polygon repairs to GeometryCollection[MultiPolygon, LineString];
    make_valid + one explode + a Polygon filter wrote no layer at all (both squares, about 1.7 km2, lost)."""
    import pyogrio
    bad = shapely.from_wkt(CORRIDOR)
    mv = shapely.make_valid(bad)
    assert mv.geom_type == "GeometryCollection" and "MultiPolygon" in {p.geom_type for p in shapely.get_parts(mv)}
    cover = gpd.GeoDataFrame({"class": ["woodland"]}, geometry=[bad], crs=4326)
    conf = vegetation.tile_input(cover, None, tmp_path / "in.gpkg", 47.5)
    assert conf
    got = pd.concat([gpd.read_file(tmp_path / "in.gpkg", layer=n) for n, _ in pyogrio.list_layers(tmp_path / "in.gpkg")])
    assert len(shapely.get_parts(got.geometry.values)) == 2
    assert got.to_crs(build.CRS).area.sum() == pytest.approx(
        gpd.GeoSeries([mv], crs=4326).to_crs(build.CRS).area.sum(), rel=1e-6)


def test_minus_water_cuts_water_given_as_a_nested_collection():
    """pg-run #79 finding 4, case 2: water as GeometryCollection[MultiPolygon, LineString] was not cut out
    (one get_parts left the MultiPolygon, the type filter dropped it): 800 m2 stayed 800, expected 600."""
    gc = shapely.GeometryCollection([shapely.MultiPolygon([shapely.box(0, 0, 10, 10), shapely.box(20, 0, 30, 10)]),
                                     shapely.LineString([(0, 0), (50, 50)])])
    veg = gpd.GeoSeries([shapely.box(-5, -5, 35, 15)], crs=5070)
    out = build.minus_water(veg, gpd.GeoSeries([gc], crs=5070), 0.0)
    assert out.area.sum() == pytest.approx(600.0)


def test_minus_water_cuts_ponds_and_drops_slivers():
    wood = gpd.GeoSeries([shapely.box(0, 0, 1000, 1000)], crs=5070)
    water = gpd.GeoSeries([shapely.box(100, 100, 150, 150), shapely.box(990, -10, 1100, 1100)], crs=5070)
    out = build.minus_water(wood, water, 4047)
    assert len(out) == 1 and out.iloc[0].area == pytest.approx(990 * 1000 - 50 * 50)
    assert len(out.iloc[0].interiors) == 1
    assert build.minus_water(wood, gpd.GeoSeries([], crs=5070), 4047).iloc[0].area == 1e6


def test_grid_is_aligned_to_the_national_30m_grid():
    x0, y1, w, h = build.grid([-110.9, 43.6, -110.4, 44.0], 900)
    ox, oy = build.GRID_ORIGIN
    assert (x0 - ox) % 30 == 0 and (oy - y1) % 30 == 0 and w > 1000 and h > 1000


# ------------------------------------------------------------------------------------------------ geometry
def test_contour_polygons_smooth_sieve_and_holes(tmp_path):
    """A 20 x 30 px block becomes one polygon of about its area (no stair steps: many vertices, smooth corners);
    a 2-px speck is dropped (under 1 acre); a 2-px hole is filled; a 6 x 6 px hole is kept."""
    mask = np.zeros((60, 70), bool)
    mask[10:30, 10:40] = True          # 600 px = 540,000 m2
    mask[20, 20] = mask[20, 21] = False  # 2-px hole: 1,800 m2 < 1 acre
    mask[13:19, 30:36] = False         # 36-px hole: 32,400 m2
    mask[45, 50:52] = True             # 2-px speck
    g = build.contour_polygons(mask, from_origin(0, 0, 30, 30), tmp_path, "t")
    assert len(g) == 1
    p = g.iloc[0]
    assert len(p.interiors) == 1
    assert abs(p.area - (540_000 - 32_400)) / 540_000 < 0.05
    assert not list(tmp_path.glob("t-*")), "temporary rasters are removed"


def test_contour_tiles_match_one_pass(tmp_path):
    """Seams: a mask traced in 16 x 16 px windows covers the same ground as one window (pieces are not merged)."""
    from scipy.ndimage import gaussian_filter
    m = gaussian_filter(np.random.default_rng(0).random((90, 90)), 2) > 0.5
    s = dict(build.cfg()["smooth"], tile_px=16, simplify_m=0)
    a = shapely.union_all(build.contour_polygons(m, from_origin(0, 0, 30, 30), tmp_path, "a", s).values)
    s["tile_px"] = 4096
    b = shapely.union_all(build.contour_polygons(m, from_origin(0, 0, 30, 30), tmp_path, "b", s).values)
    assert shapely.symmetric_difference(a, b).area / b.area < 0.002
    assert len(shapely.get_parts(a)) == len(shapely.get_parts(b))


def test_raster_sieve():
    m = np.zeros((20, 20), bool)
    m[2:12, 2:12] = True
    m[5, 5] = False          # 1-px hole: filled
    m[15, 15:17] = True      # 2-px speck: removed
    out = build.raster_sieve(m, 5)
    assert out[5, 5] and not out[15, 15] and out[2:12, 2:12].all() and out.sum() == 100


def test_sieve_drops_small_parts():
    big, small = shapely.box(0, 0, 100, 100), shapely.box(200, 0, 230, 30)
    out = build.sieve(gpd.GeoSeries([shapely.MultiPolygon([big, small])], crs=5070), 4047, 1)
    assert len(out) == 1 and out.iloc[0].area == pytest.approx(10_000)


def test_tile_input_minzoom_by_visual_size(tmp_path):
    t = build.cfg()["tiles"]
    big = shapely.box(-110.6, 43.7, -110.5, 43.8)
    small = shapely.box(-110.6, 43.7, -110.5995, 43.7004)
    cover = gpd.GeoDataFrame({"class": ["woodland", "woodland"]}, geometry=[big, small], crs=4326)
    wet = gpd.GeoDataFrame({"class": ["marsh"], "submerged": [1]}, geometry=[big], crs=4326)
    conf = vegetation.tile_input(cover, wet, tmp_path / "in.gpkg", 43.75)
    zooms = {k: v["minzoom"] for k, v in conf.items()}
    assert zooms["cover__z%02d" % t["minzoom"]] == t["minzoom"]
    assert max(zooms.values()) > t["minzoom"], "the small polygon starts at a higher zoom"
    assert {v["target_name"] for v in conf.values()} == {"cover", "wetland"}
    assert all(v["maxzoom"] == t["maxzoom"] for v in conf.values())


# ------------------------------------------------------------------------------------------------ steps
def test_steps_apply_to_the_us_land_packs_only():
    steps = [s for s in pipeline.load_steps(pipeline.GROUPS) if s.group == "vegetation"]
    assert [s.name for s in steps] == ["vegetation.cover", "vegetation.wetlands", "vegetation.tiles"]
    for rid in VEG_REGIONS:
        assert all(s.applies(regions.get(rid)) for s in steps), rid
        assert build.cfg()["nwi_states"][rid]
    assert not any(s.applies(regions.get("bahamas")) for s in steps)
    assert pipeline.GROUPS.index("inland") < pipeline.GROUPS.index("vegetation") < pipeline.GROUPS.index("assemble")


# ------------------------------------------------------------------------------------------------ style
def _frag():
    return json.loads((REPO / "src/gisnav/style/fragments/vegetation.json").read_text(encoding="utf-8"))


def _patterns(v):
    """Sprite names inside a fill-pattern value (a string or an expression)."""
    if isinstance(v, str):
        return {v} if not v.startswith(("#", "get")) else set()
    if isinstance(v, list):
        out = set()
        for x in v[1:]:
            out |= _patterns(x)
        return out - {"class", "subclass", "mangrove", "vineyard", "orchard"}
    return set()


def test_vegetation_draws_below_relief_water_contours_roads_and_trails():
    srcs = {s for f in gstyle.load_fragments() for s in f["sources"]}
    st = gstyle.compose("t", "day", srcs)
    idx = {lyr["id"]: n for n, lyr in enumerate(st["layers"])}
    veg = [lyr for lyr in st["layers"] if lyr.get("source") == "vegetation"]
    assert {lyr["id"] for lyr in veg} == {lyr["id"] for lyr in _frag()["layers"]}
    above = ["hillshade", "contour-minor", "contour-index", "inland-waterway-minor", "inland-waterway-major",
             "land-road-minor", "land-road-track", "land-trail-casing", "land-trail", "land-protected-fee"]
    for lyr in veg:
        assert lyr["metadata"]["gisnav:order"] < 310 and lyr["metadata"]["gisnav:group"] == "land cover"
        assert all(idx[lyr["id"]] < idx[a] for a in above), lyr["id"]
    assert idx["land-landcover"] < min(idx[lyr["id"]] for lyr in veg)


def test_every_pattern_has_a_sprite_and_a_night_variant():
    land = json.loads((REPO / "src/gisnav/style/fragments/land.json").read_text(encoding="utf-8"))
    for frag in (_frag(), land):
        for lyr in frag["layers"]:
            day = _patterns(lyr.get("paint", {}).get("fill-pattern"))
            if not day:
                continue
            night = _patterns(frag["night"].get(lyr["id"], {}).get("fill-pattern"))
            assert night == {f"{p}-night" for p in day}, lyr["id"]
            for p in day | night:
                assert (ICONS / f"{p}.svg").is_file(), p


def test_every_vegetation_layer_has_a_night_override():
    f = _frag()
    assert set(f["night"]) == {lyr["id"] for lyr in f["layers"]}
    st = gstyle.compose("t", "night", {"vegetation", "land"})
    for lyr in st["layers"]:
        for k, v in lyr.get("paint", {}).items():
            if k == "fill-pattern":
                assert all(p.endswith("-night") for p in _patterns(v)), lyr["id"]


def test_osm_forest_scrub_wetland_give_way_only_where_the_pack_has_vegetation():
    with_veg = gstyle.compose("t", "day", {"land", "vegetation"})
    without = gstyle.compose("t", "day", {"land"})
    ids_with = {lyr["id"]: lyr for lyr in with_veg["layers"]}
    ids_without = {lyr["id"]: lyr for lyr in without["layers"]}
    # OSM wetland stays (fallback where NWI is missing; NWI wetlands draw on top)
    assert "land-landcover-wetland" in ids_without and "land-landcover-wetland" in ids_with
    assert "filter" not in ids_without["land-landcover"]
    assert ids_with["land-landcover"]["filter"] == _frag()["overrides"]["land-landcover"]["filter"]
    # night palette still applies to the overridden layer
    night = {lyr["id"]: lyr for lyr in gstyle.compose("t", "night", {"land", "vegetation"})["layers"]}
    assert night["land-landcover"]["paint"]["fill-opacity"] == 0.9 and "filter" in night["land-landcover"]
    # the fragment file itself is not modified by composing
    assert "filter" not in json.loads((REPO / "src/gisnav/style/fragments/land.json").read_text(
        encoding="utf-8"))["layers"][0]


def test_overrides_combine_with_an_existing_filter():
    layers = [(300, 0, {"id": "a", "filter": ["==", 1, 1], "paint": {"x": 1}}), (301, 1, {"id": "b"})]
    gstyle._apply_overrides(layers, [({"veg"}, {"a": {"filter": ["==", 2, 2], "paint": {"y": 2}}, "b": None})],
                            {"veg": {}})
    assert [t[2]["id"] for t in layers] == ["a"]
    assert layers[0][2]["filter"] == ["all", ["==", 1, 1], ["==", 2, 2]] and layers[0][2]["paint"] == {"x": 1, "y": 2}


def test_attribution_names_every_source():
    a = _frag()["sources"]["vegetation"]["attribution"]
    for name in ("Tree Canopy Cover", "LANDFIRE", "National Wetlands Inventory"):
        assert name in a


# ------------------------------------------------------------------------------------------------ built packs
def _built(region):
    p = paths.PACKS / region / "tiles" / "vegetation.pmtiles"
    return p if p.exists() else None


@pytest.mark.pack
@pytest.mark.parametrize("region", VEG_REGIONS)
def test_built_vegetation_layer(region):
    p = _built(region)
    if p is None:
        pytest.skip(f"{region}: vegetation layer not built")
    from gisnav.land import tiles
    assert set(tiles.vector_layer_names(p)) <= {"cover", "wetland"} and "cover" in tiles.vector_layer_names(p)
    assert p.stat().st_size <= 100e6, "decision 0030 size cap"
    m = json.loads((paths.PACKS / region / "manifest.json").read_text(encoding="utf-8"))
    lyr = [x for x in m["layers"] if x["id"] == "vegetation"]
    if not lyr:
        pytest.skip(f"{region}: vegetation tiles built but the pack is not assembled with them (south-florida waits "
                    "for the water-routing branch, decision 0030)")
    assert set(lyr[0]["sources"]) == {"usfs-tcc", "landfire-evc", "fws-nwi"}
    srcs = {s["id"]: s for s in m["sources"]}
    for sid in lyr[0]["sources"]:
        assert srcs[sid]["licence"] and srcs[sid]["edition"], sid
    st = json.loads((paths.PACKS / region / "styles" / "day.json").read_text(encoding="utf-8"))
    assert "vegetation" in st["sources"]
    assert [x for x in st["layers"] if x["id"] == "land-landcover"][0].get("filter")
    _ = re


def test_tile_input_is_ogc_oriented_and_unbuffered(tmp_path):
    """Verifier finding (2026-12-01): GDAL's MVT writer lost parts of clockwise polygons and, with its default tile
    buffer, whole parts of some clipped polygons. Tile input is oriented OGC-style and the tile buffer is 0."""
    import pyogrio
    cw = shapely.Polygon([(-110.6, 43.7), (-110.6, 43.8), (-110.5, 43.8), (-110.5, 43.7)],
                         [[(-110.58, 43.72), (-110.52, 43.72), (-110.52, 43.78), (-110.58, 43.78)]])
    assert not cw.exterior.is_ccw
    cover = gpd.GeoDataFrame({"class": ["woodland"]}, geometry=[cw], crs=4326)
    vegetation.tile_input(cover, None, tmp_path / "in.gpkg", 43.75)
    for name, _ in pyogrio.list_layers(tmp_path / "in.gpkg"):
        for g in gpd.read_file(tmp_path / "in.gpkg", layer=name).geometry:
            for p in shapely.get_parts(g):
                assert p.exterior.is_ccw and all(not r.is_ccw for r in p.interiors)
    assert build.cfg()["tiles"]["buffer"] == 0
