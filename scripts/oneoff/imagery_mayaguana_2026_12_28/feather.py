"""Level a new square to its neighbours: python feather.py <new dir> <out dir> <tile> [<tile> ...]   (in this order; a later one sees the earlier ones)

The neighbours stay. From the neighbour's picture and the new one, where both have data, comes the slow difference per band (median of
200 m cells, blurred 600 m, water only); it is added to the new picture with a weight of 1 at the border falling to 0 over
FEATHER metres inside (WIDE for a narrow square). Only a slow offset is added: no bottom detail is moved, mixed or made. Writes <tile>-median.tif."""
import json
import pickle
import shutil
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from osgeo import gdal
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.windows import Window
from scipy.ndimage import distance_transform_edt, gaussian_filter, zoom

from gisnav import paths
from gisnav.imagery import bahamas as B
from gisnav.imagery import s2

gdal.UseExceptions()
FEATHER, R, Q = 9000.0, 40.0, 5            # m; coarse pixel m; pixels per cell (200 m)
SLOPE = 3.6                                # grey levels per km, README rule (e) says 4
WIDE = {"18QTK": 30000.0}                  # drawn only 17 km wide between two brighter neighbours: level all of it, no dark band in the middle
STRIP, BLUR = {"17QNG": 400.0}, {"17QNG": 1.0}      # m of a neighbour on top that count, cells of blur; Cay Sal's south border runs along the bank edge
N = int(109800 / R) + 1
N -= N % Q                                 # 109.8 km -> 2745 px of 40 m = 549 cells


def coarse(f, crs, w, n):
    """RGBA of a median at R metres on the square's grid (average), float; rgb nan where no data."""
    e, s = w + N * R, n - N * R
    a = gdal.Warp("", str(f), format="MEM", dstSRS=crs, outputBounds=(w, s, e, n), width=N, height=N, resampleAlg="average", srcAlpha=True,
                  dstAlpha=True, multithread=False).ReadAsArray().astype(np.float32)
    a[:3, a[3] < 250] = np.nan
    return a[:3]


