"""Decision 0040 (PROPOSED) code for salish-cascades: the OSM land-polygons mask, the US-Canada border cut, the
`nochart` water of the coast layer, clips by rules, the BC extract, tides / routing tables, and the WorldCover
woodland fallback. Synthetic cases always run; checks against the downloaded files (data/raw, read only) skip when
a file is absent. The other regions' gating and styles are pinned so that this code changes none of their output."""
import json

import geopandas as gpd
import numpy as np
import pytest
import shapely
from rasterio.transform import from_origin
from shapely.geometry import LineString, Point
from shapely.geometry import box as sbox

from gisnav import coast, landpolymask, paths, pipeline, regions, style, tides, waterroute
from gisnav import marine as gmarine
from gisnav.land import osm as land_osm
from gisnav.mask import area_km2, write_mask
from gisnav.vegetation import build as veg

SC = "salish-cascades"
OTHERS = ["south-florida", "greater-yellowstone", "canyon-country", "sierra-tahoe", "bahamas"]
CRS = regions.get(SC).rules["metric_crs"]


# ------------------------------------------------------------------------------------------------ region keys
def test_salish_mask_keys():
    r = regions.get(SC).rules
    assert r["mask"] == "osm-land-polygons" and r["marine_clip"] == "mask"
    assert r["marine_tile_exclude"] == ["LNDARE", "COALNE"] and "marine_cells" not in r   # ENC cells by bbox
    assert "+lat_1=47 +lat_2=48.7 +lat_0=47.85 +lon_0=-122.7" in r["metric_crs"]
    b = r["border"]
    assert set(b["us_points"]) == {"Friday Harbor", "Point Roberts", "Boundary Bay"} and set(b["not_us_points"]) == {
        "Sidney"}
    assert "WorldCover" in r["attribution"]["vegetation"] and "Coast Survey" in r["attribution"]["marine"]


def test_coastal_mask_rule_by_rules_not_ids():
    """Terrain and land clip to land_clip for SF (ENC mask) and every rules.mask region; land-only packs do not."""
    want = {"south-florida": True, "bahamas": True, SC: True, "greater-yellowstone": False, "canyon-country": False,
            "sierra-tahoe": False}
    assert {rid: regions.get(rid).coastal_mask for rid in want} == want


def test_terrain_land_clip_none_for_land_only_regions():
    from gisnav.terrain import build as tb
    ctx = pipeline.Ctx(region=regions.get("greater-yellowstone"))
    assert tb.land_clip(ctx) is None


# ------------------------------------------------------------------------------------------------ gating
# Steps that apply to each existing region, pinned 2026-12-03 from main (04dc201) with real regions.yaml: the 0040
# code must not add or remove any of them.
def _steps(rid):
    return {s.name for s in pipeline.load_steps(pipeline.GROUPS) if s.applies(regions.get(rid))}


def test_existing_regions_steps_unchanged():
    pinned = json.loads((paths.REPO / "tests" / "fixtures" / "phase5-gating-pinned.json").read_text(encoding="utf-8"))
    for rid in OTHERS:
        assert sorted(_steps(rid)) == pinned[rid], rid


def test_exact_tables_list_salish():
    assert SC in gmarine.REGIONS and SC in tides.REGIONS and SC in waterroute.REGIONS
    assert SC in veg.cfg()["nwi_states"] and veg.cfg()["nwi_states"][SC] == ["WA"]
    from gisnav.mask import coast_regions
    assert coast_regions() == {"bahamas", SC}


# ------------------------------------------------------------------------------------------------ border
def test_us_side_split_by_line_and_named_points():
    box = sbox(0, 0, 10, 10)
    line = LineString([(-1, 4), (5, 6), (11, 6.5)])        # crosses the box west to east
    us, rep = landpolymask.us_side(box, [line], {"south": (5, 1)}, {"north": (5, 9)})
    assert us.covers(Point(5, 1)) and not us.covers(Point(5, 9))
    assert rep["faces"] == 2 and rep["us_faces"] == 1
    north = shapely.Polygon([(0, 4 + 1 / 3), (5, 6), (10, 6 + 5 / 12), (10, 10), (0, 10)])
    assert us.area == pytest.approx(box.area - north.area, rel=1e-9)


def test_us_side_fails_when_the_line_does_not_split_the_box():
    box = sbox(0, 0, 10, 10)
    short = LineString([(-1, 5), (4, 5)])                  # stops inside the box: one face
    with pytest.raises(RuntimeError, match="north"):
        landpolymask.us_side(box, [short], {"south": (5, 1)}, {"north": (5, 9)})
    with pytest.raises(RuntimeError, match="outside the box"):
        landpolymask.us_side(box, [short], {"far": (20, 1)}, {})


