"""Land vectors (workstream D1): rules (fast) and built-pack checks (marked `pack`, skipped if not built)."""
import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pyogrio
import pytest
import shapely
from shapely.geometry import LineString, Point

from gisnav import paths, regions
from gisnav.land import common, merge, tiles

REPO = Path(__file__).resolve().parents[1]
FRAG = REPO / "src" / "gisnav" / "style" / "fragments" / "land.json"
ICONS = REPO / "src" / "gisnav" / "style" / "icons"


# ------------------------------------------------------------------------------------------------ fast tests
def test_config_and_attrs():
    c = common.cfg()
    assert c["tiles"]["maxzoom"] <= 14 and c["dedupe"]["radius_m"] == 100
    assert set(common.TILE_ATTRS) == set(common.SOURCE_LAYERS)
    for attrs in common.TILE_ATTRS.values():
        assert attrs[:6] == common.COMMON


def test_a_broken_outline_across_the_edge_does_not_become_the_whole_box():
    """White Mountains study area (#1177): GEOS answers the whole box for this kind of outline."""
    g = gpd.GeoDataFrame({"id": [1]}, geometry=[shapely.from_wkt("POLYGON ((9 6, 11 4, 10 4, 9 6, 10 3, 11 3, 9 6))")], crs=4326)
    assert shapely.clip_by_rect(g.geometry.values, 0, 0, 10, 10)[0].area > 50
    assert merge._clip(g, [0, 0, 10, 10], None).geometry.area.sum() < 1


def test_area_minzoom_monotonic():
    zs = [common.area_minzoom(a, 44, 4, 12) for a in (1e2, 1e4, 1e6, 1e8, 1e10)]
    assert zs == sorted(zs, reverse=True) and zs[0] == 12 and zs[-1] == 4


def _row(id, src, cls="campsite", sub="campground", name=None, **kw):
    return {"id": id, "src": src, "class": cls, "subclass": sub, "name": name, **kw}


@pytest.mark.parametrize("a,b,d,expect", [
    (_row("usfs-edw-rec-1", "usfs-edw", name="Granite Creek Campground"),
     _row("geofabrik-osm-n1", "geofabrik-osm", name="Granite Creek"), 60, True),
    (_row("usfs-edw-rec-1", "usfs-edw", name="Granite Creek Campground"),
     _row("geofabrik-osm-n1", "geofabrik-osm", name="Granite Creek"), 150, False),
    (_row("nps-arcgis-poi-1", "nps-arcgis", sub="pitch", name="Jenny Lake Site 12"),
     _row("geofabrik-osm-n1", "geofabrik-osm", sub="pitch", name="Jenny Lake Site 14"), 10, False),
    (_row("nps-arcgis-poi-1", "nps-arcgis", sub="pitch", name="Site 12"),
     _row("geofabrik-osm-n1", "geofabrik-osm", sub="campground", name="Site 12"), 10, False),
    (_row("usfs-edw-rec-1", "usfs-edw", name="Dispersed 1"), _row("usfs-edw-rec-2", "usfs-edw", name="Dispersed 1"),
     10, False),
    (_row("nps-arcgis-yellbc-a", "nps-arcgis", sub="backcountry", name="Ice Lake 4D1"),
     _row("nps-arcgis-poi-b", "nps-arcgis", sub="backcountry", name="Campsite 4D1"), 5, True),
    (_row("nps-arcgis-poi-1", "nps-arcgis", cls="toilets", sub="vault_toilet", name="Vault Toilet"),
     _row("geofabrik-osm-n1", "geofabrik-osm", cls="toilets", sub="toilets"), 30, True),
    (_row("geofabrik-osm-n1", "geofabrik-osm", cls="hot_spring", sub="hot_spring", name="Octopus Spring"),
     _row("geofabrik-osm-w2", "geofabrik-osm", cls="hot_spring", sub="hot_spring"), 20, False),
    (_row("geofabrik-osm-n1", "geofabrik-osm", name="Dubois KOA"),
     _row("geofabrik-osm-w2", "geofabrik-osm", name="Dubois KOA"), 40, True),
    (_row("geofabrik-osm-n1", "geofabrik-osm", name="Dubois KOA"),
     _row("geofabrik-osm-n2", "geofabrik-osm", name="Dubois KOA"), 40, False),
    (_row("usfs-edw-rec-1", "usfs-edw", name="Palisades", recgov_id="70925"),
     _row("recreation-gov-ridb-fac-9", "recreation-gov-ridb", name="Other name", recgov_legacy_id="70925"), 90, True),
])
def test_is_dup_rules(a, b, d, expect):
    layer = "poi" if a["class"] != "campsite" else "campsites"
    assert merge.is_dup(layer, a, b, d) is expect


