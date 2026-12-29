"""Second levelling of a new square to its neighbours: python level.py <new dir> <out dir> <tile> [<tile> ...]

Replaces feather.py of #1259 (scripts/oneoff/imagery_mayaguana_2026_12_28). As there: the neighbours stay, only a slow offset per colour is added, no bottom detail is moved, mixed or made.
What is new, and why: README.md here. The offset is ONE surface over the whole square, not a strip that fades to nothing:
- at the drawn borders it takes the difference neighbour minus new (200 m cells, medians, within STRIP of the line);
- between them it is the most even surface there is (least sum of squared slopes), so it has no hump or hollow of its own inside the square;
- nowhere does a colour change by more than SLOPE grey levels per km: a condition of the fit, not a repair afterwards;
- where two neighbours disagree at a corner the misfit is shared by border, not by kilometre: a border of 4 km counts as much as one of 70 km (at most CAP times per km).
Neighbours mended by #1259 are read from its finished medians. Writes <tile>-median.tif and <tile>-level.json; settings are the same for every square."""
import concurrent.futures as cf
import json
import pickle
import shutil
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import scipy.sparse as sp
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.windows import Window
from scipy.ndimage import map_coordinates
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "imagery_mayaguana_2026_12_28"))
import feather as F                                                        # noqa: E402

from gisnav import paths                                                   # noqa: E402
from gisnav.imagery import bahamas as B                                    # noqa: E402
from gisnav.imagery import s2                                              # noqa: E402

DONE = paths.DATA / "work" / "bahamas" / "mayaguana-1259"
STRIP, SLOPE, EVEN, CAP, IT = 500.0, 3.3, 2.0, 4.0, 6000       # m; grey levels per km; evenness against fit in cells (2 = 400 m along the border); weight cap; steps
CELL = F.Q * F.R                                              # 200 m
M = F.N // F.Q


def grad(f):
    g = np.zeros((2,) + f.shape, np.float32)
    g[0, :-1], g[1, :, :-1] = f[1:] - f[:-1], f[:, 1:] - f[:, :-1]
    return g


def div(g):
    d = g[0] + g[1]
    d[1:] -= g[0, :-1]
    d[:, 1:] -= g[1, :, :-1]
    return -d                                                              # the transpose of grad


def surface(D, w, lim=SLOPE * CELL / 1000):
    """min 1/2 sum w (f - D)^2 + EVEN/2 sum |grad f|^2 with |grad f| <= lim in every cell. Exact start without the limit, then Chambolle-Pock."""
    n = D.shape[0]
    e = sp.diags([-np.ones(n), np.ones(n - 1)], [0, 1]).tolil()
    e[-1, -1] = 0
    e, i = e.tocsr(), sp.identity(n)
    gy, gx = sp.kron(e, i), sp.kron(i, e)
    f = splu((sp.diags(w.ravel()) + EVEN * (gy.T @ gy + gx.T @ gx) + 1e-9 * sp.identity(n * n)).tocsc()).solve((w * D).ravel()).reshape(D.shape).astype(np.float32)
    D, w = D.astype(np.float32), w.astype(np.float32)
    p, bar, t = EVEN * grad(f), f.copy(), 1 / np.sqrt(8.0)
    for k in range(IT):
        v = p + t * grad(bar)
        z = v / t                                                          # Moreau: prox of the conjugate
        q = z * (t / (t + EVEN))
        s = np.maximum(np.hypot(q[0], q[1]) / lim, 1)
        p = v - t * q / s
        old = f
        f = (f - t * div(p) + t * w * D) / (1 + t * w)
        bar = 2 * f - old
        if k % 250 == 249 and np.abs(f - old).max() < 1e-3 and np.hypot(*grad(f)).max() <= 1.005 * lim:
            break
    return f, k + 1


