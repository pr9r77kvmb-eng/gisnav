"""Line 6 of the README: is the bottom detail the same as before? python detail.py <dir of new medians> <tile> [...]
Windows of 1.3 km (0.6 km at Mayaguana, whose banks are narrow) over the banks, at 10 m: old and new picture, detail between 10 and 60 m (mean of R, G, B less its blur). Used where the old
picture is clear (few pixels off the local red). Prints the middle correlation and the middle shift in pixels."""
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window
from scipy.ndimage import gaussian_filter

from gisnav.imagery import bahamas as B
from gisnav.imagery import orbview3 as O
from gisnav.imagery import s2

rng = np.random.default_rng(1259)
for c in sys.argv[2:]:
    a, b = rasterio.open(s2.median_path(c, B.S2_JOB)), rasterio.open(Path(sys.argv[1]) / f"{c}-median.tif")
    r, sh, win = [], [], [(x, y) for x in range(0, 10900, 100) for y in range(0, 10900, 100)]
    n = 128
    if c in ("18QXK", "18QYK"):
        n, win = 64, [(x, y) for x in range(0, 10900, 40) for y in range(0, 10900, 40)]
        x0, y0, w, h = {"18QXK": (8704, 1024, 2276, 2200), "18QYK": (0, 1500, 4420, 2100)}[c]
        win = [(x, y) for x, y in win if x0 <= x < x0 + w - n and y0 <= y < y0 + h - n]
    for x, y in rng.permutation(win):
        if len(r) >= 150:
            break
        w = Window(int(x), int(y), n, n)
        p, q = a.read(window=w).astype(np.float32), b.read(window=w).astype(np.float32)
        if (p[3] < 255).any() or (q[3] < 255).any() or (p == q).all():
            continue
        if not (np.median(q[2]) > 70 and np.median(q[0]) < 60 and np.median(q[2] - q[0]) > 40):       # bank water, not land, not deep
            continue
        red = p[0] - q[0]
        if np.mean(np.abs(red - np.median(red)) > 10) > 0.02:                                       # cloud or edges in the old one
            continue
        lp, lq = p[:3].mean(0), q[:3].mean(0)
        hp, hq = (gaussian_filter(t, 0.7) - gaussian_filter(t, 3.0) for t in (lp, lq))
        if hq.std() < 0.8:                                                                          # nothing to see there
            continue
        r.append(np.corrcoef(hp.ravel(), hq.ravel())[0, 1])
        dx, dy, pk = O.phase_shift(*(np.pad(t, (128 - n) // 2) for t in (hp, hq)))
        if pk > O.MIN_PEAK:
            sh.append((dx, dy))
    m = np.median(sh, axis=0) if len(sh) else (np.nan, np.nan)
    print(c, len(r), "windows, correlation middle", round(float(np.median(r)), 2) if r else None, "lowest tenth", round(float(np.percentile(r, 10)), 2) if r else None,
          "| shift px", np.round(m, 2).tolist(), "from", len(sh))