def _pts(rows):
    return gpd.GeoDataFrame(rows, geometry=[Point(r.pop("x"), r.pop("y")) for r in rows], crs=4326)


def test_dedupe_points_prefers_agency():
    g = _pts([
        {**_row("geofabrik-osm-n1", "geofabrik-osm", name="Granite Creek", fee="yes"), "x": -110.0, "y": 43.0},
        {**_row("usfs-edw-rec-1", "usfs-edw", name="Granite Creek Campground", fee=None), "x": -110.0003, "y": 43.0},
        {**_row("geofabrik-osm-n2", "geofabrik-osm", name="Far Away"), "x": -110.1, "y": 43.0},
    ])
    out, st = merge.dedupe_points("campsites", g)
    assert st["dropped"] == 1 and set(out["id"]) == {"usfs-edw-rec-1", "geofabrik-osm-n2"}
    kept = out.set_index("id").loc["usfs-edw-rec-1"]
    assert kept["fee"] == "yes" and kept["dup_ids"] == "geofabrik-osm-n1"


def test_conflate_lines():
    osm = gpd.GeoDataFrame({"id": ["geofabrik-osm-w1"], "src": ["geofabrik-osm"], "name": [None], "ref": [None]},
                           geometry=[LineString([(-110.0, 43.0), (-110.0, 43.01)])], crs=4326)
    ag = gpd.GeoDataFrame({"id": ["usfs-edw-trl-1", "usfs-edw-trl-2"], "src": ["usfs-edw"] * 2,
                           "name": ["Cache Creek Trail", "Other"], "ref": ["4031", "9"],
                           "agency_id": ["usfs-edw-trl-1", "usfs-edw-trl-2"]},
                          geometry=[LineString([(-110.00005, 43.0), (-110.00005, 43.01)]),
                                    LineString([(-110.05, 43.0), (-110.05, 43.01)])], crs=4326)
    o2, a2, n = merge.conflate_lines("trails", osm, ag)
    assert n == 1 and list(a2["id"]) == ["usfs-edw-trl-2"]
    assert o2.loc[0, "name"] == "Cache Creek Trail" and o2.loc[0, "agency_id"] == "usfs-edw-trl-1"


def test_mask_clipper_matches_intersection():
    ring = shapely.Point(-80.5, 25.5).buffer(0.3, quad_segs=200)   # > 400 vertices -> gridded
    clip = merge.MaskClipper([ring], cell=0.05)
    geoms = [LineString([(-81.0, 25.5), (-80.0, 25.5)]), LineString([(-80.55, 25.45), (-80.45, 25.55)]),
             LineString([(-81.5, 26.5), (-81.4, 26.6)]), shapely.box(-80.9, 25.3, -80.6, 25.7),
             LineString([(-80.51, 25.75), (-80.49, 25.85)])]   # last: crosses the edge, few pieces
    out = clip.clip(geoms)
    ref = shapely.intersection(geoms[4], ring)
    assert abs(out[4].length - ref.length) < 1e-9
    assert out[2] is None   # outside
    # inside the mask but crossing internal grid edges: reassembled from pieces, same line
    assert abs(out[1].length - geoms[1].length) < 1e-9 and shapely.hausdorff_distance(out[1], geoms[1]) < 1e-9
    for got, g in ((out[0], geoms[0]), (out[3], geoms[3])):
        ref = shapely.intersection(g, ring)
        assert abs(got.length - ref.length) < 1e-9 if g.geom_type == "LineString" else \
            abs(got.area - ref.area) < 1e-9