def main(src, dst, codes):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    sq = {c: s2.median_square(c, B.S2_JOB)[:2] for c in sorted(s2.plan(cache_only=True, job=B.S2_JOB)["tiles"])}
    parts = pickle.load(open(DONE / "parts.pkl", "rb"))
    mask = B.masks(cache_only=True)["s2"]
    now = {c: DONE / "ready" / "medians" / f"{c}-median.tif" for c in ("18QXK", "18QYK", "17RPK", "17RPL")}
    for c in codes:
        now.pop(c, None)
    for c in codes:
        epsg, box = sq[c]
        w, _, _, n = box.bounds
        ll = gpd.GeoSeries([box.buffer(3000)], crs=epsg).to_crs(4326).iloc[0]
        utm = lambda g: gpd.GeoSeries([g], crs=4326).to_crs(epsg).iloc[0]                       # noqa: E731, B023
        ras = lambda g: rasterize([g], out_shape=(F.N, F.N), transform=from_origin(w, n, F.R, F.R), fill=0).astype(bool)     # noqa: E731, B023
        water, own_g = ras(utm(mask.intersection(ll))), utm(parts[c]).simplify(20)
        new = F.coarse(src / f"{c}-median.tif", f"EPSG:{epsg}", w, n)
        yy, xx = np.mgrid[0:M, 0:M]
        cen = np.column_stack([(w + (xx + 0.5) * CELL).ravel(), (n - (yy + 0.5) * CELL).ravel()])
        num, wt, rec, lines = np.zeros((3, M, M)), np.zeros((M, M)), {}, []
        for k in sorted(sq):
            if k == c or k not in parts or (k in codes and k not in now):
                continue                                                   # a neighbour still to be made new is levelled to this one later
            nb = shapely.make_valid(parts[k]).intersection(ll)
            nb = utm(nb).simplify(20) if not nb.is_empty else nb
            if nb.is_empty or own_g.buffer(60).intersection(nb).area < 5e3:
                continue
            pts = shapely.get_coordinates(shapely.segmentize(own_g.buffer(60).intersection(nb.buffer(60)).boundary, 100))
            dist = cKDTree(pts).query(cen)[0].reshape(M, M)
            d = F.coarse(now.get(k, s2.median_path(k, B.S2_JOB)), f"EPSG:{epsg}", w, n) - new
            cc, good = F.cells(d, water & np.isfinite(d).all(0))
            good &= dist < STRIP
            if good.sum() < 5:
                print(c, k, "touch, but no common data", flush=True)
                continue
            lines.append((k, np.nan_to_num(cc), good))
        big = max(g.sum() for _, _, g in lines)
        for k, cc, g in lines:
            u = min(CAP, big / g.sum()) * g
            num += u * cc
            wt += u
            rec[k] = {"cells": int(g.sum()), "weight": round(float(min(CAP, big / g.sum())), 2), "difference_at_border": [round(float(v), 1) for v in np.median(cc[:, g], axis=1)]}
        D = num / np.maximum(wt, 1e-9)
        with cf.ProcessPoolExecutor(3) as ex:
            r = list(ex.map(surface, D, [wt] * 3))
        field = np.stack([q[0] for q in r])
        for k, cc, g in lines:
            rec[k]["left_over_grey_median_p90"] = [round(float(v), 1) for v in np.percentile(np.abs((cc - field).mean(0)[g]), [50, 90])]
        own = ras(own_g).reshape(M, F.Q, M, F.Q).any((1, 3))
        g = field.mean(0)
        slope = np.hypot(*np.gradient(g, CELL / 1000))[own]
        rec["steepest_colour_per_km"] = round(float(max(np.hypot(*grad(b)).max() for b in field) / CELL * 1000), 2)
        rec["steps_of_the_fit"] = [q[1] for q in r]
        rec["offset_grey"] = {"min": round(float(g[own].min()), 1), "median": round(float(np.median(g[own])), 1), "max": round(float(g[own].max()), 1)}
        rec["slope_grey_per_km"] = {"p50": round(float(np.median(slope)), 2), "p99": round(float(np.percentile(slope, 99)), 2), "max": round(float(slope.max()), 2)}
        out = dst / f"{c}-median.tif"
        shutil.copy2(src / f"{c}-median.tif", out)
        up = int(CELL / 10)
        with rasterio.open(out, "r+") as o:
            for bx in range(0, 10980, 1000):
                for by in range(0, 10980, 1000):
                    ww = Window(bx, by, min(1000, 10980 - bx), min(1000, 10980 - by))
                    a = o.read(window=ww)
                    if not a[3].any():
                        continue
                    co = np.meshgrid((np.arange(by, by + ww.height) + 0.5) / up - 0.5, (np.arange(bx, bx + ww.width) + 0.5) / up - 0.5, indexing="ij")
                    for b in range(3):
                        v = a[b] + map_coordinates(field[b], co, order=1, mode="nearest")
                        a[b] = np.where(a[3] > 0, np.clip(np.rint(v), 1, 255), 0)
                    o.write(a, window=ww)
        now[c] = out
        np.save(dst / f"{c}-field.npy", field.astype(np.float32))
        (dst / f"{c}-level.json").write_text(json.dumps(rec, indent=1))
        print(c, json.dumps(rec), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
