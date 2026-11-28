"""Marine spike tests. Fast tests need no data; slow tests read the built pack (skip if absent)."""
import json
import re

import numpy as np
import pytest
import shapely
from shapely.geometry import box

from gisnav import paths, regions
from gisnav.marine import bands, icons, style, symbols

REGION = "south-florida"
PM = paths.PACKS / REGION / "tiles" / "marine.pmtiles"
WORK = paths.DATA / "work" / REGION / "marine"
FONTS = {"Open Sans Regular", "Open Sans Semibold", "Open Sans Italic"}


# ---------------------------------------------------------------- fast

def test_light_label_standard_form():
    # LITCHR 2 = Fl, COLOUR 4 = green, 4.9 m = 16 ft
    assert symbols.light_label(2, "(1)", "4", 4, 4.9, 5) == "Fl G 4s 16ft 5M"
    assert symbols.light_label(2, "(2)", "3", 6, None, None) == "Fl(2) R 6s"
    assert symbols.light_label(7, "()", "1,3,4", 6, 22.9, 10) == "Iso WRG 6s 75ft 10M"
    assert symbols.light_label(4, None, [1], 1, None, None) == "Q W 1s"


def test_feet_conversion_snaps_noaa_rounded_metres():
    assert symbols.ft(9.1) == 30 and symbols.ft(1.8) == 6 and symbols.ft(0.9) == 3 and symbols.ft(2.1) == 7
    assert symbols.ft(9.1, 1) == 30.0
    assert symbols.ft(2.0) == 6            # 6.56 ft, not near a whole foot: rounded down (shoal side)
    assert symbols.ft(-0.6) == -2 and symbols.ft(None) is None


def test_us_lateral_icons_red_right_returning():
    assert symbols.buoy_icon("BOYLAT", "3", "1") == "marine-boy-nun-red"     # red nun = starboard
    assert symbols.buoy_icon("BOYLAT", "4", "2") == "marine-boy-can-green"   # green can = port
    assert symbols.buoy_icon("BOYLAT", "3,4,3", "4") == "marine-boy-pillar-rg"
    assert symbols.buoy_icon("BCNLAT", "3") == "marine-bcn-red"              # triangle daybeacon
    assert symbols.buoy_icon("BCNLAT", "4") == "marine-bcn-green"            # square daybeacon
    assert symbols.buoy_icon("BOYCAR", "2,6", None, "1") == "marine-boy-car-n"
    assert symbols.short_label("Key West Main Ship Channel Lighted Buoy 12") == '"12"'


def test_zranges_tile_zooms_exactly():
    cfg = bands.config()
    rs = bands.zranges(cfg)
    zs = [z for r in rs for z in range(r.zmin, r.zmax + 1)]
    assert zs == list(range(cfg["tile_minzoom"], cfg["tile_maxzoom"] + 1))
    assert [r.maxband for r in rs] == sorted(r.maxband for r in rs)


def test_stack_prefers_band_then_finer_fallback():
    r = bands.ZRange(11, 12, 4)
    assert r.stack([1, 2, 3, 4, 5]) == [4, 3, 2, 1, 5]


def test_show_regions_disjoint_and_complete():
    cov = {3: box(0, 0, 10, 10), 4: box(2, 2, 6, 6), 5: box(5, 5, 8, 8)}
    for stack in ([4, 3, 5], [5, 4, 3], [3, 4, 5]):
        show = bands.show_regions(cov, stack)
        geoms = list(show.values())
        for i in range(len(geoms)):
            for j in range(i + 1, len(geoms)):
                assert geoms[i].intersection(geoms[j]).area < 1e-12
        assert abs(shapely.union_all(geoms).area - shapely.union_all(list(cov.values())).area) < 1e-9


def test_clip_no_double_drawing_synthetic():
    import geopandas as gpd
    cov = {4: box(0, 0, 10, 10), 5: box(4, 4, 6, 6)}
    show = bands.show_regions(cov, [5, 4])
    pts = gpd.GeoDataFrame({"band": [4, 4, 5]}, geometry=[shapely.Point(5, 5), shapely.Point(1, 1),
                                                         shapely.Point(5, 5)], crs="EPSG:4326")
    kept = [bands.clip(pts[pts.band == b], reg) for b, reg in show.items()]
    assert sum(len(k) for k in kept) == 2      # band-4 copy at (5,5) dropped
    poly = gpd.GeoDataFrame({"band": [4]}, geometry=[box(0, 0, 10, 10)], crs="EPSG:4326")
    c = bands.clip(poly, show[4])
    assert abs(c.geometry.iloc[0].area - 96) < 1e-9


def test_overscale_zoom():
    # lat 25: z13 ~1:31k, z14 ~1:15.5k, z15 ~1:7.7k
    assert bands.overscale_zoom(12000, 25) == 15
    assert bands.overscale_zoom(22000, 25) == 14
    assert bands.overscale_zoom(45000, 25) == 13
    assert bands.display_scale(13, 25) == pytest.approx(30970, rel=0.01)


