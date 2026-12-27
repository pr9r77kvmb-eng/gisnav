"""Imagery trial, method A (task #1162): side-by-side pictures at the open sites.

    python scripts/oneoff/imagery_trial_a_look_2026_12_27.py OUT.jpg SITE ROW COL SIZE NAME=FOLDER [NAME=FOLDER ...] [--columns 3] [--px 560]

SIZE pixels of 1.07 m from ROW, COL of the site; the first picture is the sharp real one, then today's two, then the folders.
All colour pictures share one stretch; the sharp one has its own.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
import imagery_trial_score_2026_12_27 as S  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("site")
ap.add_argument("row", type=int)
ap.add_argument("col", type=int)
ap.add_argument("size", type=int)
ap.add_argument("pics", nargs="*")
ap.add_argument("--columns", type=int, default=3)
ap.add_argument("--px", type=int, default=560)
a = ap.parse_args()
d = Path("/data/gisnav/data/work/bahamas/sr-trial/open") / a.site
import rasterio  # noqa: E402

with rasterio.open(d / "truth.tif") as f:
    t, b = np.moveaxis(f.read(), 0, -1).astype(np.float32), tuple(f.bounds)
h, w = t.shape[:2]
if t.shape[2] == 1:
    t = np.repeat(t, 3, -1)
q = np.s_[a.row:a.row + a.size, a.col:a.col + a.size]
L = [("Sharp real picture", t)]
L += [(n, S.read_on(d / f, b, w, h)[0]) for n, f in (("Today: Sentinel-2", "s2.tif"), ("Today: composite", "composite.tif"))]
for p in a.pics:
    n, fo = p.split("=")
    for f in sorted(Path(fo).glob("*.tif")):
        v, ok = S.read_on(f, b, w, h)
        if ok.all():
            L.append((n, v))
            break
lo, hi = np.percentile(L[1][1][q], [0.5, 99.5], axis=(0, 1))
font = ImageFont.truetype("DejaVuSans.ttf", 20) if Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").exists() else ImageFont.load_default(20)
n, c = len(L), a.columns
W = Image.new("RGB", (c * (a.px + 6), -(-n // c) * (a.px + 34)), "white")
for k, (nm, v) in enumerate(L):
    u, (l0, h0) = v[q], (lo, hi) if k else np.percentile(v[q], [0.5, 99.5], axis=(0, 1))
    im = Image.fromarray(np.clip((u - l0) / np.maximum(h0 - l0, 1) * 255, 0, 255).astype(np.uint8)).resize((a.px, a.px), Image.BICUBIC)
    x, y = k % c * (a.px + 6), k // c * (a.px + 34)
    W.paste(im, (x, y + 28))
    ImageDraw.Draw(W).text((x + 4, y + 2), nm, "black", font)
    if k == 0:
        s = 50 / 1.07 * a.px / a.size
        ImageDraw.Draw(W).line((x + 12, y + a.px + 10, x + 12 + s, y + a.px + 10), "yellow", 5)
        ImageDraw.Draw(W).text((x + 16, y + a.px - 18), "50 m", "yellow", font)
W.save(a.out, quality=88)
