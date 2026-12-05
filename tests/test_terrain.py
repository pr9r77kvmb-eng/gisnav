"""Terrain (workstream C) tests. Fast tests use synthetic data; @slow tests read the built packs if present."""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from gisnav import paths, regions
from gisnav.terrain import build, contours, dem, raster
from gisnav.terrain.grid import TILE, res, zoom_grid

FRAG = Path(build.__file__).resolve().parents[1] / "style" / "fragments" / "terrain.json"
GY, SF = "greater-yellowstone", "south-florida"


# ---------------------------------------------------------------- fast

def test_slope_bands_match_spec():
    bands = build.config(GY)["slope_bands_deg"]
    assert [b["label"] for b in bands] == ["27-29", "30-34", "35-45", "46+"]
    s = np.array([0, 26.9, 27.0, 29.99, 30.0, 34.99, 35.0, 45.99, 46.0, 60.0, 89.9])
    assert raster.slope_classes(s, bands).tolist() == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 4]


def test_slope_of_known_plane_on_mercator_grid():
    """A 32 deg plane sampled on the z14 grid at lat 44 must read 32 deg (ground spacing = res * cos(lat))."""
    z, lat = 14, 44.0
    sp = res(z) * math.cos(math.radians(lat))
    x = np.arange(12) * sp
    dem_ = np.tile(x * math.tan(math.radians(32)), (12, 1)).astype(np.float32)
    s = raster.slope_deg(dem_, np.full(10, lat), z)
    assert np.allclose(s, 32.0, atol=0.05)
    cls = raster.slope_classes(s, build.config(GY)["slope_bands_deg"])
    assert (cls == 2).all()


def test_hillshade_flat_and_lit_slopes():
    z, lat = 13, 44.0
    flat = np.zeros((6, 6), np.float32)
    hs = raster.hillshade(flat, np.full(4, lat), z)
    assert np.all(np.abs(hs.astype(int) - int(1 + 254 * math.sin(math.radians(45)))) <= 1)
    sp = res(z) * math.cos(math.radians(lat))
    up_to_east = np.tile(np.arange(6) * sp * 0.5, (6, 1)).astype(np.float32)   # faces west: lit from NW
    hs_w = raster.hillshade(up_to_east, np.full(4, lat), z)
    hs_e = raster.hillshade(up_to_east[:, ::-1].copy(), np.full(4, lat), z)
    assert hs_w.mean() > hs.mean() > hs_e.mean()


def test_terrain_rgb_roundtrip():
    h = np.array([[-50.0, 0.0, 1234.5, 4197.3]])
    assert np.allclose(raster.decode_mapbox(raster.mapbox_rgb(h, 0.1)), h, atol=0.051)
    assert np.allclose(raster.decode_mapbox(raster.mapbox_rgb(h, 1.0)), np.round(h), atol=1e-6)


def test_usgs13_tile_names_for_gy_box():
    t = dem.usgs13_tiles(regions.get(GY).box.bbox)
    assert len(t) == 12 and "n44w111" in t and "n46w110" in t and "n43w112" in t


def test_zoom_grid_alignment():
    g = zoom_grid(regions.get(GY).sub_boxes["teton-jackson"].bbox, 12)
    xmin, ymin, xmax, ymax = g.bounds
    ts = TILE * res(12)
    assert abs((xmax - xmin) / ts - g.nx) < 1e-9 and abs((ymax - ymin) / ts - g.ny) < 1e-9


def test_pmtiles_writer_bounds(tmp_path):
    tiles = {(10, 200, 380): raster.encode(np.full((256, 256), 128, np.uint8), "png")}
    p = tmp_path / "t.pmtiles"
    raster.write_pmtiles(p, tiles, "PNG", [-110.9, 43.4, -110.55, 43.9], {"name": "t"})
    h = raster.read_pmtiles_header(p)
    assert h["min_zoom"] == h["max_zoom"] == 10
    assert abs(h["min_lon_e7"] / 1e7 + 110.9) < 1e-6 and abs(h["max_lat_e7"] / 1e7 - 43.9) < 1e-6
    assert [t[:3] for t in raster.iter_pmtiles(p)] == [(10, 200, 380)]


def _cone_dem(tmp_path, peak_ft=1000.0):
    import rasterio
    from rasterio.transform import from_origin
    n = 200
    yy, xx = np.mgrid[0:n, 0:n]
    r = np.hypot(xx - n / 2, yy - n / 2)
    h_m = np.maximum(peak_ft - r * 8, 0) * contours.FT + 2000 * contours.FT
    p = tmp_path / "cone.tif"
    with rasterio.open(p, "w", driver="GTiff", width=n, height=n, count=1, dtype="float32", crs="EPSG:3857",
                       transform=from_origin(-12_300_000, 5_450_000, 10, 10), nodata=-9999) as d:
        d.write(h_m.astype(np.float32), 1)
    return p


