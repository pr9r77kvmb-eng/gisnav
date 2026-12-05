"""OrbView-3 1 m imagery over the Andros east coast and Freeport (decision 0033): one optional layer.

Source: USGS EROS OrbView-3 archive (GeoEye, 2003-2007; public domain), Level 1B scenes downloaded by the
owner's EarthExplorer account into data/raw/usgs-orbview3/<entity>.ZIP (a GeoTIFF of raw 11-bit counts and its RPCs).
  imagery-orbview3   z15-17   panchromatic scenes (1 m), coloured from the Sentinel-2 composite
The multispectral scenes (4 m) of the same archive are registered and listed in the report but not drawn: at 4 m they
show little that the 10 m Sentinel-2 composite does not, and they bring haze and cloud shadow (0033).

Per scene:
1. Geometry: the scene's RPCs at height 0 (the banks are at sea level), then one shift in x and y that best matches
   the Sentinel-2 composite (the imagery-s2 TCI medians, 10 m): phase correlation of high-passed brightness in
   CHUNK-pixel windows at 10 m, the median of the windows with a clear peak (`register`). The windows' spread and the
   shift left after the correction are reported; a scene with too few windows keeps the RPC position (shift 0).
2. Colour: the Sentinel-2 colour of each place times the pan detail, pan / pan blurred to 10 m, limited to RATIO
   (smoothing-filter intensity modulation; Liu 2000). Brightness and hue stay those of the composite the layer lies
   on; only detail finer than 10 m comes from 2005. A cloud shadow in the scene therefore leaves no trace.
3. Cloud: the pan band sees blue to near infrared, so it is compared with the mean of the Sentinel-2 bands B02, B03,
   B04 and B08 (the 10 m reflectance medians of gisnav.sdb, same scenes as the composite), not with the picture:
   mangrove and drying flats are bright in both. The pan counts are put on that scale with a straight line fitted
   over the scene's water; a pixel is cloud where the line reads over CLOUD_ABS and more than CLOUD_DV above the
   Sentinel-2 value (bright where a cloud-free median is not), grown by CLOUD_GROW_M. Those pixels, land and water
   outside the imagery mask (decision 0021) are transparent. A scene outside the 10 m reflectance tiles is not drawn.

    python -m gisnav.imagery.orbview3 report     # footprints, shifts, cloud share
    python -m gisnav.imagery.orbview3 build      # the PMTiles file and the manifest part
"""
from __future__ import annotations

import json
import sys
import time
import warnings
import zipfile
from pathlib import Path

import numpy as np

from .. import paths
from . import tiles as T
from . import water as W

REGION = "bahamas"
SOURCE_ID = "usgs-orbview3"
LAYER = "imagery-orbview3"
ATTRIBUTION = "OrbView-3 imagery courtesy of USGS / GeoEye, public domain"
# (entity id, place); order = priority where scenes of one kind overlap. Kind is the id's 9th character (P or M).
SCENES = [
    ("3V051010P0000929251A520000100232M_001630392", "Andros east coast, Nicholls Town to Staniard Creek (2005-10-10)"),
    ("3V051010P0000929251A520002300462M_001630392", "Andros east coast, Staniard Creek to Fresh Creek (2005-10-10)"),
    ("3V051010P0000929251A520004600692M_001630392", "Andros east coast, Fresh Creek to Behring Point (2005-10-10)"),
    ("3V051010P0000929251A520006900922M_001630392", "Andros, North and Middle Bight (2005-10-10)"),
    ("3V051010P0000929251A520009201152M_001630392", "Andros, Mangrove Cay and South Bight (2005-10-10)"),
    ("3V050514P0000736791A520000100212M_001637579", "Grand Bahama, Freeport and Lucaya (2005-05-14)"),
    ("3V060328M0001145221A520000100072M_001658764", "Andros, Fresh Creek (2006-03-28)"),
    ("3V050909M0000904281A520001600222M_001659653", "Andros, north-west coast (2005-09-09)"),
    ("3V050909M0000904281A520004000462M_001659653", "Andros, Middle Bight west (2005-09-09)"),
    ("3V050909M0000904281A520004600522M_001659653", "Andros, Mangrove Cay west (2005-09-09)"),
    ("3V050909M0000904281A520006400702M_001659653", "Great Bahama Bank south of Andros (2005-09-09)"),
    ("3V061220M0001512741A520000700132M_001656563", "Great Abaco, the Marls (2006-12-20)"),
]
ZMAX, ZMIN = 17, 15
BLOCK_Z = 13
REG_M = 10.0               # registration and colour work at the Sentinel-2 pixel
CHUNK, STEP = 256, 128
MAX_SHIFT_PX = 40          # 400 m: far beyond the RPC error; a peak further out is noise
MIN_PEAK = 0.06            # phase-correlation peak (0..1) for a window to count
MIN_WINDOWS = 4
RATIO = (0.6, 1.8)
CLOUD_ABS, CLOUD_DV = 3000.0, 1200.0     # reflectance x 10000 of the Sentinel-2 pan equivalent
CLOUD_GROW_M = 150.0
QUALITY = W.QUALITY
# the scenes' TIFF tags trip a libtiff notice on every open (four samples, RGB photometric); the pixels read fine
warnings.filterwarnings("ignore", message=".*TIFFReadDirectory.*")