def test_layers_synthetic_coast_and_border():
    """A mainland running off the box edge (the box edge is not a shore), an island across the border, a lake."""
    box = sbox(-123.0, 48.0, -122.8, 48.2)
    frame = landpolymask.frame_of(box)
    main = sbox(-123.1, 47.9, -122.9, 48.3)               # west part of the frame is land, through the box edges
    island = Point(-122.85, 48.15).buffer(0.01)            # an island north of the line (foreign)
    land_frame = shapely.union_all([main, island]).intersection(frame)
    us = sbox(-123.0, 48.0, -122.8, 48.1)                 # border: latitude 48.1
    lake = Point(-122.95, 48.05).buffer(0.005)
    edge_lake = sbox(-123.05, 48.12, -122.99, 48.13)       # crosses the west box edge; its own interior point is out
    sea_pond = Point(-122.85, 48.05).buffer(0.002)          # water polygon at sea: not inland water
    L = landpolymask.layers(box, frame, land_frame, us, [lake, edge_lake, sea_pond], [], CRS)
    assert L["inland_water"].area == pytest.approx(lake.area + 0.01 * 0.01, rel=1e-3)
    assert L["inland_water"].covers(Point(-122.995, 48.125))
    # inland water on the US side is in marine_clip (NOAA charts Lake Washington); foreign lakes are not
    assert L["marine_clip"].covers(Point(-122.95, 48.05)) and L["marine_clip"].covers(lake.buffer(-1e-6))
    assert L["land"].covers(Point(-122.95, 48.15)) and not L["land"].covers(Point(-122.95, 48.05))
    # US water and foreign water split at the line; neither covers land; together they are all salt water
    assert L["marine"].covers(Point(-122.85, 48.05)) and L["nochart"].covers(Point(-122.82, 48.15))
    assert L["marine"].intersection(L["nochart"]).area == pytest.approx(0, abs=1e-12)
    assert L["nochart"].intersection(island).area == pytest.approx(0, abs=1e-12)
    salt = box.difference(land_frame)
    assert shapely.union_all([L["marine"], L["nochart"]]).symmetric_difference(salt).area < 1e-9
    # clips: marine_clip stops at the line, land_clip keeps foreign land, both add 200 m at the shore
    assert not L["marine_clip"].covers(Point(-122.82, 48.15))
    assert L["land_clip"].covers(Point(-122.85, 48.15))
    assert L["land_clip"].covers(L["land"]) and L["marine_clip"].covers(L["marine"].buffer(-1e-7))
    near = Point(-122.9 - 0.0015, 48.05)                   # ~110 m inland from the shore at -122.9
    assert L["marine_clip"].covers(near) and not L["marine_clip"].covers(Point(-122.9 - 0.004, 48.05))
    # no shore along the box edges: the coast band touches the west and south edges only where the shore does
    edge_w = sbox(-123.0, 48.02, -122.995, 48.18)          # west edge strip, all land, far from the shore
    assert L["coast_band"].intersection(edge_w).area == pytest.approx(0, abs=1e-12)
    assert area_km2(L["coast_band"], CRS) > 0


# ------------------------------------------------------------------------------------------------ real files
def _raw(source, name):
    p = paths.DATA / "raw" / source / name
    return p if p.exists() else None


BOUNDARY = _raw("noaa-maritime-boundaries", "USMaritimeLimitsAndBoundariesSHP.zip")
LAND = _raw("osm-land-polygons", "land-polygons-split-4326.zip")


@pytest.mark.skipif(BOUNDARY is None, reason="NOAA maritime boundaries not downloaded")
def test_noaa_line_splits_the_salish_box():
    """0040 criterion 3 (geometry part): Friday Harbor, Point Roberts and Boundary Bay on the US side, Sidney not;
    Victoria and the north half of Juan de Fuca foreign; Patos Island and the south half of Juan de Fuca US."""
    r = regions.get(SC)
    b = r.rules["border"]
    rb = sbox(*r.box.bbox)
    lines = landpolymask.boundary_lines(BOUNDARY, rb.buffer(landpolymask.LINE_FRAME_DEG).bounds, b["feat_types"])
    us, rep = landpolymask.us_side(rb, lines, b["us_points"], b["not_us_points"])
    assert rep["us_faces"] == 1
    for lonlat, side in [((-123.37, 48.43), False), ((-123.9, 48.4), False), ((-123.17, 48.78), False),
                         ((-122.96, 48.785), True), ((-123.9, 48.2), True), ((-124.62, 48.37), True)]:
        assert us.covers(Point(lonlat)) is side, lonlat
    foreign = area_km2(rb.difference(us), CRS)
    assert 8000 < foreign < 10000          # 8,964 km2 on 2026-12-03 (Vancouver Island south, Gulf Islands, waters)


