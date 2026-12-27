"""Imagery trial review (#1165): method C's two main numbers by a second route.
1. Acklins: does the pass of 2025-03-08 (raw file, own registration by phase correlation on today's Sentinel-2) confirm the detail that the picture
   made from the pass of 03-13 adds? FFT coherence on 256 px tiles; control = the 08 pass moved 150 m.
2. The share of the banks: counted from coverage.tif with the area of every cell."""
import math
from pathlib import Path
import numpy as np
import rasterio
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
from scipy.ndimage import gaussian_filter as G, shift
C = Path("/data/gisnav/data/work/bahamas/sr-trial/work-C")
PX = 1.194328566955879

z = np.load(C / "tmp/ack.npz")
h, w = z["k"].shape
m = PX * math.cos(math.radians(22.55))
b0 = transform_bounds(4326, 3857, -74.352, 22.5395, -74.309, 22.5605)
import sys
sys.path.insert(0, "scripts/oneoff/imagery_trial_c2_2026_12_27")
print("grid", w, h, "box", [round(v) for v in b0])
left, top = round(b0[0] / PX) * PX, round(b0[3] / PX) * PX
with rasterio.open(C / "pan/ack08.tif") as d, WarpedVRT(d, crs="EPSG:3857", transform=from_bounds(left, top - h * PX, left + w * PX, top, w, h), width=w, height=h,
                                                         resampling=rasterio.enums.Resampling.cubic) as v:
    p = v.read(1).astype(np.float64)
print("08 pass covers", round((p > 0).mean(), 3))
tone = lambda a: np.log(a.astype(np.float64).mean(-1) + 10)
ref, t = tone(z["s2"]), np.log(np.maximum(p, 1))
t = np.where(p > 0, t, np.median(t[p > 0]))
bp = lambda a: G(a, 5 / m) - G(a, 25 / m)
A, B = np.fft.fft2(bp(ref) * np.hanning(h)[:, None] * np.hanning(w)), np.fft.fft2(bp(t) * np.hanning(h)[:, None] * np.hanning(w))
cc = np.fft.ifft2(A * B.conj()).real
r = int(150 / m)
cc = np.fft.fftshift(cc)[h // 2 - r:h // 2 + r + 1, w // 2 - r:w // 2 + r + 1]
i, j = np.unravel_index(cc.argmax(), cc.shape)
print("08 moved, m east, north:", round((j - r) * m, 1), round(-(i - r) * m, 1))
t = shift(t, (i - r, j - r), order=1, mode="nearest")
ok = z["k"] & (shift((p > 0).astype(float), (i - r, j - r), order=0) > 0)
N = 256
win = np.outer(np.hanning(N), np.hanning(N))
f = np.hypot(*np.meshgrid(np.fft.fftfreq(N, m), np.fft.fftfreq(N, m))).clip(1e-9)
tiles = [(a, c) for a in range(0, h - N + 1, N) for c in range(0, w - N + 1, N) if ok[a:a + N, c:c + N].all()]


def spec(g):
    return np.stack([np.fft.fft2((g[a:a + N, c:c + N] - g[a:a + N, c:c + N].mean()) * win) for a, c in tiles])


T, F = spec(t), spec(np.roll(t, int(150 / m), 1))
print(len(tiles), "tiles; r against the 08 pass (10 to 90 % of tiles) | moved 150 m")
for nm in ("s2", "comp", "f13"):
    Q = spec(tone(z[nm]))
    for lo, hi in ((5, 8), (8, 12), (12, 20), (20, 40)):
        k = (1 / f >= lo) & (1 / f < hi)
        co = lambda X, Y: (X[:, k] * Y[:, k].conj()).real.sum(1) / np.sqrt((abs(X[:, k]) ** 2).sum(1) * (abs(Y[:, k]) ** 2).sum(1))
        q = co(Q, T)
        print(nm, f"{lo}-{hi} m", np.median(q).round(2), np.percentile(q, [10, 90]).round(2), "|", np.median(co(Q, F)).round(2))
with rasterio.open(C.parent / "deliver/C/coverage.tif") as d:
    v, tr = d.read(1), d.transform
lat = tr.f + (np.arange(v.shape[0]) + 0.5) * tr.e
cell = (0.0025 * 111.32) * (0.0025 * 110.8) * np.cos(np.radians(lat))[:, None] * np.ones(v.shape)
a = {i: float(cell[v == i].sum()) for i in range(1, 8)}
s = sum(a.values())
print("banks km2", round(s), {i: f"{100 * x / s:.1f} %" for i, x in a.items()})
yy = lat[:, None] * np.ones(v.shape)
xx = tr.c + (np.arange(v.shape[1]) + 0.5) * tr.a + 0 * yy
ex = (v == 4) & (yy > 23.2) & (xx < -75.6)
ak = np.isin(v, (4, 5, 6)) & (xx > -74.5) & (xx < -73.8) & (yy < 22.9) & (yy > 22.0)
gb = (v == 3) & (yy > 26)
for nm, k in (("Exuma scene", ex), ("Acklins and Crooked", ak), ("2020 strip by Grand Bahama", gb)):
    print(nm, round(float(cell[k].sum())), "km2 clear,", f"{100 * float(cell[k].sum()) / s:.1f} % of the banks")
