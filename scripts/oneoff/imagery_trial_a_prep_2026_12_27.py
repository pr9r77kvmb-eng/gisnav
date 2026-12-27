"""Imagery trial, method A (task #1162), step 1: the inputs of the upscaling models and the pairs for our own one.

    python scripts/oneoff/imagery_trial_a_prep_2026_12_27.py areas OUT [--workers 4]
    python scripts/oneoff/imagery_trial_a_prep_2026_12_27.py pairs OUT [--workers 4]

areas: OUT/area/<id>.npz (z15 grid with a rim of RIM px: Sentinel-2, the mosaic moved onto it, its cloud mask) and
       OUT/utm/<id>-<tile>.npz (the Sentinel-2 medians on their own 10 m grid, with near infrared).
pairs: OUT/pairs/<source>-<x>-<y>.npz per z13 block outside the 12 areas of the trial and GUARD m round them: the same inputs
       and, as the answer, the NOAA 2019 aerials (the project's own z17 tiles) or OrbView-3 (2005) at z17, moved onto the
       Sentinel-2 grid, brought to its contrast, with the share of agreement between the two dates as weight.
Run in the gisnav environment. Trial only: nothing goes into a pack.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import imagery_trial_prep_2026_12_27 as P0  # noqa: E402
import imagery_trial_score_2026_12_27 as S  # noqa: E402

from gisnav import paths  # noqa: E402
from gisnav.imagery import composite as C  # noqa: E402
from gisnav.imagery import orbview3 as O  # noqa: E402

RIM = 32                       # z15 px of extra ground round every input
GUARD = 600.0                  # EPSG:3857 m round the trial's areas that no pair may touch
BAH = paths.DATA / "work" / "bahamas"
TRIAL = BAH / "sr-trial"
NOAA_DB = BAH / "imagery" / "water-bahamas-noaa-q90.sqlite"
R15 = P0.R15


def z15_inputs(x15: int, y15: int, w: int, h: int):
    """Sentinel-2 RGBA, the mosaic's RGBA moved onto it (the shift of each z13 block, blended between blocks) and its cloud
    mask, at z15 with RIM px more on every side."""
    import rasterio
    from rasterio.windows import Window
    from scipy.ndimage import map_coordinates
    x0, y0, W, H = x15 - RIM, y15 - RIM, w + 2 * RIM, h + 2 * RIM
    b = P0.bounds15(x0, y0, W, H)
    ref = O.reference(b, W, H)
    with rasterio.open(C.MOSAIC) as s:
        c0, r0 = round((b[0] - s.transform.c) / s.transform.a), round((s.transform.f - b[3]) / -s.transform.e)
        pl = np.moveaxis(s.read(window=Window(c0, r0, W, H), boundless=True, fill_value=0), 0, -1)
    k = 512                                               # shift from windows of about 2.2 km, median-smoothed over the picture
    pts, sh = [], []
    for i in range(0, max(H - k, 0) + 1, max(min(k // 2, H - k), 1)):
        for j in range(0, max(W - k, 0) + 1, max(min(k // 2, W - k), 1)):
            q = np.s_[i:i + k, j:j + k]
            ok = (pl[q][..., 3] == 255) & (ref[q][..., 3] == 255)
            if ok.mean() > 0.2:
                dx, dy, pk = O.phase_shift(O._highpass(C.luma(ref[q]), ok), O._highpass(C.luma(pl[q]), ok))
                if pk >= O.MIN_PEAK and abs(dx - C.SHIFT0[0]) < 2.5 and abs(dy - C.SHIFT0[1]) < 2.5:
                    pts.append((i + k / 2, j + k / 2))
                    sh.append((dx, dy))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    if pts:                                               # a smooth field: inverse square distance over 2 km
        num, den = np.zeros((2, H, W), np.float32), np.zeros((H, W), np.float32)
        for (pi, pj), (dx, dy) in zip(pts, sh):
            g = 1 / (((yy - pi) ** 2 + (xx - pj) ** 2) + 250.0 ** 2)
            num[0] += g * dx
            num[1] += g * dy
            den += g
        fx, fy = num / den
    else:
        fx, fy = np.full((H, W), C.SHIFT0[0], np.float32), np.full((H, W), C.SHIFT0[1], np.float32)
    mv = np.stack([np.clip(np.rint(map_coordinates(pl[..., c].astype(np.float32), [yy + fy, xx + fx], order=3 if c < 3 else 0,
                                                   mode="nearest")), 0, 255) for c in range(4)], -1).astype(np.uint8)
    f = C.F
    Hc, Wc = H // f * f, W // f * f
    cloud = np.zeros((H, W), bool)
    px_m = R15 * math.cos(math.radians(P0.lonlat(x15, y15)[1]))
    cloud[:Hc, :Wc] = cloud_rect(mv[:Hc, :Wc], ref[:Hc, :Wc], px_m)
    return ref, mv, cloud | (mv[..., 3] < 255), {"shifts": [[round(float(v), 2) for v in s] for s in sh]}


def cloud_rect(pl, ref, px_m):
    """composite.mosaic_cloud on a picture that need not be square: run on square windows, results joined."""
    H, W = ref.shape[:2]
    n = min(1024, H, W)
    out = np.zeros((H, W), bool)
    for i in sorted({*range(0, H - n + 1, n), H - n}):
        for j in sorted({*range(0, W - n + 1, n), W - n}):
            q = np.s_[i:i + n, j:j + n]
            out[q] |= C.mosaic_cloud(pl[q], ref[q], np.ones((n, n), bool), px_m)
    return out


def area_job(a):
    import rasterio
    import shapely
    from osgeo import gdal
    from rasterio.warp import transform_bounds

    from gisnav.sdb import refl
    r, out = a
    x15, y15, w, h = r["z13"][0] * 1024, r["z13"][1] * 1024, r["z13"][2] * 1024, r["z13"][3] * 1024
    ref, mv, cloud, log = z15_inputs(x15, y15, w, h)
    b = P0.bounds15(x15 - RIM, y15 - RIM, w + 2 * RIM, h + 2 * RIM)
    nir = np.moveaxis(P0.s2_bands(b, w + 2 * RIM, h + 2 * RIM), 0, -1)[..., 3]
    (out / "area").mkdir(parents=True, exist_ok=True)
    (out / "utm").mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "area" / f"{r['id']}.npz", s2=ref, mosaic=mv, cloud=cloud, nir=nir, bounds=np.array(b))
    names = []
    for order, (f, e) in enumerate(O._medians()):             # as drawn: later ones on top
        if not e.intersects(shapely.box(*b)):
            continue
        code = Path(f).name[:5]
        with rasterio.open(f) as d:
            bb = transform_bounds(3857, d.crs, *b, densify_pts=21)
            t = d.transform
            c0, r0 = math.floor((bb[0] - t.c) / 10) - 16, math.floor((t.f - bb[3]) / 10) - 16
            c1, r1 = math.ceil((bb[2] - t.c) / 10) + 16, math.ceil((t.f - bb[1]) / 10) + 16
            win = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
            rgba = np.moveaxis(d.read(window=win, boundless=True, fill_value=0), 0, -1)
            ub = (t.c + c0 * 10, t.f - r1 * 10, t.c + c1 * 10, t.f - r0 * 10)
            wkt, epsg = d.crs.to_wkt(), d.crs.to_epsg()
        if (rgba[..., 3] > 0).mean() < 0.001:
            continue
        bands = None
        for res in (10, 20):
            g = refl.workdir(res) / f"{code}.tif"
            if g.exists():
                bands = gdal.Warp("", str(g), format="MEM", dstSRS=f"EPSG:{epsg}", outputBounds=ub, width=c1 - c0, height=r1 - r0,
                                  resampleAlg="cubic", srcNodata=0, dstNodata=0).ReadAsArray().astype(np.float32)
                break
        np.savez_compressed(out / "utm" / f"{r['id']}-{order:02d}-{code}.npz", rgba=rgba, refl=bands, refl_res=res,
                            bounds=np.array(ub), epsg=epsg, wkt=wkt)
        names.append((code, res, round(float((rgba[..., 3] > 0).mean()), 3)))
    return r["id"], names, log


def areas3857():
    return [a["bounds_3857"] for a in json.loads((TRIAL / "areas.json").read_text())]


def noaa_truth(x: int, y: int):
    """(luma uint8, valid) at z17 of a z13 block from the project's NOAA tiles."""
    from PIL import Image
    c = sqlite3.connect(f"file:{NOAA_DB}?mode=ro", uri=True)
    t, ok = np.zeros((4096, 4096), np.uint8), np.zeros((4096, 4096), bool)
    for tx, ty, d in c.execute("select x,y,data from tiles where z=17 and x between ? and ? and y between ? and ?",
                               (x * 16, x * 16 + 15, y * 16, y * 16 + 15)):
        a = np.asarray(Image.open(io.BytesIO(d)).convert("RGBA"))
        q = np.s_[(ty - y * 16) * 256:(ty - y * 16 + 1) * 256, (tx - x * 16) * 256:(tx - x * 16 + 1) * 256]
        t[q], ok[q] = np.rint(a[..., :3].mean(-1)), a[..., 3] == 255
    c.close()
    return t.astype(np.float32), ok


