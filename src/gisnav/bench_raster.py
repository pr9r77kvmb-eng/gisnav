"""Bahamas raster compaction bench, options a-e (docs/bahamas-compaction-bench.md, decision 0024 PROPOSED).

Offline: reads the cached pilot sources (bench_bahamas.hopetown_blocks, the Exumas S2 store) and the priority
classes (gisnav.priority). Writes one JSON row per tile to data/work/bahamas/bench/rows-<src>.jsonl; aggregate()
turns the rows into the option table. Nothing goes into packs/.

    python -m gisnav.bench_raster noaa | s2 | report
"""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import shapely

from . import paths
from .bench_bahamas import BENCH, HIGHRES_Z
from .regions import get

CLASS_ID = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
Q_BY_CLASS = {1: 90, 2: 90, 3: 75, 4: 65}       # option c (starting proposal)
HR_ZMAX = {1: 19, 2: 19, 3: 17}                 # option b for the high-res layer; P4 gets none
CURVE_QS = (85, 80, 70, 60)
CURVE_EVERY = 5                                 # quality curve on tiles with (x + y) % 5 == 0
SNAP_TOL = 3.0                                  # option d: per-channel std under 3 (0-255) and fully opaque


class Classes:
    """P1..P4 and the variant masks in EPSG:3857 for one pilot box, cut into z12 pieces."""

    def __init__(self, box: list[float], shallow4326):
        from . import priority
        from .imagery import water as W
        b = shapely.box(*box)
        g = {k: priority.read(k).intersection(b) for k in CLASS_ID}
        self.cls = {CLASS_ID[k]: W.Pieces(W.to3857(v)) for k, v in g.items()}
        self.masks = {"B0": W.Pieces(W.to3857(shallow4326.intersection(b))),
                      "P123": W.Pieces(W.to3857(shapely.union_all([g["P1"], g["P2"], g["P3"]]))),
                      "P12": W.Pieces(W.to3857(shapely.union_all([g["P1"], g["P2"]]))),
                      "P1234": W.Pieces(W.to3857(shapely.union_all(list(g.values()))))}

    def best(self, z: int, x: int, y: int) -> int:
        """Lowest class number touching tile z/x/y (0 = none)."""
        from .imagery import tiles as T
        tb = shapely.box(*T.tile_bounds_3857(z, x, y))
        for c in (1, 2, 3, 4):
            p = self.cls[c]
            g = p.at(x, y, z) if z >= p.Z else p.geom
            if g.intersects(tb):
                return c
        return 0


def tile_row(src: str, z: int, x: int, y: int, cls: int, t: dict, curve: bool) -> dict:
    """t: {variant: RGBA tile or None}. Per variant: bytes at q90 and the class qualities (plus the curve on a
    sample), SSIM of each against that variant's q90 decode, and the snapped tile when near-uniform."""
    from .imagery import compact as K
    row = {"src": src, "z": z, "x": x, "y": y, "cls": cls, "bytes": {}, "ssim": {}}
    qs = set(Q_BY_CLASS.values()) | (set(CURVE_QS) if curve else set())
    for var, tile in t.items():
        if tile is None or tile[..., 3].max() == 0:
            continue
        b90 = K.encode(tile, 90)
        d90 = K.decode_rgba(b90)
        row["bytes"][f"{var}_q90"] = len(b90)
        row["sha_" + var] = hashlib.sha1(b90).hexdigest()[:16]
        for q in sorted(qs - {90}):
            bq = K.encode(tile, q)
            row["bytes"][f"{var}_q{q}"] = len(bq)
            row["ssim"][f"{var}_q{q}"] = round(K.ssim_rgba(d90, K.decode_rgba(bq)), 5)
        if K.is_near_uniform(tile, SNAP_TOL):
            bs = K.encode(K.snap(tile), 90)
            row["bytes"][f"{var}_snap"] = len(bs)
            row["snap_" + var] = hashlib.sha1(bs).hexdigest()[:16]
            row["ssim"][f"{var}_snap"] = round(K.ssim_rgba(d90, K.decode_rgba(bs)), 5)
        row["alpha_" + var] = round(float(tile[..., 3].mean() / 255), 4)
    return row


