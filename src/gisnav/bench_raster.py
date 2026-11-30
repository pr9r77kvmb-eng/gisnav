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
        # B0 = all imagery water (shallow + tidal seam, priority.imagery_water) without class limits: inside the
        # pilot boxes all of it is in coverage, so it is P1-P4 plus any shallow water the classes leave out.
        self.masks = {"B0": W.Pieces(W.to3857(shapely.union_all([shallow4326.intersection(b), *g.values()]))),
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

_CL: dict = {}
_SHALLOW = None


def _classes(box) -> Classes:
    """Classes for one box, cached per box (the pilot uses one box; the held-out bench one per block)."""
    global _SHALLOW
    k = tuple(box)
    if k not in _CL:
        from . import mask as M
        if _SHALLOW is None:
            _SHALLOW = M.read_layer("bahamas", "shallow")
        _CL[k] = Classes(box, _SHALLOW)
    return _CL[k]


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


# ---------------------------------------------------------------- NOAA held-out blocks (0024 consequence)

def heldout_block(args) -> dict:
    """Rows of one held-out block, plus its NOAA data share: the part of its P1-P3 water inside the research
    footprint that has NOAA pixels (the estimate uses 0.691, measured at Hope Town)."""
    from . import priority as P
    from .estimate_bahamas import noaa_footprint
    from .imagery import sizing as S
    from .imagery import tiles as T
    from .imagery import water as W
    path, box = args
    x, y = map(int, Path(path).stem.split("-"))
    rows = noaa_block_rows((path, box))
    for r in rows:
        r["block"] = f"{x}-{y}"
    arr = S.read_rgba(Path(path))
    n = 1024
    k = arr.shape[0] // n
    data = (arr[..., 3] > 0).reshape(n, k, n, k).mean(axis=(1, 3))
    water = shapely.union_all([P.read(c) for c in ("P1", "P2", "P3")]).intersection(shapely.box(*box))
    w = W.mask_alpha(W.to3857(water.intersection(noaa_footprint())), T.tile_bounds_3857(15, x, y), n) / 255.0
    return {"block": f"{x}-{y}", "rows": rows, "water_px": float(w.sum()), "data_px": float((w * data).sum())}


def bench_heldout(workers: int = 10, log=print) -> Path:
    from .bench_bahamas import heldout_blocks
    todo = heldout_blocks(log=log)
    out = BENCH / "rows-noaa-heldout.jsonl"
    share = {}
    with cf.ProcessPoolExecutor(min(workers, len(todo))) as ex, out.open("w", encoding="utf-8", newline="\n") as f:
        for res in ex.map(heldout_block, [(str(p), b) for p, b in todo]):
            for r in res["rows"]:
                f.write(json.dumps(r) + "\n")
            share[res["block"]] = {"water_px": res["water_px"], "data_px": res["data_px"]}
            s = res["data_px"] / res["water_px"] if res["water_px"] else float("nan")
            log(f"  {res['block']}: {len(res['rows'])} rows, data share {s:.3f}")
    (BENCH / "heldout-share.json").write_text(json.dumps(share, indent=1), encoding="utf-8")
    return out


# Held-out pass band, set 2026-11-30 before the run: P2 at z17-19 and P3 at z17 must lie between the estimate's low
# (every class at the Hope Town P2 density) and high (P1 density) at that zoom, scaled to the Hope Town latitude.
# A class with less water drawn than estimate_bahamas.MIN_KM2 at a zoom is "thin": reported, not judged.
HELDOUT_CHECK = {"P2": (17, 18, 19), "P3": (17,)}


def heldout_check(log=print) -> dict:
    """Judge the held-out densities against the band and re-price the north high-res layer with them."""
    import math

    from . import estimate_bahamas as E
    rep = json.loads((BENCH / "bench-report.json").read_text(encoding="utf-8"))["noaa"]
    ht = rep["density_q90"]
    tiles, _ = load_rows("noaa-heldout")
    ho = density(tiles, SELECT["noaa"]["b"])
    verdicts = {}
    for c, zs in HELDOUT_CHECK.items():
        for z in zs:
            e = ho.get(str(z), {}).get(c)
            lo, hi = ht[str(z)]["P2"]["bytes_per_km2"], ht[str(z)]["P1"]["bytes_per_km2"]
            key = f"{c}_z{z}"
            if not e or not e["bytes_per_km2"] or e["covered_km2"] < E.MIN_KM2[z]:
                verdicts[key] = {"verdict": "thin", "sample": e}
                continue
            f = (math.cos(math.radians(e["lat"])) / math.cos(math.radians(ht[str(z)]["P1"]["lat"]))) ** 2
            d = round(e["bytes_per_km2"] * f)
            verdicts[key] = {"verdict": "pass" if lo <= d <= hi else ("low" if d < lo else "high"),
                             "bytes_per_km2_at_ht_lat": d, "low": lo, "high": hi,
                             "hope_town_same_class": ht[str(z)].get(c, {}).get("bytes_per_km2"),
                             "tiles": e["tiles"], "covered_km2": e["covered_km2"], "lat": e["lat"]}
    share = json.loads((BENCH / "heldout-share.json").read_text(encoding="utf-8"))
    wpx = sum(v["water_px"] for v in share.values())
    dpx = sum(v["data_px"] for v in share.values())
    # re-price the north high-res layer with the held-out P2/P3 figures where not thin (P1 stays Hope Town)
    dens = json.loads(json.dumps(ht))
    for z, dz in ho.items():
        for c in ("P2", "P3"):
            if c in dz and dz[c]["bytes_per_km2"] and dz[c]["covered_km2"] >= E.MIN_KM2[int(z)]:
                dens.setdefault(z, {})[c] = dz[c]
    est = json.loads((paths.work("bahamas", "priority") / "estimate.json").read_text(encoding="utf-8"))
    a = est["areas"]["north"]
    dedup = rep["d"]["bytes"] / rep["b"]["bytes"]
    re_hr = {}
    for label, sh in (("share_0.691", E.NOAA_DATA_SHARE), ("share_heldout", dpx / wpx if wpx else None)):
        if sh is not None:
            noaa = {k: v * sh for k, v in a["noaa"].items()}
            re_hr[label] = round(sum(E.layer_bytes(noaa, a["lat"], dens, E.HR_ZOOMS, dedup).values()) / 1e6, 1)
    north = est["packs"]["recommended"]["north"]
    out = {"checks": verdicts,
           "data_share": {"heldout": round(dpx / wpx, 3) if wpx else None, "estimate": E.NOAA_DATA_SHARE,
                          "per_block": {k: round(v["data_px"] / v["water_px"], 3) if v["water_px"] else None
                                        for k, v in share.items()}},
           "density_heldout": ho, "repriced_north_highres_mb": re_hr,
           "estimate_north_highres_mb": north["highres_mb"],
           "estimate_range_mb": [north["highres_low_mb"], north["highres_high_mb"]]}
    (BENCH / "heldout-check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for k, v in verdicts.items():
        log(f"  {k}: {v['verdict']} {v.get('bytes_per_km2_at_ht_lat', '')} [{v.get('low', '')}, {v.get('high', '')}]")
    log(f"  data share {out['data_share']['heldout']} (estimate {E.NOAA_DATA_SHARE}); north high-res re-priced "
        f"{re_hr} MB vs {north['highres_mb']} ({north['highres_low_mb']}-{north['highres_high_mb']})")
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


# ---------------------------------------------------------------- report (options a-h)

# Variant chosen per zoom for each layer selection. NOAA = the free high-res layer, z15-19 (Hope Town);
# S2 = Sentinel-2, z8-14 (northern Exumas). "base" is the reference every % change is taken against.
SELECT = {
    "noaa": {"base": lambda z: "B0", "a": lambda z: "P123", "b": lambda z: "P12" if z >= 18 else "P123"},
    "s2": {"base": lambda z: "B0", "a": lambda z: "P1234", "b": lambda z: "P1234"},
}
JOIN_VAR = {"noaa": "P123", "s2": "P1234"}


def load_rows(src: str) -> tuple[list[dict], list[dict]]:
    """(256 px tile rows, 512 px join rows) of one source."""
    tiles, joins = [], []
    with (BENCH / f"rows-{src}.jsonl").open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            (joins if r.get("kind") == "512" else tiles).append(r)
    return tiles, joins


def _q(cls: int, by_class: bool) -> int:
    return Q_BY_CLASS.get(cls, 90) if by_class else 90


def _stats(v: list[float]) -> dict:
    if not v:
        return {"n": 0}
    a = np.asarray(v)
    return {"n": len(v), "mean": round(float(a.mean()), 4), "p5": round(float(np.percentile(a, 5)), 4),
            "min": round(float(a.min()), 4)}


def option_bytes(tiles: list[dict], sel, by_class: bool = False, snap: bool = False, dedup: bool = False) -> dict:
    """Bytes of the layer for one selection (variant per zoom), with c (per-class quality), d (snap near-uniform
    tiles) and exact dedup (what the PMTiles writer already does: identical bytes are stored once). Dedup keys on the
    q90 SHA of the same pixels: identical pixels give identical bytes at any quality. SSIM per class is each tile's
    encoding against that variant's q90 decode."""
    total, n, seen, ssim = 0, 0, set(), {c: [] for c in (0, 1, 2, 3, 4)}
    for r in tiles:
        v = sel(r["z"])
        if f"{v}_q90" not in r["bytes"]:
            continue
        q = _q(r["cls"], by_class)
        key, s = f"{v}_q{q}", (1.0 if q == 90 else r["ssim"].get(f"{v}_q{q}"))
        sha = r["sha_" + v]
        if snap and f"{v}_snap" in r["bytes"]:
            key, s, sha = f"{v}_snap", r["ssim"][f"{v}_snap"], "snap:" + r["snap_" + v]
        n += 1
        if s is not None:
            ssim[r["cls"]].append(s)
        if dedup:
            if sha in seen:
                continue
            seen.add(sha)
        total += r["bytes"][key]
    return {"bytes": total, "tiles": n, "unique": len(seen) if dedup else n,
            "ssim": {f"P{c}" if c else "none": _stats(v) for c, v in ssim.items() if v}}


def option_512(tiles: list[dict], joins: list[dict], var: str, by_class: bool = False) -> dict:
    """Option e: 512 px tiles at z (= 4 tiles of z+1) against the same 256 px tiles of that variant."""
    small = {(r["z"], r["x"], r["y"]): r for r in tiles if f"{var}_q90" in r["bytes"]}
    b256 = b512 = 0
    ssim = {c: [] for c in (0, 1, 2, 3, 4)}
    for j in joins:
        if j["var"] != var:
            continue
        q = _q(j["cls"], by_class)
        b512 += j["bytes"].get(f"q{q}", j["bytes"]["q90"])
        for k in [(j["z"] + 1, 2 * j["x"] + i, 2 * j["y"] + jj) for i in (0, 1) for jj in (0, 1)]:
            r = small.get(k)
            if r is not None:
                b256 += r["bytes"].get(f"{var}_q{_q(r['cls'], by_class)}", r["bytes"][f"{var}_q90"])
        ssim[j["cls"]].append(j["ssim"]["q90_vs_256q90"])
    return {"bytes_256": b256, "bytes_512": b512, "ratio": round(b512 / b256, 4) if b256 else None,
            "ssim_q90_vs_256q90": {f"P{c}" if c else "none": _stats(v) for c, v in ssim.items() if v}}


def q_curve(tiles: list[dict], var: str) -> dict:
    """Bytes and SSIM against q90 per quality, per class, on the curve sample (rows that carry every quality)."""
    qs = sorted(set(CURVE_QS) | set(Q_BY_CLASS.values()) | {90}, reverse=True)
    out = {}
    for c in (1, 2, 3, 4):
        rs = [r for r in tiles if r["cls"] == c and all(f"{var}_q{q}" in r["bytes"] for q in qs)]
        if not rs:
            continue
        b90 = sum(r["bytes"][f"{var}_q90"] for r in rs)
        out[f"P{c}"] = {"tiles": len(rs), "kb_per_tile_q90": round(b90 / len(rs) / 1024, 2), "q": {
            q: {"bytes_vs_q90": round(sum(r["bytes"][f"{var}_q{q}"] for r in rs) / b90, 4),
                "ssim": _stats([1.0 if q == 90 else r["ssim"][f"{var}_q{q}"] for r in rs])} for q in qs}}
    return out


def per_zoom(tiles: list[dict], sel, by_class: bool = False) -> dict:
    """Tiles, bytes and KB/tile per zoom and class for one selection (feeds the size estimate)."""
    out: dict = {}
    for r in tiles:
        v = sel(r["z"])
        if f"{v}_q90" not in r["bytes"]:
            continue
        q = _q(r["cls"], by_class)
        d = out.setdefault(str(r["z"]), {}).setdefault(f"P{r['cls']}" if r["cls"] else "none", [0, 0])
        d[0] += 1
        d[1] += r["bytes"].get(f"{v}_q{q}", r["bytes"][f"{v}_q90"])
    return {z: {c: {"tiles": n, "bytes": b, "kb_per_tile": round(b / n / 1024, 2)} for c, (n, b) in d.items()}
            for z, d in sorted(out.items(), key=lambda kv: int(kv[0]))}


def density(tiles: list[dict], sel, by_class: bool = False) -> dict:
    """Bytes per km2 of imagery water drawn, per zoom and best class, for the size estimate. Covered area of a tile
    = its mean alpha x its ground area (tiles.tile_area_km2), so part-filled edge tiles are counted at their real
    cost. `lat` is the area-weighted mean latitude of the sample (pixels per km2 scale with 1 / cos2(lat))."""
    import math

    from .imagery import tiles as T
    acc: dict = {}
    for r in tiles:
        v = sel(r["z"])
        if v is None or f"{v}_q90" not in r["bytes"]:
            continue
        q = _q(r["cls"], by_class)
        km2 = r["alpha_" + v] * T.tile_area_km2(r["z"], r["y"])
        n = 2 ** r["z"]
        lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (r["y"] + 0.5) / n))))
        for key in (f"P{r['cls']}" if r["cls"] else "none", "all"):
            d = acc.setdefault(str(r["z"]), {}).setdefault(key, [0, 0.0, 0.0, 0])
            d[0] += r["bytes"].get(f"{v}_q{q}", r["bytes"][f"{v}_q90"])
            d[1] += km2
            d[2] += km2 * lat
            d[3] += 1
    return {z: {c: {"tiles": n, "bytes": b, "covered_km2": round(a, 3),
                    "bytes_per_km2": round(b / a) if a else None, "lat": round(la / a, 2) if a else None}
                for c, (b, a, la, n) in d.items()}
            for z, d in sorted(acc.items(), key=lambda kv: int(kv[0]))}