def test_depth_band_edges_read_from_config():
    d = bands.depth_config()
    frag = json.loads(style.FRAGMENT.read_text(encoding="utf-8"))
    dep = next(x for x in frag["layers"] if x["id"] == "marine-depare")
    expr = dep["paint"]["fill-color"]
    assert expr[1][2] == d["edges_ft"][0]               # drying threshold
    step = expr[3]
    assert step[3::2] == d["edges_ft"][1:]               # step stops = band edges
    assert [step[2]] + step[4::2] == d["day"]
    assert frag["depth_bands_ft"] == d["edges_ft"]


def test_fragment_is_generated_and_contract_rules():
    frag = json.loads(style.FRAGMENT.read_text(encoding="utf-8"))
    assert frag == json.loads(json.dumps(style.fragment())), "fragment stale: run python -m gisnav.marine.style"
    assert frag["sources"]["marine"]["url"] == "pmtiles://{PACK}/tiles/marine.pmtiles"
    icon_names = set(icons.icons())
    for lyr in frag["layers"]:
        m = lyr["metadata"]
        assert {"gisnav:order", "gisnav:group", "gisnav:display"} <= set(m)
        assert m["gisnav:display"] in ("base", "standard", "full")
        if m["gisnav:group"] in ("Hazards", "Aids to navigation", "Depths") and lyr["id"] != "marine-pilpnt":
            assert m["gisnav:display"] == "base", lyr["id"]
        if m["gisnav:group"] == "Hazards" and "icon-image" in lyr.get("layout", {}):
            assert "maxzoom" not in lyr and "minzoom" not in lyr or lyr["id"] == "marine-pilpnt"
            if lyr["id"] != "marine-pilpnt":
                assert lyr["layout"]["icon-allow-overlap"] and lyr["layout"]["icon-ignore-placement"]
        tf = lyr.get("layout", {}).get("text-font")
        if tf is not None:     # single-font array (pack glyphs are one folder per font)
            assert isinstance(tf, list) and len(tf) == 1 and tf[0] in FONTS, lyr["id"]
        for name in re.findall(r'"(marine-[a-z0-9-]+)"', json.dumps(lyr.get("layout", {})) +
                               json.dumps(lyr.get("paint", {}))):
            assert name in icon_names, name


def test_icons_written():
    for name in icons.icons():
        assert (icons.ICON_DIR / f"{name}.svg").exists(), name


def test_every_assigned_icon_exists():
    names = set(icons.icons())
    for cls in ("BOYLAT", "BCNLAT"):
        for col in ("3", "4", "3,4,3", "4,3,4", "6", None):
            for shp in ("1", "2", "3", "4", "5", None):
                assert symbols.buoy_icon(cls, col, shp) in names
    for cls in ("BOYCAR", "BCNCAR", "BOYSAW", "BOYISD", "BCNISD", "BOYSPP", "BCNSPP"):
        for q in ("1", "2", "3", "4"):
            assert symbols.buoy_icon(cls, None, None, q) in names
    for cls in ("UWTROC", "WRECKS", "OBSTRN"):
        for w in (None, "1", "2", "3", "4", "5"):
            for c in (None, "1", "2", "4", "5"):
                assert symbols.hazard_icon(cls, {"WATLEV": w, "CATWRK": c, "CATOBS": c}) in names
    for c in ("1", "3", "4", "6", "1,3,4", None):
        assert symbols.light_icon(c) in names


# ---------------------------------------------------------------- slow (built pack)

needs_pack = pytest.mark.skipif(not PM.exists(), reason="marine pack not built")
CHECK_LAYERS = ("soundg", "boylat", "bcnlat", "bcnspp", "boyspp", "lights", "wrecks", "obstrn", "uwtroc", "depare")
_DECODED: dict = {}


def _decoded() -> dict:
    """One pass over every tile: {z: {layer: {lnam: (band, set of (x, y) tiles)}}}. ~30 s for south-florida."""
    if _DECODED:
        return _DECODED
    import gzip

    import mapbox_vector_tile as mvt
    from pmtiles.reader import MmapSource, all_tiles
    with PM.open("rb") as f:
        for (z, x, y), data in all_tiles(MmapSource(f)):
            raw = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
            tile = mvt.decode(raw, default_options={"geojson": False})
            for name in CHECK_LAYERS:
                for feat in tile.get(name, {}).get("features", []):
                    pr = feat["properties"]
                    rec = _DECODED.setdefault(z, {}).setdefault(name, {}).setdefault(pr["lnam"], [set(), set()])
                    rec[0].add(pr["band"])
                    rec[1].add((x, y))
    return _DECODED


@pytest.mark.slow
@needs_pack
def test_pmtiles_bounds_inside_region():
    from gisnav.marine import tiles
    s = tiles.size_by_zoom(PM)
    w, so, e, n = regions.get(REGION).box.bbox
    b = s["bounds"]
    eps = 1e-6
    assert w - eps <= b[0] < b[2] <= e + eps and so - eps <= b[1] < b[3] <= n + eps


