"""Parallel strip tiler: zoom-grid DEM -> product (hillshade, terrain-RGB, slope classes) -> encoded tiles.

Each job is one row of tiles (256 px strip, with a 1 px halo where the product needs neighbours). Workers read the
strip from the zoom DEM GeoTIFF, compute the product, apply the optional mask (alpha) and encode each tile."""
from __future__ import annotations

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from . import raster
from .grid import TILE, ZoomGrid


def _alpha(grid: ZoomGrid, ty: int, mask_wkb: bytes | None, valid: np.ndarray) -> np.ndarray:
    a = valid.copy()
    if mask_wkb is not None:
        import shapely
        from . import masks
        geom = shapely.from_wkb(mask_wkb)
        a &= masks.rasterize(geom, grid, ty * TILE, TILE)
    return a


def strip_job(job: dict):
    """Returns (tiles: list[((z,x,y), bytes)], class_strip or None)."""
    g = ZoomGrid(*job["grid"])
    ty, z, product = job["ty"], g.z, job["product"]
    lats = g.row_lats(ty * TILE, TILE)
    halo = 1 if product in ("hillshade", "slope") else 0
    if "array" in job:                       # pre-computed class strip (slope low zooms)
        img, valid, extra = job["array"], job["array"] > 0, None
    else:
        dem = raster.read_rows(Path(job["dem"]), ty * TILE, TILE, halo=halo)
        core = dem[halo:dem.shape[0] - halo, halo:dem.shape[1] - halo] if halo else dem
        valid = np.isfinite(core)
        extra = None
        if product == "hillshade":
            img = raster.hillshade(dem, lats, z, z_factor=job.get("z_factor", 1.0))
        elif product == "rgb":
            h = np.where(valid, core, np.nan)
            img = raster.mapbox_rgb(h, job.get("quantize_m", 0.1))
        elif product == "slope":
            img = raster.slope_classes(raster.slope_deg(dem, lats, z), job["bands"])
            img[~valid] = 0
            extra = img
        else:
            raise ValueError(product)
    if not valid.any() and product != "rgb":
        return [], extra
    alpha = _alpha(g, ty, job.get("mask_wkb"), valid) if (job.get("mask_wkb") or product == "hillshade") else None
    if product == "rgb" and job.get("mask_wkb"):
        land = _alpha(g, ty, job["mask_wkb"], np.ones_like(valid))
        img = raster.mapbox_rgb(np.where(land & valid, core, 0.0), job.get("quantize_m", 0.1))
        alpha = None
    out = []
    pal = job.get("palette")
    for x, y, t, a in raster.tiles_from_array(img if img.ndim == 2 else img, g, ty, alpha=alpha,
                                              skip_value=0 if product == "slope" else None):
        if product == "slope":
            t = t.copy()
            if a is not None:
                t[~a] = 0
            if not t.any():
                continue
            b = raster.encode(np.ascontiguousarray(t), job["fmt"], palette=pal)
        elif product == "rgb":
            if not valid[:, (x - g.x0) * TILE:(x - g.x0 + 1) * TILE].any():
                continue
            b = raster.encode(np.ascontiguousarray(t), job["fmt"])
        else:
            aa = None if (a is None or a.all()) else (a.astype(np.uint8) * 255)
            b = raster.encode(np.ascontiguousarray(t), job["fmt"], quality=job.get("quality", 80), alpha=aa)
        out.append(((z, x, y), b))
    return out, extra


def default_workers() -> int:
    """Process count for the strip jobs: GISNAV_WORKERS if set (a shared machine: each worker holds a strip of the
    grid, a few hundred MB at z14), else all CPUs but two."""
    v = os.environ.get("GISNAV_WORKERS", "").strip()
    return max(1, int(v)) if v else max(1, (os.cpu_count() or 4) - 2)


def run_jobs(jobs: list[dict], workers: int | None = None, keep_extra: bool = False):
    workers = workers or default_workers()
    tiles: dict = {}
    extras: dict = {}
    if len(jobs) <= 2:
        results = map(strip_job, jobs)
        for job, (t, e) in zip(jobs, results):
            tiles.update(t)
            if keep_extra and e is not None:
                extras[job["ty"]] = e
        return tiles, extras
    # spawn, as on Windows: a forked worker can inherit a lock held by one of GDAL's threads in the parent and
    # wait on it for ever (Linux, the box: every worker stuck in a futex, 0 s of CPU; the e2e tiny run timed out)
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as ex:
        for job, (t, e) in zip(jobs, ex.map(strip_job, jobs, chunksize=1)):
            tiles.update(t)
            if keep_extra and e is not None:
                extras[job["ty"]] = e
    return tiles, extras


def strip_mask_wkb(mask3857, grid: ZoomGrid, ty: int) -> bytes | None | bool:
    """WKB of the mask clipped to this strip; False if the strip misses the mask entirely."""
    import shapely
    if mask3857 is None:
        return None
    xmin, _, xmax, ymax = grid.bounds
    from .grid import res
    y1 = ymax - ty * TILE * res(grid.z)
    y0 = y1 - TILE * res(grid.z)
    part = shapely.clip_by_rect(mask3857, xmin, y0, xmax, y1)
    if part.is_empty:
        return False
    return shapely.to_wkb(part)
