"""verify-bahamas-0117 check 1c: every z11 depth plane of the built routing raster equals the deepest value of its
8 x 8 z14 cells (waterroute.coarse_from_fine), so the coarse search never sees water the fine level lacks.
Writes out/verify-0117/check1c.json."""
import gzip
import json
import sys

import numpy as np

from gisnav import paths
from gisnav import waterroute as W

N = 256 * 256


def main():
    from pmtiles.reader import MmapSource, all_tiles
    f = open(paths.PACKS / "bahamas" / "routing" / "depth.pmtiles", "rb")
    fine, coarse = {}, {}
    for (z, x, y), b in all_tiles(MmapSource(f)):
        a = np.frombuffer(gzip.decompress(b), np.uint8)[:N].reshape(256, 256)
        (fine if z == W.Z_FINE else coarse)[(x, y)] = a
    st = {"coarse_tiles": len(coarse), "tiles_mismatch": 0, "cells_coarse_deeper": 0, "cells_coarse_shoaler": 0,
          "coarse_tiles_without_fine": 0, "fine_without_coarse": 0}
    ex = []
    for (cx, cy), c in coarse.items():
        d = W.coarse_from_fine(fine, cx, cy)
        if d is None:
            st["coarse_tiles_without_fine"] += 1
            continue
        m = d != c
        if m.any():
            st["tiles_mismatch"] += 1
            c16, d16 = c.astype(int), d.astype(int)
            st["cells_coarse_deeper"] += int((m & (c16 > d16)).sum())
            st["cells_coarse_shoaler"] += int((m & (c16 < d16)).sum())
            if len(ex) < 10:
                r, q = np.argwhere(m)[0]
                ex.append({"tile": [cx, cy], "row": int(r), "col": int(q), "coarse": int(c[r, q]), "from_fine": int(d[r, q])})
    f8 = 2 ** (W.Z_FINE - W.Z_COARSE)
    st["fine_without_coarse"] = sum(1 for (x, y) in fine if (x // f8, y // f8) not in coarse)
    st["examples"] = ex
    (paths.REPO / "out" / "verify-0117" / "check1c.json").write_text(json.dumps(st, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(st, indent=1))


if __name__ == "__main__":
    sys.exit(main())
