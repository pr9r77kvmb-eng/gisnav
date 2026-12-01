"""Water imagery build (decision 0017): block rendering with the water mask as alpha, PMTiles part splitting."""
import json
import sqlite3
from pathlib import Path

import numpy as np
import geopandas as gpd
import shapely

from gisnav.imagery import tiles as T
from gisnav.imagery import water as W


def test_render_masks_cuts_and_reduces():
    x, y, zmax = 9070, 13970, 17                     # a z15 block in Biscayne Bay; 4x4 z17 tiles
    b = T.tile_bounds_3857(W.BLOCK_Z, x, y)
    west_half = shapely.box(b[0], b[1], (b[0] + b[2]) / 2, b[3])
    arr = np.full((1024, 1024, 4), 200, np.uint8)
    arr[..., 3] = 255
    lv = W.render(arr, x, y, zmax, W.Pieces(west_half))
    assert set(lv) == {15, 16, 17}
    assert len(lv[17]) == 8                          # only the western 2 columns of 4 carry water
    assert all(tx < (x << 2) + 2 for tx, _ in lv[17])
    t15 = lv[15][(x, y)]
    assert t15[:, :120, 3].min() == 255 and t15[:, 136:, 3].max() == 0
    km2 = W.covered_km2(lv[17], 17)
    assert abs(km2 - T.tile_area_km2(15, y) / 2) / km2 < 0.01


def test_render_narrower_mask_from_a_cut_zoom():
    """Bahamas high-res (decision 0024 b): z18-19 only in P1-P2, z15-17 in P1-P3, from one z19 read."""
    x, y, zmax = 9300, 13850, 19
    b = T.tile_bounds_3857(W.BLOCK_Z, x, y)
    whole = shapely.box(*b)
    west_quarter = shapely.box(b[0], b[1], b[0] + (b[2] - b[0]) / 4, b[3])
    arr = np.full((4096, 4096, 4), 120, np.uint8)
    arr[..., 3] = 255
    lv = W.render(arr, x, y, zmax, W.Pieces(whole), hi=(18, W.Pieces(west_quarter)))
    assert set(lv) == {15, 16, 17, 18, 19}
    assert len(lv[17]) == 16 and len(lv[18]) == 8 * 2 and len(lv[19]) == 16 * 4
    assert all(tx < (x << 3) + 2 for tx, _ in lv[18]) and all(tx < (x << 4) + 4 for tx, _ in lv[19])
    assert lv[15][(x, y)][..., 3].min() == 255           # low zooms keep the wide mask
    plain = W.render(arr, x, y, zmax, W.Pieces(whole))
    assert np.array_equal(plain[16][(x << 1, y << 1)], lv[16][(x << 1, y << 1)])


def test_block_zmax_reads_blocks_outside_the_narrow_mask_lower():
    hi = (18, "pieces")
    assert W.block_zmax((1, 2), 19, None, set()) == (19, None)
    assert W.block_zmax((1, 2), 19, hi, {(1, 2)}) == (19, hi)
    assert W.block_zmax((3, 4), 19, hi, {(1, 2)}) == (17, None)


def test_write_parts_zoom_range(tmp_path):
    n = _tiny_store(tmp_path / "s.sqlite")
    out = W.write_parts(tmp_path / "s.sqlite", "lyr", tmp_path, [-80.3, 25.5, -80.2, 25.6], {}, log=lambda m: None,
                        zooms=(16, 19))
    assert len(out) == 1 and (out[0]["minzoom"], out[0]["maxzoom"], out[0]["tiles"]) == (16, 16, 2) and n


def test_encode_snaps_only_flat_opaque_tiles():
    from gisnav.imagery import compact as K
    rng = np.random.default_rng(0)
    flat = np.zeros((256, 256, 4), np.uint8)
    flat[..., :3] = 100 + rng.integers(0, 3, (256, 256, 3))
    flat[..., 3] = 255
    busy = flat.copy()
    busy[:128, :, :3] = 30
    edge = flat.copy()
    edge[:, :10, 3] = 0
    assert W.encode(flat, 90, snap=True) == W.encode(K.snap(flat), 90)
    assert W.encode(busy, 90, snap=True) == W.encode(busy, 90)
    assert W.encode(edge, 90, snap=True) == W.encode(edge, 90)
    flat2 = flat.copy()
    flat2[0, 0, :3] = 101                                # a near-identical neighbour snaps to the same bytes
    assert W.encode(flat2, 90, snap=True) == W.encode(flat, 90, snap=True)