@pytest.mark.skipif(LAND is None, reason="OSM land polygons not downloaded")
def test_land_polygons_haro_pilot():
    hp = regions.get(SC).sub_boxes["haro-pilot"].bbox
    land = landpolymask.read_land(LAND, hp)
    for lonlat, on_land in [((-123.013, 48.535), True), ((-123.399, 48.650), True), ((-123.20, 48.55), False),
                            ((-122.80, 48.60), False)]:
        assert land.covers(Point(lonlat)) is on_land, lonlat
    assert 700 < area_km2(land, CRS) < 850        # 776 km2 on 2026-12-03


# ------------------------------------------------------------------------------------------------ coast layer
def _mask(tmp_path, nochart=True):
    p = tmp_path / "mask.gpkg"
    layers = {"land": [("l", sbox(0, 0, 1, 2))], "marine": [("m", sbox(1, 0, 2, 1))],
              "inland_water": [("w", sbox(0.2, 0.2, 0.3, 0.3))]}
    if nochart:
        layers["nochart"] = [("n", sbox(1, 1, 2, 2))]
    write_mask(p, layers)
    return p


def test_coast_chart_mode_classes(tmp_path):
    out = coast.build_layers(_mask(tmp_path), chart=True)
    assert set(out) == {"land", "water", "nochart"}
    assert sorted(out["water"]["class"].unique()) == ["inland", "marine"]
    assert out["nochart"]["class"].tolist() == ["nochart"] and out["nochart"].to_crs(3857).area.sum() > 0
    assert coast.chart_mode(regions.get(SC)) and not coast.chart_mode(regions.get("bahamas"))


def test_coast_bahamas_mode_unchanged(tmp_path):
    out = coast.build_layers(_mask(tmp_path))                  # a nochart layer in the mask is ignored
    assert set(out) == {"land", "water"} and sorted(out["water"]["class"].unique()) == ["deep", "inland"]


def test_nochart_style_only_with_its_source_layer():
    base = {"coast": {"id": "coast", "vector_layers": ["land", "water"]}}
    ids = lambda st: [lyr["id"] for lyr in st["layers"]]   # noqa: E731
    without = style.compose("x", "day", base)
    assert "coast-nochart" not in ids(without) and "coast-nochart-hatch" not in ids(without)
    assert "coast-nochart" not in ids(style.compose("x", "day", ["coast"]))        # unknown source-layers: left out
    st = style.compose("x", "day", {"coast": {"id": "coast", "vector_layers": ["land", "water", "nochart"]}})
    lyr = {lyr["id"]: lyr for lyr in st["layers"]}
    assert lyr["coast-nochart-hatch"]["paint"]["fill-pattern"] == "inland-hatch"
    assert "Canadian" in lyr["coast-nochart"]["metadata"]["gisnav:legend"][0]["label"]
    order = ids(st)
    assert order.index("coast-water") < order.index("coast-nochart") < order.index("coast-nochart-hatch") < \
        order.index("coast-land")
    assert (paths.REPO / "src/gisnav/style/icons/inland-hatch.svg").exists()


# ------------------------------------------------------------------------------------------------ land extracts
def test_bc_extract_url_and_names():
    assert land_osm.extract_names(SC) == ["washington", "british-columbia"]
    assert land_osm.extract_url("british-columbia") == \
        "https://download.geofabrik.de/north-america/canada/british-columbia/british-columbia-261127.osm.pbf"
    assert land_osm.extract_url("wyoming") == \
        "https://download.geofabrik.de/north-america/us/wyoming/wyoming-261127.osm.pbf"     # unchanged
    from gisnav.inland import config as icfg
    assert icfg.source("osm-geofabrik")["states"][SC] == ["washington", "british-columbia"]


# ------------------------------------------------------------------------------------------------ vegetation
def test_cover_masks_fallback_only_where_tcc_has_no_data():
    c = veg.cfg()["classify"]
    cc = np.array([[255, 255, 255, 0, 80]], np.uint8)
    evc = np.array([[veg.EVC_NODATA, veg.EVC_NODATA, 11, 150, 150]], np.int16)
    fb = np.array([[1, 0, 1, 1, 0]], bool)
    m = veg.cover_masks(evc, cc, c, fallback_wood=fb)
    # only where TCC has no data; there WorldCover decides alone (EVC is CONUS only, whatever it reads outside)
    assert m["woodland"].tolist() == [[1, 0, 1, 0, 1]]
    assert not m["woodland_closed"][0, :3].any() and not m["shrubland"].any()
    assert (veg.cover_masks(evc, cc, c)["woodland"] == veg.cover_masks(evc, cc, c, None)["woodland"]).all()