def kind(eid: str) -> str:
    return eid[8]


def raw() -> Path:
    return paths.raw(SOURCE_ID)


def workdir() -> Path:
    p = paths.work(REGION, "orbview3")
    p.mkdir(parents=True, exist_ok=True)
    return p


def available() -> list[tuple[str, str]]:
    return [(e, n) for e, n in SCENES if (raw() / f"{e}.ZIP").exists()]


def tif(eid: str) -> Path:
    """The scene's GeoTIFF, unpacked once beside its RPC and metadata files."""
    d = workdir() / "scenes" / eid
    hit = list(d.glob("*.tif"))
    if not hit:
        d.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(raw() / f"{eid}.ZIP") as z:
            z.extractall(d)
        hit = list(d.glob("*.tif"))
    return next(p for p in hit if "_" in p.stem and not p.stem.endswith(("_aoi", "_src")))


def _warp(eid: str, bounds, w: int, h: int, alg: str, shift=(0.0, 0.0)) -> np.ndarray:
    """Scene counts on a EPSG:3857 grid (bands, h, w) uint16, 0 = outside. `shift` (m) moves the scene on the map."""
    from osgeo import gdal
    gdal.UseExceptions()
    b = (bounds[0] - shift[0], bounds[1] - shift[1], bounds[2] - shift[0], bounds[3] - shift[1])
    ds = gdal.Warp("", str(tif(eid)), format="MEM", rpc=True, transformerOptions=["RPC_HEIGHT=0"], dstSRS="EPSG:3857",
                   outputBounds=b, width=w, height=h, resampleAlg=alg, dstNodata=0, errorThreshold=0.1)
    a = ds.ReadAsArray()
    return a[None] if a.ndim == 2 else a


def footprint(eid: str):
    """Scene outline on the map (EPSG:4326 polygon) from the RPCs at height 0."""
    import shapely
    from osgeo import gdal
    gdal.UseExceptions()
    ds = gdal.Open(str(tif(eid)))
    tr = gdal.Transformer(ds, None, ["METHOD=RPC", "RPC_HEIGHT=0"])
    w, h = ds.RasterXSize, ds.RasterYSize
    ring = [(x, 0) for x in np.linspace(0, w, 5)] + [(w, y) for y in np.linspace(0, h, 9)[1:]] \
        + [(x, h) for x in np.linspace(w, 0, 5)[1:]] + [(0, y) for y in np.linspace(h, 0, 9)[1:]]
    pts = [tr.TransformPoint(0, float(x), float(y), 0.0)[1][:2] for x, y in ring]
    return shapely.Polygon(pts)


# ---------------------------------------------------------------- the Sentinel-2 reference

_REF: dict = {}


