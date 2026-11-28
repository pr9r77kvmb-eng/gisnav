"""NAIP imagery sizing for one sub-box.

Stage A (download): one windowed read of the whole sub-box at z15 resolution -> master_z15.tif (lossless).
Stage B (download): stratified sample of z15 tile blocks read at z17 resolution -> block_<x>_<y>.tif.
Measure: pyramid z10..z15 for the whole box, z16/z17 for sampled blocks; size of every tile per encoding, SSIM/PSNR,
stratified estimate of full-box z16/z17 sizes, PMTiles archives per zoom cap.

Why a sample at z16/z17: full-box reads at those zooms would pull ~25 GB (Teton NAIP 0.6 m COGs are ~400 MB each)
against a ~5 GB budget. Bytes are measured from curl traces of /vsicurl/ reads (Content-Length of 200/206 replies).
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

import numpy as np
import rasterio

from .. import fetch, paths
from . import gdalio, stac, tiles as T

SOURCE = "naip-planetary-computer"
BASE_Z = 15                  # whole-box stage
SAMPLE_Z = 17                # sample stage resolution
MINZOOM = 10
ENCS_ALL = ["jpeg75", "jpeg85", "webp75", "webp85"]
ENCS_MASKED = ["webp75", "webp85"]      # JPEG has no alpha channel, so a masked layer needs WebP (or PNG)
ENCS = ENCS_ALL
SSIM_TOL = 0.005             # "looks the same" = not worse than JPEG q85 (SSIM vs unencoded tile, z14-17) by more than this
SUBBOX_OF = {"south-florida": "biscayne-bay", "greater-yellowstone": "teton-jackson"}
SAMPLE_FRACTION = {"biscayne-bay": 0.2, "teton-jackson": 0.07}


def workdir(region: str) -> Path:
    return paths.work(region, "imagery")


def read_json(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1), encoding="utf-8")


def sub_bbox(region, subbox: str, tiny: list[float] | None) -> list[float]:
    b = region.sub_boxes[subbox].bbox
    if tiny:
        b = [max(b[0], tiny[0]), max(b[1], tiny[1]), min(b[2], tiny[2]), min(b[3], tiny[3])]
        if b[0] >= b[2] or b[1] >= b[3]:
            b = tiny
    return b


# ---------------------------------------------------------------- stage A / B (network)

def build_vrt(region_id: str, subbox: str, bbox: list[float], tag: str) -> tuple[Path, dict]:
    wd = workdir(region_id)
    items = stac.latest_items(bbox)
    token = stac.sas_token()
    lst = wd / f"vrt-{subbox}{tag}.txt"
    lst.write_text("\n".join(stac.vsi(i["href"], token) for i in items), encoding="utf-8")
    vrt = wd / f"naip-{subbox}{tag}.vrt"
    nbytes, nreq = gdalio.run("gdalbuildvrt", ["-overwrite", "-b", "1", "-b", "2", "-b", "3",
                                               "-input_file_list", str(lst), str(vrt)])
    lst.unlink()  # contains the (anonymous, expiring) SAS token
    fetch.log_download(SOURCE, "gdalbuildvrt headers", nbytes, "vsicurl-window", region_id,
                       f"{subbox}: {len(items)} NAIP COG headers")
    meta = {"items": [{k: v for k, v in i.items() if k != "geometry"} for i in items],
            "geometries": [i["geometry"] for i in items], "header_bytes": nbytes, "header_requests": nreq}
    return vrt, meta


def _warp(vrt: Path, out: Path, te: tuple, z: int, region_id: str, note: str, cutline: Path | None = None) -> dict:
    r = T.res(z)
    t0 = time.time()
    cut = ["-cutline", str(cutline), "-cl", "shallow"] if cutline else []
    nbytes, nreq = gdalio.run("gdalwarp", [
        "-overwrite", "-q", *cut, "-t_srs", "EPSG:3857", "-te", *map(repr, te), "-tr", repr(r), repr(r),
        "-r", "average", "-dstalpha", "-multi", "-wo", "NUM_THREADS=4",
        "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=2", "-co", "BIGTIFF=IF_SAFER",
        str(vrt), str(out)])
    fetch.log_download(SOURCE, "NAIP COG windows (Planetary Computer)", nbytes, "vsicurl-window", region_id, note)
    return {"bytes": nbytes, "requests": nreq, "seconds": round(time.time() - t0, 1)}


def stage_a(region_id: str, subbox: str, bbox: list[float], tag: str = "", log=print, cutline: Path | None = None) -> dict:
    wd = workdir(region_id)
    st_path = wd / f"stageA-{subbox}{tag}.json"
    st = read_json(st_path)
    master = wd / f"master-z{BASE_Z}-{subbox}{tag}.tif"
    if st and master.exists():
        return st
    vrt, meta = build_vrt(region_id, subbox, bbox, tag)
    x0, y0, x1, y1 = T.tile_range(bbox, BASE_Z)
    ulx, _, _, uly = T.tile_bounds_3857(BASE_Z, x0, y0)
    _, lry, lrx, _ = T.tile_bounds_3857(BASE_Z, x1, y1)
    log(f"stage A {subbox}: warp z{BASE_Z} {x1 - x0 + 1}x{y1 - y0 + 1} tiles from {len(meta['items'])} NAIP quads")
    w = _warp(vrt, master, (ulx, lry, lrx, uly), BASE_Z, region_id, f"{subbox}{tag} stage A z{BASE_Z} " + ("masked" if cutline else "whole box"), cutline)
    st = {"subbox": subbox, "bbox": bbox, "tile_range_z15": [x0, y0, x1, y1], "warp": w, **meta}
    write_json(st_path, st)
    return st


def read_rgba(path: Path) -> np.ndarray:
    """Read a warped RGBA GeoTIFF as HxWx4 uint8. Pure black RGB (0,0,0) is NAIP's no-data fill (quad corners, water
    beyond the footprint; 24% of the Biscayne master, none in Teton), so it becomes transparent here."""
    with rasterio.open(path) as ds:
        arr = np.moveaxis(ds.read(), 0, -1)
    arr = np.array(arr)
    arr[..., 3] = np.where(arr[..., :3].max(axis=2) == 0, 0, arr[..., 3])
    return arr


def load_master_tiles(region_id: str, subbox: str, st: dict, tag: str = "") -> dict:
    x0, y0, _, _ = st["tile_range_z15"]
    arr = read_rgba(workdir(region_id) / f"master-z{BASE_Z}-{subbox}{tag}.tif")
    return T.cut_tiles(arr, x0, y0)


def choose_samples(base: dict, frac: float, seed: int = 17, nstrata: int = 8, masked: bool = False) -> list[dict]:
    """Stratified (by z15 JPEG85 size) sample of fully covered z15 tiles."""
    cand = [(k, len(T.encode(v, "jpeg85"))) for k, v in base.items() if masked or (v[..., 3] == 255).all()]
    cand.sort(key=lambda kv: kv[1])
    rng = random.Random(seed)
    n = len(cand)
    out = []
    for h in range(nstrata):
        grp = cand[h * n // nstrata:(h + 1) * n // nstrata]
        k = min(len(grp), max(1, round(frac * len(grp) * 1.0)))
        for (xy, size) in rng.sample(grp, k):
            out.append({"x": xy[0], "y": xy[1], "stratum": h, "z15_jpeg85": size})
    return sorted(out, key=lambda d: (d["x"], d["y"]))


def stage_b(region_id: str, subbox: str, bbox: list[float], st: dict, frac: float, tag: str = "", log=print,
            cutline: Path | None = None) -> dict:
    wd = workdir(region_id)
    path = wd / f"stageB-{subbox}{tag}.json"
    sb = read_json(path) or {}
    base = load_master_tiles(region_id, subbox, st, tag)
    if "samples" not in sb:
        sb["samples"] = choose_samples(base, frac, masked=bool(cutline))
        sb["strata_counts"] = {}
        cand = [1 for v in base.values() if cutline or (v[..., 3] == 255).all()]
        sb["n_opaque_z15"] = len(cand)
        sb["n_z15"] = len(base)
        write_json(path, sb)
    todo = [s for s in sb["samples"] if "bytes" not in s]
    if todo:
        vrt, meta = build_vrt(region_id, subbox, bbox, tag)
        sb["header_bytes_b"] = sb.get("header_bytes_b", 0) + meta["header_bytes"]
        for i, s in enumerate(todo):
            te = T.tile_bounds_3857(BASE_Z, s["x"], s["y"])
            out = wd / f"block-{subbox}{tag}-{s['x']}-{s['y']}.tif"
            w = _warp(vrt, out, te, SAMPLE_Z, region_id, f"{subbox} stage B block z{BASE_Z}/{s['x']}/{s['y']} at z{SAMPLE_Z}", cutline)
            s.update(w)
            if i % 10 == 0:
                write_json(path, sb)
                log(f"stage B {subbox}: {i + 1}/{len(todo)} blocks, {sum(t.get('bytes', 0) for t in sb['samples']) / 1e6:.0f} MB so far")
        write_json(path, sb)
    return sb


# ---------------------------------------------------------------- measurement (offline)

def build_pyramid(base: dict) -> dict[int, dict]:
    levels = {BASE_Z: base}
    for z in range(BASE_Z - 1, MINZOOM - 1, -1):
        levels[z] = T.reduce_level(levels[z + 1])
    return levels


def block_levels(region_id: str, subbox: str, samples: list[dict], tag: str = "") -> dict[int, dict]:
    out = {17: {}, 16: {}}
    for s in samples:
        arr = read_rgba(workdir(region_id) / f"block-{subbox}{tag}-{s['x']}-{s['y']}.tif")
        t17 = T.cut_tiles(arr, 4 * s["x"], 4 * s["y"])
        out[17].update(t17)
        out[16].update(T.reduce_level(t17))
    return out


def _panel(path: Path, tl: list, encs: list[str]) -> None:
    """Rows = sample tiles, columns = source then each encoding (central 128 px crop, 2x nearest) for eyeballing."""
    from PIL import Image
    rows = []
    for t in tl:
        cols = [t[..., :3] * (t[..., 3:4] > 0)] + [T.decode(T.encode(t, e)) * (t[..., 3:4] > 0) for e in encs if e != "png"]
        rows.append(np.concatenate([c[64:192, 64:192].repeat(2, 0).repeat(2, 1) for c in cols], axis=1))
    Image.fromarray(np.concatenate(rows, axis=0).astype(np.uint8)).save(path)


def measure(region_id: str, subbox: str, bbox: list[float], tag: str = "", seed: int = 3, log=print,
            masked: bool = False) -> dict:
    ENCS = ENCS_MASKED if masked else ENCS_ALL
    wd = workdir(region_id)
    st = read_json(wd / f"stageA-{subbox}{tag}.json")
    sb = read_json(wd / f"stageB-{subbox}{tag}.json")
    base = load_master_tiles(region_id, subbox, st, tag)
    pyr = build_pyramid(base)
    blk = block_levels(region_id, subbox, sb["samples"], tag)
    levels = {**pyr, **blk}
    rng = random.Random(seed)

    sizes: dict[int, dict[str, int]] = {}
    ntiles: dict[int, int] = {}
    quality: dict[int, dict] = {}
    table: list[dict] = []
    for z in sorted(levels):
        tl = levels[z]
        ntiles[z] = len(tl)
        encs = ENCS + (["png"] if z == 14 else [])
        sizes[z] = {e: 0 for e in encs}
        for k, v in tl.items():
            row = {"z": z, "x": k[0], "y": k[1], "cover": round(float((v[..., 3] > 0).mean()), 4)}
            for e in encs:
                n = len(T.encode(v, e))
                sizes[z][e] += n
                row[e] = n
            table.append(row)
        if z >= 14:
            opaque = [k for k, v in tl.items() if (v[..., 3] >= 128).mean() >= (0.5 if masked else 1.0)]
            pick = rng.sample(opaque, min(24, len(opaque)))
            q = {}
            for e in encs:
                ss, ps = [], []
                for k in pick:
                    keep = (tl[k][..., 3:4] > 0)
                    src = tl[k][..., :3] * keep          # compare on black: transparent pixels carry no colour
                    dec = T.decode(T.encode(tl[k], e)) * keep
                    ss.append(T.ssim(src, dec))
                    ps.append(T.psnr(src, dec))
                q[e] = {"ssim_mean": round(float(np.mean(ss)), 4), "ssim_min": round(float(np.min(ss)), 4),
                        "psnr_mean": round(float(np.mean(ps)), 2), "n": len(pick)}
            quality[z] = q
            if z in (14, 17) and pick:
                _panel(wd / f"compare-{subbox}{tag}-z{z}.png", [tl[k] for k in pick[:3]], encs)
        log(f"{subbox}{tag} z{z}: {ntiles[z]} tiles, {ENCS[-1]} {sizes[z][ENCS[-1]] / 1e6:.1f} MB")

    # full-box z16/z17 by stratified estimate from sampled blocks
    est = {}
    cand = sorted((len(T.encode(v, "jpeg85")), k) for k, v in base.items() if masked or (v[..., 3] == 255).all())
    nopaque = len(cand)
    nstrata = 8   # fixed; a stratum without samples borrows the pooled sample
    # Post-stratify: the stored sample is an equal-probability draw from the original pool; keep the sampled tiles that
    # are still in today's pool (no-data handling can empty a tile) and re-rank them by size within it.
    rank = {k: h for h in range(nstrata) for (_, k) in cand[h * nopaque // nstrata:(h + 1) * nopaque // nstrata]}
    eff = [{**s, "stratum": rank[(s["x"], s["y"])]} for s in sb["samples"] if (s["x"], s["y"]) in rank]
    strata: dict[int, list[dict]] = {}
    for s in eff:
        strata.setdefault(s["stratum"], []).append(s)
    n_partial = len(base) - nopaque
    for z in (16, 17):
        est[z] = {}
        for e in ENCS:
            tot = var = 0.0
            for h in range(nstrata):
                ss = strata.get(h) or eff
                Nh = len(cand[h * nopaque // nstrata:(h + 1) * nopaque // nstrata])
                vals = []
                for s in ss:
                    b = [(x, y) for (x, y) in levels[z]
                         if (x >> (z - BASE_Z) if z >= BASE_Z else 0) == s["x"] and (y >> (z - BASE_Z)) == s["y"]]
                    vals.append(sum(len(T.encode(levels[z][k], e)) for k in b))
                mean = float(np.mean(vals))
                tot += Nh * mean
                if len(vals) > 1:
                    var += Nh ** 2 * float(np.var(vals, ddof=1)) / len(vals)
            # partially covered z15 tiles (coast, box edge) are priced at the mean opaque tile
            opaque_mean = tot / nopaque if nopaque else 0
            tot_all = tot + n_partial * opaque_mean * 0.5
            est[z][e] = {"bytes": int(tot_all), "ci95": int(1.96 * var ** 0.5)}
    write_json(wd / f"tiletable-{subbox}{tag}.json", table)   # per-tile sizes; classified by land/water in extrapolate.py
    per_block_tiles = {z: len(levels[z]) / max(1, len(sb["samples"])) for z in (16, 17)}
    res = {"subbox": subbox, "bbox": bbox, "n_z15_tiles": len(base), "n_z15_opaque": nopaque,
           "n_blocks_downloaded": len(sb["samples"]), "n_blocks_in_pool": len(eff),
           "sample_fraction_of_pool": round(len(eff) / max(1, nopaque), 4),
           "tiles": ntiles, "sizes_bytes": sizes, "quality": quality, "estimate_full_box_z16_z17": est,
           "tiles_per_block": per_block_tiles}
    return res


def choose_encoding(m: dict) -> dict:
    """Smallest encoding at least as good as the JPEG q85 baseline (worst-zoom mean SSIM within SSIM_TOL of it)."""
    rows = {}
    sizes = {int(z): v for z, v in m["sizes_bytes"].items()}
    qual = {int(z): v for z, v in m["quality"].items()}
    encs = [e for e in ENCS_ALL if e in sizes[15]]
    for e in encs:
        tot = sum(v[e] for z, v in sizes.items() if z <= 15)
        worst = min(v[e]["ssim_mean"] for v in qual.values())
        rows[e] = {"total_z10_15_bytes": tot, "worst_zoom_ssim": worst}
    floor = rows["jpeg85" if "jpeg85" in rows else "webp85"]["worst_zoom_ssim"] - SSIM_TOL
    ok = [e for e in encs if rows[e]["worst_zoom_ssim"] >= floor]
    pick = min(ok, key=lambda e: rows[e]["total_z10_15_bytes"])
    return {"rule": f"smallest total at z10-15 with worst-zoom mean SSIM >= JPEG q85 baseline - {SSIM_TOL}",
            "ssim_floor": round(floor, 4), "chosen": pick, "rows": rows}


def write_archives(region_id: str, subbox: str, bbox: list[float], enc: str, tag: str = "", caps=(14, 15, 16, 17),
                   log=print, prefix: str = "imagery") -> dict:
    wd = workdir(region_id)
    st = read_json(wd / f"stageA-{subbox}{tag}.json")
    sb = read_json(wd / f"stageB-{subbox}{tag}.json")
    base = load_master_tiles(region_id, subbox, st, tag)
    levels = {**build_pyramid(base), **block_levels(region_id, subbox, sb["samples"], tag)}
    fmt, kw = T.ENCODINGS[enc]
    kw6 = {**kw, "method": 6} if fmt == "WEBP" else kw
    T.ENCODINGS["final"] = (fmt, kw6)
    blobs = {z: {k: T.encode(v, "final") for k, v in levels[z].items()} for z in sorted(levels)}
    out = {}
    for cap in caps:
        b = {(z, x, y): d for z in blobs if z <= cap for (x, y), d in blobs[z].items()}
        p = paths.pack(region_id) / "tiles" / f"{prefix}-{subbox}-z{cap}.pmtiles"
        meta = {"name": f"NAIP {subbox} z{cap}", "format": T.EXT[fmt], "attribution": "USDA FSA NAIP via Microsoft Planetary Computer",
                "description": "Not for navigation. Sizing build." + (" z16/z17 cover sampled blocks only." if cap >= 16 else "")}
        size = T.write_pmtiles(p, b, fmt, bbox, meta)
        out[cap] = {"file": str(p), "bytes": size, "tiles": len(b),
                    "sample_only": cap >= 16}
        log(f"wrote {p.name}: {size / 1e6:.1f} MB ({len(b)} tiles)")
    return out
