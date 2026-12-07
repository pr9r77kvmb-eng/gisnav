"""Vegetation and wet ground for the land packs (decision 0030, docs/vegetation-schema.md).

Cover (woodland, closed woodland, shrubland) comes from 30 m rasters on one EPSG:5070 grid: Tree Canopy Cover (USFS)
for woodland and its density; LANDFIRE Existing Vegetation Cover (EVC) for dense shrubland (shrub cover >= 30 %;
sparse desert shrub stays white, as on the classic quads) and for water and ice. Each class is a 0/1 mask. Masks are
nested (closed woodland inside woodland inside shrubland-or-woodland), so the style draws them bottom-up with opaque
fills and adjacent classes never leave slivers. Each mask is Gaussian-blurred and its 0.5 contour is taken with
gdal_contour (sub-pixel, interpolated edges instead of 30 m stair steps); polygons and holes under the minimum mapping
unit are dropped.

Wetlands come from the National Wetlands Inventory (vector): Cowardin codes map to marsh, wooded marsh and mangrove,
with a `submerged` flag from the water regime.
"""
from __future__ import annotations

import re
import subprocess
import time
import urllib.request
import zipfile
from functools import lru_cache
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import yaml

from .. import fetch, paths

CFG_PATH = paths.REPO / "src" / "gisnav" / "config" / "vegetation.yaml"
CRS = 5070
GRID_ORIGIN = (-2415585.0, 3314805.0)   # NLCD / TCC / LANDFIRE CONUS 30 m grid (a pixel's upper left corner)
RES = 30.0
COVER_CLASSES = ["shrubland", "woodland", "woodland_closed"]   # drawn in this order; closed lies inside woodland
WETLAND_CLASSES = ["marsh", "wooded_marsh", "mangrove"]
EVC_NODATA = -9999


@lru_cache(maxsize=1)
def cfg() -> dict:
    return yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ inputs
def _unzip_member(z: Path, pattern: str) -> Path | str:
    """The first zip member whose name matches pattern: a /vsizip/ path when it is stored uncompressed (TCC, read in
    place), else extracted next to the zip once."""
    with zipfile.ZipFile(z) as zf:
        names = [n for n in zf.namelist() if re.search(pattern, n) and ".." not in n]
        if not names:
            raise FileNotFoundError(f"no member matching {pattern} in {z}")
        if zf.getinfo(names[0]).compress_type == zipfile.ZIP_STORED:
            return f"/vsizip/{z}/{names[0]}"
        out = z.parent / Path(names[0]).name
        if not out.exists() or out.stat().st_size != zf.getinfo(names[0]).file_size:
            tmp = out.with_suffix(out.suffix + ".part")
            with zf.open(names[0]) as src, open(tmp, "wb") as dst:
                while chunk := src.read(1 << 24):
                    dst.write(chunk)
            tmp.replace(out)
    return out


def tcc_tif(region: str | None = None) -> Path | str:
    s = cfg()["sources"]["usfs-tcc"]
    return _unzip_member(fetch.fetch(s["url"], "usfs-tcc", region=region, timeout=7200), r"\.tif$")


def evc_path(x0: float, y1: float, wpx: int, hpx: int) -> Path:
    return paths.raw("landfire-evc") / f"{cfg()['sources']['landfire-evc']['product']}_{int(x0)}_{int(y1)}_{wpx}x{hpx}.tif"


