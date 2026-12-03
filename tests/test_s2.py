"""Sentinel-2 composite for the SF gap-fill (decision 0019 item 3): median numerics, scene choice, block selection and
the local render into z14 tiles. No network."""
import numpy as np
import shapely
from affine import Affine

from gisnav.imagery import s2
from gisnav.imagery import tiles as T
from gisnav.imagery import water as W


def _stack(vals):
    """vals: per scene, one RGB triple for a 2 x 2 image."""
    return np.stack([np.full((2, 2, 3), v, np.uint8) for v in vals])


def test_median_removes_unflagged_cloud_pixel():
    st = _stack([(20, 60, 90), (22, 62, 92), (24, 64, 94)])
    st[1, 0, 0] = (250, 250, 250)                     # a cloud the scene classification missed
    out, stats = s2.median(st, np.full((3, 2, 2), 6, np.uint8))     # SCL 6 = water
    assert tuple(out[0, 0]) == (24, 64, 94, 255)      # median of (20, 250, 24): the cloud value is dropped
    assert tuple(out[1, 1]) == (22, 62, 92, 255)
    assert stats == {"data_px": 4, "fallback_px": 0, "lt3_px": 0}


def test_median_uses_scl_then_falls_back():
    st = _stack([(20, 60, 90), (200, 200, 200), (30, 70, 100)])
    scl = np.full((3, 2, 2), 6, np.uint8)
    scl[1] = 9                                        # scene 2 flagged cloud everywhere: excluded
    scl[:, 1, 1] = 8                                  # every scene flagged at (1, 1): fall back to all data
    out, stats = s2.median(st, scl)
    assert tuple(out[0, 0, :3]) == (25, 65, 95)       # median of the two clear scenes
    assert tuple(out[1, 1, :3]) == (30, 70, 100)      # median of all three
    assert stats["fallback_px"] == 1 and stats["lt3_px"] == 3


def test_median_ignores_nodata_and_marks_empty():
    st = _stack([(0, 0, 0), (40, 80, 120), (0, 0, 0)])
    st[1, 0, 1] = 0                                   # no scene has data here
    out, stats = s2.median(st, np.full((3, 2, 2), 6, np.uint8))
    assert tuple(out[0, 0]) == (40, 80, 120, 255)
    assert tuple(out[0, 1]) == (0, 0, 0, 0)
    assert stats["data_px"] == 3


def test_median_keeps_dark_valid_pixels_visible():
    st = _stack([(0, 0, 3), (0, 0, 5), (0, 0, 4)])   # deep water: red and green 0 but the pixel has data
    out, _ = s2.median(st, np.full((3, 2, 2), 6, np.uint8))
    assert tuple(out[0, 0]) == (1, 1, 4, 255)         # clipped to 1 so 0 stays reserved for no data


def test_choose_prefers_full_cover_then_clearest():
    part = shapely.box(0, 0, 1, 1)
    full = shapely.geometry.mapping(shapely.box(-1, -1, 2, 2))
    half = shapely.geometry.mapping(shapely.box(0, 0, 0.5, 1))
    c = [{"id": "a", "cloud": 2.0, "date": "2025-01-01", "geometry": full},
         {"id": "b", "cloud": 0.1, "date": "2025-02-01", "geometry": half},
         {"id": "c", "cloud": 0.5, "date": "2025-03-01", "geometry": full},
         {"id": "d", "cloud": 0.0, "date": "2025-04-01", "geometry": shapely.geometry.mapping(shapely.box(5, 5, 6, 6))}]
    assert [s["id"] for s in s2.choose(c, part, 3)] == ["c", "a", "b"]
    assert [s["id"] for s in s2.choose(c, part, 1)] == ["c"]


def test_dedup_keeps_newest_processing():
    a = {"id": "S2A_17RMH_20250101_0_L2A", "grid": "17RMH", "date": "2025-01-01", "baseline": "05.10"}
    b = {"id": "S2A_17RMH_20250101_1_L2A", "grid": "17RMH", "date": "2025-01-01", "baseline": "05.11"}
    assert [i["id"] for i in s2.dedup([b, a])] == [b["id"]]


def test_touched_blocks_in_utm():
    # a 4 x 4 block raster (10 m, 1024 px blocks) in UTM 17N; the polygon touches only the top-left block
    tr = Affine(10, 0, 500000, 0, -10, 2800000)
    x0, y0 = tr * (100, 100)
    x1, y1 = tr * (200, 200)
    import geopandas as gpd
    g = gpd.GeoSeries([shapely.box(x0, y1, x1, y0)], crs=32617).to_crs(4326).iloc[0]
    assert s2.touched_blocks(g, 32617, tr, 4096, 4096, 1024) == [(0, 0)]


