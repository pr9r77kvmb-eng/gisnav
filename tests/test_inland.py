"""Inland waterways (group inland, layer inland-water). Fast tests use synthetic data; tests marked slow read
the built outputs (data/work/<region>/inland/, packs/<region>/) and skip when a region is not built."""
import json
import re

import geopandas as gpd
import jsonschema
import pytest
import shapely

from gisnav import paths, regions
from gisnav.inland import build, config, osm, style, tiles

REGIONS = ["south-florida", "greater-yellowstone"]
FT = 3.28084


# ------------------------------------------------------------------ fast
@pytest.mark.parametrize("v,m", [("4.5", 4.5), ("4.5 m", 4.5), ("15 ft", 4.57), ("14'6\"", 4.42), ("default", None),
                                 ("", None), ("3,2", 3.2)])
def test_parse_height(v, m):
    assert osm.parse_height_m(v) == m


def test_bridge_clearance_tags_only_mean_water_clearance():
    assert osm.bridge_clearance({"seamark:bridge:clearance_height": "6.5"}) == (6.5, "seamark:bridge:clearance_height")
    assert osm.bridge_clearance({"maxheight": "4.2", "height": "9"}) == (None, None)


def test_clearance_ft_rounding():
    g = gpd.GeoDataFrame({"clearance_m": [6.5, 3.0, None, 0.3]}, geometry=[shapely.Point(0, 0)] * 4, crs=4326)
    b = build.finish_bridges(g)
    assert list(b.clearance_ft[:2]) == [round(6.5 * FT), round(3.0 * FT)]
    assert b.clearance_ft.isna().iloc[2] and b.clearance_ft.iloc[3] == 1


def test_osm_classification():
    assert osm.classify_point({"leisure": "slipway"}) == ("access", "boat_ramp")
    assert osm.classify_point({"waterway": "weir"}) == ("structures", "lowhead_dam")
    assert osm.classify_point({"whitewater": "put_in"}) == ("access", "put_in")
    assert osm.classify_point({"waterway": "waterfall"}) == ("hazards", "waterfall")
    assert osm.water_kind({"natural": "water", "water": "canal"}) == "canal"


def test_classify_sf_splits_on_enc_cover(tmp_path):
    cover = gpd.GeoDataFrame({"objl": ["depare"]}, geometry=[shapely.box(0, 0, 1, 2)], crs=4326)
    gp = tmp_path / "enc-inputs.gpkg"
    cover.to_file(gp, layer="depth_cover", driver="GPKG")
    surveys = gpd.GeoDataFrame({"sdsfeaturename": ["X CHANNEL"]}, geometry=[shapely.box(1, 0, 1.5, 2)], crs=4326)
    water = gpd.GeoDataFrame({"id": ["osm:w1", "osm:w2"], "class": ["canal", "lake"], "name": ["A", None]},
                             geometry=[shapely.box(0.5, 0.5, 2, 1), shapely.box(5, 5, 6, 6)], crs=4326)
    out, stats = build.classify_sf(water, gp, surveys)
    w1 = out[out.id.str.startswith("osm:w1")].set_index("water_class")
    assert set(w1.index) == {"charted", "surveyed", "uncharted"}
    assert w1.loc["charted"].geometry.within(shapely.box(0, 0, 1, 2).buffer(1e-9))
    assert abs(w1.loc["charted"].geometry.area - 0.25) < 1e-9
    assert out[out.id == "osm:w2"].water_class.item() == "uncharted"
    assert out["class"].notna().all()


def test_classify_gy_reads_lake_coverage(monkeypatch):
    water = gpd.GeoDataFrame({"id": ["usgs-nhd:1", "usgs-nhd:2", "usgs-nhd:3"], "class": ["lake"] * 3,
                              "name": ["Yellowstone Lake", "Jackson Lake", "Palisades Reservoir"],
                              "gnis_id": [None] * 3}, geometry=[shapely.box(0, 0, 1, 1)] * 3, crs=4326)
    monkeypatch.setattr(build, "lake_coverage", lambda region_id="greater-yellowstone": [
        {"lake": "Yellowstone Lake", "status": "surveyed", "source": "nps-yell-lake-bathymetry"},
        {"lake": "Jackson Lake", "status": "none"},
        {"lake": "Palisades Reservoir", "status": "surveyed-not-fetched", "source": "usbr"}])
    out, _ = build.classify_gy(water)
    assert list(out.water_class) == ["surveyed", "uncharted", "uncharted"]
    assert "not in pack" in out.survey.iloc[2]