def evc_tif(x0: float, y1: float, wpx: int, hpx: int, region: str | None = None, chunk: int = 4096) -> Path:
    """LANDFIRE EVC for exactly this grid window, exported from the keyless image service in chunks (nearest
    neighbour on the service's own 30 m grid, which this grid shares) and cached by window."""
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.windows import Window
    s = cfg()["sources"]["landfire-evc"]
    out = evc_path(x0, y1, wpx, hpx)
    if out.exists():
        return out
    tmp = out.with_name(out.stem + ".part.tif")
    prof = dict(driver="GTiff", width=wpx, height=hpx, count=1, dtype="int16", crs=f"EPSG:{CRS}", nodata=EVC_NODATA,
                transform=from_origin(x0, y1, RES, RES), compress="deflate", tiled=True, blockxsize=512,
                blockysize=512)
    with rasterio.open(tmp, "w", **prof) as dst:
        for r0 in range(0, hpx, chunk):
            for c0 in range(0, wpx, chunk):
                w, h = min(chunk, wpx - c0), min(chunk, hpx - r0)
                bx0, by1 = x0 + c0 * RES, y1 - r0 * RES
                url = (f"{s['url']}/exportImage?bbox={bx0},{by1 - h * RES},{bx0 + w * RES},{by1}&bboxSR={CRS}"
                       f"&imageSR={CRS}&size={w},{h}&format=tiff&pixelType=S16&noData={EVC_NODATA}"
                       f"&interpolation=RSP_NearestNeighbor&f=image")
                data = _get_tiff(url)
                fetch.log_download("landfire-evc", url, len(data), "rest-query", region, f"EVC chunk {w}x{h}")
                with rasterio.MemoryFile(data) as mf, mf.open() as src:
                    a = src.read(1)
                    t = src.transform
                if a.shape != (h, w) or abs(t.c - bx0) > 1 or abs(t.f - by1) > 1:
                    raise RuntimeError(f"LANDFIRE export off grid: {t} for {bx0},{by1} {w}x{h}")
                dst.write(a.astype("int16"), 1, window=Window(c0, r0, w, h))
    tmp.replace(out)
    return out


def _get_tiff(url: str, tries: int = 5) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": fetch.UA})
            with urllib.request.urlopen(req, timeout=600) as r:
                data = r.read()
            if data[:2] in (b"II", b"MM"):
                return data
            raise OSError(f"not a TIFF: {data[:200]!r}")
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))
    raise AssertionError("unreachable")


def nwi_zip(state: str, region: str | None = None) -> Path:
    s = cfg()["sources"]["fws-nwi"]
    url = s["url"].format(state=state)
    z = fetch.fetch(url, "fws-nwi", region=region, timeout=7200)
    remember_edition(z, url)
    return z


def remember_edition(path: Path, url: str) -> None:
    """Keep the server's Last-Modified date of a cached download in <file>.edition (NWI state files are re-issued
    without a version number; that date is their edition)."""
    import email.utils
    side = path.with_name(path.name + ".edition")
    if side.exists():
        return
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": fetch.UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            lm = r.headers.get("Last-Modified")
        if lm:
            side.write_text(email.utils.parsedate_to_datetime(lm).date().isoformat(), encoding="utf-8")
    except OSError:
        pass


def edition_of(path: Path) -> str | None:
    side = path.with_name(path.name + ".edition")
    return side.read_text(encoding="utf-8").strip() if side.exists() else None


def grid(bbox: list[float], margin_m: float) -> tuple[float, float, int, int]:
    """(x0, y1, width, height) of the 30 m EPSG:5070 grid (GRID_ORIGIN-aligned) covering bbox (lon/lat) + margin."""
    from pyproj import Transformer
    t = Transformer.from_crs(4326, CRS, always_xy=True)
    w, s, e, n = bbox
    lons = np.concatenate([np.linspace(w, e, 50), np.full(50, e), np.linspace(e, w, 50), np.full(50, w)])
    lats = np.concatenate([np.full(50, s), np.linspace(s, n, 50), np.full(50, n), np.linspace(n, s, 50)])
    xs, ys = t.transform(lons, lats)
    ox, oy = GRID_ORIGIN
    x0 = ox + np.floor((min(xs) - margin_m - ox) / RES) * RES
    x1 = ox + np.ceil((max(xs) + margin_m - ox) / RES) * RES
    y1 = oy - np.floor((oy - (max(ys) + margin_m)) / RES) * RES
    y0 = oy - np.ceil((oy - (min(ys) - margin_m)) / RES) * RES
    return float(x0), float(y1), int(round((x1 - x0) / RES)), int(round((y1 - y0) / RES))


