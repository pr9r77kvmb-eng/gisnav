"""Decision 0027: depth raster encoding and conservative rasterisation (synthetic data, no pack needed)."""
import warnings

import geopandas as gpd
import numpy as np
import pyogrio
import pytest
import shapely
from shapely.geometry import Point, box

from gisnav import paths
from gisnav import waterroute as W


def test_encoding_uses_charted_feet():
    """NOAA stores 3 ft as 0.9 m (below 3 x 0.3048): the test is in charted feet, so 3 ft passes d = 3."""
    assert W.enc_ft(W.charted_ft(0.9)) == 10 and W.need(3) == 10
    assert W.enc_ft(W.charted_ft(1.8)) == 19 and W.need(4) == 13 and W.need(6) == 19
    assert W.enc_ft(W.charted_ft(3.6)) >= W.need(12) and W.enc_ft(W.charted_ft(3.6)) < W.need(13)
    assert W.enc_ft(W.charted_ft(5.4)) >= W.need(16)
    # NOAA truncates to 0.1 m: these are 12, 18, 15, 21, 36, 60 ft; a metric 2.0 m rounds down to 6 ft
    assert [W.charted_ft(m) for m in (3.6, 5.4, 4.5, 6.4, 10.9, 18.2, 2.0)] == [12, 18, 15, 21, 36, 60, 6]
    assert W.charted_ft(None) is None and W.charted_ft(0.0) == 0
    assert W.enc_ft(None) == W.LAND and W.enc_ft(W.charted_ft(-0.7)) == W.LAND
    assert W.enc_ft(W.charted_ft(30.0)) == W.DEEP
    for d in range(3, 17):                       # a 3 ft area blocks every d above 3
        assert (W.enc_ft(3) >= W.need(d)) == (d == 3)


def _gpkg(tmp_path, lon0, lat0):
    """One tile-sized patch: 12 ft water, a 3 ft shoal, a channel 1 cell wide, an unknown-depth wreck."""
    d = 0.02
    p = tmp_path / "full.gpkg"
    cov = box(lon0 - d, lat0 - d, lon0 + d, lat0 + d)
    deep = cov.difference(box(lon0, lat0, lon0 + d, lat0 + d))
    shoal = box(lon0, lat0, lon0 + d, lat0 + d)
    lay = {
        "m_covr": gpd.GeoDataFrame({"band": [5]}, geometry=[cov], crs=4326),
        "depare": gpd.GeoDataFrame({"drval1_m": [3.6, 0.9]}, geometry=[deep, shoal], crs=4326),
        "drgare": gpd.GeoDataFrame({"drval1_m": [3.6]}, geometry=[box(lon0 + 0.005, lat0 + 0.005, lon0 + 0.005 + 4e-5,
                                                                      lat0 + 0.015)], crs=4326),
        "wrecks": gpd.GeoDataFrame({"valsou_m": [None], "watlev": ["3"]},
                                   geometry=[Point(lon0 - 0.01, lat0 - 0.01)], crs=4326),
        "obstrn": gpd.GeoDataFrame({"valsou_m": [2.1], "watlev": ["3"]},
                                   geometry=[Point(lon0 - 0.01, lat0 + 0.01)], crs=4326),
        "soundg": gpd.GeoDataFrame({"depth_m": [2.4]}, geometry=[Point(lon0 - 0.015, lat0 - 0.015)], crs=4326),
        "m_qual": gpd.GeoDataFrame({"catzoc": [4]}, geometry=[cov], crs=4326),
    }
    for k, g in lay.items():
        pyogrio.write_dataframe(g, p, layer=k)
    return p, cov