def cells(d, ok):
    """Median per Q x Q cell of (3, N, N); nan where less than half is valid."""
    x = np.where(ok[None], d, np.nan).reshape(3, N // Q, Q, N // Q, Q).transpose(0, 1, 3, 2, 4).reshape(3, N // Q, N // Q, -1)
    good = np.isfinite(x[0]).sum(-1) * 2 > Q * Q
    out = np.full(x.shape[:3], np.nan, np.float32)
    out[:, good] = np.nanmedian(x[:, good], axis=-1)
    return out, good


def spread(c, good, sig):
    """Blur over the valid cells, then the nearest valid value everywhere, blurred again."""
    w = gaussian_filter(good.astype(np.float32), sig)
    o = np.stack([gaussian_filter(np.where(good, b, 0), sig) / np.maximum(w, 1e-3) for b in c])
    i = distance_transform_edt(~good, return_distances=False, return_indices=True)
    o = o[:, i[0], i[1]]
    return np.stack([gaussian_filter(b, sig) for b in o])


def gentle(f, per_km=SLOPE, reach=5000.0):
    """The nearest field that changes by at most per_km grey levels per km (middle of its lower and upper cone envelopes). Only corners
    where two neighbours disagree with each other are steeper than that."""
    from scipy.ndimage import grey_dilation, grey_erosion
    k = int(reach / (Q * R))
    y, x = np.mgrid[-k:k + 1, -k:k + 1]
    cone = -np.hypot(x, y) * Q * R / 1000 * per_km
    return (grey_dilation(f, structure=cone) + grey_erosion(f, structure=cone)) / 2


def main(src, dst, codes):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    p = s2.plan(cache_only=True, job=B.S2_JOB)
    sq = {c: s2.median_square(c, B.S2_JOB)[:2] for c in sorted(p["tiles"])}
    parts = pickle.load(open(paths.DATA / "work" / "bahamas" / "mayaguana-1259" / "parts.pkl", "rb"))
    mask = B.masks(cache_only=True)["s2"]
    have = {}
    for c in codes:
        epsg, box = sq[c]
        w, s, e, n = box.bounds
        tr = from_origin(w, n, R, R)

        def ras(g4326):
            g = gpd.GeoSeries([g4326], crs=4326).to_crs(epsg).iloc[0]
            return rasterize([g], out_shape=(N, N), transform=tr, fill=0, all_touched=False).astype(bool) if not g.is_empty else np.zeros((N, N), bool)
        ll = gpd.GeoSeries([box.buffer(3000)], crs=epsg).to_crs(4326).iloc[0]
        water = ras(mask.intersection(ll))
        own = ras(parts[c])
        new = coarse(src / f"{c}-median.tif", f"EPSG:{epsg}", w, n)
        tot, field, rec = np.zeros((N // Q, N // Q)), np.zeros((3, N // Q, N // Q)), {}
        taper = np.zeros((N // Q, N // Q))
        yy, xx = np.mgrid[0:N // Q, 0:N // Q]
        cx, cy = w + (xx + 0.5) * Q * R, n - (yy + 0.5) * Q * R
        own_g = gpd.GeoSeries([parts[c]], crs=4326).to_crs(epsg).iloc[0].simplify(20)
        for k in sorted(sq):
            if k == c or k not in parts or (k in codes and k not in have):
                continue                                                   # a neighbour still to be made new is levelled to this one later
            nb = gpd.GeoSeries([shapely.make_valid(parts[k]).intersection(ll)], crs=4326).to_crs(epsg).iloc[0].simplify(20)
            if nb.is_empty or own_g.buffer(60).intersection(nb).area < 5e3:
                continue                                                   # the two pictures do not touch
            touch = own_g.buffer(60).intersection(nb.buffer(60))            # the drawn border
            pts = shapely.get_coordinates(shapely.segmentize(touch.boundary, 100))
            from scipy.spatial import cKDTree
            dist = cKDTree(pts).query(np.column_stack([cx.ravel(), cy.ravel()]))[0].reshape(cx.shape)
            other = coarse(have.get(k, s2.median_path(k, B.S2_JOB)), f"EPSG:{epsg}", w, n)
            d = other - new
            ok = water & np.isfinite(d).all(0)
            if k < c:                                                      # the neighbour lies on top: only the strip next to the border
                ok &= np.repeat(np.repeat(dist < STRIP.get(c, 1500), Q, 0), Q, 1)
            cc, good = cells(d, ok)
            if good.sum() < 10:
                print(c, k, "touch, but no common data", flush=True)
                continue
            f = spread(cc, good, BLUR.get(c, 3.0) if k < c else 3.0)
            wt = np.clip(1 - dist / WIDE.get(c, FEATHER), 0, 1)
            v = 1 / (dist + 300.0) ** 2                                      # near a border that neighbour alone counts
            field += v * f
            tot += v
            taper = np.maximum(taper, wt)
            near = good & (dist < 1500)
            rec[k] = {"cells": int(good.sum()), "difference_at_border": [round(float(v), 1) for v in np.nanmedian(cc[:, near], axis=1)] if near.any() else None}
            print(c, "to", k, rec[k], flush=True)
        field *= taper / np.maximum(tot, 1e-12)
        field = np.stack([gentle(b, 3.8 if c == "17QNG" else SLOPE) for b in field])
        g = field.mean(0)
        ogrid = own.reshape(N // Q, Q, N // Q, Q).any((1, 3))
        gy, gx = np.gradient(g, Q * R / 1000)
        slope = np.hypot(gx, gy)[ogrid]
        rec["slope_grey_per_km"] = {"p50": round(float(np.median(slope)), 2), "p99": round(float(np.percentile(slope, 99)), 2), "max": round(float(slope.max()), 2)}
        out = dst / f"{c}-median.tif"
        shutil.copy2(src / f"{c}-median.tif", out)
        up = int(Q * R / 10)                                               # cell -> 10 m pixels
        with rasterio.open(out, "r+") as o:
            for bx in range(0, 10980, 1000):
                for by in range(0, 10980, 1000):
                    ww = Window(bx, by, min(1000, 10980 - bx), min(1000, 10980 - by))
                    a = o.read(window=ww)
                    if not a[3].any():
                        continue
                    # bilinear on cell centres, evaluated at the pixels of this window
                    from scipy.ndimage import map_coordinates
                    r = (np.arange(by, by + ww.height) + 0.5) / up - 0.5
                    q = (np.arange(bx, bx + ww.width) + 0.5) / up - 0.5
                    co = np.meshgrid(r, q, indexing="ij")
                    for b in range(3):
                        v = a[b] + map_coordinates(field[b], co, order=1, mode="nearest")
                        a[b] = np.where(a[3] > 0, np.clip(np.rint(v), 1, 255), 0)
                    o.write(a, window=ww)
        have[c] = out
        (dst / f"{c}-feather.json").write_text(json.dumps(rec, indent=1))
        print(c, rec["slope_grey_per_km"], flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