def _pb_varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def test_mvt_layer_sizes():
    def layer(name, pad):
        body = b"\x0a" + _pb_varint(len(name)) + name.encode() + b"\x78\x02" + b"\x2a" + _pb_varint(pad) + b"x" * pad
        return b"\x1a" + _pb_varint(len(body)) + body, len(body)
    t1, n1 = layer("trails", 300)
    t2, n2 = layer("poi", 5)
    assert tiles.mvt_layer_sizes(t1 + t2) == {"trails": n1, "poi": n2}


def test_style_fragment():
    f = json.loads(FRAG.read_text(encoding="utf-8"))
    assert f["group"] == "land" and f["sources"]["land"]["url"] == "pmtiles://{PACK}/tiles/land.pmtiles"
    ids = [lyr["id"] for lyr in f["layers"]]
    assert len(ids) == len(set(ids)) and set(f["night"]) <= set(ids)
    icons = {p.stem for p in ICONS.glob("land-*.svg")}
    text = json.dumps(f)
    for lyr in f["layers"]:
        m = lyr["metadata"]
        assert isinstance(m["gisnav:order"], int) and m["gisnav:display"] in ("base", "standard", "full")
        assert lyr["source"] == "land" and lyr["source-layer"] in common.SOURCE_LAYERS
        font = lyr.get("layout", {}).get("text-font")
        if isinstance(font, list) and font and font[0] not in ("match", "case", "literal"):
            assert len(font) == 1, lyr["id"]
    for stack in re.findall(r'"text-font": \[([^\]]*)\]', text):
        assert stack.count('"Open Sans') <= 1 or "match" in stack
    for name in set(re.findall(r'"(land-[a-z_\-]+)"', text)) - set(ids):
        if not name.startswith("land-road") and not name.startswith("land-trail"):
            assert name in icons, name


# ------------------------------------------------------------------------------------------- built-pack tests
def _built(region):
    p = paths.PACKS / region / "features" / "land.gpkg"
    t = paths.PACKS / region / "tiles" / "land.pmtiles"
    if not (p.exists() and t.exists()):
        pytest.skip(f"land not built for {region}")
    return p, t


REGIONS = ["greater-yellowstone", "south-florida"]


@pytest.mark.pack
@pytest.mark.parametrize("region", REGIONS)
def test_bounds_inside_region(region):
    p, t = _built(region)
    W, S, E, N = regions.get(region).box.bbox
    eps = 1e-6
    b = tiles.bounds(t)
    assert W - eps <= b[0] < b[2] <= E + eps and S - eps <= b[1] < b[3] <= N + eps
    for lyr, _ in pyogrio.list_layers(p):
        x0, y0, x1, y1 = pyogrio.read_info(p, layer=lyr)["total_bounds"]
        assert W - eps <= x0 and x1 <= E + eps and S - eps <= y0 and y1 <= N + eps, lyr


@pytest.mark.pack
@pytest.mark.parametrize("region", REGIONS)
def test_every_feature_has_src_and_date(region):
    p, t = _built(region)
    layers = [lyr for lyr, _ in pyogrio.list_layers(p)]
    assert set(layers) >= {"transportation", "trails", "poi", "campsites", "protected", "places"}
    for lyr in layers:
        df = pyogrio.read_dataframe(p, layer=lyr, columns=["id", "src", "src_date"], read_geometry=False)
        assert df["src"].notna().all() and df["src_date"].notna().all() and df["id"].notna().all(), lyr
        assert df["src_date"].str.match(r"^\d{4}-\d{2}-\d{2}$").all(), lyr
        assert df["id"].is_unique, lyr
        assert all(i.startswith(s + "-") for i, s in zip(df["id"], df["src"])), lyr
    assert set(tiles.vector_layer_names(t)) >= {"transportation", "trails", "poi", "campsites", "protected"}