def test_render_conservative_and_hazards(tmp_path):
    lon0, lat0 = -80.2, 25.5
    p, cov = _gpkg(tmp_path, lon0, lat0)
    bbox = list(cov.bounds)
    out = tmp_path / "d.pmtiles"
    st = W.build(p, bbox, out, log=lambda *_: None)
    assert st["fine_tiles"] >= 1 and st["coarse_tiles"] >= 1
    r = W.Raster(out)
    v12 = W.enc_ft(12)
    assert r.cell(lon0 - 0.005, lat0 - 0.005) == (v12, 4)
    assert r.cell(lon0 + 0.01, lat0 + 0.01)[0] == W.enc_ft(3)
    # the 4e-5 deg (about 4 m) dredged channel inside the 3 ft shoal: no cell may read deeper than 3 ft there
    assert r.cell(lon0 + 0.005 + 2e-5, lat0 + 0.01)[0] == W.enc_ft(3)
    # shared edge of 12 ft and 3 ft areas: the shoaler value wins (all-touched)
    gx, gy = W.global_cell(lon0 + 1e-7, lat0 - 0.005, W.Z_FINE)
    lon_e, lat_e = W.cell_lonlat(gx + 0.5, gy + 0.5, W.Z_FINE)
    assert r.cell(lon_e - 1e-5 * 9, lat_e)[0] in (v12, W.enc_ft(3))
    # unknown-depth wreck: its cell and the 8 neighbours are blocked
    gx, gy = W.global_cell(lon0 - 0.01, lat0 - 0.01, W.Z_FINE)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            lo, la = W.cell_lonlat(gx + dx + 0.5, gy + dy + 0.5, W.Z_FINE)
            assert r.cell(lo, la)[0] == W.LAND
    lo, la = W.cell_lonlat(gx + 2.5, gy + 0.5, W.Z_FINE)
    assert r.cell(lo, la)[0] == v12
    # obstruction with VALSOU 2.1 m (7 ft) caps its neighbourhood at 7 ft
    assert r.cell(lon0 - 0.01, lat0 + 0.01)[0] == W.enc_ft(7)
    # a sounding of 8 ft in 12 ft water caps its own cell
    assert r.cell(lon0 - 0.015, lat0 - 0.015)[0] == W.enc_ft(8)
    # outside coverage
    assert r.cell(lon0 + 0.5, lat0)[0] == W.NODATA
    r.close()