def test_partition_by_zoom_band_then_columns():
    sizes = {10: 1, 11: 2, 12: 5, 13: 9}
    cols = {13: {0: 3, 1: 3, 2: 3}}
    parts = W.partition(sizes, cols, limit=8)
    assert parts == [{"zooms": [10, 11, 12], "bytes": 8},
                     {"zooms": [13], "x_range": [0, 1], "bytes": 6}, {"zooms": [13], "x_range": [2, 2], "bytes": 3}]


def test_write_parts_from_store(tmp_path):
    db = sqlite3.connect(tmp_path / "s.sqlite")
    db.execute("CREATE TABLE tiles (z INT, x INT, y INT, data BLOB, PRIMARY KEY (z, x, y))")
    t = np.zeros((256, 256, 4), np.uint8)
    t[..., 2] = 180
    t[..., 3] = 255
    blob = W.encode(t, 90)
    rows = [(15, 9070, 13970, blob), (16, 18140, 27940, blob), (16, 18141, 27940, blob + b"\0")]
    db.executemany("INSERT INTO tiles VALUES (?, ?, ?, ?)", rows)
    db.commit()
    out = W.write_parts(tmp_path / "s.sqlite", "imagery-water", tmp_path, [-80.3, 25.5, -80.2, 25.6],
                        {"attribution": "test"}, limit=len(blob) * 2 + 10, log=lambda m: None)
    assert [p["id"] for p in out] == ["imagery-water-1", "imagery-water-2"]
    assert out[0]["maxzoom"] == 15 and out[1]["minzoom"] == 16 and out[1]["tiles"] == 2
    from pmtiles.reader import MmapSource, Reader
    with open(tmp_path / "imagery-water-2.pmtiles", "rb") as f:
        r = Reader(MmapSource(f))
        assert r.get(16, 18141, 27940) == blob + b"\0"
        assert json.loads(json.dumps(r.metadata()))["name"] == "imagery-water-2"


def test_naip_source_editions_and_date():
    feats = [{"properties": {"id": i, "year": y, "gsd": g}} for i, y, g in [
        ("wy_m_4411001_ne_12_060_20240804", 2024, 0.6), ("id_m_4211106_ne_12_030_20250728", 2025, 0.3),
        ("mt_m_4511001_se_12_030_20250911_20251201", 2025, 0.3)]]
    s = W.naip_source(feats, retrieved="2026-11-29")
    assert s["edition"] == "NAIP WY 2024 (0.6 m), ID 2025 (0.3 m), MT 2025 (0.3 m)"
    assert s["edition_date"] == "2025-09-11" and s["id"] == "naip" and s["retrieved"] == "2026-11-29"