def read_rasters(bbox: list[float], region: str | None = None, evc: Path | None = None, tcc: Path | None = None):
    """LANDFIRE EVC code (int16, EVC_NODATA = no data) and tree canopy percent (uint8, 255 = no data) on the same
    30 m EPSG:5070 grid, plus the grid transform."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT
    from rasterio.windows import from_bounds
    x0, y1, wpx, hpx = grid(bbox, cfg()["smooth"]["margin_m"])
    transform = from_origin(x0, y1, RES, RES)
    with rasterio.open(evc or evc_tif(x0, y1, wpx, hpx, region)) as src:
        win = from_bounds(x0, y1 - hpx * RES, x0 + wpx * RES, y1, src.transform).round_offsets().round_lengths()
        ev = src.read(1, window=win, boundless=True, fill_value=EVC_NODATA)
    # TCC is on the same 30 m Albers grid but in a WGS 84 datum Albers CRS (sub-metre shift): warp onto EPSG:5070.
    with rasterio.open(tcc or tcc_tif(region)) as src:
        nod = src.nodata if src.nodata is not None else 255
        with WarpedVRT(src, crs=f"EPSG:{CRS}", transform=transform, width=wpx, height=hpx,
                       resampling=Resampling.bilinear, src_nodata=nod, nodata=255) as vrt:
            cc = vrt.read(1)
    cc = np.where(cc > 100, 255, cc).astype(np.uint8)
    return ev, cc, transform


# ------------------------------------------------------------------ WorldCover fallback (decision 0040 D6)
def worldcover_tiles(region: str | None) -> list[Path]:
    """The region's WorldCover tiles (cached downloads); [] for regions without the fallback."""
    names = (cfg().get("worldcover", {}).get("tiles") or {}).get(region) or []
    url = cfg()["sources"]["esa-worldcover"]["url"]
    return [fetch.fetch(url.format(tile=t), "esa-worldcover", region=region, timeout=3600) for t in names]