@pytest.mark.pack
def test_south_florida_inside_land_clip():
    p, _ = _built("south-florida")
    read = lambda lyr: shapely.union_all(gpd.read_file(paths.mask_gpkg("south-florida"), layer=lyr).geometry.values)
    mask = read("land_clip")
    tol = shapely.buffer(mask, 1e-5)   # ~1 m: clip output vertices sit on the mask edge
    shapely.prepare(tol)
    sea = shapely.buffer(shapely.union(mask, read("marine_clip")), 1e-5)     # closures (0066) lie on water too: bird islands, bays
    for lyr, _ in pyogrio.list_layers(p):
        g = gpd.read_file(p, layer=lyr)
        s = g if lyr == "land_units" else g.sample(min(400, len(g)), random_state=0)
        inside = shapely.within(s.geometry.values, sea if lyr == "closures" else tol)
        assert inside.all(), f"{lyr}: {(~inside).sum()} of {len(s)} sampled features leave land_clip"


@pytest.mark.pack
@pytest.mark.parametrize("region", REGIONS)
def test_manifest_part_matches_schema(region):
    import jsonschema
    _built(region)
    part = json.loads((paths.work(region, "land") / "manifest-part.json").read_text(encoding="utf-8"))
    schema = json.loads(paths.SCHEMA.read_text(encoding="utf-8"))
    defs = {"$defs": schema["$defs"]}
    for lyr in part["layers"]:
        jsonschema.validate({**lyr, "size_bytes": 1, "sha256": "0" * 64},
                            {**schema["properties"]["layers"]["items"], **defs})
    for s in part["sources"]:
        jsonschema.validate(s, {**schema["properties"]["sources"]["items"], **defs})
    ids = {s["id"] for s in part["sources"]}
    assert set(part["layers"][0]["sources"]) == ids and "geofabrik-osm" in ids


@pytest.mark.pack
@pytest.mark.parametrize("region", REGIONS)
def test_no_duplicate_campsites(region):
    _built(region)
    full = paths.work(region, "land") / "land-full.gpkg"
    g = gpd.read_file(full, layer="campsites")
    gm = g.to_crs(merge.M_CRS)
    r = common.cfg()["dedupe"]["radius_m"]
    tree = shapely.STRtree(gm.geometry.values)
    i, j = tree.query(gm.geometry.values, predicate="dwithin", distance=r)
    keep = i < j
    recs = g.to_dict("records")
    xy = np.c_[gm.geometry.x.values, gm.geometry.y.values]
    dups = [(recs[a]["id"], recs[b]["id"]) for a, b in zip(i[keep], j[keep])
            if merge.is_dup("campsites", recs[a], recs[b], float(np.hypot(*(xy[a] - xy[b]))))
            or merge.is_dup("campsites", recs[b], recs[a], float(np.hypot(*(xy[a] - xy[b]))))]
    assert not dups, dups[:10]


def test_trails_draw_above_every_non_label_layer():
    """Addendum C2 / decision 0015: trail lines sit in their own z-order band (880-899), above every fill and line
    of every fragment (land cover, hillshade, contours, imagery, ownership, boundaries, roads, rail, marine areas and
    lines), below hazard/aid symbols (900+) and labels (1000+). No other layer shares the band, so the web viewer's
    group reorder (which only reorders within a band) cannot move trails under anything."""
    from gisnav import style as gstyle
    frags = gstyle.load_fragments()
    every = [(lyr["id"], lyr["metadata"]["gisnav:order"], lyr["type"]) for f in frags for lyr in f["layers"]]
    trails = {i: o for i, o, _ in every if i in ("land-trail", "land-trail-casing", "land-trail-urban")}
    assert set(trails) == {"land-trail", "land-trail-casing", "land-trail-urban"}
    assert all(880 <= o < 900 for o in trails.values()), trails
    others = [(i, o, t) for i, o, t in every if i not in trails]
    assert not [x for x in others if 880 <= x[1] < 900], "another layer shares the trail band"
    above = [(i, o, t) for i, o, t in others if o >= 900]
    assert all(t == "symbol" or i in ("marine-overscale", "marine-m-qual", "marine-depare-wide",
                                                 "inland-hazards-line") for i, o, t in above), above
    # The composed style (what both apps load, in order) puts trails after every lower-band layer.
    srcs = {s for f in frags for s in f["sources"]}
    st = gstyle.compose("t", "day", srcs)
    idx = {lyr["id"]: n for n, lyr in enumerate(st["layers"])}
    lowest_trail = min(idx[i] for i in trails)
    assert all(idx[i] < lowest_trail for i, o, _ in others if o < 880 and i in idx)