def _tiny_store(path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE tiles (z INT, x INT, y INT, data BLOB, PRIMARY KEY (z, x, y))")
    t = np.zeros((256, 256, 4), np.uint8)
    t[..., 2], t[..., 3] = 180, 255
    blob = W.encode(t, 90)
    db.executemany("INSERT INTO tiles VALUES (?, ?, ?, ?)",
                   [(10, 283, 437, blob), (15, 9070, 13970, blob), (16, 18140, 27940, blob), (16, 18141, 27940, blob)])
    db.commit()
    db.close()
    return len(blob)


def test_write_layer_replaces_demo_and_keeps_sizing(tmp_path):
    """SF: the new imagery-shallow parts replace the Biscayne demo layer and stale part files; sizing layers stay."""
    n = _tiny_store(tmp_path / "s.sqlite")
    out = tmp_path / "tiles"
    out.mkdir()
    for f in ("imagery-shallow.pmtiles", "imagery-shallow-7.pmtiles", "imagery-shallow-biscayne-bay-z14.pmtiles"):
        (out / f).write_bytes(b"old")
    part = tmp_path / "manifest-part.json"
    part.write_text(json.dumps({"layers": [{"id": "imagery-shallow"}, {"id": "imagery-shallow-7"},
                                           {"id": "imagery-shallow-biscayne-bay-z14"}],
                                "sources": [{"id": "naip", "edition": "NAIP 2023 (fl)"}]}), encoding="utf-8")
    src = {"id": "naip", "edition": "NAIP FL 2025 (0.3 m)"}
    lay = W.write_layer("south-florida", tmp_path / "s.sqlite", out, part, [-80.3, 25.5, -80.2, 25.6], src,
                        1234.5, 7024.0, log=lambda m: None, limit=n * 2 + 10)
    assert [l["id"] for l in lay] == ["imagery-shallow-1", "imagery-shallow-2"]
    assert lay[0]["minzoom"] == 10 and lay[0]["maxzoom"] == 15 and lay[1]["minzoom"] == 16
    assert all(l["optional"] and l["encoding"] == "webp" and l["sources"] == ["naip", "noaa-enc"] for l in lay)
    assert "7024 km2" in lay[0]["notes"] and "1.2 m overview" in lay[0]["notes"] and "part 2 of 2" in lay[1]["description"]
    assert sorted(f.name for f in out.iterdir()) == ["imagery-shallow-1.pmtiles", "imagery-shallow-2.pmtiles",
                                                      "imagery-shallow-biscayne-bay-z14.pmtiles"]
    cur = json.loads(part.read_text(encoding="utf-8"))
    assert [l["id"] for l in cur["layers"]] == ["imagery-shallow-biscayne-bay-z14", "imagery-shallow-1",
                                                "imagery-shallow-2"]
    assert cur["sources"] == [src]


def test_compose_expands_split_parts():
    """One style layer per part, off by default, zoom range and bounds from the manifest; higher zooms on top."""
    from gisnav import style as gstyle
    avail = {"imagery-lakes-1": {"minzoom": 10, "maxzoom": 17, "bounds": [-111, 43, -110, 44]},
             "imagery-lakes-2": {"minzoom": 18, "maxzoom": 18, "bounds": [-111, 43, -110.5, 44]}, "land": {}}
    st = gstyle.compose("t", "night", avail, groups=["imagery"])
    ids = [l["id"] for l in st["layers"] if l["id"] != "background"]
    assert ids == ["imagery-lakes-1", "imagery-lakes-2"]
    s2 = st["sources"]["imagery-lakes-2"]
    assert s2["url"] == "pmtiles://{PACK}/tiles/imagery-lakes-2.pmtiles" and s2["minzoom"] == 18
    assert s2["bounds"] == [-111, 43, -110.5, 44] and "imagery-lakes" not in st["sources"]
    lyr = st["layers"][2]
    assert lyr["layout"]["visibility"] == "none" and lyr["paint"]["raster-brightness-max"] == 0.55
    assert lyr["metadata"]["gisnav:title"].endswith("part 2 of 2")
    one = gstyle.compose("t", "day", {"imagery-shallow": {"minzoom": 10, "maxzoom": 17}}, groups=["imagery"])
    assert [l["id"] for l in one["layers"]] == ["background", "imagery-shallow"]
    assert one["sources"]["imagery-shallow"]["maxzoom"] == 17


def test_optional_parts_ship_with_their_base_name():
    from gisnav.assemble import shipped_optional
    w = {"imagery-lakes"}
    assert shipped_optional("imagery-lakes", w) and shipped_optional("imagery-lakes-3", w)
    assert not shipped_optional("imagery-lakes-z17", w) and not shipped_optional("imagery-shallow-1", w)


def test_items_cache_requeried_for_another_bbox(tmp_path, monkeypatch):
    """A quad list cached by a tiny run must not be reused for the whole region (it held 1 quad for SF)."""
    monkeypatch.setattr(W, "workdir", lambda r: tmp_path)
    calls = []

    def fake(bbox):
        calls.append(bbox)
        return [{"id": f"q{len(calls)}", "href": "h", "geometry": {}, "year": 2025}]

    (tmp_path / "naip-items-r.json").write_text(json.dumps([{"id": "old", "href": "h", "geometry": {}}]))
    assert W.cached_items("r", [0, 0, 1, 1], fake)[0]["id"] == "q1"          # old bare-list format: re-queried
    assert W.cached_items("r", [0, 0, 1, 1], fake)[0]["id"] == "q1"          # same bbox: cached
    assert W.cached_items("r", [0, 0, 2, 2], fake)[0]["id"] == "q2" and len(calls) == 2


def test_block_source_builds_from_the_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "workdir", lambda r: tmp_path)
    bbox = [-80.3, 25.5, -80.2, 25.6]
    g = shapely.geometry.mapping(shapely.box(*bbox))
    (tmp_path / "naip-items-r.json").write_text(json.dumps({"bbox": bbox, "items": [{"id": "q", "href": "h", "geometry": g}]}))
    src = W.BlockSource("r", bbox, tmp_path)
    assert len(src.geoms) == 1 and src.items[0]["id"] == "q"


