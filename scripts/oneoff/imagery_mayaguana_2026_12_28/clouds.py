"""Cloud rests over the whole Bahamas: python clouds.py <imagery-s2.pmtiles> <out.json> [part of n]
areas.py's red measure per cell of 0.25 degrees with 5 km2 of deep water or more; km2 more than 12 off the local red."""
import json
import sys
from pathlib import Path

import numpy as np

import areas as A
import survey as V
from gisnav.imagery import bahamas as B

if __name__ == "__main__":
    pic, out = V.Pic(sys.argv[1]), []
    i, n = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, 1)
    w, s, e, no = B.masks(cache_only=True)["s2"].bounds
    todo = [(x, y) for x in np.arange(np.floor(w * 4) / 4, e, 0.25) for y in np.arange(np.floor(s * 4) / 4, no, 0.25)]
    for x, y in todo[i::n]:
        a, km2 = A.grid(pic, (x, y, x + 0.25, y + 0.25))
        d = V.deep(a)
        if d.sum() * km2 < 5:
            continue
        r = np.abs(A.patch(a[..., 0].astype(np.float32), d))
        if len(r):
            out.append({"lon": round(float(x), 2), "lat": round(float(y), 2), "deep_km2": round(float(d.sum() * km2), 1), "patch12": round(float((r > 12).mean()), 3),
                        "patch12_km2": round(float((r > 12).sum() * km2), 2), "patch6": round(float((r > 6).mean()), 3)})
    Path(sys.argv[2]).write_text(json.dumps(out))
    print(len(out), "cells")
