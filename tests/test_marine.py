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


def test_feet_conversion_reads_noaa_truncated_metres():
    # NOAA truncates feet-compiled values to 0.1 m: these read 1 ft shoal under a nearest-foot snap
    assert [symbols.ft(m) for m in (3.6, 5.4, 4.5, 6.0, 10.9)] == [12, 18, 15, 20, 36]
    assert symbols.ft(3.6, 1) == 12.0 and symbols.ft(3.7) == 12 and symbols.ft(3.7, 1) == 12.0   # metric 3.7 still 12


def test_feet_conversion_matches_router_rule():
    from gisnav import waterroute as W
    for dm in range(-50, 3001):
        m = dm / 10
        assert symbols.ft(m) == W.charted_ft(m), m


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


def test_seam_hazard_on_finer_cell_edge_is_kept():
    """A band-4 wreck exactly on the seam between two band-5 cells that neither charts must survive (real case:
    US4FL2AI wreck at -80.144444 25.65 on the US5FL5MO / US5MIABC edge); one strictly inside a band-5 cell, or
    duplicated by a band-5 hazard within 10 m, must not. (A point on the OUTER edge of finer coverage is already kept
    by the clip: the coarser band's region is closed.)"""
    import geopandas as gpd
    import pandas as pd
    covr = gpd.GeoDataFrame({"cell": ["C4", "C5a", "C5b"], "band": [4, 5, 5], "CATCOV": [1, 1, 1]},
                            geometry=[box(-1, -1, 3, 3), box(0, 0, 1, 1), box(0, 1, 1, 2)], crs="EPSG:4326")
    clipbox = box(-2, -2, 4, 4)
    cov = bands.coverage(covr, clipbox)
    cells = bands.cell_coverage(covr, clipbox)
    pts = [shapely.Point(0.5, 1.0),        # 0 band 4 on the 5a/5b seam, no band-5 copy  -> keep
           shapely.Point(0.5, 0.5),        # 1 band 4 inside 5a                           -> drop
           shapely.Point(0.3, 1.0),        # 2 band 4 on the seam, band-5 copy 5 m away    -> drop (duplicate)
           shapely.Point(2.0, 2.0),        # 3 band 4 outside band 5                       -> kept by the clip
           shapely.Point(0.3, 1.0 - 4.5e-5)]   # 4 band 5 copy of #2
    raw = gpd.GeoDataFrame({"band": [4, 4, 4, 4, 5], "cell": ["C4"] * 4 + ["C5a"]}, geometry=pts, crs="EPSG:4326")
    finest = bands.show_regions(cov, sorted(cov, reverse=True))
    fine = pd.concat([bands.clip(raw[raw["band"] == b], reg) for b, reg in finest.items()])
    assert sorted(fine.index) == [3, 4]               # the clip alone loses the seam wreck
    seam = bands.seam_hazards(raw, fine, cells, clipbox)
    assert list(seam.index) == [0]



def _cell(name, status="Active", ring=((0, 0), (1, 0), (1, 1), (0, 1))):
    from gisnav.marine.catalog import Cell
    return Cell(name=name, lname=name, cscale=45000, status=status, edition="1", update="0", update_date=None,
                issue_date=None, zip_url="", zip_size=0, coverage=[list(ring)])


def test_select_names_fixed_list_fails_on_inactive_or_missing():
    """Decision 0026: the Bahamas cells are a fixed list; a cancelled or missing cell fails the build."""
    from gisnav.marine.catalog import select_names
    cat = [_cell("US4PQ1V0"), _cell("US4PP2Z0", ring=((5, 5), (6, 5), (6, 6), (5, 6))), _cell("US2EC01M", "Cancelled")]
    assert [c.name for c in select_names(cat, ["US4PP2Z0", "US4PQ1V0"])] == ["US4PP2Z0", "US4PQ1V0"]
    assert [c.name for c in select_names(cat, ["US4PP2Z0", "US4PQ1V0"], bbox=[0.2, 0.2, 0.4, 0.4])] == ["US4PQ1V0"]
    for names in (["US2EC01M"], ["US9NOPE0"]):
        with pytest.raises(RuntimeError, match="not Active"):
            select_names(cat, names)


