"""Straight seams and cloud rests in the Bahamas Sentinel-2 picture (imagery-s2, z13 of a pack file). Reads only.

    python survey.py <imagery-s2.pmtiles> <out.json>

Seams: along every drawn border of the Sentinel-2 squares (a square is on top of the ones later in code order), per
2 km of border, the median of (just outside - just inside), 40 to 200 m from the line, in grey levels (mean of R, G, B).
The same is measured on lines 0.6 and 1.2 km either side; `ctl` is the largest of those four: what the sea does by itself.
Cloud rests: per 0.1 degree cell, the share of the deep water more than 12 grey levels over the cell's own median (the
measure of scripts/oneoff/imagery_cbers_2026_12_27/mayaguana.py, same deep-water test).
"""
import io
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer

from gisnav.imagery import bahamas as B
from gisnav.imagery import composite as K
from gisnav.imagery import s2
from gisnav.imagery import tiles as T

Z = 13
SEG = 2000.0


class Pic:
    """Random access to the z13 pixels of the archive (tiles decoded once, kept)."""

    def __init__(self, f):
        self.ix, self.t = K._PackIndex(Path(f)), {}

    def tile(self, x, y):
        k = (x, y)
        if k not in self.t:
            if len(self.t) > 4000:
                self.t.clear()
            b = self.ix.get(Z, x, y)
            self.t[k] = None if b is None else np.asarray(Image.open(io.BytesIO(b)).convert("RGBA"))
        return self.t[k]

    def at(self, X, Y):
        """RGBA at EPSG:3857 points (n arrays); alpha 0 = nothing."""
        r = T.res(Z)
        px, py = np.floor((X + T.ORIGIN) / r).astype(int), np.floor((T.ORIGIN - Y) / r).astype(int)
        out = np.zeros(X.shape + (4,), np.uint8)
        tx, ty = px >> 8, py >> 8
        for k in set(zip(tx.ravel().tolist(), ty.ravel().tolist())):
            t = self.tile(*k)
            if t is not None:
                m = (tx == k[0]) & (ty == k[1])
                out[m] = t[py[m] & 255, px[m] & 255]
        return out


def deep(p):
    q = p[..., :3].astype(int)
    lum = q.mean(-1)
    return (p[..., 3] > 200) & (q[..., 0] < 75) & (lum < 90) & (q[..., 2] - q[..., 1] > 8)


def step(pic, tr, x, y, nx, ny):
    """Outside minus inside along the points (x, y), normal (nx, ny) pointing out; (all water, deep water) and counts."""
    off = np.arange(40.0, 201.0, 20.0)
    v = []
    for s in (1.0, -1.0):
        X, Y = tr.transform(x[:, None] + s * nx * off[None], y[:, None] + s * ny * off[None])
        v.append(pic.at(X, Y))
    ok = (v[0][..., 3] > 200).all(1) & (v[1][..., 3] > 200).all(1)
    dp = ok & (deep(v[0]).mean(1) > 0.6) & (deep(v[1]).mean(1) > 0.6)
    lum = [np.median(a[..., :3].astype(float).mean(-1), axis=1) for a in v]
    d = lum[0] - lum[1]
    return (float(np.median(d[ok])) if ok.sum() >= 15 else None, float(np.median(d[dp])) if dp.sum() >= 15 else None,
            int(ok.sum()), int(dp.sum()), float(np.median(lum[1][dp])) if dp.sum() >= 15 else None)


def squares():
    p = s2.plan(cache_only=True, job=B.S2_JOB)
    out = {}
    for c in sorted(p["tiles"]):
        with rasterio.open(s2.median_path(c, B.S2_JOB)) as ds:
            out[c] = (ds.crs.to_epsg(), tuple(ds.bounds))
    return out


def seams(pic):
    sq = squares()
    codes = list(sq)
    rows = []
    for i, c in enumerate(codes):
        epsg, (w, s, e, n) = sq[c]
        to3857 = Transformer.from_crs(epsg, 3857, always_xy=True)
        toll = Transformer.from_crs(epsg, 4326, always_xy=True)
        t = np.arange(0, e - w, 50.0) + 25
        for side, (x, y, nx, ny) in {"E": (np.full_like(t, e), s + t, 1, 0), "W": (np.full_like(t, w), s + t, -1, 0),
                                     "N": (w + t, np.full_like(t, n), 0, 1), "S": (w + t, np.full_like(t, s), 0, -1)}.items():
            show = np.ones(len(t), bool)                    # hidden where an earlier square lies on top
            for k in codes[:i]:
                ek, (kw, ks, ke, kn) = sq[k]
                xx, yy = (x, y) if ek == epsg else Transformer.from_crs(epsg, ek, always_xy=True).transform(x, y)
                show &= ~((xx > kw) & (xx < ke) & (yy > ks) & (yy < kn))
            for a in np.arange(0, e - w, SEG):
                m = show & (t >= a) & (t < a + SEG)
                if m.sum() < 15:
                    continue
                r = step(pic, to3857, x[m], y[m], nx, ny)
                if r[0] is None:
                    continue
                ctl = [step(pic, to3857, x[m] + nx * o, y[m] + ny * o, nx, ny) for o in (-1200, -600, 600, 1200)]
                lon, lat = toll.transform(x[m].mean(), y[m].mean())
                rows.append({"tile": c, "side": side, "lon": round(lon, 4), "lat": round(lat, 4), "step": r[0], "step_deep": r[1],
                             "n": r[2], "n_deep": r[3], "in_deep": r[4],
                             "ctl": max((abs(q[0]) for q in ctl if q[0] is not None), default=None),
                             "ctl_deep": max((abs(q[1]) for q in ctl if q[1] is not None), default=None)})
    return rows


def cells(pic):
    b = B.masks(cache_only=True)["s2"].bounds
    x0, y0, x1, y1 = T.tile_range(list(b), Z)
    acc = {}
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            t = pic.tile(x, y)
            if t is None:
                continue
            w, s, e, n = T.tile_lonlat_bbox(Z, x, y)
            d = deep(t)
            if d.any():
                acc.setdefault((round(np.floor((w + e) / 2 * 10) / 10, 1), round(np.floor((s + n) / 2 * 10) / 10, 1)), []).append(
                    (t[..., :3].astype(np.float32).mean(-1)[d], T.tile_area_km2(Z, y) / 65536))
    out = []
    for (lo, la), v in acc.items():
        q, a = np.concatenate([i[0] for i in v]), v[0][1]
        m = float(np.median(q))
        out.append({"lon": lo, "lat": la, "deep_km2": round(len(q) * a, 1), "median": round(m, 1),
                    "over12": round(float((q > m + 12).mean()), 3), "under8": round(float((q < m - 8).mean()), 3),
                    "over12_km2": round(float((q > m + 12).sum() * a), 2)})
    return out


if __name__ == "__main__":
    pic = Pic(sys.argv[1])
    r = {"file": sys.argv[1], "seams": seams(pic), "cells": cells(pic)}
    Path(sys.argv[2]).write_text(json.dumps(r, indent=0))
    print(len(r["seams"]), "border pieces,", len(r["cells"]), "cells")