def test_presets_and_legend_in_composed_style():
    """O3/O4: the composed style carries gisnav:presets (groups the pack has only; a preset whose `requires`
    groups are all absent is left out) and the ownership legend, for both viewers."""
    import yaml

    from gisnav import style as gstyle
    frags = gstyle.load_fragments()
    cfg = yaml.safe_load(gstyle.PRESETS.read_text(encoding="utf-8"))["presets"]
    every_group = {lyr["metadata"]["gisnav:group"] for f in frags for lyr in f["layers"]} | {"base"}
    missing = {p["id"]: [g for g in p["groups"] + p["requires"] if g not in every_group] for p in cfg}
    assert not any(missing.values()), f"presets name groups no fragment has (typo?): {missing}"
    srcs = {s for f in frags for s in f["sources"]}
    full = gstyle.compose("t", "day", srcs)["metadata"]["gisnav:presets"]
    assert [p["id"] for p in full] == ["boating", "hiking", "ownership", "imagery"]
    # A land-only pack (no marine, no satellite depths, no imagery, no lake bathymetry): no Boating, no Imagery preset.
    land_only = gstyle.compose("t", "night", {s for s in srcs if s not in ("marine", "marine-lights", "map-rocks", "deep-contours", "lake-bathy",
                                                                   "imagery-shallow", "depth-sdb", "depth-sdb-hd", "depth-sdb-overview", "depth-warnings", "coral-heads")
                                              and not s.startswith("imagery")})
    groups = {lyr["metadata"].get("gisnav:group") for lyr in land_only["layers"]}
    pres = {p["id"]: p for p in land_only["metadata"]["gisnav:presets"]}
    assert set(pres) == {"hiking", "ownership"}
    assert all(g in groups for p in pres.values() for g in p["groups"])
    # gisnav:legend is either swatches [{label, color}] (ownership, slope) or a text note (inland).
    for lyr in land_only["layers"]:
        leg = lyr.get("metadata", {}).get("gisnav:legend")
        assert leg is None or isinstance(leg, str) or all(re.fullmatch(r"#[0-9a-f]{6}", i["color"]) and i["label"]
                                                          for i in leg), lyr["id"]
    own = [lyr["metadata"]["gisnav:legend"] for lyr in land_only["layers"] if lyr["id"] == "land-protected-fee"]
    assert len(own[0]) >= 10



def test_compose_drops_groups_the_tiles_cannot_draw():
    """Bahamas land is OSM-only (no `protected`, `protected_label`, `boundaries`): the ownership and boundaries
    groups and the Ownership preset are left out. A group with any drawable layer keeps all its layers (SF and GY
    compose unchanged), and a manifest layer without vector_layers keeps everything (unknown contents)."""
    from gisnav import style as gstyle
    land = ["transportation", "trails", "poi", "campsites", "landcover", "places"]
    st = gstyle.compose("t", "day", {"land": {"id": "land", "vector_layers": land}})
    groups = {lyr["metadata"].get("gisnav:group") for lyr in st["layers"]}
    assert "ownership" not in groups and "boundaries" not in groups and "labels" in groups
    assert [p["id"] for p in st["metadata"]["gisnav:presets"]] == ["hiking"]
    every = land + ["protected", "protected_label", "boundaries"]
    full = gstyle.compose("t", "day", {"land": {"id": "land", "vector_layers": every}})
    assert "ownership" in [p["id"] for p in full["metadata"]["gisnav:presets"]]
    unknown = gstyle.compose("t", "day", {"land": {"id": "land"}})
    assert [lyr["id"] for lyr in unknown["layers"]] == [lyr["id"] for lyr in full["layers"]]