def test_source_entry_region_extra_overrides_licence():
    from gisnav.marine.catalog import source_entry
    recs = [{"name": "US4PQ1V0", "band": 4, "cscale": 45000, "edition": "3", "update": "0",
             "issue_date": "2024-01-02", "update_date": None}]
    assert source_entry(recs)["licence"].startswith("US Government work")
    e = source_entry(recs, {"licence": "NOAA ENC user agreement", "attribution": "Chart data: NOAA", "survey_note": "old"})
    assert e["licence"] == "NOAA ENC user agreement" and e["attribution"] == "Chart data: NOAA"
    assert e["survey_note"] == "old" and e["cells"][0]["name"] == "US4PQ1V0"


def test_prepare_clips_to_area_and_leaves_excluded_classes_out_of_tiles(tmp_path):
    """Bahamas (0026): features are cut to marine_clip, not the bbox; LNDARE / COALNE stay in the GeoPackages
    (island names for search) but not in the tiles."""
    import geopandas as gpd
    import pyogrio

    from gisnav.marine import build
    allg = tmp_path / "all.gpkg"
    base = {"cell": ["C4"], "band": [4], "cscale": [45000]}
    lay = {"m_covr": ({**base, "CATCOV": [1]}, box(0, 0, 1, 1)),
           "depare": ({**base, "DRVAL1": [1.8], "DRVAL2": [3.6]}, box(0, 0, 1, 1)),
           "lndare": ({**base, "OBJNAM": ["Cay"]}, box(0.4, 0.4, 0.5, 0.5)),
           "coalne": (base, shapely.LineString([(0.4, 0.4), (0.5, 0.4)]))}
    for name, (cols, g) in lay.items():
        pyogrio.write_dataframe(gpd.GeoDataFrame(cols, geometry=[g], crs="EPSG:4326"), allg, layer=name)
    wrecks = gpd.GeoDataFrame({"cell": ["C4"] * 2, "band": [4] * 2, "cscale": [45000] * 2, "CATWRK": ["2"] * 2},
                              geometry=[shapely.Point(0.2, 0.2), shapely.Point(0.8, 0.8)], crs="EPSG:4326")
    pyogrio.write_dataframe(wrecks, allg, layer="wrecks")
    clip = box(0, 0, 0.6, 0.6)                            # the bbox is the whole cell; the clip is a corner
    tiling, feats, full = tmp_path / "tiling.gpkg", tmp_path / "marine.gpkg", tmp_path / "full.gpkg"
    plan = build.prepare(allg, [0, 0, 1, 1], [{"name": "C4", "issue_date": None}], tiling, feats,
                         log=lambda *_: None, full_gpkg=full, clip=clip, tile_exclude={"LNDARE", "COALNE"})
    targets = {c["target_name"] for c in plan["conf"].values()}
    assert "lndare" not in targets and "coalne" not in targets and {"depare", "wrecks"} <= targets
    for name in pyogrio.list_layers(tiling)[:, 0]:
        g = pyogrio.read_dataframe(tiling, layer=name).geometry
        assert all(clip.buffer(1e-9).covers(x) for x in g), name
    assert len(pyogrio.read_dataframe(tiling, layer="wrecks__all")) == 1
    assert {"lndare", "coalne"} <= set(pyogrio.list_layers(full)[:, 0])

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


RAW_CELLS = paths.DATA / "raw" / "noaa-enc" / "cells"
HAZ_CLASSES = ("WRECKS", "OBSTRN", "UWTROC")
HAZ_MERGE_M = 30.0
_RAW_HAZ: dict = {}        # region -> merged hazards
R_MERC = 6378137.0


def _merc(c):
    """(N, 2) lon/lat -> EPSG:3857 metres."""
    c = np.asarray(c, dtype=float)
    return np.c_[R_MERC * np.radians(c[:, 0]), R_MERC * np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2))]