def test_contour_interval_and_index(tmp_path):
    cfg = build.config(GY)["contours"]
    ft = contours.smooth_to_feet(_cone_dem(tmp_path), tmp_path / "ft.tif", 0)
    gp = tmp_path / "c.gpkg"
    contours.trace(ft, gp, "raw", cfg["interval_ft"])
    g = contours.generalise(gp, "raw", 16, cfg, src_id="test", src_date="2026-01-01", min_ring_px=0)
    assert len(g) > 10
    assert (g["ele_ft"] % 40 == 0).all()
    assert (g["index"] == (g["ele_ft"] % 200 == 0)).all()
    assert np.allclose(g["ele_m"], g["ele_ft"] * 0.3048, atol=0.006)
    gi = contours.generalise(gp, "raw", 16, cfg, index_only=True, min_ring_px=0)
    assert len(gi) > 0 and (gi["ele_ft"] % 200 == 0).all()


def test_generalise_chunked_equals_one_read(tmp_path):
    """generalise reads in chunks (memory on the salish-cascades z14 layer); the result must not depend on the chunk."""
    import shapely
    cfg = build.config(GY)["contours"]
    ft = contours.smooth_to_feet(_cone_dem(tmp_path), tmp_path / "ft.tif", 0)
    gp = tmp_path / "c.gpkg"
    contours.trace(ft, gp, "raw", cfg["interval_ft"])
    clip = shapely.box(-12_300_000, 5_449_000 - 1_000, -12_299_000, 5_450_000)   # cuts the cone's rings
    one = contours.generalise(gp, "raw", 16, cfg, clip=clip, min_ring_px=0, chunk=10 ** 9)
    for chunk in (1, 3):
        part = contours.generalise(gp, "raw", 16, cfg, clip=clip, min_ring_px=0, chunk=chunk)
        assert len(part) == len(one) > 5
        assert part.drop(columns="geometry").equals(one.drop(columns="geometry"))
        assert all(a.equals_exact(b, 0) for a, b in zip(part.geometry, one.geometry))
    gi = contours.generalise(gp, "raw", 16, cfg, index_only=True, min_ring_px=0, chunk=2)
    assert (gi["ele_ft"] % 200 == 0).all() and len(gi) == len(
        contours.generalise(gp, "raw", 16, cfg, index_only=True, min_ring_px=0))


def test_sf_contours_one_foot(tmp_path):
    cfg = build.config(SF)["contours"]
    assert cfg["interval_ft"] == 1 and cfg["index_ft"] == 5
    ft = contours.smooth_to_feet(_cone_dem(tmp_path, peak_ft=12), tmp_path / "ft.tif", 0)
    contours.trace(ft, tmp_path / "c.gpkg", "raw", 1)
    g = contours.generalise(tmp_path / "c.gpkg", "raw", 18, cfg, min_ring_px=0)
    v = sorted(set(g["ele_ft"].tolist()))
    assert v == list(range(v[0], v[-1] + 1)) and len(v) >= 10


def test_style_fragment_contract():
    frag = json.loads(FRAG.read_text(encoding="utf-8"))
    assert frag["group"] == "terrain"
    for sid, s in frag["sources"].items():
        assert s["url"] == f"pmtiles://{{PACK}}/tiles/{sid}.pmtiles"
    ids = set()
    for lyr in frag["layers"]:
        ids.add(lyr["id"])
        md = lyr["metadata"]
        assert isinstance(md["gisnav:order"], (int, float)) and md["gisnav:group"]
        assert md["gisnav:display"] in ("base", "standard", "full")
        assert lyr["source"] in frag["sources"]
        font = lyr.get("layout", {}).get("text-font")
        if font is not None:
            assert isinstance(font, list) and len(font) == 1 and font[0] in (
                "Open Sans Regular", "Open Sans Semibold", "Open Sans Italic")
    assert set(frag["night"]) <= ids


# ---------------------------------------------------------------- slow: built outputs

def _tiles(region):
    return paths.PACKS / region / "tiles"


TERRAIN_LAYERS = ["hillshade", "contours", "terrain-rgb", "slope", "topobathy", "lake-bathy"]


@pytest.mark.slow
@pytest.mark.parametrize("region", [GY, SF])
def test_pmtiles_bounds_inside_region(region):
    box = regions.get(region).box
    found = 0
    for name in TERRAIN_LAYERS:
        p = _tiles(region) / f"{name}.pmtiles"
        if not p.exists():
            continue
        found += 1
        h = raster.read_pmtiles_header(p)
        w, s, e, n = (h[k] / 1e7 for k in ("min_lon_e7", "min_lat_e7", "max_lon_e7", "max_lat_e7"))
        assert box.west - 1e-6 <= w < e <= box.east + 1e-6, name
        assert box.south - 1e-6 <= s < n <= box.north + 1e-6, name
    if not found:
        pytest.skip("no terrain layers built")