def _medians() -> list[tuple[Path, object]]:
    if "med" not in _REF:
        from . import bahamas as B
        from . import s2
        p = s2.plan(cache_only=True, job=B.S2_JOB)
        # reverse code order, as the imagery-s2 build (bahamas.py): gdalwarp draws later sources on top, so the owner
        # of an overlap strip (first in code order) wins; forward order showed the neighbour's median there, e.g. its
        # cloud at 25.20-25.24 N, 78.97-79.01 W that imagery-s2 does not have
        files = [s2.median_path(c, B.S2_JOB) for c in sorted(p["tiles"], reverse=True)]
        files = [f for f in files if f.exists()]
        _REF["med"] = list(zip(files, s2.median_bounds(files)))
    return _REF["med"]


def reference(bounds, w: int, h: int) -> np.ndarray:
    """Sentinel-2 composite (the pack's imagery-s2 picture) on the grid: (h, w, 4) uint8 RGBA, alpha 0 = no data."""
    import shapely
    from osgeo import gdal
    gdal.UseExceptions()
    bb = shapely.box(*bounds)
    src = [str(f) for f, e in _medians() if e.intersects(bb)]
    if not src:
        return np.zeros((h, w, 4), np.uint8)
    ds = gdal.Warp("", src, format="MEM", dstSRS="EPSG:3857", outputBounds=bounds, width=w, height=h,
                   resampleAlg="cubic", srcAlpha=True, dstAlpha=True)
    return np.moveaxis(ds.ReadAsArray(), 0, -1)


def _mask3857():
    if "mask" not in _REF:
        from . import bahamas as B
        _REF["mask"] = W.Pieces(W.to3857(B.masks(cache_only=True)["s2"]))
    return _REF["mask"]


def luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., :3].astype(np.float32).mean(axis=-1)


def reference_pan(bounds, w: int, h: int) -> np.ndarray:
    """Sentinel-2 pan equivalent on the grid: mean of the B02 B03 B04 B08 reflectance medians (x 10000), float32,
    NaN = no data. From sdb/refl10 (the tiles of gisnav.sdb.refl.P10M)."""
    import shapely
    from osgeo import gdal
    from ..sdb import refl
    gdal.UseExceptions()
    if "refl" not in _REF:
        import rasterio
        from rasterio.warp import transform_bounds
        _REF["refl"] = []
        for f in sorted(refl.workdir(10).glob("*.tif"), reverse=True):      # owner of an overlap on top, as above
            if not f.stem.endswith(".tmp"):
                with rasterio.open(f) as ds:
                    _REF["refl"].append((f, shapely.box(*transform_bounds(ds.crs, 3857, *ds.bounds, densify_pts=21))))
    bb = shapely.box(*bounds)
    src = [str(f) for f, e in _REF["refl"] if e.intersects(bb)]
    if not src:
        return np.full((h, w), np.nan, np.float32)
    ds = gdal.Warp("", src, format="MEM", dstSRS="EPSG:3857", outputBounds=bounds, width=w, height=h,
                   resampleAlg="bilinear", srcNodata=0, dstNodata=0, srcBands=[1, 2, 3, 4])
    a = ds.ReadAsArray().astype(np.float32)
    return np.where((a > 0).all(axis=0), a.mean(axis=0), np.nan)


# ---------------------------------------------------------------- registration

def phase_shift(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    """(dx, dy, peak): b is a moved by (dx, dy) pixels (x to the right, y down); peak 0..1 is the correlation
    strength. Sub-pixel by a parabola through the peak. Both arrays the same shape, already high-passed."""
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1])).astype(np.float32)
    fa, fb = np.fft.rfft2(a * win), np.fft.rfft2(b * win)
    r = fb * np.conj(fa)
    c = np.fft.irfft2(r / np.maximum(np.abs(r), 1e-9), s=a.shape)
    m = MAX_SHIFT_PX
    c = np.fft.fftshift(c)
    cy, cx = a.shape[0] // 2, a.shape[1] // 2
    sub = c[cy - m:cy + m + 1, cx - m:cx + m + 1]
    iy, ix = np.unravel_index(int(sub.argmax()), sub.shape)
    peak = float(sub[iy, ix])

    def refine(v0, v1, v2):
        d = v0 - 2 * v1 + v2
        return 0.0 if abs(d) < 1e-12 else 0.5 * (v0 - v2) / d

    oy = refine(sub[iy - 1, ix], peak, sub[iy + 1, ix]) if 0 < iy < 2 * m else 0.0
    ox = refine(sub[iy, ix - 1], peak, sub[iy, ix + 1]) if 0 < ix < 2 * m else 0.0
    return ix - m + ox, iy - m + oy, peak