AID_CLASSES = ("BOYLAT", "BOYCAR", "BOYSAW", "BOYSPP", "BOYISD", "BCNLAT", "BCNCAR", "BCNSPP", "BCNISD", "LIGHTS")
_RAW: dict = {}            # region -> {cov, feats}


def _region_area(region: str):
    """Where the region's marine layer may draw: the box, or for rules.marine_clip = mask (Bahamas, 0026) the mask's
    marine_clip inside the box."""
    r = regions.get(region)
    reg = box(*r.box.bbox)
    if r.rules.get("marine_clip") == "mask":
        from gisnav.mask import read_layer
        reg = shapely.make_valid(read_layer(region, "marine_clip")).intersection(reg)
    shapely.prepare(reg)
    return reg


def _pm(region: str):
    return paths.PACKS / region / "tiles" / "marine.pmtiles"


def _raw_cells(region: str = REGION) -> dict:
    """One pass over the raw .000 cells with OGR (independent of gisnav.marine), cached:
    {"cov": [(band, M_COVR CATCOV=1 union)], "feats": [(class, band, cell, geometry_lonlat, rep_point)]} for the
    hazard and aid classes whose representative point lies in the region box."""
    if region in _RAW:
        return _RAW[region]
    from osgeo import gdal
    from shapely import wkb
    gdal.UseExceptions()
    reg = _region_area(region)
    listed = regions.get(region).rules.get("marine_cells")     # fixed list (0026): other cached cells are not used
    cov, feats = [], []
    for f in sorted(RAW_CELLS.glob("*/ENC_ROOT/*/*.000")):
        name, band = f.stem, int(f.stem[2])
        if listed is not None and name not in listed:
            continue
        ds = gdal.OpenEx(str(f), gdal.OF_VECTOR, open_options=["SPLIT_MULTIPOINT=ON", "RETURN_PRIMITIVES=OFF",
                                                                "UPDATES=APPLY"])
        polys = []
        lyr = ds.GetLayerByName("M_COVR")
        for ft in (lyr or []):
            if ft.GetField("CATCOV") == 1 and ft.GetGeometryRef() is not None:
                polys.append(wkb.loads(bytes(ft.GetGeometryRef().ExportToWkb())))
        if polys:
            u = shapely.union_all(shapely.make_valid(np.asarray(polys, dtype=object)))
            shapely.prepare(u)
            cov.append((band, u))
        for cls in HAZ_CLASSES + AID_CLASSES:
            lyr = ds.GetLayerByName(cls)
            for ft in (lyr or []):
                g = ft.GetGeometryRef()
                if g is None:
                    continue
                geom = wkb.loads(bytes(g.ExportToWkb()))
                if geom.is_empty:
                    continue
                rep = geom if geom.geom_type == "Point" else geom.representative_point()
                if reg.covers(rep):
                    feats.append((cls, band, name, geom, rep))
        del ds
    assert len(cov) >= (len(listed) if listed else 100) and feats, f"raw ENC cells not found under {RAW_CELLS}"
    _RAW[region] = {"cov": cov, "feats": feats}
    return _RAW[region]