def test_gapfill_pixel_cover_ignores_black(tmp_path):
    """Keys tiles declare no nodata: black is no data, so only the painted half counts as covered."""
    import rasterio
    from rasterio.transform import from_bounds

    from gisnav.imagery import gapfill as G
    a = np.zeros((3, 64, 64), np.uint8)
    a[:, :, :32] = 90                                           # west half has pixels
    f = tmp_path / "t.tif"
    b = (500000, 2800000, 500640, 2800640)                      # UTM 17N, 640 m square
    with rasterio.open(f, "w", driver="GTiff", width=64, height=64, count=3, dtype="uint8", crs="EPSG:26917",
                       transform=from_bounds(*b, 64, 64)) as ds:
        ds.write(a)
    g = gpd.GeoSeries([shapely.box(*b)], crs=26917).to_crs(4326).iloc[0]
    item = {"id": "t", "href": str(f), "geometry": shapely.geometry.mapping(g)}
    cov = G.pixel_cover([item], g, level=None, workers=1, log=lambda m: None)
    km2 = W._km2(cov)
    assert abs(km2 - 0.2048) < 0.01, km2                       # half of 0.4096 km2


def test_fill_layers_coexist_with_the_naip_layer(tmp_path):
    """Gap-fill layers (decision 0019): writing imagery-shallow-s2 keeps the imagery-shallow parts and the naip source;
    rewriting imagery-shallow keeps the fill layers; each layer cites its own source."""
    n = _tiny_store(tmp_path / "s.sqlite")
    out, part = tmp_path / "tiles", tmp_path / "manifest-part.json"
    out.mkdir()
    q = lambda m: None                                                       # noqa: E731
    naip = {"id": "naip", "edition": "NAIP FL 2025 (0.3 m)"}
    W.write_layer("south-florida", tmp_path / "s.sqlite", out, part, [-80.3, 25.5, -80.2, 25.6], naip, 1.0, 2.0,
                  log=q, limit=n * 2 + 10)
    s2src = {"id": "sentinel-2", "edition": "median"}
    spec = {"layer": "imagery-shallow-s2", "head": "Sentinel-2 composite", "attribution": "Contains modified "
            "Copernicus Sentinel data 2024-2026", "notes": "5170 km2 imaged"}
    lay = W.write_layer("south-florida", tmp_path / "s.sqlite", out, part, [-80.3, 25.5, -80.2, 25.6], s2src, 0, 0,
                        log=q, spec=spec)
    assert [l["id"] for l in lay] == ["imagery-shallow-s2"] and lay[0]["sources"] == ["sentinel-2", "noaa-enc"]
    assert lay[0]["description"].startswith("Sentinel-2 composite, WebP q90") and lay[0]["notes"] == "5170 km2 imaged"
    W.write_layer("south-florida", tmp_path / "s.sqlite", out, part, [-80.3, 25.5, -80.2, 25.6], naip, 1.0, 2.0,
                  log=q, limit=n * 2 + 10)
    assert sorted(f.name for f in out.iterdir()) == ["imagery-shallow-1.pmtiles", "imagery-shallow-2.pmtiles",
                                                      "imagery-shallow-s2.pmtiles"]
    cur = json.loads(part.read_text(encoding="utf-8"))
    assert sorted(l["id"] for l in cur["layers"]) == ["imagery-shallow-1", "imagery-shallow-2", "imagery-shallow-s2"]
    assert sorted(s["id"] for s in cur["sources"]) == ["naip", "sentinel-2"]
    from gisnav.assemble import shipped_optional
    want = {"imagery-shallow", "imagery-shallow-naip2021", "imagery-shallow-noaa2019", "imagery-shallow-s2"}
    assert shipped_optional("imagery-shallow-s2", want) and not shipped_optional("imagery-shallow-s2", {"imagery-shallow"})
    assert not shipped_optional("imagery-shallow-naip2021", {"imagery-shallow"})