def _highpass(a: np.ndarray, ok: np.ndarray, ndi=None) -> np.ndarray:
    """ndi: a namespace with gaussian_filter (gisnav.gpu.ndimage(), for the composite); scipy.ndimage by default."""
    from scipy.ndimage import gaussian_filter
    if ndi is not None:
        gaussian_filter = ndi.gaussian_filter
    f = np.where(ok, a, 0).astype(np.float32)
    w = gaussian_filter(ok.astype(np.float32), 6)
    hp = np.where(ok, f - gaussian_filter(f, 6) / np.maximum(w, 1e-3), 0)
    s = hp[ok].std() if ok.any() else 1.0
    return np.clip(hp / max(float(s), 1e-6), -4, 4)          # clouds and whitecaps must not own the correlation


def grid10(eid: str):
    """The scene's box on a 10 m grid: (bounds 3857, w, h)."""
    import geopandas as gpd
    fp = gpd.GeoSeries([footprint(eid)], crs=4326).to_crs(3857).iloc[0]
    lat = footprint(eid).centroid.y
    r = REG_M / np.cos(np.radians(lat))
    x0, y0, x1, y1 = fp.bounds
    w, h = int(np.ceil((x1 - x0) / r)), int(np.ceil((y1 - y0) / r))
    return (x0, y1 - h * r, x0 + w * r, y1), w, h


def scene10(eid: str, shift=(0.0, 0.0)):
    """Scene brightness (visible bands' mean, or the pan band), the reference RGBA and the common valid mask at 10 m."""
    b, w, h = grid10(eid)
    ov = _warp(eid, b, w, h, "average", shift).astype(np.float32)
    ref = reference(b, w, h)
    ok = (ov > 0).all(axis=0) & (ref[..., 3] == 255)
    return ov, ref, ok, b


def register(eid: str, shift=(0.0, 0.0)) -> dict:
    """Shift (m, EPSG:3857 x east, y north) that moves the scene onto the Sentinel-2 composite, from windows."""
    ov, ref, ok, b = scene10(eid, shift)
    r = float(b[2] - b[0]) / ov.shape[2]
    a = _highpass(ov[:3].mean(axis=0) if ov.shape[0] > 1 else ov[0], ok)
    g = _highpass(luma(ref), ok)
    rows = []
    for y in range(0, a.shape[0] - CHUNK + 1, STEP):
        for x in range(0, a.shape[1] - CHUNK + 1, STEP):
            k = ok[y:y + CHUNK, x:x + CHUNK]
            if k.mean() < 0.6:
                continue
            dx, dy, pk = phase_shift(a[y:y + CHUNK, x:x + CHUNK], g[y:y + CHUNK, x:x + CHUNK])
            if pk >= MIN_PEAK and max(abs(dx), abs(dy)) < MAX_SHIFT_PX - 1:
                rows.append((y, dx, dy, pk))
    out = {"windows": len(rows), "px_m": round(float(r), 2)}
    if len(rows) < MIN_WINDOWS:
        return {**out, "dx_m": 0.0, "dy_m": 0.0, "registered": False}
    v = np.array(rows)
    dx, dy = float(np.median(v[:, 1])), float(np.median(v[:, 2]))
    # the reference is the scene moved by (dx, dy) pixels (y down): move the scene the same way; map y is up
    return {**out, "dx_m": round(dx * r, 1), "dy_m": round(-dy * r, 1), "registered": True,
            "spread_m": [round(float(np.median(np.abs(v[:, 1] - dx))) * r, 1),
                         round(float(np.median(np.abs(v[:, 2] - dy))) * r, 1)],
            "peak": round(float(np.median(v[:, 3])), 3)}