def report_source(src: str) -> dict:
    tiles, joins = load_rows(src)
    s = SELECT[src]
    base = option_bytes(tiles, s["base"])["bytes"]
    o = {
        "base": option_bytes(tiles, s["base"]),
        "a": option_bytes(tiles, s["a"]),
        "b": option_bytes(tiles, s["b"]),
        "c": option_bytes(tiles, s["b"], by_class=True),
        "dedup_only": option_bytes(tiles, s["b"], dedup=True),
        "d": option_bytes(tiles, s["b"], snap=True, dedup=True),
        "bcd": option_bytes(tiles, s["b"], by_class=True, snap=True, dedup=True),
        "e": option_512(tiles, joins, JOIN_VAR[src]),
        "e_with_c": option_512(tiles, joins, JOIN_VAR[src], by_class=True),
    }
    if src == "noaa":       # h (optional): no z19 at all; MapLibre overzooms z18 (0.53 m/px at 26.5 N)
        o["h"] = option_bytes(tiles, lambda z: None if z >= 19 else s["b"](z))
        o["bcdh"] = option_bytes(tiles, lambda z: None if z >= 19 else s["b"](z), by_class=True, snap=True,
                                 dedup=True)
    for k in ("base", "a", "b", "c", "dedup_only", "d", "bcd", "h", "bcdh"):
        if k not in o:
            continue
        o[k]["pct_vs_base"] = round(100 * (o[k]["bytes"] - base) / base, 1)
    o["q_curve"] = q_curve(tiles, JOIN_VAR[src])
    o["per_zoom_b"] = per_zoom(tiles, s["b"])
    o["per_zoom_c"] = per_zoom(tiles, s["b"], by_class=True)
    o["density_q90"] = density(tiles, s["b"])
    o["density_c"] = density(tiles, s["b"], by_class=True)
    return o