def join_rows(src: str, levels: dict, var: str, classes: Classes, zs) -> list[dict]:
    """Option e: the 512 px tile at z from the 4 tiles of z+1; bytes at q90 and the class quality; SSIM of its q90
    decode against the four q90 256 px decodes joined."""
    from .imagery import compact as K
    out = []
    for z in zs:
        kids = levels.get(z + 1, {})
        for (px, py) in sorted({(x // 2, y // 2) for (x, y) in kids}):
            big = K.join512(kids, px, py)
            cls = classes.best(z, px, py)
            b90 = K.encode(big, 90)
            row = {"src": src, "z": z, "x": px, "y": py, "cls": cls, "kind": "512", "var": var,
                   "bytes": {"q90": len(b90)}, "ssim": {}}
            q = Q_BY_CLASS.get(cls, 90)
            if q != 90:
                row["bytes"][f"q{q}"] = len(K.encode(big, q))
            d = {k: K.decode_rgba(K.encode(kids[k], 90))
                 for k in [(2 * px + i, 2 * py + j) for i in (0, 1) for j in (0, 1)] if k in kids}
            row["ssim"]["q90_vs_256q90"] = round(K.ssim_rgba(K.join512(d, px, py), K.decode_rgba(b90)), 5)
            out.append(row)
    return out


def levels(top: dict, ztop: int, zmin: int) -> dict[int, dict]:
    from .imagery import tiles as T
    lv = {ztop: top}
    for z in range(ztop - 1, zmin - 1, -1):
        lv[z] = T.reduce_level(lv[z + 1])
    return lv


def masked(arr: np.ndarray, x: int, y: int, bz: int, pieces) -> np.ndarray:
    from .imagery import tiles as T
    from .imagery import water as W
    a = W.mask_alpha(pieces.at(x, y, bz), T.tile_bounds_3857(bz, x, y), arr.shape[0]).astype(np.uint16)
    out = arr.copy()
    out[..., 3] = (out[..., 3].astype(np.uint16) * a // 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------- NOAA (Hope Town)

_CL: Classes | None = None


def _classes(box) -> Classes:
    global _CL
    if _CL is None:
        from . import mask as M
        _CL = Classes(box, M.read_layer("bahamas", "shallow"))
    return _CL


def noaa_block_rows(args) -> list[dict]:
    """One z15 block (z19 RGBA): variants B0 (all water <= 18 m), P123 (option a) and, at z18-19, P12 (option b)."""
    from .imagery import sizing as S
    from .imagery import tiles as T
    path, box = args
    cl = _classes(box)
    x, y = map(int, Path(path).stem.split("-"))
    arr = S.read_rgba(Path(path))
    k = HIGHRES_Z - 15
    lv = {v: levels(T.cut_tiles(masked(arr, x, y, 15, cl.masks[v]), x << k, y << k), HIGHRES_Z, 15)
          for v in ("B0", "P123", "P12")}
    rows = []
    for z in range(15, HIGHRES_Z + 1):
        for (tx, ty) in sorted(set(lv["B0"][z]) | set(lv["P123"][z])):
            t = {"B0": lv["B0"][z].get((tx, ty)), "P123": lv["P123"][z].get((tx, ty))}
            if z >= 18:
                t["P12"] = lv["P12"][z].get((tx, ty))
            rows.append(tile_row("noaa", z, tx, ty, cl.best(z, tx, ty), t, (tx + ty) % CURVE_EVERY == 0))
    rows += join_rows("noaa", lv["P123"], "P123", cl, range(14, HIGHRES_Z))     # 512 px z14-18 = detail z15-19
    return rows


def bench_noaa(workers: int = 20, limit: int | None = None, log=print) -> Path:
    box = get("bahamas").sub_boxes["hope-town-pilot"].bbox
    files = [f for f in sorted((BENCH / "hopetown-noaa").glob("*-*.tif")) if ".tmp" not in f.name][:limit]
    out = BENCH / "rows-noaa.jsonl"
    t0 = time.time()
    with cf.ProcessPoolExecutor(workers) as ex, out.open("w", encoding="utf-8", newline="\n") as f:
        for i, rows in enumerate(ex.map(noaa_block_rows, [(str(p), box) for p in files])):
            for r in rows:
                f.write(json.dumps(r) + "\n")
            if i % 10 == 0:
                log(f"  noaa {i + 1}/{len(files)} blocks, {time.time() - t0:.0f} s")
    return out


# ---------------------------------------------------------------- Sentinel-2 (northern Exumas)

def _s2_job(j):
    return tile_row(*j)


def bench_s2(workers: int = 20, log=print) -> Path:
    """z14 base tiles of the all-water pilot store: variants B0 (all water <= 18 m) and P1234 (classes), z8-14."""
    from . import mask as M
    from .imagery import water as W
    box = get("bahamas").sub_boxes["exumas-north-pilot"].bbox
    db = sqlite3.connect(paths.DATA / "work" / "bahamas" / "imagery" / "bench" / "s2-exumas-pilot-all-water-q90.sqlite")
    base = {(x, y): W._unpng(p) for x, y, p in db.execute("SELECT x, y, png FROM base")}
    cl = Classes(box, M.read_layer("bahamas", "shallow"))
    lv = {}
    for v in ("B0", "P1234"):
        top = {k: m for k, m in ((k, masked(t, *k, 14, cl.masks[v])) for k, t in base.items()) if m[..., 3].max()}
        lv[v] = levels(top, 14, 8)
    jobs = [("s2", z, tx, ty, cl.best(z, tx, ty), {v: lv[v][z].get((tx, ty)) for v in lv}, (tx + ty) % CURVE_EVERY == 0)
            for z in range(8, 15) for (tx, ty) in sorted(set(lv["B0"][z]) | set(lv["P1234"][z]))]
    out = BENCH / "rows-s2.jsonl"
    with cf.ThreadPoolExecutor(workers) as ex, out.open("w", encoding="utf-8", newline="\n") as f:
        for r in ex.map(_s2_job, jobs):
            f.write(json.dumps(r) + "\n")
        for r in join_rows("s2", lv["P1234"], "P1234", cl, range(7, 14)):    # 512 px z7-13 = detail z8-14
            f.write(json.dumps(r) + "\n")
    log(f"  s2: {len(jobs)} tiles")
    return out


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "noaa":
        bench_noaa(limit=int(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif what == "s2":
        bench_s2()