def _median_tif(path, epsg, bounds, rgb):
    import rasterio
    from rasterio.enums import ColorInterp
    w, h = int((bounds[2] - bounds[0]) // 10), int((bounds[3] - bounds[1]) // 10)
    with rasterio.open(path, "w", driver="GTiff", width=w, height=h, count=4, dtype="uint8", crs=f"EPSG:{epsg}",
                       transform=Affine(10, 0, bounds[0], 0, -10, bounds[3]), photometric="RGB", alpha="YES") as o:
        a = np.zeros((4, h, w), np.uint8)
        a[0], a[1], a[2], a[3] = *rgb, 255
        o.write(a)
        o.colorinterp = [ColorInterp.red, ColorInterp.green, ColorInterp.blue, ColorInterp.alpha]


def test_render_block_from_local_medians(tmp_path):
    """Several medians in two UTM zones (as the 10 SF tiles): gdalwarp must treat band 4 as alpha (a 5-band output
    with an empty alpha rendered nothing in the first full run)."""
    import geopandas as gpd
    from gisnav.imagery import sizing as S
    x, y = 1130, 1746                                 # a z12 tile in Florida Bay
    b = T.tile_lonlat_bbox(s2.RENDER_Z, x, y)
    ub = gpd.GeoSeries([shapely.box(*b)], crs=4326).to_crs(32617).total_bounds
    _median_tif(tmp_path / "m17.tif", 32617, [ub[0] - 2000, ub[1] - 2000, ub[2] + 2000, ub[3] + 2000], (30, 90, 120))
    far = gpd.GeoSeries([shapely.box(-87.5, 29.5, -87.4, 29.6)], crs=4326).to_crs(32616).total_bounds
    _median_tif(tmp_path / "m16.tif", 32616, list(far), (200, 0, 0))    # elsewhere, another zone
    out = tmp_path / "b.tif"
    s2.warp_block([tmp_path / "m16.tif", tmp_path / "m17.tif"], x, y, out)
    arr = S.read_rgba(out)
    assert arr.shape == (1024, 1024, 4) and arr[..., 3].min() == 255
    west = shapely.box(b[0], b[1], (b[0] + b[2]) / 2, b[3])          # mask: the western half
    tt = s2.render_block(arr, x, y, W.Pieces(W.to3857(west)))
    assert len(tt) == 8 and all(tx < (x << 2) + 2 for tx, _ in tt)
    t = tt[(x << 2, y << 2)]
    assert tuple(t[128, 128]) == (30, 90, 120, 255)


def test_choose_tops_up_an_orbit_edge():
    """Five scenes of one orbit see only the west 70 % of the share; one scene of the other orbit is added for the
    east strip (red-team finding: the picks must cover the share together)."""
    part = shapely.box(0, 0, 1, 1)
    west = shapely.geometry.mapping(shapely.box(-1, -1, 0.7, 2))
    east = shapely.geometry.mapping(shapely.box(0.6, -1, 2, 2))
    c = [{"id": f"w{i}", "cloud": 0.1 * i, "date": f"2025-01-0{i + 1}", "geometry": west} for i in range(6)]
    c += [{"id": "e0", "cloud": 2.5, "date": "2025-02-01", "geometry": east},
          {"id": "e1", "cloud": 1.0, "date": "2025-02-02", "geometry": east}]
    got = [s["id"] for s in s2.choose(c, part, 5)]
    assert got == ["w0", "w1", "w2", "w3", "w4", "e1"]
    assert [s["id"] for s in s2.choose(c[:6], part, 5)] == ["w0", "w1", "w2", "w3", "w4"]   # nothing can help


def test_set_source_keeps_retrieved_when_unchanged():
    part = {"sources": [{"id": "naip", "edition": "NAIP FL 2025", "retrieved": "2026-11-30"}]}
    W.set_source(part, {"id": "naip", "edition": "NAIP FL 2025", "retrieved": "2026-12-05"})
    assert part["sources"] == [{"id": "naip", "edition": "NAIP FL 2025", "retrieved": "2026-11-30"}]
    W.set_source(part, {"id": "naip", "edition": "NAIP FL 2021, FL 2025", "retrieved": "2026-12-05"})
    assert part["sources"][0]["retrieved"] == "2026-12-05"


# ---------------------------------------------------------------- 0045: growing the Bahamas mask keeps the scenes

def _plan_one_tile(blocks):
    return {"tiles": {"18RTQ": {"epsg": 32618, "owned_km2": 1.0, "blocks": [list(b) for b in blocks],
                                "scenes": [{"id": "a", "bytes": 100}], "bytes": 100 * len(blocks)}},
            "bytes": 100 * len(blocks), "mask_km2": 1.0}


def _square(code, job):
    # a 20 x 20 km UTM 18N square at 600-620 km E, 2,700-2,720 km N, 10 m pixels, 1000 px blocks
    tr = Affine(10, 0, 600000, 0, -10, 2720000)
    return 32618, shapely.box(600000, 2700000, 620000, 2720000), tr, 2000, 2000


def _ll(x0, y0, x1, y1):
    import geopandas as gpd
    return gpd.GeoSeries([shapely.box(x0, y0, x1, y1)], crs=32618).to_crs(4326).iloc[0]


def test_extend_plan_adds_blocks_keeps_scenes():
    p = _plan_one_tile([(0, 0)])
    grown = _ll(601000, 2711000, 612000, 2719000)          # reaches from block (0, 0) into block (1, 0)
    q = s2.extend_plan(p, grown, s2.SF, log=lambda *a: None, save=False, bs=1000, square=_square)
    row = q["tiles"]["18RTQ"]
    assert row["blocks"] == [[0, 0], [1, 0]] and row["added_blocks"] == [[1, 0]]
    assert row["scenes"] == [{"id": "a", "bytes": 100}]
    assert row["added_bytes_est"] == 100 and q["bytes"] == 200
    assert q["unplanned_km2"] < 0.01


def test_extend_plan_is_a_no_op_when_nothing_is_new():
    p = _plan_one_tile([(0, 0), (1, 0)])
    q = s2.extend_plan(p, _ll(601000, 2711000, 612000, 2719000), s2.SF, log=lambda *a: None, save=False, bs=1000,
                       square=_square)
    assert "extended" not in q and q["bytes"] == 200 and "added_blocks" not in q["tiles"]["18RTQ"]


def test_extend_plan_reports_mask_outside_planned_tiles():
    q = s2.extend_plan(_plan_one_tile([(0, 0)]), _ll(625000, 2701000, 630000, 2705000), s2.SF,
                       log=lambda *a: None, save=False, bs=1000, square=_square)
    assert q["unplanned_km2"] > 15 and q["tiles"]["18RTQ"]["blocks"] == [[0, 0]]


def test_composite_tile_reads_only_added_blocks(tmp_path, monkeypatch):
    import rasterio
    from rasterio.transform import Affine as A
    job = s2.Job(region="t", name="-t")
    monkeypatch.setattr(s2, "wd", lambda job=None: tmp_path)
    monkeypatch.setattr(s2.fetch, "log_download", lambda *a, **k: None)
    tr = A(10, 0, 600000, 0, -10, 2720000)
    for nm, val in (("tci", 120), ("scl", 6)):
        n, cnt = (64, 3) if nm == "tci" else (32, 1)
        t = tr if nm == "tci" else A(20, 0, 600000, 0, -20, 2720000)
        with rasterio.open(tmp_path / f"{nm}.tif", "w", driver="GTiff", width=n, height=n, count=cnt, dtype="uint8",
                           crs="EPSG:32618", transform=t, tiled=True, blockxsize=n // 2, blockysize=n // 2) as o:
            o.write(np.full((cnt, n, n), val, np.uint8))
    monkeypatch.setattr(s2, "_open", lambda href: rasterio.open(href))
    scene = {"id": "a", "tci": str(tmp_path / "tci.tif"), "scl": str(tmp_path / "scl.tif"), "bytes": 10}
    row = {"scenes": [scene], "blocks": [[0, 0]], "bytes": 10}
    reads = []
    real = s2.median

    def spy(stack, scl):
        reads.append(stack.shape)
        return real(stack, scl)
    monkeypatch.setattr(s2, "median", spy)
    s2.composite_tile("X", row, workers=1, log=lambda *a: None, job=job)
    assert len(reads) == 1
    row2 = {"scenes": [scene], "blocks": [[0, 0], [1, 0]], "bytes": 20}
    res = s2.composite_tile("X", row2, workers=1, log=lambda *a: None, job=job)
    assert len(reads) == 2 and res["added_blocks"] == [[1, 0]] and res["blocks"] == [[0, 0], [1, 0]]
    with rasterio.open(s2.median_path("X", job)) as ds:
        a = ds.read(4)
    assert (a[:32, :] == 255).all() and (a[32:, :] == 0).all()        # both top blocks now, bottom still empty
    assert s2.composite_tile("X", row2, workers=1, log=lambda *a: None, job=job) == res and len(reads) == 2


def test_pending_bytes_counts_full_rereads(tmp_path, monkeypatch):
    import json
    job = s2.Job(region="t", name="-t")
    monkeypatch.setattr(s2, "wd", lambda job=None: tmp_path)
    p = {"tiles": {"A": {"scenes": [{"id": "a"}], "blocks": [[0, 0], [1, 0]], "bytes": 200},
                   "B": {"scenes": [{"id": "b"}], "blocks": [[0, 0]], "bytes": 100},
                   "C": {"scenes": [{"id": "c2"}], "blocks": [[0, 0]], "bytes": 50}}}
    for code, scenes, blocks in (("A", ["a"], [[0, 0]]), ("B", ["b"], [[0, 0]]), ("C", ["c1"], [[0, 0]])):
        s2.median_path(code, job).parent.mkdir(parents=True, exist_ok=True)
        s2.median_path(code, job).write_bytes(b"x")
        s2.median_path(code, job).with_suffix(".json").write_text(json.dumps({"scenes": scenes, "blocks": blocks}))
    assert s2.pending_bytes(p, job) == 100 + 0 + 50      # A: one added of two blocks; B: done; C: other scenes