def _vector_features(p: Path, z: int, layer: str, bbox=None, limit=20000):
    from osgeo import gdal
    ds = gdal.OpenEx(str(p), gdal.OF_VECTOR, open_options=[f"ZOOM_LEVEL={z}"])
    lyr = ds.GetLayerByName(layer)
    if bbox:                                   # tiles are EPSG:3857
        from pyproj import Transformer
        t = Transformer.from_crs(4326, 3857, always_xy=True)
        (x0, x1), (y0, y1) = t.transform([bbox[0], bbox[2]], [bbox[1], bbox[3]])
        lyr.SetSpatialFilterRect(x0, y0, x1, y1)
    out = []
    for f in lyr:
        out.append({k: f.GetField(k) for k in ("ele_ft", "ele_m", "index")})
        if len(out) >= limit:
            break
    return out


@pytest.mark.slow
@pytest.mark.parametrize("region,interval,index,z,bbox", [
    (GY, 40, 200, 14, (-110.82, 43.70, -110.78, 43.76)),     # Grand Teton
    (GY, 40, 200, 12, (-110.9, 43.6, -110.6, 43.9)),
    (SF, 1, 5, 14, (-80.40, 25.45, -80.30, 25.55)),          # Homestead / Redland
])
def test_contour_tiles_interval(region, interval, index, z, bbox):
    p = _tiles(region) / "contours.pmtiles"
    if not p.exists():
        pytest.skip("contours not built")
    feats = _vector_features(p, z, "contours", bbox)
    assert len(feats) > 20
    for f in feats:
        assert f["ele_ft"] % interval == 0
        assert bool(f["index"]) == (f["ele_ft"] % index == 0)
        assert abs(f["ele_m"] - f["ele_ft"] * 0.3048) < 0.006


@pytest.mark.slow
def test_gy_index_only_below_full_zoom():
    p = _tiles(GY) / "contours.pmtiles"
    if not p.exists():
        pytest.skip("contours not built")
    full = build.config(GY)["contours"]["full_from_zoom"]
    feats = _vector_features(p, full - 1, "contours", (-111.0, 43.4, -110.5, 43.9))
    assert feats and all(f["ele_ft"] % 200 == 0 for f in feats)


@pytest.mark.slow
@pytest.mark.parametrize("layer,z", [("hillshade", 12), ("hillshade", 14)])
def test_sf_land_layers_off_open_water(layer, z):
    """Opaque hillshade pixels must not fall in open water = marine_clip minus seam minus land_clip.
    land_clip already reaches 200 m over water (the seam rule), so only rasterisation edges may leak."""
    import shapely
    from gisnav.terrain import masks
    p = _tiles(SF) / f"{layer}.pmtiles"
    if not p.exists() or not masks.ready():
        pytest.skip("SF hillshade or masks missing")
    marine = masks.load(SF, "marine_clip", 3857)
    seam = masks.load(SF, "seam", 3857)
    land = masks.load(SF, "land_clip", 3857)
    open_water = shapely.difference(shapely.difference(marine, seam), land)
    rng = np.random.default_rng(0)
    tiles = [t for t in raster.iter_pmtiles(p) if t[0] == z]
    assert tiles
    bad = tot = 0
    from gisnav.terrain.grid import ZoomGrid
    for zz, x, y, data in [tiles[i] for i in rng.choice(len(tiles), min(60, len(tiles)), replace=False)]:
        img = raster.decode(data)
        alpha = img[..., -1] > 0 if img.ndim == 3 and img.shape[2] in (2, 4) else np.ones(img.shape[:2], bool)
        g = ZoomGrid(z, x, y, 1, 1)
        ow = masks.rasterize(shapely.clip_by_rect(open_water, *g.bounds), g)
        bad += int((alpha & ow).sum())
        tot += int(alpha.sum())
    assert tot > 0
    assert bad / tot < 0.002, f"{bad} of {tot} opaque pixels over open water"


@pytest.mark.slow
def test_slope_tiles_use_only_band_colours():
    p = _tiles(GY) / "slope.pmtiles"
    if not p.exists():
        pytest.skip("slope not built")
    cols = {tuple(int(b["color"][i:i + 2], 16) for i in (1, 3, 5)) for b in build.config(GY)["slope_bands_deg"]}
    n = 0
    for z, x, y, data in raster.iter_pmtiles(p):
        if z != 13:
            continue
        img = raster.decode(data)
        if img.ndim == 2:          # palette PNG
            continue
        rgb = img[..., :3][img[..., 3] > 0]
        got = {tuple(c) for c in np.unique(rgb.reshape(-1, 3), axis=0)}
        assert got <= cols, got - cols
        n += 1
        if n >= 30:
            break
    assert n > 0