def test_minzooms_thin_small_water_and_keep_hazards_low():
    g = gpd.GeoDataFrame({"class": ["lake", "pond"]},
                         geometry=[shapely.box(-110.5, 44.3, -110.2, 44.5), shapely.box(-110, 44, -109.999, 44.001)],
                         crs=4326)
    z = tiles.minzooms("water", g)
    assert z[0] == config.load()["zoom"]["min"] and z[1] >= 12
    hz = gpd.GeoDataFrame({"class": ["rapids"]}, geometry=[shapely.Point(0, 0)], crs=4326)
    assert tiles.minzooms("hazards", hz)[0] <= 6


def test_fragment_is_generated_and_valid():
    frag = json.loads(style.FRAGMENT.read_text(encoding="utf-8"))
    assert frag == json.loads(json.dumps(style.fragment())), "run python -m gisnav.inland.style"
    assert frag["group"] == "inland"
    assert frag["sources"]["inland-water"]["url"] == "pmtiles://{PACK}/tiles/inland-water.pmtiles"
    icons = {p.stem for p in (style.FRAGMENT.parents[1] / "icons").glob("inland-*.svg")}
    for lyr in frag["layers"]:
        md = lyr["metadata"]
        assert {"gisnav:order", "gisnav:group", "gisnav:display"} <= set(md)
        assert md["gisnav:display"] in ("base", "standard", "full")
        font = lyr.get("layout", {}).get("text-font")
        if font:
            assert len(font) == 1 and font[0] in ("Open Sans Regular", "Open Sans Semibold", "Open Sans Italic")
        for s in re.findall(r'"(inland-[a-z-]+)"', json.dumps(lyr.get("layout", {})) + json.dumps(lyr["paint"])):
            if s != "inland-water":
                assert s in icons, s
        if "hazard" in lyr["id"] and lyr["type"] == "symbol":
            assert lyr["layout"]["icon-allow-overlap"] and lyr["layout"]["icon-ignore-placement"]
            assert "maxzoom" not in lyr and md["gisnav:display"] == "base"
    for lid in frag["night"]:
        assert lid in {lyr["id"] for lyr in frag["layers"]}
    assert "inland-hatch-night" in icons and "inland-hatch" in icons


def test_fragment_uses_shared_depth_bands():
    b = config.depth_bands()
    expr = style.fragment()["layers"][0]["paint"]["fill-color"][2]
    assert expr[2] == b["day"][0] and expr[3::2] == b["edges_ft"][1:] and expr[4::2] == b["day"][1:]


# ------------------------------------------------------------------ slow (built outputs)
def _full(region):
    p = paths.work(region, "inland") / "inland-full.gpkg"
    if not p.exists():
        pytest.skip(f"{region} inland not built")
    return p


@pytest.mark.slow
@pytest.mark.parametrize("region", REGIONS)
def test_bounds_inside_region(region):
    box = regions.get(region).box
    full = _full(region)
    for layer in build.LAYERS:
        g = gpd.read_file(full, layer=layer)
        if len(g):
            w, s, e, n = g.total_bounds
            assert box.west - 1e-9 <= w and e <= box.east + 1e-9 and box.south - 1e-9 <= s and n <= box.north + 1e-9
    pm = paths.PACKS / region / "tiles" / "inland-water.pmtiles"
    if pm.exists():
        w, s, e, n = tiles.info(pm)["bounds"]
        assert box.west - 1e-6 <= w and e <= box.east + 1e-6 and box.south - 1e-6 <= s and n <= box.north + 1e-6


