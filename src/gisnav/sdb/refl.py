"""Sentinel-2 L2A reflectance median at 20 m for the SDB (decision 0032).

Same scenes, MGRS tiles and blocks as the imagery composite (imagery/s2.py plan `-national`), so the depth layer and
the picture show the same water. Bands B02, B03, B04, B08: the 20 m overview level of the 10 m COGs (overviews are
AVERAGE-resampled, checked 2026-12-01: 2 x 2 means of the 10 m pixels), and SCL at its native 20 m. Reading the
overview costs a quarter of the bytes and halves the pixel noise; SDB at 10 m would need the same smoothing anyway.

A 1024 px block of the 10 m plan is the 512 px block with the same index at the overview level.

10 m mode (`res=10`, the priority tiles of the owner's request of 2026-12-01, P10M): the same scenes and blocks read
at full resolution, SCL repeated 2 x 2, output sdb/refl10/<code>.tif at 10 m. Four times the bytes: `size()` adds up
the block tables first (budget guard, 20 GB).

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
from . import REGION

BANDS = ("B02", "B03", "B04", "B08")
JOB = s2.Job(region=REGION, name="-national")
SOURCE_ID = "sentinel-2"
ITEM = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/"
OVR_BS = 512
# Andros; Bimini; Berry Islands; Grand Bahama and Little Bahama Bank; Abacos (owner, 2026-12-01)
P10M = ("17RQH", "17RRH", "17QRG", "17QRF", "17RPJ", "17RPH", "17RQJ", "17RRJ", "18RTP", "17RPK", "17RQK", "17RQL",
        "17RPL", "18RTQ", "18RTR")


def workdir(res: int = 20) -> Path:
    p = paths.work(REGION, "sdb") / ("refl" if res == 20 else f"refl{res}")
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
    p = s2.plan(log, cache_only=True, job=JOB)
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
    if dst.exists() and stats_f.exists():
        old = json.loads(stats_f.read_text(encoding="utf-8"))
        if all(old.get(k) == v for k, v in key.items()):
            return old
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
                           REGION, f"sdb reflectance {code} {s['id']}: {len(row['blocks'])} blocks of B02 B03 B04 "
                                   f"B08 ({'20 m overview' if ovr else '10 m'}) + SCL")
    tmp.replace(dst)
    out = {"code": code, "res_m": res, "data_px": px, "bytes": nbytes[0], "seconds": round(time.time() - t0, 1), **key}
    stats_f.write_text(json.dumps(out), encoding="utf-8", newline="\n")
    log(f"  {code}: {len(row['scenes'])} scenes, {len(row['blocks'])} blocks, {nbytes[0] / 1e9:.2f} GB in "
        f"{out['seconds'] / 60:.1f} min, {px * res * res / 1e6:,.0f} km2 with data")
    return out


def build(tiles: list[str] | None = None, workers: int = 6, log=print, res: int = 20) -> dict:
    p = s2.plan(log, cache_only=True, job=JOB)
    codes = tiles or (list(P10M) if res == 10 else sorted(p["tiles"], key=lambda c: -p["tiles"][c]["owned_km2"]))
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
    return out