def orb_truth(x: int, y: int, eid: str, shift):
    a, ok = P0.read_truth(f"orbview3:{eid}", P0.bounds15(x * 1024, y * 1024, 1024, 1024), 4096, 4096, shift)
    return a[..., 0], ok


def pair_job(a):
    from scipy.ndimage import binary_erosion, gaussian_filter, map_coordinates
    from scipy.ndimage import zoom
    src, x, y, out = a[:4]
    f = Path(out) / "pairs" / f"{src}-{x}-{y}.npz"
    if f.exists():
        return f.name, "there"
    t, ok = noaa_truth(x, y) if src == "noaa" else orb_truth(x, y, a[4], a[5])
    b = P0.bounds15(x * 1024, y * 1024, 1024, 1024)
    r17 = R15 / 4
    for e in areas3857():                                     # nothing in or near the trial's areas
        i0, i1 = math.floor((b[3] - e[3] - GUARD) / r17), math.ceil((b[3] - e[1] + GUARD) / r17)
        j0, j1 = math.floor((e[0] - GUARD - b[0]) / r17), math.ceil((e[2] + GUARD - b[0]) / r17)
        if i1 > 0 and j1 > 0:
            ok[max(i0, 0):max(i1, 0), max(j0, 0):max(j1, 0)] = False
    if ok.mean() < 0.03:
        return f.name, "too little"
    ref, mv, cloud, _ = z15_inputs(x * 1024, y * 1024, 1024, 1024)
    core = ref[RIM:-RIM, RIM:-RIM]
    if src != "noaa":
        dark = float(np.percentile(t[ok], 0.5))
        t = np.maximum(t - dark, 0) * (60.0 / max(float(np.median(t[ok])) - dark, 1.0))
    # line up on Sentinel-2, twice
    sh = np.zeros(2)
    small = lambda v: v.reshape(1024, 4, 1024, 4).mean((1, 3))  # noqa: E731
    yy, xx = np.mgrid[0:4096, 0:4096].astype(np.float32)
    for _ in range(2):
        o15 = small(ok.astype(np.float32)) > 0.99
        o15 &= core[..., 3] == 255
        dx, dy, pk = O.phase_shift(O._highpass(small(t), o15), O._highpass(C.luma(core), o15))
        if pk < 0.05 or math.hypot(dx, dy) > 5:
            break
        t = map_coordinates(t, [yy - dy * 4, xx - dx * 4], order=1, mode="nearest")
        ok = map_coordinates(ok.astype(np.float32), [yy - dy * 4, xx - dx * 4], order=1, mode="constant") > 0.99
        sh += (dx, dy)
    # agreement of the two dates in 20 to 80 m waves and the contrast of today's picture, at z15
    px = R15 * math.cos(math.radians(P0.lonlat(x * 1024, y * 1024)[1]))
    o15 = small(ok.astype(np.float32)) > 0.99
    o15 &= core[..., 3] == 255
    o15 = binary_erosion(o15, iterations=3)
    if o15.mean() < 0.03:
        return f.name, "too little after lining up"
    A, B = S.band(S.tone(small(t)), o15, 20, 80, px), S.band(S.tone(C.luma(core)), o15, 20, 80, px)

    def local(v, m):
        q = m / px
        return gaussian_filter(np.where(o15, v, 0).astype(np.float32), q) / np.maximum(gaussian_filter(o15.astype(np.float32), q), 1e-3)
    va, vb, vab = (local(v, 40) for v in (A * A, B * B, A * B))
    c = np.where(o15, vab / np.sqrt(np.maximum(va * vb, 1e-12)), 0)
    good = o15 & (c > 0.6)
    if good.mean() < 0.005:
        return f.name, "dates do not agree"
    g0 = float(B[good].std() / max(A[good].std(), 1e-9))
    wa, wb = (gaussian_filter(np.where(good, v, 0).astype(np.float32), 250 / px) for v in (A * A, B * B))
    n = gaussian_filter(good.astype(np.float32), 250 / px)
    gain = np.sqrt((wb + 0.02 * g0 ** 2 * A[good].var()) / (wa + 0.02 * A[good].var() + 1e-12))
    gain = np.where(n > 1e-3, gain, g0).clip(0.2, 5)
    np.savez_compressed(f, s2=ref, mosaic=mv, cloud=cloud, truth=np.clip(np.rint(t), 0, 255).astype(np.uint8),
                        agree=np.clip(c * 100, 0, 100).astype(np.uint8), quiet=((np.sqrt(np.maximum(va, 0)) * gain < P0.QUIET) &
                        (np.sqrt(np.maximum(vb, 0)) < P0.QUIET) & o15), gain=zoom(gain, 1 / 16, order=1).astype(np.float32),
                        shift=sh, px=px)
    return f.name, f"ok {o15.mean():.2f} agree>.35 {float((c > .35).mean()):.2f} gain {g0:.2f} shift {sh.round(2).tolist()} pk {pk:.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["areas", "pairs"])
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    os.nice(10)
    out = Path(a.out)
    if a.step == "areas":
        jobs, fn = [(r, out) for r in json.loads((TRIAL / "areas.json").read_text())], area_job
    else:
        (out / "pairs").mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(f"file:{NOAA_DB}?mode=ro", uri=True)
        jobs = [("noaa", x, y, str(out)) for x, y in sorted(set(c.execute("select x/16,y/16 from tiles where z=17")))]
        table = json.loads((O.workdir() / "scenes.json").read_text())
        import shapely
        fp = {e: O.footprint(e) for e, r in table.items() if O.drawn(r)}
        for x, y in O.blocks(table):
            (w, n), (e4, s4) = P0.lonlat(x * 1024, y * 1024), P0.lonlat(x * 1024 + 1024, y * 1024 + 1024)
            box = shapely.box(w, s4, e4, n)
            best = max(((fp[e].intersection(box).area, e) for e in fp), default=(0, ""))
            if best[0] > 0.05 * box.area:
                r = table[best[1]]["register"]
                jobs.append(("orb", x, y, str(out), best[1], (r["dx_m"], r["dy_m"])))
        fn = pair_job
        if a.limit:
            jobs = jobs[:: max(len(jobs) // a.limit, 1)]
        print(len(jobs), "blocks", flush=True)
    with ProcessPoolExecutor(a.workers, get_context("spawn")) as ex:
        for r in ex.map(fn, jobs):
            print(*r, flush=True)


if __name__ == "__main__":
    main()