def report(log=print) -> dict:
    """Aggregate rows-noaa.jsonl and rows-s2.jsonl (whichever exist) plus vector.json into bench-report.json."""
    out = {"q_by_class": Q_BY_CLASS, "hr_zmax": HR_ZMAX, "snap_tol": SNAP_TOL, "curve_every": CURVE_EVERY,
           "f": "skipped: Pillow in the gisnav env has no AVIF encoder, and AVIF decode in MapLibre Native iOS is "
                "unverified"}
    for src in ("noaa", "s2"):
        p = BENCH / f"rows-{src}.jsonl"
        if p.exists() and p.stat().st_size:
            out[src] = report_source(src)
            r = out[src]
            log(f"{src}: base {r['base']['bytes'] / 1e6:.2f} MB; " + ", ".join(
                f"{k} {r[k]['pct_vs_base']:+.1f} %" for k in ("a", "b", "c", "dedup_only", "d", "bcd"))
                + f"; e x{r['e']['ratio']}")
    vj = BENCH / "vector.json"
    if vj.exists():
        out["g"] = {k: {"mb": round(v["bytes"] / 1e6, 2), "pct": v["change_pct"]}
                    for k, v in json.loads(vj.read_text(encoding="utf-8")).items()}
    with (BENCH / "bench-report.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1)
    return out


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "noaa":
        bench_noaa(limit=int(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif what == "s2":
        bench_s2()
    elif what == "report":
        report()
    elif what == "heldout":
        bench_heldout()
        heldout_check()
    elif what == "heldout-check":
        heldout_check()
