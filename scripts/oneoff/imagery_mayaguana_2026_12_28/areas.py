"""Cloud rests and patchwork in deep water, per named area: areas.py <imagery-s2.pmtiles> [name w s e n ...]
over12: share of the deep water over the area's median + 12 (mayaguana.py's measure, on z13 of imagery-s2);
red8: share whose RED is over the area's median + 8. Red light does not come back from a bottom deeper than about 6 m, so red in
deep water is cloud, haze or glint, never bottom; the blue slope that over12 also counts is left out. This is the cloud-rest measure.
patch: share whose red is more than 6 grey levels off its own 1.5 km median (cloud rests, cloud shadow, edges between dates)."""
import sys

import numpy as np
from scipy.ndimage import median_filter

import survey as V
from gisnav.imagery import tiles as T

AREAS = {"mayaguana west": (-73.20, 22.20, -72.961, 22.52), "mayaguana east": (-72.961, 22.20, -72.60, 22.52),
         "samana": (-73.90, 23.02, -73.55, 23.15), "plana": (-73.72, 22.55, -73.45, 22.65),
         "crooked-acklins north": (-74.40, 22.62, -73.78, 22.95), "acklins east": (-74.05, 22.15, -73.85, 22.60),
         "acklins south": (-74.45, 22.08, -74.05, 22.30),
         "inagua": (-73.75, 20.85, -72.95, 21.75), "cat-conception": (-75.80, 23.75, -74.95, 24.20), "rum cay": (-75.0, 23.55, -74.75, 23.75),
         "san salvador": (-74.62, 23.9, -74.38, 24.2)}


def grid(pic, b):
    x0, y0, x1, y1 = T.tile_range(list(b), V.Z)
    a = np.zeros(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256, 4), np.uint8)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            t = pic.tile(x, y)
            if t is not None:
                a[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = t
    c0 = int(((b[0] + 180) / 360 * 2 ** V.Z - x0) * 256)
    c1 = int(((b[2] + 180) / 360 * 2 ** V.Z - x0) * 256)
    return a[:, c0:c1], T.tile_area_km2(V.Z, y0) / 65536


def patch(lum, d, win=85, q=5):
    """|lum - 1.5 km median| over the deep water; the median is taken on a grid q times coarser, water only."""
    h, w = (lum.shape[0] // q) * q, (lum.shape[1] // q) * q
    blk = np.where(d, lum, np.nan)[:h, :w].reshape(h // q, q, w // q, q).swapaxes(1, 2).reshape(h // q, w // q, -1)
    m = np.full(blk.shape[:2], np.nan)
    ok = np.isfinite(blk).sum(-1) > q * q // 2
    m[ok] = np.nanmedian(blk[ok], axis=-1)
    k = win // q // 2
    p = np.pad(m, k, constant_values=np.nan)
    v = np.lib.stride_tricks.sliding_window_view(p, (2 * k + 1, 2 * k + 1))
    loc = np.full(m.shape, np.nan)
    ys, xs = np.nonzero(ok)
    loc[ys, xs] = np.nanmedian(v[ys, xs].reshape(len(ys), -1), axis=1)
    big = np.repeat(np.repeat(loc, q, 0), q, 1)
    r = lum[:h, :w] - big
    return r[d[:h, :w] & np.isfinite(big)]


def main():
    pic = V.Pic(sys.argv[1])
    for nm, b in AREAS.items():
        a, km2 = grid(pic, b)
        d = V.deep(a)
        lum = a[..., :3].astype(np.float32).mean(-1)
        if d.sum() < 500:
            print(nm, "no deep water")
            continue
        m = np.median(lum[d])
        red = a[..., 0].astype(np.float32)
        r = patch(red, d)
        print(f"{nm:24s} deep {d.sum() * km2:7.1f} km2  median {m:5.1f}  over12 {np.mean(lum[d] > m + 12):.3f}  red {np.median(red[d]):4.1f}  red8 {np.mean(red[d] > np.median(red[d]) + 8):.3f}"
              f"  patch>6 {np.mean(np.abs(r) > 6):.3f}  patch>12 {np.mean(np.abs(r) > 12):.3f}")


if __name__ == "__main__":
    main()