def test_coarse_is_deepest_of_block():
    f = 2 ** (W.Z_FINE - W.Z_COARSE)
    t = np.full((W.TILE, W.TILE), 10, dtype=np.uint8)
    t[0:8, 0:8] = 0
    t[0, 8] = 200
    t[8:16, 0:8] = W.NODATA
    c = W.coarse_from_fine({(0, 0): t}, 0, 0)
    assert c[0, 0] == 0 and c[0, 1] == 200 and c[1, 0] == W.NODATA and c[1, 1] == 10
    assert c[W.TILE // f, 0] == W.NODATA            # cells from absent fine tiles


def test_astar_no_corner_cutting():
    ok = np.ones((5, 5), dtype=bool)
    ok[1, 2] = ok[2, 1] = False
    p = W.astar(ok, (1, 1), (2, 2))
    assert p is None or all(not (abs(a[0] - b[0]) == 1 and abs(a[1] - b[1]) == 1 and
                                 not (ok[b[0], a[1]] and ok[a[0], b[1]])) for a, b in zip(p, p[1:]))
    ok[1, 1] = True
    assert W.astar(ok, (0, 0), (4, 4)) is not None


# ---------------------------------------------------------------- 0027 step 2: pipeline build, pack file, manifest

def test_band_2_is_no_coverage(tmp_path):
    """0027: routing uses band 3 or finer only; band-2 coverage and depths read as 255 (no chart depths)."""
    lon0, lat0 = -80.2, 25.5
    p = tmp_path / "b2.gpkg"
    cov = box(lon0 - 0.02, lat0 - 0.02, lon0 + 0.02, lat0 + 0.02)
    pyogrio.write_dataframe(gpd.GeoDataFrame({"band": [2]}, geometry=[cov], crs=4326), p, layer="m_covr")
    pyogrio.write_dataframe(gpd.GeoDataFrame({"drval1_m": [9.1], "band": [2]}, geometry=[cov], crs=4326), p,
                            layer="depare")
    st = W.build(p, list(cov.bounds), tmp_path / "d.pmtiles", log=lambda *_: None)
    assert st["fine_tiles"] == 0


def test_step_and_ship_write_a_valid_manifest_entry(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from gisnav import paths
    lon0, lat0 = -80.2, 25.5
    p, cov = _gpkg(tmp_path, lon0, lat0)
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    work = paths.work("x", "marine")
    (work / "tiny").mkdir(parents=True)
    import shutil
    shutil.copyfile(p, work / "marine-full.gpkg")
    monkeypatch.setattr(W, "cell_datums", lambda recs, names: {"US5XX": {"band": 5, "sdat": 12, "datum": "MLLW"},
                                                                "US4YY": {"band": 4, "sdat": 5, "datum": "MLW"}})
    import gisnav.marine.steps as ms
    monkeypatch.setattr(ms, "ensure_cells", lambda ctx: [])
    pyogrio.write_dataframe(gpd.GeoDataFrame({"band": [5], "cell": ["US5XX"]}, geometry=[cov], crs=4326),
                            work / "marine-full.gpkg", layer="m_covr")
    ctx = SimpleNamespace(region=SimpleNamespace(id="x"), tiny_bbox=None, bbox=list(cov.bounds), log=lambda *_: None,
                          work=lambda g: paths.work("x", g))
    W.run_step(ctx)
    pack = tmp_path / "pack"
    pack.mkdir()
    e = W.ship("x", pack)
    assert (pack / W.PACK_PATH).read_bytes() == W.work_files("x")[0].read_bytes()
    assert e["sounding_datum"] == {"MLLW": 1, "MLW": 1} and e["cells_not_mllw"] == ["US4YY"]
    schema = __import__("json").loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    import jsonschema
    jsonschema.validate({"depth": e}, schema["properties"]["routing"])
    W.work_files("x")[0].unlink()
    assert W.ship("x", pack) is None and not (pack / W.PACK_PATH).exists()


# Checks on the built rasters (0027 steps 2 and 7); skipped when a raster or its inputs are absent.
MIN_BLOCKING = {"south-florida": 100, "bahamas": 1, "salish-cascades": 1}


def _built(region):
    raster = W.work_files(region)[0]
    full = paths.work(region, "marine") / "marine-full.gpkg"
    if not (raster.exists() and full.exists()):
        pytest.skip(f"{region} depth raster not built")
    return raster, full


built_regions = pytest.mark.parametrize("region", sorted(W.REGIONS))


@built_regions
def test_no_navigable_cell_deeper_than_its_depth_area(region):
    """Random water points: the raster never reads deeper than the shoalest DEPARE/DRGARE containing the point, except
    where the cell's centre lies in a dredged area (decision 0047): there it reads at most that DRGARE's depth."""
    import json
    raster, full = _built(region)
    rep = json.loads(W.work_files(region)[1].read_text(encoding="utf-8"))
    bbox = rep["bbox"]
    r = W.Raster(raster)
    areas = pyogrio.read_dataframe(full, layer="depare", columns=["drval1_m", "band"], bbox=tuple(bbox))
    dr = pyogrio.read_dataframe(full, layer="drgare", columns=["drval1_m", "band"], bbox=tuple(bbox))
    import pandas as pd
    a = gpd.GeoDataFrame(pd.concat([areas, dr], ignore_index=True), crs=areas.crs)
    a = a[a["band"] >= W.MIN_BAND]
    a["v"] = [W.enc_ft(W.charted_ft(m)) for m in a["drval1_m"]]
    rng = np.random.default_rng(2026)
    # sample inside areas that fill at least 0.1 % of their bounding box: geopandas samples by rejection, and the salish
    # chart holds sliver areas (area / box down to 5e-12) where that never ends. Slivers still bound the check below.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)              # area in degrees: only the ratio is used
        fill = a.area / a.envelope.area
    pts = a[fill >= 1e-3].sample_points(1, rng=rng).explode(index_parts=False)
    pts = pts.sample(min(3000, len(pts)), random_state=1)
    vec = W._vector_value(a, pts.values)
    drg = gpd.GeoDataFrame(dr[dr["band"] >= W.MIN_BAND].copy(), crs=dr.crs)
    drg["v"] = [W.enc_ft(W.charted_ft(m)) for m in drg["drval1_m"]]
    import shapely
    deeper, by_centre = 0, 0
    for (lon, lat), v in zip(zip(pts.x, pts.y), vec):
        c = r.cell(lon, lat)[0]
        if c not in (W.NODATA,) and c > max(v, 0):
            gx, gy = W.global_cell(lon, lat, W.Z_FINE)
            ctr = shapely.Point(*W.cell_lonlat(gx + 0.5, gy + 0.5, W.Z_FINE))
            dv = drg["v"][drg.geometry.contains(ctr)]
            if len(dv) and c <= int(dv.min()):
                by_centre += 1
            else:
                deeper += 1
    r.close()
    assert deeper == 0
    assert by_centre <= 0.01 * len(pts)


def _ring(r, lon, lat):
    """Values of a cell and its 8 neighbours (decision 0027 item 3: a hazard blocks or caps all nine)."""
    gx, gy = W.global_cell(lon, lat, W.Z_FINE)
    out = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            x, y = gx + dx, gy + dy
            t = r.tile(W.Z_FINE, x // W.TILE, y // W.TILE)
            out.append(W.NODATA if t is None else int(t[0][y % W.TILE, x % W.TILE]))
    return out


@built_regions
@pytest.mark.parametrize("which", ["work", "shipped"])
def test_blocking_hazards_are_zero(region, which):
    """Point hazards with unknown VALSOU or WATLEV 1, 2, 4, 5 read 0 at their own cell and its 8 neighbours; hazards
    with a known depth cap all nine cells. Checked on the ENC work raster and on the shipped pack raster (after the
    satellite merge, fill, owner lift, channels and GEBCO steps), where that is built."""
    import json
    raster, full = _built(region)
    if which == "shipped":
        raster = paths.PACKS / region / W.PACK_PATH
        if not raster.exists():
            pytest.skip(f"{region} pack raster not built")
    bbox = json.loads(W.work_files(region)[1].read_text(encoding="utf-8"))["bbox"]
    inp = W.load_inputs(full, bbox)
    hz = inp["hazards"]
    hz = hz[hz.geometry.geom_type == "Point"].to_crs(4326)
    hz = hz[hz.geometry.x.between(bbox[0], bbox[2]) & hz.geometry.y.between(bbox[1], bbox[3])]
    r = W.Raster(raster)
    rings = [_ring(r, g.x, g.y) for g in hz.geometry]
    r.close()
    blk = hz["v"].to_numpy() == W.LAND
    assert blk.sum() >= MIN_BLOCKING[region]
    if which == "work":
        assert all(ring[4] == W.LAND for ring, b in zip(rings, blk) if b)
    # never routable: land (0), or no coverage outside the archive's tiles
    bad = [(i, ring) for i, (ring, b) in enumerate(zip(rings, blk)) if b and any(v not in (W.LAND, W.NODATA) for v in ring)]
    assert bad == []
    # hazards with a known depth cap their nine cells (land / no-coverage cells excepted)
    over = [(i, ring, hv) for i, (ring, hv, b) in enumerate(zip(rings, hz["v"], blk))
            if not b and any(v > hv and v not in (W.LAND, W.NODATA) for v in ring)]
    assert over == []


@built_regions
def test_dedup_and_pack_size(region):
    """Identical tiles are stored once (every distinct tile blob is one stored content), in the work raster and the
    shipped pack raster. The owner dropped the 10 MB pack budget of 2026-12-01 (owner, 2026-12-05: "Budget dropped;
    fix test (Recommended)"; the shipped bahamas raster is 167 MB); the shipped size is measured and reported, not
    bounded. (The old form, stored < addressed / 2, assumed mostly uniform tiles; the salish coast has few.)"""
    import hashlib

    from pmtiles.reader import MmapSource, Reader, all_tiles
    raster, _ = _built(region)
    for f in (raster, paths.PACKS / region / W.PACK_PATH):
        if not f.exists():
            continue
        with f.open("rb") as fh:
            src = MmapSource(fh)
            h = Reader(src).header()
            blobs, n = set(), 0
            for _, data in all_tiles(src):
                blobs.add(hashlib.blake2b(data, digest_size=16).digest())
                n += 1
        assert n == h["addressed_tiles_count"], f
        assert h["tile_contents_count"] == len(blobs), f
        print(f"{f}: {f.stat().st_size / 1e6:.1f} MB, {len(blobs)} stored of {n} tiles")
