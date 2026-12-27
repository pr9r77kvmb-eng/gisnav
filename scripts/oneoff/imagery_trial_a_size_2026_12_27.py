"""Imagery trial, method A (task #1162): what the pictures would weigh in the pack.

    PY scripts/oneoff/imagery_trial_a_size_2026_12_27.py FOLDER_OF_Z17_FILES

FOLDER_OF_Z17_FILES, such as work-A/out/e2t-x1.5-k.8 (what lies in deliver/A is z16 already).

WebP q87 tiles of 256 px over water, as the pack's composite layer, at z15, z16 and z17, of every delivered area; scaled to the whole
layer by the composite's own size there: whole layer = (this picture's bytes / the composite's z15 bytes on the same ground) x the
291.0 MB the composite weighs in the pack (decision 0045, 119,755 km2).
"""
import io
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

TRIAL, LAYER_MB = Path("/data/gisnav/data/work/bahamas/sr-trial"), 291.0


def tiles(a: np.ndarray, water: np.ndarray, q: int = 87) -> int:
    n = 0
    for i in range(0, a.shape[0], 256):
        for j in range(0, a.shape[1], 256):
            w = water[i:i + 256, j:j + 256]
            if not w.any():
                continue
            p = a[i:i + 256, j:j + 256]
            im = Image.fromarray(p if w.all() else np.dstack([p, w.astype(np.uint8) * 255]))
            b = io.BytesIO()
            im.save(b, "WEBP", quality=q, method=4)
            n += b.tell()
    return n


def one(f):
    f = Path(f)
    d = TRIAL / "inputs" / f.stem
    with rasterio.open(d / "water-z15.tif") as s:
        w = s.read(1) > 0
    with rasterio.open(d / "composite-mosaic-only-z15.tif") as s:
        c = np.moveaxis(s.read([1, 2, 3]), 0, -1)
    with rasterio.open(f) as s:
        a = np.ascontiguousarray(np.moveaxis(s.read(), 0, -1))
    out = {"composite z15": tiles(np.ascontiguousarray(c), w)}
    for z, k in ((15, 4), (16, 2), (17, 1)):
        h, v = a.shape[0] // k, a.shape[1] // k
        b = a if k == 1 else np.rint(a.reshape(h, k, v, k, 3).mean((1, 3), dtype=np.float32)).astype(np.uint8)
        out[f"z{z}"] = tiles(b, np.repeat(np.repeat(w, 4 // k, 0), 4 // k, 1))
    return f.stem, out


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as ex:
        r = dict(ex.map(one, sorted(str(p) for p in Path(sys.argv[1]).glob("[DO]?.tif"))))
    print(json.dumps(r))
    s = {k: sum(v[k] for v in r.values()) for k in next(iter(r.values()))}
    per = {k: sorted(v[k] / v["composite z15"] * LAYER_MB for v in r.values()) for k in s}
    for k in s:
        print(f"{k}: {s[k] / 1e6:.2f} MB here; whole Bahamas about {s[k] / s['composite z15'] * LAYER_MB:.0f} MB"
              f" (single areas give {per[k][0]:.0f} to {per[k][-1]:.0f})")