def worldcover_shares(tiles: list, transform, shape: tuple[int, int], rows: slice | None = None,
                      classes: tuple[int, ...] = (10, 50)) -> dict[int, np.ndarray]:
    """Share (0-1, float32) of the 10 m WorldCover pixels of each class in each 30 m cell of the vegetation grid
    (transform, shape), for the grid rows `rows`. Each tile is warped (nearest) onto the grid at a third of its
    pixel size, then counted 3 x 3. Cells outside every tile read 0 for every class."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    r0, r1 = (rows.start or 0, rows.stop if rows.stop is not None else shape[0]) if rows else (0, shape[0])
    h, w = r1 - r0, shape[1]
    from affine import Affine
    t10 = transform @ Affine.translation(0, r0) @ Affine.scale(1 / 3)
    lab = np.zeros((3 * h, 3 * w), np.uint8)
    for tif in tiles:
        with rasterio.open(tif) as src:
            with WarpedVRT(src, crs=f"EPSG:{CRS}", transform=t10, width=3 * w, height=3 * h,
                           resampling=Resampling.nearest, src_nodata=src.nodata if src.nodata is not None else 0,
                           nodata=0) as vrt:
                a = vrt.read(1)
        lab = np.where(lab == 0, a, lab)
    blocks = lab.reshape(h, 3, w, 3)
    return {k: (blocks == k).sum(axis=(1, 3), dtype=np.uint8).astype(np.float32) / 9 for k in classes}


def worldcover_wood(tiles: list, transform, shape: tuple[int, int], where: np.ndarray | None = None,
                    chunk: int = 512) -> np.ndarray:
    """Boolean woodland on the vegetation grid from WorldCover: tree share >= min_share and built-up share below
    builtup_max_share. Computed in row chunks, only for chunks where `where` (TCC no data) has any cell."""
    c = cfg()["worldcover"]
    out = np.zeros(shape, bool)
    for r0 in range(0, shape[0], chunk):
        rs = slice(r0, min(r0 + chunk, shape[0]))
        if where is not None and not where[rs].any():
            continue
        sh = worldcover_shares(tiles, transform, shape, rs, (c["tree_class"], c["builtup_class"]))
        out[rs] = (sh[c["tree_class"]] >= c["min_share"]) & (sh[c["builtup_class"]] < c["builtup_max_share"])
    return out if where is None else out & where


# ------------------------------------------------------------------ classes
def cover_masks(evc: np.ndarray, cc: np.ndarray, c: dict | None = None,
                fallback_wood: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """0/1 masks: woodland, woodland_closed (inside woodland) and shrubland (dense brush outside woodland).
    LANDFIRE EVC codes: 2xx = shrub lifeform with xx % cover; 11 open water; 12 snow/ice; 13-15 and 22-24
    developed (trees in built-up areas are left out, as on the quads). EVC no-data blocks shrubland only; canopy
    no-data (255) blocks shrubland and native woodland.
    fallback_wood (decision 0040 D6): woodland from another source (WorldCover), used only where the canopy raster
    has no data (255), whatever EVC reads there (EVC is CONUS only; WorldCover has its own water and built-up
    classes); it never adds closed woodland or brush."""
    c = c or cfg()["classify"]
    water = np.isin(evc, c["no_veg_evc"])
    wood = ~water & ~np.isin(evc, c["no_woodland_evc"]) & (cc != 255) & (cc >= c["woodland_min_tcc"])
    if fallback_wood is not None:
        wood = wood | ((cc == 255) & fallback_wood)
    closed = wood & (cc != 255) & (cc >= c["closed_min_tcc"])     # no closed tone from the fallback (0040 D6)
    # no dense brush where the canopy raster has no data (outside CONUS; 0040 D6), although LANDFIRE EVC answers with
    # real classes over Canada (pg-run #79 finding 3)
    shrub = ~wood & (cc != 255) & (evc >= 200 + c["shrub_min_cover"]) & (evc < 300)
    return {"shrubland": shrub, "woodland": wood, "woodland_closed": closed}


_NWI = re.compile(r"^(?P<sys>[PELRM])(?P<sub>\d?)(?P<cls>[A-Z]{2})")
_MIXED = re.compile(r"^\d*/(?P<cls>[A-Z]{2})")


def nwi_class(code: str, c: dict | None = None, region: str | None = None) -> tuple[str | None, int]:
    """Cowardin code (NWI ATTRIBUTE) -> (symbol class or None, submerged 0/1). A mixed code takes its first
    vegetated class (PSS1/EM1C -> wooded marsh; PUB/EM1F -> marsh). Estuarine woody (E2FO, E2SS) is mangrove only
    in the regions listed under mangrove_regions (south-florida), else estuarine_woody (decision 0040 D6)."""
    c = c or cfg()["classify"]["nwi"]
    estuarine = "mangrove" if region in c.get("mangrove_regions", []) else c["estuarine_woody"]
    m = _NWI.match(code or "")
    if not m:
        return None, 0
    sys_, rest = m["sys"], code[m.end():]
    classes = [m["cls"]] + ([mx["cls"]] if (mx := _MIXED.match(rest)) else [])
    out = None
    for cls in classes:
        if cls in ("EM", "ML"):
            out = c["emergent"]
        elif cls in ("FO", "SS"):
            out = c["forested"] if sys_ in ("P", "L", "R") else estuarine
        if out:
            break
    if out is None:
        return None, 0
    rest = re.sub(r"^\d*(/([A-Z]{2})?\d*)?", "", rest)   # subclass, mixed class (PSS1/EM1C) or subclass (PFO2/3F)
    regime = rest[:1]
    return out, int(regime in c["submerged"])


def water_polygons(region: str | None, bbox: list[float]) -> gpd.GeoSeries:
    """Inland water areas (lakes, ponds, reservoirs, rivers) of the region's inland group, EPSG:5070. Empty when
    the inland group has not been built."""
    if not region:
        return gpd.GeoSeries([], crs=CRS)
    p = paths.DATA / "work" / region / "inland" / "inland_water.gpkg"
    if not p.exists():
        return gpd.GeoSeries([], crs=CRS)
    g = gpd.read_file(p, bbox=tuple(bbox), columns=["class"])
    return g.geometry.to_crs(CRS).make_valid()


def minus_water(geoms: gpd.GeoSeries, water: gpd.GeoSeries, mmu_m2: float) -> gpd.GeoSeries:
    """Cut water areas out of vegetation polygons (small ponds that the 1-acre hole rule filled, lake shores the
    blur crossed); pieces left under mmu_m2 are dropped."""
    if water.empty or geoms.empty:
        return geoms
    wv = polygon_parts(water.values)
    tree = shapely.STRtree(wv)
    out = []
    for gm in geoms.values:
        idx = tree.query(gm, predicate="intersects")
        if len(idx):
            gm = shapely.difference(gm, shapely.union_all(wv[idx]))
        for p in polygon_parts([gm]):
            if p.area >= mmu_m2:
                out.append(p)
    return gpd.GeoSeries(out, crs=geoms.crs)

# ------------------------------------------------------------------ polygons
def raster_sieve(mask: np.ndarray, min_px: int) -> np.ndarray:
    """Remove connected patches (8-connected) and fill holes smaller than min_px pixels: the minimum mapping unit,
    applied before tracing so that no step needs whole-region polygons."""
    from scipy.ndimage import label
    st = np.ones((3, 3), bool)
    lab, n = label(mask, structure=st)
    if n:
        keep = np.bincount(lab.ravel()) >= min_px
        keep[0] = False
        mask = keep[lab]
    lab, n = label(~mask, structure=st)
    if n:
        small = np.bincount(lab.ravel()) < min_px
        small[0] = False
        mask = mask | small[lab]
    return mask


def contour_polygons(mask: np.ndarray, transform, workdir: Path, name: str, s: dict | None = None):
    """Polygons of the 0.5 level of the blurred, raster-sieved mask (EPSG:5070), simplified. Returned in pieces cut
    at window seams (a region-wide forest is never one polygon; fills draw the pieces seamlessly)."""
    import rasterio
    from scipy.ndimage import gaussian_filter
    s = s or cfg()["smooth"]
    if not mask.any():
        return gpd.GeoSeries([], crs=CRS)
    mask = raster_sieve(mask, int(np.ceil(s["mmu_m2"] / (RES * RES))))
    f = gaussian_filter(mask.astype(np.float32), s["sigma_px"], mode="nearest")
    del mask
    # Pad with zeros so every polygon closes inside the grid (the margin keeps the box itself unaffected).
    f = np.pad(f, 1)
    tif = workdir / f"{name}-blur.tif"
    tif.unlink(missing_ok=True)
    t = transform @ transform.translation(-1, -1)   # one pixel up and left: the zero padding
    with rasterio.open(tif, "w", driver="GTiff", width=f.shape[1], height=f.shape[0], count=1, dtype="float32",
                       crs=f"EPSG:{CRS}", transform=t, compress="deflate", tiled=True) as dst:
        dst.write(f, 1)
    shape = f.shape
    del f
    polys = _contour_tiled(tif, shape, t, workdir / f"{name}-tiles", s.get("tile_px", 1024), s["mmu_m2"],
                           s["simplify_m"])
    tif.unlink(missing_ok=True)
    return gpd.GeoSeries(polys, crs=CRS)


def _contour_tiled(tif: Path, shape: tuple[int, int], t, tdir: Path, step: int, mmu_m2: float,
                   simplify_m: float) -> np.ndarray:
    """gdal_contour polygon mode on windows of step+1 pixels, 8 in parallel. Adjacent windows share one pixel
    column/row and each window's polygons are clipped to the rectangle of its first and last pixel centres, so
    neighbours meet exactly on the shared centre line. Pieces are not merged across seams: a region-wide union took
    over 20 minutes on greater-yellowstone. Holes under mmu_m2 are dropped per piece; pieces under mmu_m2 only when
    they do not touch a seam (they may be the corner of a larger polygon)."""
    import shutil
    from concurrent.futures import ThreadPoolExecutor
    h, w = shape
    shutil.rmtree(tdir, ignore_errors=True)
    tdir.mkdir(parents=True)
    wins = [(r0, c0, min(step + 1, h - r0), min(step + 1, w - c0))
            for r0 in range(0, h - 1, step) for c0 in range(0, w - 1, step)]

    def one(win):
        r0, c0, hh, ww = win
        vrt, out = tdir / f"w{r0}_{c0}.vrt", tdir / f"w{r0}_{c0}.gpkg"
        subprocess.run(["gdal_translate", "-q", "-of", "VRT", "-srcwin", str(c0), str(r0), str(ww), str(hh),
                        str(tif), str(vrt)], check=True, capture_output=True)
        # Polygon mode needs both bounds of the band: polygons are where the blurred mask is in [0.5, 2].
        subprocess.run(["gdal_contour", "-q", "-p", "-amin", "amin", "-amax", "amax", "-fl", "0.5", "2",
                        str(vrt), str(out)], check=True, capture_output=True)
        g = gpd.read_file(out)
        geo = g.geometry.values[(g["amin"] >= 0.5 - 1e-6).to_numpy()]
        x0, x1 = t.c + (c0 + 0.5) * t.a, t.c + (c0 + ww - 0.5) * t.a
        y0, y1 = t.f + (r0 + hh - 0.5) * t.e, t.f + (r0 + 0.5) * t.e
        parts = shapely.get_parts(shapely.clip_by_rect(geo, x0, y0, x1, y1))
        parts = parts[shapely.get_type_id(parts) == 3]
        out_p = []
        for p in parts:
            holes = [r for r in p.interiors if shapely.Polygon(r).area >= mmu_m2]
            q = shapely.Polygon(p.exterior, holes)
            b = q.bounds
            seam = b[0] <= x0 + 1 or b[2] >= x1 - 1 or b[1] <= y0 + 1 or b[3] >= y1 - 1
            if q.area >= mmu_m2 or seam:
                out_p.append(q)
        if not out_p:
            return []
        s = shapely.make_valid(shapely.simplify(np.array(out_p, dtype=object), simplify_m, preserve_topology=True))
        return list(polygon_parts(s))

    with ThreadPoolExecutor(max_workers=8) as ex:
        parts = [p for lst in ex.map(one, wins) for p in lst]
    shutil.rmtree(tdir, ignore_errors=True)
    return np.array(parts, dtype=object)


def sieve(geoms: gpd.GeoSeries, mmu_m2: float, simplify_m: float) -> gpd.GeoSeries:
    """Explode to polygons, drop holes and polygons under mmu_m2, simplify (topology kept per polygon)."""
    polys = polygon_parts(geoms.values)
    out = []
    for p in polys:
        holes = [h for h in p.interiors if shapely.Polygon(h).area >= mmu_m2]
        q = shapely.Polygon(p.exterior, holes)
        if q.area >= mmu_m2:
            out.append(q)
    s = shapely.simplify(np.array(out, dtype=object), simplify_m, preserve_topology=True) if out else []
    return gpd.GeoSeries(polygon_parts(shapely.make_valid(np.asarray(s, dtype=object))), crs=geoms.crs)



def cover(bbox: list[float], workdir: Path, region: str | None = None, log=print, rasters=None,
          worldcover: list | None = None) -> gpd.GeoDataFrame:
    """worldcover: WorldCover tiles (paths) for the TCC no-data fallback; default the region's configured tiles."""
    evc, cc, transform = rasters or read_rasters(bbox, region)
    fb = None
    tiles = worldcover if worldcover is not None else worldcover_tiles(region)
    if tiles:
        t0 = time.time()
        fb = worldcover_wood(tiles, transform, cc.shape, cc == 255)
        log(f"  WorldCover woodland where TCC has no data: {int(fb.sum()) * RES * RES / 1e6:.0f} km2 "
            f"in {time.time() - t0:.0f}s")
    masks = cover_masks(evc, cc, fallback_wood=fb)
    water = water_polygons(region, bbox)
    mmu = cfg()["smooth"]["mmu_m2"]
    frames = []
    for cls in COVER_CLASSES:
        t0 = time.time()
        g = minus_water(contour_polygons(masks[cls], transform, workdir, cls), water, mmu)
        log(f"  {cls}: {int(masks[cls].sum()) * RES * RES / 1e6:.0f} km2 of pixels -> {len(g)} polygons "
            f"in {time.time() - t0:.0f}s")
        frames.append(gpd.GeoDataFrame({"class": [cls] * len(g)}, geometry=g.values, crs=CRS))
    out = pd.concat(frames, ignore_index=True)
    return clip_box(gpd.GeoDataFrame(out, crs=CRS), bbox)


