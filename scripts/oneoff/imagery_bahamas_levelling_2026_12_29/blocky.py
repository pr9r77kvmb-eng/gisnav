"""Is the shipped picture softer or blockier? python blocky.py <tiles dir old> <tiles dir new>
Whole opaque tiles of the bank square (18QTK), and the unchanged neighbours within 0.15 degrees, zoom 14 and 15, grey = mean of R, G, B.
block: mean jump across the 16-pixel lines of WebP over the mean jump elsewhere (1 = none). detail: spread of the 1 to 5 pixel detail. flat: share of 16 x 16 blocks without any texture (spread under 0.3)."""
import io
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from PIL import Image
from region import changed
from scipy.ndimage import gaussian_filter

from gisnav.imagery import composite as K
from gisnav.imagery import tiles as T


def stat(ix, z, g):
    a = []
    shapely.prepare(g)
    x0, y0, x1, y1 = T.tile_range(list(gpd.GeoSeries([g], crs=3857).to_crs(4326).total_bounds), z)
    on, off, det, flat = [], [], [], []
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if not g.contains(shapely.box(*T.tile_bounds_3857(z, x, y))) or (b := ix.get(z, x, y)) is None:
                continue
            q = np.asarray(Image.open(io.BytesIO(b)).convert("RGBA")).astype(np.float32)
            if (q[..., 3] < 255).any():
                continue
            q = q[..., :3].mean(-1)
            a.append(q.mean())
            for d in (np.abs(np.diff(q, axis=0)).mean(1), np.abs(np.diff(q, axis=1)).mean(0)):
                on.append(d[15::16].mean())
                off.append(np.delete(d, np.s_[15::16]).mean())
            det.append((gaussian_filter(q, 1) - gaussian_filter(q, 5)).std())
            flat.append((q.reshape(16, 16, 16, 16).std((1, 3)) < 0.3).mean())
    return {"tiles": len(a), "grey": round(float(np.mean(a)), 1), "block": round(float(np.mean(on) / np.mean(off)), 2), "detail": round(float(np.mean(det)), 2), "flat": round(float(np.mean(flat)), 3)}


if __name__ == "__main__":
    sq = changed(["18QTK"])
    w, s, e, n = sq.bounds
    m = 0.15 * 111320
    ring = changed(["17QRE", "17QRF", "18QTL", "18QUK"]).intersection(shapely.box(w - m, s, e + m, n + m)).buffer(-60)
    for z, lid in ((14, "imagery-s2"), (15, "imagery-composite")):
        o, k = (K._PackIndex(Path(p) / f"{lid}.pmtiles") for p in sys.argv[1:3])
        print(z, "bank old", stat(o, z, sq), "\n   bank new", stat(k, z, sq), "\n   neighbours", stat(o, z, ring), flush=True)