@pytest.mark.slow
@pytest.mark.parametrize("region", REGIONS)
def test_every_water_polygon_has_class(region):
    g = gpd.read_file(_full(region), layer="water")
    assert len(g) and g.water_class.isin(["charted", "surveyed", "uncharted"]).all()
    assert g.geometry.geom_type.isin(["Polygon", "MultiPolygon"]).all()


@pytest.mark.slow
def test_charted_only_where_enc_covers():
    g = gpd.read_file(_full("south-florida"), layer="water")
    gp = paths.work("south-florida", "inland") / "enc-inputs.gpkg"
    cover = gpd.read_file(gp, layer="depth_cover")
    tree = shapely.STRtree(cover.geometry.values)
    ch = g[g.water_class == "charted"]
    assert len(ch)
    for geom in ch.geometry.values:
        u = shapely.union_all(cover.geometry.values[tree.query(geom, predicate="intersects")])
        assert shapely.difference(geom, u).area <= 1e-6 * max(geom.area, 1e-12) + 1e-12
    assert (gpd.read_file(_full("greater-yellowstone"), layer="water").water_class != "charted").all() \
        if (paths.work("greater-yellowstone", "inland") / "inland-full.gpkg").exists() else True


@pytest.mark.slow
@pytest.mark.parametrize("region", REGIONS)
def test_gauges_have_site_no(region):
    g = gpd.read_file(_full(region), layer="gauges")
    assert len(g) and g.site_no.str.fullmatch(r"\d{8,15}").all()


@pytest.mark.slow
@pytest.mark.parametrize("region", REGIONS)
def test_bridge_clearance_ft(region):
    g = gpd.read_file(_full(region), layer="bridges")
    h = g[g.clearance_m.notna()]
    assert (h.clearance_ft == (h.clearance_m * FT).round().astype(int)).all()
    assert g[g.clearance_m.isna()].clearance_ft.isna().all()


@pytest.mark.slow
@pytest.mark.parametrize("region", REGIONS)
def test_manifest_part_matches_schema(region):
    p = paths.work(region, "inland") / "manifest-part.json"
    if not p.exists():
        pytest.skip("not built")
    part = json.loads(p.read_text(encoding="utf-8"))
    schema = json.loads(paths.SCHEMA.read_text(encoding="utf-8"))
    assert set(part) == {"layers", "sources"}
    defs = {"$defs": schema["$defs"]}
    for lyr in part["layers"]:
        jsonschema.validate({**lyr, "size_bytes": 0, "sha256": "0" * 64},
                            {**schema["properties"]["layers"]["items"], **defs})
    for s in part["sources"]:
        jsonschema.validate(s, {**schema["properties"]["sources"]["items"], **defs})
    used = {s["id"] for s in part["sources"]}
    assert set(part["layers"][0]["sources"]) == used


@pytest.mark.slow
@pytest.mark.parametrize("region", REGIONS)
def test_every_feature_has_src_and_date(region):
    full = _full(region)
    for layer in build.LAYERS:
        g = gpd.read_file(full, layer=layer)
        if len(g):
            assert g.src.notna().all() and g.src_date.notna().all(), layer


def test_attribution_credits_only_the_region_sources():
    a = {r: style.attribution(r) for r in ("south-florida", "greater-yellowstone", "canyon-country", "sierra-tahoe")}
    assert a["canyon-country"] == "USGS NHD, USGS NWIS, USFS, (c) OpenStreetMap contributors."
    assert a["sierra-tahoe"] == a["canyon-country"]
    for w in ("SFWMD", "FWC", "USACE", "NOAA ENC"):
        assert w in a["south-florida"] and w not in a["greater-yellowstone"]
    for w in ("WGFD", "IDFG", "USGS NHD"):
        assert w in a["greater-yellowstone"] and w not in a["south-florida"]
    # every configured source has a short credit (no raw ids in a credit line)
    docs = {s.get("doc", k) for k, s in config.sources().items()}
    assert docs <= set(style.CREDIT)