def test_compose_two_sf_imagery_layers_satellite_below():
    """Decision 0019 amendment 1: SF ships the merged aerial layer (imagery-shallow) and the Sentinel-2 layer."""
    from gisnav import style as gstyle
    avail = {"imagery-shallow": {"minzoom": 10, "maxzoom": 17}, "imagery-shallow-s2": {"minzoom": 10, "maxzoom": 14}}
    st = gstyle.compose("t", "night", avail, groups=["imagery"])
    ids = [l["id"] for l in st["layers"] if l["id"] != "background"]
    assert ids == ["imagery-shallow-s2", "imagery-shallow"]
    assert all(l["layout"]["visibility"] == "none" and l["paint"]["raster-brightness-max"] == 0.55
               for l in st["layers"][1:])
    assert st["sources"]["imagery-shallow-s2"]["attribution"].startswith("Contains modified Copernicus Sentinel data")
    assert "NOAA" in st["sources"]["imagery-shallow"]["attribution"]
    frag = json.loads((Path(gstyle.__file__).parent / "fragments" / "imagery.json").read_text(encoding="utf-8"))
    assert not [k for k in frag["sources"] if k.endswith(("naip2021", "noaa2019"))]


def test_combine_fills_only_what_the_higher_source_leaves():
    from gisnav.imagery import gapfill as G
    hi = np.zeros((2, 2, 4), np.uint8)
    lo = np.zeros((2, 2, 4), np.uint8)
    hi[0, 0] = (200, 0, 0, 255)          # hi only
    lo[0, 1] = (0, 200, 0, 255)          # lo only
    hi[1, 0] = (200, 0, 0, 255)          # both opaque: hi wins
    lo[1, 0] = (0, 200, 0, 255)
    hi[1, 1] = (200, 0, 0, 128)          # complementary anti-aliased edge: opaque, weighted colour
    lo[1, 1] = (0, 200, 0, 127)
    out = G.combine(hi, lo)
    assert tuple(out[0, 0]) == (200, 0, 0, 255) and tuple(out[0, 1]) == (0, 200, 0, 255)
    assert tuple(out[1, 0]) == (200, 0, 0, 255)
    assert out[1, 1, 3] == 255 and abs(int(out[1, 1, 0]) - 100) <= 1 and abs(int(out[1, 1, 1]) - 100) <= 1


def test_merge_stores_copies_single_tiles_and_combines_shared(tmp_path):
    import io
    from PIL import Image
    from gisnav.imagery import gapfill as G

    def store(path, tiles):
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE tiles (z INT, x INT, y INT, data BLOB, PRIMARY KEY (z, x, y))")
        db.executemany("INSERT INTO tiles VALUES (?, ?, ?, ?)", [(*k, v) for k, v in tiles.items()])
        db.commit()
        db.close()

    left = np.zeros((256, 256, 4), np.uint8)
    left[:, :128] = (200, 0, 0, 255)
    right = np.zeros((256, 256, 4), np.uint8)
    right[:, 128:] = (0, 200, 0, 255)
    store(tmp_path / "a.sqlite", {(15, 1, 1): W.encode(left, 90), (15, 2, 2): b"only-a"})
    store(tmp_path / "b.sqlite", {(15, 1, 1): W.encode(right, 90), (15, 3, 3): b"only-b"})
    out = tmp_path / "m.sqlite"
    r = G.merge_stores([tmp_path / "a.sqlite", tmp_path / "b.sqlite"], out, log=lambda m: None)
    assert (r["copied"], r["combined"]) == (2, 1)
    db = sqlite3.connect(out)
    got = dict(((z, x, y), d) for z, x, y, d in db.execute("SELECT z, x, y, data FROM tiles"))
    db.close()
    assert got[(15, 2, 2)] == b"only-a" and got[(15, 3, 3)] == b"only-b"
    t = np.asarray(Image.open(io.BytesIO(got[(15, 1, 1)])).convert("RGBA"))
    assert t[..., 3].min() == 255 and t[10, 10, 0] > 150 and t[10, 250, 1] > 150
    assert G.merge_stores([tmp_path / "a.sqlite", tmp_path / "b.sqlite"], out)["rebuilt"] is False


