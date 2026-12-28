"""Place of the finished tiles by another route: tiles read from the built pack, against today's map (with Planet detail, which the fit
did not use), plain cross-correlation. Pairs of 2 x 2 tiles, drawn by seed among those wholly drawn: place_check.py"""
import io

import numpy as np
from gisnav import paths
from PIL import Image
from pmtiles.reader import MmapSource, Reader, all_tiles
from scipy.ndimage import gaussian_filter

def shift(b, a):
    """How far a must move (down, right) in pixels to lie best on b, and the correlation there."""
    c = np.fft.fftshift(np.fft.ifft2(np.fft.fft2(b) * np.conj(np.fft.fft2(a))).real) / np.sqrt((a * a).sum() * (b * b).sum())
    i, j = np.unravel_index(c.argmax(), c.shape)
    q = lambda l, m, r: 0.5 * (l - r) / (l - 2 * m + r)                                     # noqa: E731
    h = len(a) // 2
    return (i - h + q(c[i - 1, j], c[i, j], c[i + 1, j]), j - h + q(c[i, j - 1], c[i, j], c[i, j + 1])), c[i, j]


T = paths.pack("bahamas") / "tiles"
f, g = open(T / "imagery-cbers.pmtiles", "rb"), open(T / "imagery-composite.pmtiles", "rb")
new, old = Reader(MmapSource(f)), Reader(MmapSource(g))
keys = {(x, y) for (z, x, y), _ in all_tiles(MmapSource(f))}
im = lambda b: np.asarray(Image.open(io.BytesIO(b)).convert("RGBA")).astype(float)                                   # noqa: E731
quads = sorted((x // 2, y // 2) for x, y in keys if x % 2 == 0 and y % 2 == 0 and {(x + 1, y), (x, y + 1), (x + 1, y + 1)} <= keys)
rng, out = np.random.default_rng(20261227), []
for x, y in rng.permutation(quads):
    o = old.get(15, int(x), int(y))
    n = np.vstack([np.hstack([im(new.get(16, int(2 * x + i), int(2 * y + j))) for i in (0, 1)]) for j in (0, 1)])
    if o is None or (n[..., 3] > 250).mean() < 0.9:
        continue
    a = n[..., 1]
    b = np.asarray(Image.open(io.BytesIO(o)).convert("RGB").resize(a.shape, Image.BICUBIC)).astype(float)[..., 1]
    # only detail under about 12 m: CBERS on one side, mostly Planet on the other; the broad colour of both is Sentinel-2
    a, b = (z - gaussian_filter(z, 2.5) for z in (a, b))
    if a.std() < 1 or b.std() < 0.7:                         # an even bottom has nothing to compare
        continue
    w = np.outer(np.hanning(len(a)), np.hanning(len(a)))
    s, e = shift((b - b.mean()) * w, (a - a.mean()) * w)
    out.append((*(np.array(s) * 2.387 * np.cos(np.radians(22.5))), e))
    if len(out) == 80:
        break
v = np.array(out)
d = np.hypot(v[:, 0], v[:, 1])
bad = v[:, 2] < 0.15                                          # no common pattern found
print(int(bad.sum()), "of", len(v), "without a common pattern, left out")
v, d = v[~bad], d[~bad]
print(len(quads), "groups,", len(v), "measured; shift north-south, east-west, median m", np.median(v[:, :2], 0).round(2), "| correlation", np.median(v[:, 2]).round(2), "| distance median", np.median(d).round(2), "90 %", np.percentile(d, 90).round(2), "max", d.max().round(2))