def polygons_only(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Repair invalid geometries and keep their polygon parts, one Polygon per row. make_valid can return
    collections (polygons plus collapsed lines or points); those parts are dropped."""
    bad = ~g.geometry.is_valid
    if bad.any():
        g = g.copy()
        g.loc[bad, "geometry"] = shapely.make_valid(g.loc[bad, "geometry"].values)
    return single_polygons(g)


def polygon_parts(geoms, return_index: bool = False):
    """The non-empty Polygon parts of any geometries (array-like; None and empties allowed), as an object array.
    get_parts is applied until no multi-part or collection is left: one level is not enough, because make_valid,
    a clip or a difference can return a GeometryCollection holding a MultiPolygon, and a `type == Polygon` filter
    after one level drops that MultiPolygon with all its area (#58 class, pg-run #79 finding 4). Lines and points
    are dropped. return_index: also the input position of each part."""
    a = np.asarray(geoms, dtype=object).ravel()
    idx = np.arange(len(a))
    while True:
        a, i = shapely.get_parts(a, return_index=True)
        idx = idx[i]
        if not np.isin(shapely.get_type_id(a), (4, 5, 6, 7)).any():
            break
    keep = (shapely.get_type_id(a) == 3) & ~shapely.is_empty(a)
    return (a[keep], idx[keep]) if return_index else a[keep]


def single_polygons(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """One non-empty Polygon per row (polygon_parts), each row keeping its source row's attributes and index."""
    parts, idx = polygon_parts(g.geometry.values, return_index=True)
    out = g.iloc[idx].copy()
    return out.set_geometry(gpd.GeoSeries(parts, index=out.index, crs=g.crs), crs=g.crs)


def clip_box(g: gpd.GeoDataFrame, bbox: list[float]) -> gpd.GeoDataFrame:
    """Reproject to EPSG:4326 and clip to bbox. Polygons valid in EPSG:5070 can turn invalid on reprojection
    (near-touching vertices round onto each other, self-intersecting rings), which makes the GEOS clip fail
    with a TopologyException (salish-cascades, pg-run #58), so they are repaired between the two steps."""
    g = polygons_only(g.to_crs(4326))
    g = single_polygons(g.clip(shapely.box(*bbox)))
    return g.reset_index(drop=True)


def wetlands(bbox: list[float], states: list[str], region: str | None = None, log=print,
             zips: dict | None = None) -> gpd.GeoDataFrame:
    """NWI wetlands in bbox as (class, submerged) polygons, same class and flag dissolved. Water areas are cut out
    of all but submerged marsh, which the style draws with a translucent tint over the water (the sheet's
    "submerged marsh": tufts on blue)."""
    s = cfg()["sources"]["fws-nwi"]
    parts = []
    for st in states:
        z = (zips or {}).get(st) or nwi_zip(st, region)
        gdb = f"/vsizip/{z}/{st}_geodatabase_wetlands.gdb"
        box = gpd.GeoSeries([shapely.box(*bbox)], crs=4326).to_crs(CRS).total_bounds
        g = gpd.read_file(gdb, layer=s["layer"].format(state=st), bbox=tuple(box), columns=["ATTRIBUTE"])
        log(f"  NWI {st}: {len(g)} polygons in the box")
        parts.append(g.to_crs(CRS))
    if not parts:
        return gpd.GeoDataFrame({"class": [], "submerged": []}, geometry=[], crs=4326)
    g = pd.concat(parts, ignore_index=True)
    cs = g["ATTRIBUTE"].map(lambda a: nwi_class(a, region=region))
    g["class"], g["submerged"] = cs.str[0], cs.str[1]
    g = g[g["class"].notna()]
    g["geometry"] = g.geometry.make_valid()
    d = g.dissolve(by=["class", "submerged"], as_index=False)[["class", "submerged", "geometry"]]
    d = gpd.GeoDataFrame(d, crs=CRS).explode(index_parts=False).reset_index(drop=True)
    water = water_polygons(region, bbox)
    keep = (d["class"] == "marsh") & (d["submerged"] == 1)
    frames = [d[keep]]
    for (cls, sub), grp in d[~keep].groupby(["class", "submerged"]):
        geo = minus_water(grp.geometry, water, 0.0)
        frames.append(gpd.GeoDataFrame({"class": [cls] * len(geo), "submerged": [int(sub)] * len(geo)},
                                      geometry=geo.values, crs=CRS))
    d = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=CRS)
    return clip_box(d, bbox)