def test_write_layer_extra_sources_and_drop_old_layers(tmp_path):
    from gisnav.imagery import gapfill as G
    n = _tiny_store(tmp_path / "s.sqlite")
    out, part = tmp_path / "tiles", tmp_path / "manifest-part.json"
    out.mkdir()
    for f in ("imagery-shallow-naip2021.pmtiles", "imagery-shallow-noaa2019.pmtiles", "imagery-shallow-s2.pmtiles"):
        (out / f).write_bytes(b"old")
    part.write_text(json.dumps({"layers": [{"id": "imagery-shallow-naip2021"}, {"id": "imagery-shallow-noaa2019"},
                                           {"id": "imagery-shallow-s2"}], "sources": []}), encoding="utf-8")
    G.drop_layers(out, part, G.OLD_LAYERS)
    assert sorted(f.name for f in out.iterdir()) == ["imagery-shallow-s2.pmtiles"]
    spec = {"layer": "imagery-shallow", "head": "Aerial imagery", "attribution": "NAIP; NOAA", "notes": "n",
            "sources": [{"id": "noaa-ngs-2019-keys", "edition": "2019"}]}
    lay = W.write_layer("south-florida", tmp_path / "s.sqlite", out, part, [-80.3, 25.5, -80.2, 25.6],
                        {"id": "naip", "edition": "x"}, 0, 0, log=lambda m: None, spec=spec)
    assert lay[0]["sources"] == ["naip", "noaa-ngs-2019-keys", "noaa-enc"]
    cur = json.loads(part.read_text(encoding="utf-8"))
    assert [l["id"] for l in cur["layers"]] == ["imagery-shallow-s2", "imagery-shallow"]
    assert sorted(s["id"] for s in cur["sources"]) == ["naip", "noaa-ngs-2019-keys"]


def test_s2_source_entry_and_attribution():
    from gisnav.imagery import s2
    p = {"years": ["2024", "2026"], "made": "2026-11-30T07:05:00",
         "tiles": {"17RMH": {"scenes": [{"date": "2024-02-14"}, {"date": "2026-04-29"}]},
                   "17RLH": {"scenes": [{"date": "2025-03-18"}]}}}
    assert s2.attribution(p) == "Contains modified Copernicus Sentinel data 2024-2026"
    e = s2.source_entry(p)
    assert e["id"] == "sentinel-2" and e["edition_date"] == "2026-04-29" and e["retrieved"] == "2026-11-30"
    assert "3 L2A scenes on 2 MGRS tiles" in e["edition"] and "2024-02-14 to 2026-04-29" in e["edition"]
    assert s2.attribution({"years": ["2025"]}) == "Contains modified Copernicus Sentinel data 2025"


def test_boating_preset_shows_lake_imagery():
    """Owner 2026-11-30: the Boating preset turns on Imagery and Lake depths; the opaque lake depth fill must draw
    below the lake imagery (as the marine depth fills do), with contours and their labels above it."""
    from gisnav import style as gstyle
    st = gstyle.compose("t", "day", {"lake-bathy": {}, "imagery-lakes": {"minzoom": 10, "maxzoom": 18}})
    ids = [l["id"] for l in st["layers"]]
    assert ids.index("lake-depare") < ids.index("imagery-lakes") < ids.index("lake-depcnt") < ids.index(
        "lake-depcnt-label")
    boating = next(p for p in st["metadata"]["gisnav:presets"] if p["id"] == "boating")
    assert {"Imagery", "Lake depths"} <= set(boating["groups"])
    opaque_above = [l["id"] for l in st["layers"][ids.index("imagery-lakes") + 1:]
                    if l["type"] == "fill" and l.get("paint", {}).get("fill-opacity", 1) == 1
                    and l["metadata"].get("gisnav:group") in boating["groups"]]
    assert opaque_above == [], opaque_above