def _raw_hazards(region: str = REGION) -> list:
    """Expected hazards from the raw cells: every WRECKS / OBSTRN / UWTROC whose representative point lies in the
    region box and is not strictly inside the M_COVR CATCOV=1 coverage of a cell of a finer band; then merged
    within 30 m, finest band first. Returns [(class, band, cell, geometry_lonlat, rep_point)]."""
    if region in _RAW_HAZ:
        return _RAW_HAZ[region]
    import math
    from collections import defaultdict
    raw = _raw_cells(region)
    cov = raw["cov"]
    haz = [h for h in raw["feats"] if h[0] in HAZ_CLASSES]
    kept = [h for h in haz if not any(cb > h[1] and cg.contains(h[4]) for cb, cg in cov)]
    kept.sort(key=lambda h: -h[1])
    grid, out = defaultdict(list), []
    for h in kept:
        kx = 111320.0 * math.cos(math.radians(h[4].y))
        x, y = h[4].x * kx, h[4].y * 110574.0
        k = (int(x // HAZ_MERGE_M), int(y // HAZ_MERGE_M))
        near = [q for dx in (-1, 0, 1) for dy in (-1, 0, 1) for q in grid[(k[0] + dx, k[1] + dy)]]
        if any(math.hypot(x - u, y - v) <= HAZ_MERGE_M for u, v in near):
            continue
        grid[k].append((x, y))
        out.append(h)
    _RAW_HAZ[region] = out
    return out


def _hazard_tile_points(z: int, tiles_needed: set, pm=PM) -> dict:
    """{layer: (N, 2) array of EPSG:3857 coordinates} of every vertex of wrecks/obstrn/uwtroc in the given tiles."""
    import gzip

    import mapbox_vector_tile as mvt
    import mercantile
    from pmtiles.reader import MmapSource, Reader
    pts = {c.lower(): [] for c in HAZ_CLASSES}

    def flat(c):
        if c and isinstance(c[0], (int, float)):
            yield c
        else:
            for q in c:
                yield from flat(q)
    with pm.open("rb") as f:
        rd = Reader(MmapSource(f))
        for x, y in tiles_needed:
            d = rd.get(z, x, y)
            if not d:
                continue
            d = gzip.decompress(d) if d[:2] == b"\x1f\x8b" else d
            t = mvt.decode(d, default_options={"y_coord_down": True})
            b = mercantile.xy_bounds(x, y, z)
            for name in pts:
                L = t.get(name)
                if not L:
                    continue
                ext = L.get("extent", 4096)
                for feat in L["features"]:
                    for px, py in flat(feat["geometry"]["coordinates"]):
                        pts[name].append((b.left + (b.right - b.left) * px / ext,
                                          b.top - (b.top - b.bottom) * py / ext))
    return {k: np.asarray(v, dtype=float).reshape(-1, 2) for k, v in pts.items()}


@pytest.mark.slow
@pytest.mark.skipif(not RAW_CELLS.exists(), reason="raw ENC cells not downloaded")
@pytest.mark.parametrize("region", [REGION, "bahamas", "salish-cascades"])   # salish: 0040 criterion 5
@pytest.mark.parametrize("z", [4, 6, 8, 10, 12, 14])
def test_hazards_from_raw_cells_present_at_zoom(z, region):
    """Owner rule: rocks, wrecks and obstructions visible at every zoom. Every hazard from the raw cells (finest
    band by M_COVR coverage, merged within 30 m) has a feature of its class in the tiles within max(50 m, 2 tile
    units) of its charted geometry (exact Web-Mercator decoding of tile coordinates)."""
    import math

    import mercantile
    from scipy.spatial import cKDTree
    pm = _pm(region)
    if not pm.exists():
        pytest.skip(f"{region} marine pack not built")
    haz = _raw_hazards(region)
    unit = 2 * math.pi * R_MERC / 2 ** z / bands.config()["mvt_extent"]
    need = set()
    for h in haz:
        t = mercantile.tile(h[4].x, h[4].y, z)
        need |= {(t.x + dx, t.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    pts = _hazard_tile_points(z, need, pm)
    trees = {k: cKDTree(v) if len(v) else None for k, v in pts.items()}
    missing = []
    for cls, band, cell, geom, rep in haz:
        tol = max(50.0 / math.cos(math.radians(rep.y)), 2 * unit)      # Mercator metres
        gm = shapely.transform(geom, _merc)
        rm = _merc([[rep.x, rep.y]])[0]
        tree = trees[cls.lower()]
        ok = False
        if tree is not None:
            reach = tol + (0 if geom.geom_type == "Point" else shapely.hausdorff_distance(gm, shapely.Point(rm)))
            for i in tree.query_ball_point(rm, reach):
                if gm.distance(shapely.Point(pts[cls.lower()][i])) <= tol:
                    ok = True
                    break
        if not ok:
            missing.append((cls, band, cell, round(rep.x, 7), round(rep.y, 7)))
    assert not missing, f"z{z}: {len(missing)} of {len(haz)} raw-cell hazards missing from the tiles: {missing[:5]}"



@pytest.mark.slow
def test_bahamas_tiling_inside_marine_clip_and_no_enc_land():
    """0026: every feature that goes into the Bahamas tiles lies in marine_clip (no Florida side of the band-3
    cells), and LNDARE / COALNE stay out of the tiles."""
    import pyogrio
    t = paths.DATA / "work" / "bahamas" / "marine" / "tiling.gpkg"
    if not t.exists():
        pytest.skip("bahamas marine not built")
    reg = _region_area("bahamas").buffer(1e-7)
    shapely.prepare(reg)
    names = list(pyogrio.list_layers(t)[:, 0])
    assert not any(n.startswith(("lndare__", "coalne__")) for n in names)
    for name in names:
        g = np.asarray(pyogrio.read_dataframe(t, layer=name).geometry.values, dtype=object)
        out = ~shapely.covers(reg, g)
        assert not out.any(), f"{name}: {int(out.sum())} of {len(g)} features outside marine_clip"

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


# ---------------------------------------------------------------- one band per location: aids and lines (Phase 1 D3)

AID_LAYERS = tuple(c.lower() for c in AID_CLASSES)
LINE_LAYERS = ("coalne", "depcnt", "navlne", "rectrc", "cblsub", "cblohd", "pipsol")
GOULDS = (-80.36, 25.50, -80.28, 25.56)       # Goulds Canal / Black Point Channel, where D3 was seen
_SHOW: dict = {}


def _show_regions_merc(z: int) -> dict:
    """band -> area (EPSG:3857) where decision 0003 draws that band at zoom z, from the raw M_COVR coverage: the
    highest preferred band that covers a location, else the nearest finer one. Written here from the rule, not
    with gisnav.marine.bands; only the band_zoom table is read from the config."""
    from collections import defaultdict
    maxband = next(int(b) for b, (z0, z1) in bands.config()["band_zoom"].items() if z0 <= z <= z1)
    if maxband in _SHOW:
        return _SHOW[maxband]
    by = defaultdict(list)
    for b, g in _raw_cells()["cov"]:
        by[b].append(g)
    present = sorted(by)
    stack = [b for b in reversed(present) if b <= maxband] + [b for b in present if b > maxband]
    reg = box(*regions.get(REGION).box.bbox)
    out, taken = {}, shapely.Polygon()
    for b in stack:
        c = shapely.union_all(by[b]).intersection(reg)
        r = c.difference(taken)
        if not r.is_empty:
            out[b] = shapely.transform(r, _merc)
            shapely.prepare(out[b])
        taken = shapely.union_all([taken, c])
    _SHOW[maxband] = out
    return out


def _tile_features(z: int, bbox, layers) -> dict:
    """{layer: [(band, cell, (N, 2) EPSG:3857 coords, is_line)]} for the tiles over bbox at zoom z."""
    import gzip

    import mapbox_vector_tile as mvt
    import mercantile
    from pmtiles.reader import MmapSource, Reader
    out = {n: [] for n in layers}
    with PM.open("rb") as f:
        rd = Reader(MmapSource(f))
        for t in mercantile.tiles(*bbox, zooms=[z]):
            d = rd.get(z, t.x, t.y)
            if not d:
                continue
            d = gzip.decompress(d) if d[:2] == b"\x1f\x8b" else d
            tile = mvt.decode(d, default_options={"y_coord_down": True})
            b = mercantile.xy_bounds(t.x, t.y, z)
            for name in layers:
                L = tile.get(name)
                if not L:
                    continue
                ext = L.get("extent", 4096)
                for feat in L["features"]:
                    g = feat["geometry"]
                    parts = {"Point": [[g["coordinates"]]], "MultiPoint": [g["coordinates"]],
                             "LineString": [g["coordinates"]], "MultiLineString": g["coordinates"]}.get(g["type"])
                    if parts is None:
                        continue
                    for part in parts:
                        a = np.asarray(part, dtype=float).reshape(-1, 2)
                        xy = np.c_[b.left + (b.right - b.left) * a[:, 0] / ext,
                                   b.top - (b.top - b.bottom) * a[:, 1] / ext]
                        out[name].append((int(feat["properties"]["band"]), feat["properties"].get("cell"), xy,
                                          "Line" in g["type"]))
    return out


def _layer_zooms() -> dict:
    from pmtiles.reader import MmapSource, Reader
    with PM.open("rb") as f:
        md = Reader(MmapSource(f)).metadata()
    return {v["id"]: (v.get("minzoom", 0), v.get("maxzoom", 99)) for v in md.get("vector_layers", [])}


def _lonlat(P):
    P = np.asarray(P, dtype=float).reshape(-1, 2)
    return [(round(float(np.degrees(x / R_MERC)), 6), round(float(np.degrees(2 * np.arctan(np.exp(y / R_MERC))
                                                                           - np.pi / 2)), 6)) for x, y in P]


def _one_band_report(z: int, bbox) -> dict:
    """Every aid and line in the tiles at zoom z (inside bbox) must come from the band that 0003 assigns to its
    location (points: the point; lines: each segment midpoint). Then the same object can never be drawn from two
    bands at one location, whatever its LNAM or charted position in each cell. Locations within `tol` of a band
    boundary are not judged (clipping and tile quantisation move them). Also: every raw aid whose own band is the
    band drawn at its location is in the tiles (same class, within max(10 m, 2 tile units))."""
    import math

    from scipy.spatial import cKDTree
    unit = 2 * math.pi * R_MERC / 2 ** z / bands.config()["mvt_extent"]
    tol = max(5.0, 3 * unit)
    show = _show_regions_merc(z)
    boundaries = {b: g.boundary for b, g in show.items()}
    for g in boundaries.values():
        shapely.prepare(g)
    w, s, e, n = bbox
    (x0, y0), (x1, y1) = _merc([[w, s], [e, n]])
    zooms = _layer_zooms()
    feats = _tile_features(z, bbox, AID_LAYERS + LINE_LAYERS)
    report = {"z": z, "checked": {}, "wrong_band": {}, "near_seam": 0, "missing_aids": [], "aids_expected": 0}

    def expected(P):
        exp = np.zeros(len(P), dtype=int)
        for b, g in show.items():
            exp[shapely.contains_xy(g, P[:, 0], P[:, 1])] = b
        return exp

    def near_boundary(P):
        pts = shapely.points(P)
        near = np.zeros(len(P), dtype=bool)
        for g in boundaries.values():
            near |= shapely.dwithin(g, pts, tol)
        return near

    tile_pts = {}
    for name, items in feats.items():
        P, B, C = [], [], []
        for band, cell, xy, is_line in items:
            q = (xy[1:] + xy[:-1]) / 2 if is_line and len(xy) > 1 else xy
            P.append(q)
            B += [band] * len(q)
            C += [cell] * len(q)
        if not P:
            continue
        P, B, C = np.vstack(P), np.asarray(B), np.asarray(C, dtype=object)
        inside = (P[:, 0] > x0 + tol) & (P[:, 0] < x1 - tol) & (P[:, 1] > y0 + tol) & (P[:, 1] < y1 - tol)
        P, B, C = P[inside], B[inside], C[inside]
        if name in AID_LAYERS:
            tile_pts[name] = P
        exp = expected(P)
        bad = np.flatnonzero(exp != B)
        if len(bad):
            near = near_boundary(P[bad])
            report["near_seam"] += int(near.sum())
            bad = bad[~near]
        report["checked"][name] = len(P)
        if len(bad):
            report["wrong_band"][name] = (len(bad), [(C[i], int(B[i]), int(exp[i])) for i in bad[:5]],
                                          _lonlat(P[bad[:5]]))
    # Completeness of aids (the classes the tiles carry at this zoom).
    raw = [h for h in _raw_cells()["feats"] if h[0] in AID_CLASSES and h[0].lower() in zooms
           and zooms[h[0].lower()][0] <= z <= zooms[h[0].lower()][1] and w <= h[4].x <= e and s <= h[4].y <= n]
    if raw:
        R = _merc([[h[4].x, h[4].y] for h in raw])
        inside = (R[:, 0] > x0 + tol) & (R[:, 0] < x1 - tol) & (R[:, 1] > y0 + tol) & (R[:, 1] < y1 - tol)
        exp = expected(R)
        own = np.array([h[1] for h in raw])
        cand = np.flatnonzero((exp == own) & inside)
        cand = cand[~near_boundary(R[cand])] if len(cand) else cand
        report["aids_expected"] = len(cand)
        trees = {k: cKDTree(v) for k, v in tile_pts.items() if len(v)}
        lim = max(10.0, 2 * unit)
        for i in cand:
            tr = trees.get(raw[i][0].lower())
            if tr is None or tr.query(R[i])[0] > lim:
                report["missing_aids"].append((raw[i][0], raw[i][2], round(raw[i][4].x, 6), round(raw[i][4].y, 6)))
    return report


@pytest.mark.slow
@needs_pack
@pytest.mark.skipif(not RAW_CELLS.exists(), reason="raw ENC cells not downloaded")
@pytest.mark.parametrize("area", ["goulds", "region"])
@pytest.mark.parametrize("z", [6, 8, 10, 11, 12, 14])
def test_aids_and_lines_one_band_per_location(z, area):
    """Decision 0003 for aids (buoys, beacons, lights) and lines (coastline, contours, nav lines, tracks, cables,
    pipes): at each zoom every location shows one band only, and no aid of that band is lost. Checked against the
    raw .000 cells, first on the Goulds Canal channel (Phase 1 issue D3), then on the whole region."""
    bbox = GOULDS if area == "goulds" else regions.get(REGION).box.bbox
    r = _one_band_report(z, bbox)
    print(f"\nz{z} {area}: checked {r['checked']}, near seam {r['near_seam']}, aids expected {r['aids_expected']}")
    assert not r["wrong_band"], f"z{z} {area}: features from a band 0003 does not draw there: {r['wrong_band']}"
    assert not r["missing_aids"], (f"z{z} {area}: {len(r['missing_aids'])} of {r['aids_expected']} raw aids missing "
                                   f"from the tiles: {r['missing_aids'][:5]}")


def test_overscale_hatch_is_cut_to_water():
    """Owner 2026-12-01: the overscale hatch (M_COVR) is drawn on water only. Land comes from each location's finest
    band, so a coarse band's land does not cut a finer band's channel."""
    import geopandas as gpd
    import shapely
    from gisnav.marine.build import overscale_land, water_only
    cov = gpd.GeoDataFrame({"ovz": [12]}, geometry=[shapely.box(0, 0, 10, 10)], crs="EPSG:4326")
    lnd = gpd.GeoDataFrame({"band": [3, 5]}, crs="EPSG:4326",
                           geometry=[shapely.box(0, 0, 4, 10),       # band 3 land over x 0-4
                                     shapely.box(0, 0, 2, 10)])      # band 5 (finer) land only over x 0-2
    finest = {5: shapely.box(0, 0, 4, 10), 3: shapely.box(4, 0, 10, 10)}   # band 5 is finest on x 0-4
    land = overscale_land(lnd, finest)
    assert abs(land.area - 20) < 1e-9                                  # band 5's 2 x 10, not band 3's 4 x 10
    out = water_only(cov, land)
    assert len(out) == 1 and abs(out.geometry.iloc[0].area - 80) < 1e-9 and out["ovz"].iloc[0] == 12
    assert water_only(cov, None) is cov
    assert overscale_land(lnd.iloc[0:0], finest) is None