def test_worldcover_regions():
    wc = veg.cfg()["worldcover"]
    assert wc["tiles"] == {SC: ["N48W126", "N48W123"]}
    assert (wc["tree_class"], wc["min_share"], wc["builtup_class"]) == (10, 0.5, 50)
    for rid in OTHERS:
        assert veg.worldcover_tiles(rid) == []


def test_worldcover_shares_and_wood(tmp_path):
    """A 10 m class grid in EPSG:5070 (aligned to the vegetation grid): 30 m cells with 5 of 9 tree pixels are
    woodland, 4 of 9 not; 2 of 9 built-up blocks woodland."""
    import rasterio
    x0, y1 = 0.0, 900.0
    lab = np.full((9, 12), 30, np.uint8)                   # 3 rows x 4 cols of 30 m cells, grass
    lab[0:3, 0:3] = 10                                     # cell (0, 0): 9 trees
    blk = np.full(9, 30, np.uint8)
    blk[:5] = 10
    lab[0:3, 3:6] = blk.reshape(3, 3)                       # cell (0, 1): 5 trees
    blk[:] = 30
    blk[:4] = 10
    lab[0:3, 6:9] = blk.reshape(3, 3)                       # cell (0, 2): 4 trees
    blk[:] = 10
    blk[:2] = 50
    lab[3:6, 0:3] = blk.reshape(3, 3)                       # cell (1, 0): 7 trees, 2 built-up
    blk[:] = 10
    blk[:1] = 50
    lab[3:6, 3:6] = blk.reshape(3, 3)                       # cell (1, 1): 8 trees, 1 built-up
    tif = tmp_path / "wc.tif"
    with rasterio.open(tif, "w", driver="GTiff", width=12, height=9, count=1, dtype="uint8", crs="EPSG:5070",
                       transform=from_origin(x0, y1, 10, 10), nodata=0) as dst:
        dst.write(lab, 1)
    t30 = from_origin(x0, y1, 30, 30)
    sh = veg.worldcover_shares([tif], t30, (3, 4))
    assert sh[10][0].tolist() == pytest.approx([1, 5 / 9, 4 / 9, 0])
    assert sh[50][1, :2].tolist() == pytest.approx([2 / 9, 1 / 9])
    wood = veg.worldcover_wood([tif], t30, (3, 4))
    assert wood.tolist() == [[1, 1, 0, 0], [0, 1, 0, 0], [0, 0, 0, 0]]
    where = np.zeros((3, 4), bool)
    where[0, 1] = True
    assert veg.worldcover_wood([tif], t30, (3, 4), where).sum() == 1
    # outside every tile: no woodland
    assert not veg.worldcover_wood([tif], from_origin(1e5, 1e5, 30, 30), (3, 4)).any()


WC = _raw("esa-worldcover", "ESA_WorldCover_10m_2021_v200_N48W123_Map.tif")


@pytest.mark.skipif(WC is None, reason="WorldCover tiles not downloaded")
def test_worldcover_reads_woodland_on_the_gulf_islands():
    """Salt Spring and Pender interior (2 x 2 km windows): mostly WorldCover tree cover, on the 30 m grid."""
    tiles = [p for t in ("N48W126", "N48W123")
             if (p := _raw("esa-worldcover", f"ESA_WorldCover_10m_2021_v200_{t}_Map.tif"))]
    for lon, lat in [(-123.50, 48.80), (-123.27, 48.77)]:
        bbox = [lon - 0.013, lat - 0.009, lon + 0.013, lat + 0.009]
        x0, y1, w, h = veg.grid(bbox, 0)
        wood = veg.worldcover_wood(tiles, from_origin(x0, y1, veg.RES, veg.RES), (h, w))
        assert wood.mean() > 0.5, (lon, lat, wood.mean())


def test_tiny_markers_are_per_bbox(tmp_path, monkeypatch):
    """Pilot sub-boxes share the tiny- done markers: a marker counts only for the bbox it was written for."""
    ran = []
    step = pipeline.Step("mask.x", lambda ctx: ran.append(tuple(ctx.bbox)))
    monkeypatch.setattr(paths, "DATA", tmp_path)
    monkeypatch.setattr(pipeline, "load_steps", lambda groups: [step])
    a, b = [0.0, 0.0, 1.0, 1.0], [1.0, 1.0, 2.0, 2.0]
    for bb in (a, a, b, a):
        pipeline.build(SC, "mask", tiny_bbox=bb)
    assert ran == [tuple(a), tuple(b), tuple(a)]
    pipeline.build(SC, "mask")                       # a full run keeps its own marker rule
    pipeline.build(SC, "mask")
    assert len(ran) == 4