@pytest.mark.slow
@needs_pack
def test_no_overlapping_bands_in_tiling_layers():
    """Per zoom range, areas from different cells never overlap (depare, lndare)."""
    import pyogrio
    t = WORK / "tiling.gpkg"
    for name, _ in pyogrio.list_layers(t):
        if not (name.startswith("depare__") or name.startswith("lndare__")):
            continue
        g = pyogrio.read_dataframe(t, layer=name)
        g = g[g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
        per_cell = {c: shapely.union_all(np.asarray(list(x.geometry))) for c, x in g.groupby("cell")}
        cells = list(per_cell)
        tree = shapely.STRtree([per_cell[c] for c in cells])
        for i, c in enumerate(cells):
            for j in tree.query(per_cell[c], predicate="intersects"):
                if j <= i:
                    continue
                ov = per_cell[c].intersection(per_cell[cells[j]]).area
                assert ov < 1e-8, f"{name}: {c} and {cells[j]} overlap {ov} deg2"


@pytest.mark.slow
@needs_pack
def test_no_cross_band_point_duplicates_in_tiling_layers():
    """Per zoom range, no two point features of one class from different cells within 2 m (exact coordinates):
    the same buoy / sounding / rock charted in two bands is never drawn twice."""
    import pyogrio
    from scipy.spatial import cKDTree
    t = WORK / "tiling.gpkg"
    for name, _ in pyogrio.list_layers(t):
        g = pyogrio.read_dataframe(t, layer=name, columns=["cell", "lnam"])
        g = g[g.geometry.geom_type == "Point"]
        if len(g) < 2:
            continue
        lat = np.radians(g.geometry.y.to_numpy())
        pts = np.c_[g.geometry.x.to_numpy() * 111320 * np.cos(lat), g.geometry.y.to_numpy() * 110574]
        cells = g["cell"].to_numpy()
        bad = [(i, j) for i, j in cKDTree(pts).query_pairs(2.0) if cells[i] != cells[j]]
        assert not bad, f"{name}: {len(bad)} cross-cell pairs within 2 m, e.g. {cells[bad[0][0]]}/{cells[bad[0][1]]}"


@pytest.mark.slow
@needs_pack
def test_no_lnam_from_two_bands_at_any_zoom():
    d = _decoded()
    for z, layers in d.items():
        for name, recs in layers.items():
            two = [k for k, (bs, _) in recs.items() if len(bs) > 1]
            assert not two, f"{name} z{z}: {len(two)} LNAMs drawn from two bands"


@pytest.mark.slow
@needs_pack
@pytest.mark.parametrize("layer", ["wrecks", "obstrn", "uwtroc"])
def test_hazards_present_at_every_zoom(layer):
    """Every hazard of the inspect GeoPackage is in the tile that contains it, at every zoom z3-z14."""
    import mercantile
    import pyogrio
    cfg = bands.config()
    feats = pyogrio.read_dataframe(paths.PACKS / REGION / "features" / "marine.gpkg", layer=layer,
                                   columns=["lnam"])
    d = _decoded()
    for z in range(cfg["tile_minzoom"], cfg["tile_maxzoom"] + 1):
        got = d.get(z, {}).get(layer, {})
        missing = []
        for lnam, g in zip(feats["lnam"], feats.geometry):
            rec = got.get(lnam)
            if rec is None:
                missing.append(lnam)
                continue
            q = g if g.geom_type == "Point" else g.representative_point()   # area/line hazards carry a rep point
            t = mercantile.tile(q.x, q.y, z)
            if (t.x, t.y) not in rec[1]:
                missing.append(lnam)
        assert not missing, f"{layer} z{z}: {len(missing)} of {len(feats)} hazards missing, e.g. {missing[:3]}"


@pytest.mark.slow
def test_manifest_part_cells_match_schema_and_dsid():
    import jsonschema
    p = WORK / "manifest-part.json"
    if not p.exists():
        pytest.skip("manifest-part not built")
    part = json.loads(p.read_text(encoding="utf-8"))
    schema = json.loads(paths.SCHEMA.read_text(encoding="utf-8"))
    src_schema = schema["properties"]["sources"]["items"]
    layer_schema = dict(schema["properties"]["layers"]["items"])
    layer_schema["required"] = [r for r in layer_schema["required"] if r not in ("size_bytes", "sha256")]
    layer_schema["$defs"] = schema["$defs"]
    src_schema = {**src_schema, "$defs": schema["$defs"]}
    for s in part["sources"]:
        jsonschema.validate(s, src_schema)
    for lyr in part["layers"]:
        jsonschema.validate(lyr, layer_schema)
    recs = json.loads((WORK / "cells.json").read_text(encoding="utf-8"))
    for r in recs:
        assert r["edition"] == r["dsid_edition"] and r["update"] == r["dsid_update"], r["name"]
        assert int(r["name"][2]) == r["band"]
        if r["dsid"].get("DSID_INTU"):
            assert int(r["dsid"]["DSID_INTU"]) == r["band"], r["name"]