def test_peak_names_lose_embedded_elevation():
    """NPS peak names carry the elevation; labels showed it twice ("Rockchuck Peak 11144'" + "11,122 ft")."""
    from gisnav.land.merge import clean_peak_name
    assert clean_peak_name("Mount Moran 12605'", 12582.0) == ("Mount Moran", 12582.0)
    assert clean_peak_name("Mount Berry 8951'", None) == ("Mount Berry", 8951.0)
    assert clean_peak_name("Peak 10696", None) == ("Peak 10696", None)       # the number is the name
    assert clean_peak_name("Grand Teton", 13775.0) == ("Grand Teton", 13775.0)


def test_named_peaks_dedupe_over_a_wider_radius():
    from gisnav.land.merge import is_dup
    nps = {"id": "nps-arcgis-poi-1", "src": "nps-arcgis", "class": "peak", "subclass": None, "name": "Rockchuck Peak"}
    osm = {"id": "geofabrik-osm-n5", "src": "geofabrik-osm", "class": "peak", "subclass": None, "name": "Rockchuck Peak"}
    assert is_dup("poi", nps, osm, 250)                       # summit points 250 m apart: same peak
    assert not is_dup("poi", nps, {**osm, "name": "Mount St. John"}, 250)
    fuel = {**osm, "class": "fuel", "name": "Shell"}
    assert not is_dup("poi", {**nps, "class": "fuel", "name": "Shell"}, fuel, 250)   # other classes keep 100 m


def test_protected_label_points_one_per_unit():
    import geopandas as gpd
    from shapely.geometry import MultiPolygon, box
    from gisnav.land.merge import label_points
    # Cutler Wetlands: a big part, a sliver next to it, and a real second part 20 km away.
    d = 0.009   # ~1 km
    mp = MultiPolygon([box(-80.40, 25.50, -80.40 + 3 * d, 25.50 + 3 * d), box(-80.37, 25.50, -80.369, 25.501),
                       box(-80.20, 25.50, -80.20 + 2 * d, 25.50 + 2 * d)])
    g = gpd.GeoDataFrame([
        {"id": "padus-1", "src": "usgs-padus", "src_date": "2024-01-01", "class": "loc", "subclass": "lca",
         "name": "Cutler Wetlands", "manager": "CNTY", "designation": "lca", "feat_class": "fee", "mz": 9, "geometry": mp},
        {"id": "padus-2", "src": "usgs-padus", "src_date": "2024-01-01", "class": "loc", "subclass": "lca",
         "name": "Cutler Wetlands", "manager": "CNTY", "designation": "lca", "feat_class": "fee", "mz": 10,
         "geometry": box(-80.40 + 3 * d, 25.50, -80.40 + 3.5 * d, 25.50 + 3 * d)},     # touching record, same unit
        {"id": "padus-3", "src": "usgs-padus", "src_date": "2024-01-01", "class": "fed", "subclass": "np",
         "name": None, "manager": "NPS", "designation": "np", "feat_class": "fee", "mz": 6, "geometry": box(-80, 25, -79.9, 25.1)},
    ], geometry="geometry", crs=4326)
    pts = label_points(g)
    assert list(pts["name"]) == ["Cutler Wetlands", "Cutler Wetlands"]      # big part + the far part; no sliver
    assert all(g.geometry.iloc[0].buffer(1e-9).union(g.geometry.iloc[1]).contains(p) for p in pts.geometry)


