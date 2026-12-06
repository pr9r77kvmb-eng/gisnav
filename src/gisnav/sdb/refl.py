"""Sentinel-2 L2A reflectance median at 20 m for the SDB (decision 0032).

Same scenes, MGRS tiles and blocks as the imagery composite (imagery/s2.py plan `-national`), so the depth layer and
the picture show the same water. Bands B02, B03, B04, B08: the 20 m overview level of the 10 m COGs (overviews are
AVERAGE-resampled, checked 2026-12-01: 2 x 2 means of the 10 m pixels), and SCL at its native 20 m. Reading the
overview costs a quarter of the bytes and halves the pixel noise; SDB at 10 m would need the same smoothing anyway.

A 1024 px block of the 10 m plan is the 512 px block with the same index at the overview level.

10 m mode (`res=10`, the priority tiles of the owner's request of 2026-12-01, P10M): the same scenes and blocks read
at full resolution, SCL repeated 2 x 2, output sdb/refl10/<code>.tif at 10 m. Four times the bytes: `size()` adds up
the block tables first; `guard()` estimates the tiles still to read (budget guard, 20 GB).

Composite: per pixel and band the median of the scenes that see it clear (SCL not in s2.CLOUD_SCL); where every scene
with data is flagged (SCL calls bright shallow sand cloud), the median of all of them. Output per tile
sdb/refl/<code>.tif: uint16, 5 bands (B02, B03, B04, B08 as reflectance x 10000, offset removed, at least 1;
band 5 = scenes used), nodata 0, UTM, 20 m.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import threading
import time
import urllib.request
import warnings
from pathlib import Path

import numpy as np

from .. import fetch, paths
from ..imagery import s2
from . import REGION, region, settings

BANDS = ("B02", "B03", "B04", "B08")
JOB = s2.Job(region=REGION, name=settings(REGION).s2_job)      # the Bahamas plan ("-national"); job() for any region
SOURCE_ID = "sentinel-2"
ITEM = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/"
OVR_BS = 512
# the Bahamas 10 m tiles (regions.yaml bahamas rules.sdb.tiles_10m; owner, 2026-12-01); settings().tiles_10m per region
P10M = settings(REGION).tiles_10m


def job() -> s2.Job:
    """The Sentinel-2 scene plan of the current region (rules.sdb.s2_job)."""
    return s2.Job(region=region(), name=settings().s2_job)


def plan(log=print) -> dict:
    """The current region's scene plan. Bahamas: the imagery composite's plan, which must exist (imagery.bahamas).
    A region whose shallow mask comes from the charts (south-florida) plans its own scenes over that mask on the
    first call (STAC search and COG header reads only; cached in s2-plan-<region><s2_job>.json)."""
    try:
        p = s2.plan(log, cache_only=True, job=job())
    except RuntimeError:
        if settings().mask != "enc":
            raise
        p = None
    if settings().mask != "enc":
        return p
    from . import mask
    m = mask.load()
    if p is not None:                                   # a plan made on another mask (rebuilt, other cap) is stale
        km2 = s2._km2(m)
        if abs(km2 - p["mask_km2"]) > 0.01 * p["mask_km2"]:
            raise RuntimeError(f"scene plan made on a {p['mask_km2']:,.0f} km2 mask, the shallow mask is now "
                               f"{km2:,.0f} km2: delete s2-plan-{p['region']}{p['name']}.json and plan again")
        return p
    return s2.plan(log, job=job(), mask=m)


LIMIT_BYTES = int(20e9)          # CLAUDE.md budget guard: stop and ask before any single download over 20 GB
# Bytes read per byte of the plan's TCI + SCL block tables, measured on finished runs (the tiles' .json "bytes"):
# 20 m: bahamas 46 tiles 9.67 GB read for 14.20 GB planned (0.68), south-florida `size` 2.04 for 2.95 GB (0.69);
# 10 m: bahamas 15 tiles 16.98 GB read for 6.22 GB planned (2.73). Rounded up about 10 % so the guard stays on the
# high side; 20 m keeps 1.0 (the guard as it was).
READ_PER_PLAN = {20: 1.0, 10: 3.0}


def current(code: str, row: dict, res: int = 20) -> bool:
    """True when the tile's output is on disk and was made from this plan row (same scenes and blocks):
    composite_tile returns it without reading anything."""
    dst = tile_path(code, res)
    stats_f = dst.with_suffix(".json")
    if not (dst.exists() and stats_f.exists()):
        return False
    try:
        old = json.loads(stats_f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (old.get("scenes") == [s["id"] for s in row["scenes"]]
            and old.get("blocks") == [list(b) for b in row["blocks"]])


def guard(p: dict, codes, res: int = 20) -> int:
    """Estimated read bytes for the tiles of this run still to make (tiles already current on disk read nothing):
    the plan's TCI + SCL block bytes x READ_PER_PLAN[res]. Raises SystemExit over LIMIT_BYTES, naming the estimate."""
    todo = [c for c in codes if not current(c, p["tiles"][c], res)]
    b = int(sum(p["tiles"][c]["bytes"] for c in todo) * READ_PER_PLAN[res])
    if b > LIMIT_BYTES:
        raise SystemExit(f"reflectance at {res} m: {len(todo)} of {len(codes)} tiles to read, about {b / 1e9:.1f} GB "
                         f"(plan bytes x {READ_PER_PLAN[res]}), over the {LIMIT_BYTES / 1e9:.0f} GB guard: ask the "
                         f"owner, or run fewer tiles with --tiles")
    return b