# ---------------------------------------------------------------- colour

def line_fit(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """y = a x + c by least squares on the 2nd-90th percentile of x (cloud is the bright tail)."""
    lo, hi = np.percentile(x, [2, 90])
    k = (x >= lo) & (x <= hi)
    a, c = np.polyfit(x[k], y[k], 1)
    return float(a), float(c)


def cloud_test(pan: np.ndarray, s2pan: np.ndarray, lin) -> np.ndarray:
    """pan counts, Sentinel-2 pan equivalent (NaN = none: never cloud), lin = the counts -> reflectance line."""
    v = lin[0] * pan + lin[1]
    with np.errstate(invalid="ignore"):
        return (v > CLOUD_ABS) & (v - s2pan > CLOUD_DV)


def grow(m: np.ndarray, r_px: int) -> np.ndarray:
    """Mask grown by a disc of r_px pixels."""
    from scipy.ndimage import maximum_filter
    yy, xx = np.mgrid[-r_px:r_px + 1, -r_px:r_px + 1]
    return maximum_filter(m.astype(np.uint8), footprint=(xx * xx + yy * yy <= r_px * r_px)).astype(bool)


def calibrate(eid: str, shift) -> dict:
    """The line pan counts -> Sentinel-2 pan-equivalent reflectance over the scene's clear water, for the cloud test."""
    ov, ref, ok, b = scene10(eid, shift)
    n = ov.shape[1:]
    s2pan = reference_pan(b, n[1], n[0])
    ok = ok & _water(b, n) & np.isfinite(s2pan)
    vis = ov[:3].mean(axis=0) if ov.shape[0] > 1 else ov[0]
    use = ok
    for _ in range(3):                                   # refit without the cloud of the pass before
        if use.sum() < 5000:
            return {"ok": False, "clear_px": int(use.sum())}
        lin = line_fit(vis[use], s2pan[use])
        cloud = grow(cloud_test(vis, s2pan, lin) & ok, int(round(CLOUD_GROW_M / REG_M)))
        use = ok & ~cloud
    return {"ok": True, "clear_px": int(use.sum()), "cloud_share": round(float((cloud & ok).sum() / max(1, ok.sum())), 4),
            "lin": list(lin), "dark": float(np.percentile(vis[use], 0.5))}


def _water(bounds, shape) -> np.ndarray:
    """Imagery-water mask (decision 0021) on a grid, bool."""
    import shapely
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    g = _mask3857().geom.intersection(shapely.box(*bounds))
    if g.is_empty:
        return np.zeros(shape, bool)
    return rasterize([(g, 1)], out_shape=shape, transform=from_bounds(*bounds, shape[1], shape[0]), fill=0,
                     dtype="uint8").astype(bool)


def colour(ov: np.ndarray, ref: np.ndarray, s2pan: np.ndarray, cal: dict, px_m: float) -> tuple[np.ndarray, np.ndarray]:
    """(rgb uint8 (h, w, 3), cloud bool) of one pan scene on a block grid. ov (1, h, w) counts, ref RGBA of the block,
    s2pan the Sentinel-2 pan equivalent at about 10 m (any shape covering the block)."""
    from scipy.ndimage import gaussian_filter, zoom
    sig = max(0.5, REG_M / 2.0 / px_m)                    # blur to about the Sentinel-2 pixel
    pan = ov[0].astype(np.float32) - cal["dark"]
    low = gaussian_filter(pan, sig)
    ratio = np.clip(np.maximum(pan, 1.0) / np.maximum(low, 1.0), *RATIO)
    rgb = ref[..., :3].astype(np.float32) * ratio[..., None]
    vis = ov[0].astype(np.float32)
    # cloud at about 10 m, then grown; cheap on a reduced grid
    f = max(1, int(round(REG_M / px_m)))
    h, w = vis.shape[0] // f * f, vis.shape[1] // f * f
    small = lambda a: a[:h, :w].reshape(h // f, f, w // f, f).mean(axis=(1, 3))      # noqa: E731
    sv = small(vis)
    sp = zoom(np.nan_to_num(s2pan, nan=1e9), (sv.shape[0] / s2pan.shape[0], sv.shape[1] / s2pan.shape[1]), order=0)
    c = grow(cloud_test(sv, sp, cal["lin"]), max(1, int(round(CLOUD_GROW_M / REG_M))))
    cloud = np.zeros(vis.shape, bool)
    cloud[:h, :w] = zoom(c.astype(np.uint8), f, order=0).astype(bool)
    return np.clip(np.rint(rgb), 0, 255).astype(np.uint8), cloud


# ---------------------------------------------------------------- tiles

def scene_table(log=print) -> dict:
    """Per scene: footprint, shift, residual after the shift, colour tables. Cached in orbview3/scenes.json."""
    f = workdir() / "scenes.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    out = {}
    for eid, place in available():
        if eid in old:
            out[eid] = old[eid]
            continue
        t0 = time.time()
        reg = register(eid)
        shift = (reg["dx_m"], reg["dy_m"])
        left = register(eid, shift) if reg["registered"] else None
        cal = calibrate(eid, shift)
        out[eid] = {"place": place, "kind": kind(eid), "footprint": footprint(eid).wkt, "register": reg,
                    "residual": left and {k: left[k] for k in ("dx_m", "dy_m", "windows")}, "cal": cal}
        log(f"  {eid} {place}: shift {shift} m from {reg['windows']} windows, spread {reg.get('spread_m')}, "
            f"left {left and (left['dx_m'], left['dy_m'])}; clear px {cal.get('clear_px')}, cloud "
            f"{cal.get('cloud_share')}, {time.time() - t0:.0f}s")
        f.write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    f.write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    return out


def drawn(row: dict) -> bool:
    return row["kind"] == "P" and bool(row["cal"].get("ok"))


def render_block(x: int, y: int, table: dict) -> np.ndarray | None:
    """RGBA of block (x, y at BLOCK_Z) at ZMAX resolution from the pan scenes, first listed on top."""
    import shapely
    from shapely import wkt
    b = T.tile_bounds_3857(BLOCK_Z, x, y)
    bb4326 = shapely.box(*T.tile_lonlat_bbox(BLOCK_Z, x, y))
    n = 256 << (ZMAX - BLOCK_Z)
    out = np.zeros((n, n, 4), np.uint8)
    ref = wat = s2pan = None
    px = (b[2] - b[0]) / n * np.cos(np.radians(bb4326.centroid.y))
    for eid, row in table.items():
        if not drawn(row) or not wkt.loads(row["footprint"]).intersects(bb4326):
            continue
        ov = _warp(eid, b, n, n, "cubic", (row["register"]["dx_m"], row["register"]["dy_m"]))
        valid = (ov > 0).all(axis=0)
        if not valid.any():
            continue
        if ref is None:
            ref = reference(b, n, n)
            wat = W.mask_alpha(_mask3857().at(x, y, BLOCK_Z), b, n, ss=1)
            s2pan = reference_pan(b, n // 8, n // 8)
        rgb, cloud = colour(ov, ref, s2pan, row["cal"], px)
        a = np.where(valid & ~cloud & (ref[..., 3] == 255), wat, 0).astype(np.uint8)
        put = (out[..., 3] == 0) & (a > 0)
        out[put, :3] = rgb[put]
        out[..., 3][put] = a[put]
    return out if out[..., 3].any() else None


def blocks(table: dict) -> list[tuple[int, int]]:
    from shapely import wkt
    out = set()
    for row in table.values():
        if drawn(row):
            out |= set(W.blocks(wkt.loads(row["footprint"]), BLOCK_Z))
    return sorted(out)


def _block_job(arg):
    x, y, table = arg
    arr = render_block(x, y, table)
    if arr is None:
        return {}, 0.0
    z = ZMAX
    lv = T.cut_tiles(arr, x << (z - BLOCK_Z), y << (z - BLOCK_Z))
    km2 = sum(float(t[..., 3].sum()) / 255 / 65536 * T.tile_area_km2(z, ty) for (tx, ty), t in lv.items())
    blobs = {}
    while True:
        blobs.update({(z, tx, ty): W.encode(t, QUALITY) for (tx, ty), t in lv.items()})
        if z == ZMIN:
            break
        lv, z = T.reduce_level(lv), z - 1
    return blobs, km2


def source_entry(table: dict) -> dict:
    days = sorted({f"20{e[2:4]}-{e[4:6]}-{e[6:8]}" for e in table})
    return {"id": SOURCE_ID, "name": "USGS EROS OrbView-3 archive (GeoEye), Level 1B, via EarthExplorer",
            "url": "https://earthexplorer.usgs.gov/",
            "licence": f"Public domain (USGS archive, released without restriction). Credit: {ATTRIBUTION}",
            "edition": f"{len(table)} scenes, {days[0]} to {days[-1]}", "edition_date": days[-1],
            "retrieved": W.stamp()[:10]}


def build(log=print, workers: int = 6) -> dict:
    import concurrent.futures as cf
    import shapely
    from shapely import wkt
    from ..regions import get
    from . import bahamas as B
    from . import s2
    t0 = time.time()
    table = scene_table(log)
    rows = {e: r for e, r in table.items() if drawn(r)}
    bl = blocks(table)
    out = paths.pack(REGION) / "tiles" / f"{LAYER}.pmtiles"
    blobs, km2 = {}, 0.0
    with cf.ProcessPoolExecutor(max(1, min(workers, len(bl)))) as ex:
        for i, (bb, a) in enumerate(ex.map(_block_job, [(x, y, table) for x, y in bl])):
            blobs.update(bb)
            km2 += a
            if i % 20 == 0:
                log(f"  {LAYER}: block {i + 1}/{len(bl)}, {len(blobs):,} tiles, {km2:,.0f} km2")
    if not blobs:
        out.unlink(missing_ok=True)
        return {}
    bounds = W.layer_bounds(get(REGION).box.bbox, shapely.union_all([wkt.loads(r["footprint"]) for r in rows.values()]))
    size = T.write_pmtiles(out, blobs, "WEBP", bounds, {"attribution": ATTRIBUTION, "name": LAYER,
                                                          "description": "OrbView-3 1 m panchromatic imagery, "
                                                                         "coloured from Sentinel-2"})
    res = {"scenes": len(rows), "blocks": len(bl), "tiles": len(blobs), "km2_clear_water": round(km2, 1),
           "bytes": size, "zooms": [ZMIN, ZMAX], "seconds": round(time.time() - t0, 1)}
    layer = {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "raster", "encoding": "webp", "minzoom": ZMIN,
             "maxzoom": ZMAX, "bounds": bounds, "sources": [SOURCE_ID, "sentinel-2"], "optional": True,
             "description": f"OrbView-3 imagery over water to 18 m and 800 m past that line (0045) (panchromatic, 1 m, coloured from the Sentinel-2 "
                            f"composite), {len(rows)} scenes of 2005: {'; '.join(r['place'] for r in rows.values())}. "
                            f"WebP q{QUALITY} with alpha outside the water and over cloud, z{ZMIN}-{ZMAX}.",
             "notes": f"{km2:,.1f} km2 of clear water imaged. Placed with the scenes' RPCs at sea level and one shift "
                      "per scene onto the Sentinel-2 composite; colour and brightness are the composite's, detail "
                      "finer than 10 m is the 2005 scene's (decision 0033). Sand bores and channels have moved since."}
    part = {"layers": [layer],
            "sources": [source_entry(rows), s2.source_entry(s2.plan(cache_only=True, job=B.S2_JOB))]}
    (workdir() / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    (workdir() / "build-report.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="\n")
    log(f"  {LAYER}: {res}")
    return res


def main(argv=None) -> int:
    def log(*a):
        print(*a, flush=True)
    step = (argv or sys.argv[1:] or ["report"])[0]
    if step == "report":
        for e, r in scene_table(log).items():
            log(e, r["place"], r["register"], r["residual"], r["cal"])
    elif step == "build":
        log(json.dumps(build(log), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