# ------------------------------------------------------------------- tiling coverage (owner item 1, decision 0030)
def _coverage(out, geom, n=1500, seed=5):
    """Share of random points inside `geom` covered by the decoded z13 tiles of `out` (layer landcover)."""
    import sys
    from pmtiles.reader import MmapSource, Reader
    sys.path.insert(0, str(REPO / "scripts"))
    import land_coverage_check as lcc
    rng = np.random.default_rng(seed)
    pts = []
    while len(pts) < n:
        p = Point(rng.uniform(geom.bounds[0], geom.bounds[2]), rng.uniform(geom.bounds[1], geom.bounds[3]))
        if geom.contains(p):
            pts.append(p)
    cache, hit = {}, 0
    with open(out, "rb") as f:
        get = Reader(MmapSource(f)).get
        for p in pts:
            fx, fy = lcc.lonlat_to_tile(p.x, p.y)
            k = (int(fx), int(fy))
            if k not in cache:
                lyr = lcc.decode_tile(get, 13, *k).get("landcover")
                cache[k] = shapely.STRtree([shapely.geometry.shape(x["geometry"]) for x in lyr["features"]]) if lyr else None
            t = cache[k]
            hit += t is not None and len(t.query(Point((fx - k[0]) * 4096, (fy - k[1]) * 4096), predicate="intersects")) > 0
    return hit / n


@pytest.mark.parametrize("clockwise", [True, False])
def test_land_tiles_cover_large_holed_polygon(tmp_path, clockwise):
    """Owner item 1: the land writer (default buffer, unoriented input) keeps every part of a polygon that spans
    many z13 tiles, whichever way its exterior ring runs. Measured on 4 built packs: no loss (out/land-check)."""
    import shutil
    if shutil.which("ogr2ogr") is None:
        pytest.skip("ogr2ogr not on PATH")
    a = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    ext = [(-110.54 + (0.06 + 0.006 * np.sin(9 * t)) * np.cos(t), 43.74 + (0.04 + 0.004 * np.cos(7 * t)) * np.sin(t))
           for t in a]
    holes = [Point(-110.54 + dx, 43.74 + dy).buffer(0.006).exterior.coords[:] for dx, dy in
             [(0.02, 0), (-0.025, 0.01), (0, -0.015)]]
    poly = shapely.geometry.polygon.orient(shapely.Polygon(ext, holes), 1.0)
    assert poly.is_valid
    if clockwise:
        poly = shapely.geometry.polygon.orient(poly, -1.0)
    g = gpd.GeoDataFrame({"id": ["a"], "class": ["forest"], "mz": [7]}, geometry=[poly], crs=4326)
    conf = tiles.write_tile_input({"landcover": g}, tmp_path / "in.gpkg", 4, 13)
    out = tmp_path / "land.pmtiles"
    tiles.gdal_pmtiles(tmp_path / "in.gpkg", out, conf, "t", log=lambda *_: None)
    assert _coverage(out, poly) >= 0.998


@pytest.mark.pack
@pytest.mark.parametrize("region", REGIONS)
def test_built_land_tiles_lose_no_polygon_parts(region):
    """Built-pack form of the check (scripts/land_coverage_check.py, 600 points per layer, area-weighted): points
    inside the built polygons fall inside the z13 tile polygons, to within 2 m (quantisation)."""
    import sys
    from pmtiles.reader import MmapSource, Reader
    p, t = _built(region)
    sys.path.insert(0, str(REPO / "scripts"))
    import land_coverage_check as lcc
    with open(t, "rb") as f:
        get = Reader(MmapSource(f)).get
        for lyr in lcc.LAYERS:
            r = lcc.check_layer(get, gpd.read_file(p, layer=lyr), lyr, 600, np.random.default_rng(1), "area")
            assert r["covered_within_2m_pct"] >= 99.5, (region, lyr, r)


def test_merge_without_osm_file(tmp_path):
    """An open-water bbox writes no osm.gpkg (osm.parse found no rows): merge goes on with the agency rows alone."""
    layers, st = merge.merge(tmp_path / "osm.gpkg", {}, [-80.22, 25.58, -80.20, 25.60], None, lambda m: None)
    assert all(len(g) == 0 for g in layers.values())