def workdir(res: int = 20) -> Path:
    p = paths.work(region(), "sdb") / ("refl" if res == 20 else f"refl{res}")
    p.mkdir(parents=True, exist_ok=True)
    return p


def tile_path(code: str, res: int = 20) -> Path:
    return workdir(res) / f"{code}.tif"


def median(stack: np.ndarray, scl: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """stack (n, b, h, w) float32 reflectance x 10000 with NaN = no data, scl (n, h, w) -> (b, h, w) uint16 median
    and (h, w) count of scenes used. Clear = data and SCL not in s2.CLOUD_SCL; fallback to all data scenes."""
    data = np.isfinite(stack).all(axis=1)
    clear = data & ~np.isin(scl, s2.CLOUD_SCL)
    use = np.where(clear.any(axis=0)[None], clear, data)
    f = np.where(use[:, None], stack, np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(f, axis=0)
    n = use.sum(axis=0)
    out = np.clip(np.rint(np.nan_to_num(med, nan=0.0)), 1, 65535).astype(np.uint16)
    out[:, n == 0] = 0
    return out, n.astype(np.uint16)


def scl_to_10m(a: np.ndarray, height: int, width: int) -> np.ndarray:
    """A 20 m SCL window on the 10 m grid: each class pixel repeated 2 x 2, cut to the 10 m window's size."""
    return a.repeat(2, axis=0).repeat(2, axis=1)[:height, :width]


def offset_applied(scene_id: str) -> bool:
    """Earth Search flag: True when the COG values already have the baseline 04.00+ offset (-1000) removed."""
    cache = workdir() / "items.json"
    d = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    if scene_id not in d:
        with urllib.request.urlopen(urllib.request.Request(ITEM + scene_id, headers={"User-Agent": s2.UA}),
                                    timeout=120) as r:
            p = json.load(r)["properties"]
        d[scene_id] = {"boa_offset_applied": bool(p.get("earthsearch:boa_offset_applied")),
                       "baseline": p.get("s2:processing_baseline")}
        cache.write_text(json.dumps(d, indent=0), encoding="utf-8", newline="\n")
    return d[scene_id]["boa_offset_applied"]


_ITEM_LOCK = threading.Lock()


def size(tiles, res: int = 10, log=print) -> int:
    """Bytes a build of these tiles would read: the compressed sizes in the COG block tables (headers only)."""
    import rasterio
    p = plan(log)
    ovr = res == 20
    tot = 0
    with rasterio.Env(**s2.GDAL_ENV):
        for c in tiles:
            row, n = p["tiles"][c], 0
            for sc in row["scenes"]:
                base = sc["tci"].rsplit("/", 1)[0]
                for band in BANDS + ("SCL",):
                    with rasterio.open(f"/vsicurl/{base}/{band}.tif",
                                       **({"OVERVIEW_LEVEL": 0} if ovr and band != "SCL" else {})) as d:
                        n += sum(int(d.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", bidx=1) or 0) for x, y in row["blocks"])
            log(f"  {c}: {len(row['scenes'])} scenes, {len(row['blocks'])} blocks, {n / 1e9:.2f} GB at {res} m")
            tot += n
    log(f"reflectance at {res} m: {len(tiles)} tiles, {tot / 1e9:.2f} GB to read")
    return tot


def composite_tile(code: str, row: dict, workers: int = 6, log=print, res: int = 20) -> dict:
    import rasterio
    from rasterio.windows import Window

    ovr = res == 20                                 # 20 m = overview level 0 of the 10 m COGs
    BS = OVR_BS if ovr else 2 * OVR_BS
    dst = tile_path(code, res)
    stats_f = dst.with_suffix(".json")
    key = {"scenes": [s["id"] for s in row["scenes"]], "blocks": [list(b) for b in row["blocks"]]}
    if current(code, row, res):
        return json.loads(stats_f.read_text(encoding="utf-8"))
    t0 = time.time()
    with _ITEM_LOCK:
        sub = [0.0 if offset_applied(s["id"]) else 1000.0 for s in row["scenes"]]
    bases = [s["tci"].rsplit("/", 1)[0] for s in row["scenes"]]
    local = threading.local()
    nbytes = [0]
    lock = threading.Lock()

    def ds(href, ovr):
        d = local.__dict__.setdefault("open", {})
        if href not in d:
            d[href] = rasterio.open("/vsicurl/" + href, **({"OVERVIEW_LEVEL": 0} if ovr else {}))
        return d[href]

    with rasterio.Env(**s2.GDAL_ENV):
        with rasterio.open("/vsicurl/" + bases[0] + "/B02.tif", **({"OVERVIEW_LEVEL": 0} if ovr else {})) as ref:
            W_, H_ = ref.width, ref.height
            prof = {"driver": "GTiff", "width": W_, "height": H_, "count": 5, "dtype": "uint16", "nodata": 0,
                    "crs": ref.crs, "transform": ref.transform, "tiled": True, "blockxsize": OVR_BS,
                    "blockysize": OVR_BS, "compress": "deflate", "predictor": 2, "sparse_ok": True}

        def one(cr):
            c, r = cr
            win = Window(c * BS, r * BS, min(BS, W_ - c * BS), min(BS, H_ - r * BS))
            with rasterio.Env(**s2.GDAL_ENV):
                st = np.empty((len(bases), len(BANDS), win.height, win.width), np.float32)
                scl = np.empty((len(bases), win.height, win.width), np.uint8)
                nb = 0
                for i, b in enumerate(bases):
                    for j, band in enumerate(BANDS):
                        d = ds(f"{b}/{band}.tif", ovr)
                        a = d.read(1, window=win).astype(np.float32)
                        nb += int(d.get_tag_item(f"BLOCK_SIZE_{c}_{r}", "TIFF", bidx=1) or 0)
                        a[a == 0] = np.nan
                        st[i, j] = a - sub[i]
                    d = ds(f"{b}/SCL.tif", False)
                    if ovr:
                        scl[i] = d.read(1, window=win)
                    else:                               # SCL is 20 m: each class pixel covers 2 x 2 pixels of 10 m
                        w2 = Window(c * OVR_BS, r * OVR_BS, (win.width + 1) // 2, (win.height + 1) // 2)
                        scl[i] = scl_to_10m(d.read(1, window=w2), win.height, win.width)
                    nb += int(d.get_tag_item(f"BLOCK_SIZE_{c}_{r}", "TIFF", bidx=1) or 0)
            with lock:
                nbytes[0] += nb
            out, n = median(st, scl)
            return win, out, n

        tmp = dst.with_suffix(".tmp.tif")
        px = 0
        with rasterio.open(tmp, "w", **prof) as o:
            with cf.ThreadPoolExecutor(workers) as ex:
                for win, out, n in ex.map(one, [tuple(b) for b in row["blocks"]]):
                    o.write(out, window=win, indexes=[1, 2, 3, 4])
                    o.write(n, window=win, indexes=5)
                    px += int((n > 0).sum())
    for s in row["scenes"]:
        fetch.log_download(SOURCE_ID, s["tci"].rsplit("/", 1)[0], nbytes[0] // len(row["scenes"]), "vsicurl-window",
                           region(), f"sdb reflectance {code} {s['id']}: {len(row['blocks'])} blocks of B02 B03 B04 "
                                   f"B08 ({'20 m overview' if ovr else '10 m'}) + SCL")
    tmp.replace(dst)
    out = {"code": code, "res_m": res, "data_px": px, "bytes": nbytes[0], "seconds": round(time.time() - t0, 1), **key}
    stats_f.write_text(json.dumps(out), encoding="utf-8", newline="\n")
    log(f"  {code}: {len(row['scenes'])} scenes, {len(row['blocks'])} blocks, {nbytes[0] / 1e9:.2f} GB in "
        f"{out['seconds'] / 60:.1f} min, {px * res * res / 1e6:,.0f} km2 with data")
    return out


def build(tiles: list[str] | None = None, workers: int = 6, log=print, res: int = 20) -> dict:
    p = plan(log)
    codes = tiles or (list(settings().tiles_10m) if res == 10 else sorted(p["tiles"], key=lambda c: -p["tiles"][c]["owned_km2"]))
    guard(p, codes, res)
    out = {}
    for c in codes:
        for attempt in range(3):
            try:
                out[c] = composite_tile(c, p["tiles"][c], workers, log, res)
                break
            except Exception as e:                      # a dropped connection: the tile restarts (blocks are small)
                log(f"  {c}: attempt {attempt + 1} failed: {type(e).__name__}: {e}")
                time.sleep(20)
    log(f"reflectance: {len(out)}/{len(codes)} tiles, {sum(v['bytes'] for v in out.values()) / 1e9:.2f} GB read")
    missing = [c for c in codes if c not in out]
    if missing:                                     # the fit must not run on part of the tiles (review #153 finding 5)
        raise SystemExit(f"reflectance incomplete: {len(missing)} of {len(codes)} tiles failed three times: "
                         f"{' '.join(missing)}; rerun refl (finished tiles are kept)")
    return out
