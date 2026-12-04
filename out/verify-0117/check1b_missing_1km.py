"""verify-bahamas-0117 check 1b: satellite (plane-1 code 7) cells of the built routing raster lie more than 1 km from
every published reading (0049 owner direction, question A: SOUNDG, DEPCNT, DRGARE of bands 3+ in marine-full.gpkg).

Independent of gisnav.inferred (which uses a distance transform on its own grid): readings densified to 20 m vertices,
a KD-tree in EPSG:3857, each code-7 cell centre (every STRIDE-th row and column) queried with a ground radius of
1 km scaled by 1 / cos(latitude). Cells within 1000 - TOL m are counted as violations (TOL covers the documented
one-cell error of the 17-20 m SDB grid plus half a routing cell). Charted (ENC != 255) and uncharted cells separately.
Writes out/verify-0117/check1b.json.
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from collections import Counter

import numpy as np

from gisnav import paths
from gisnav import waterroute as W

TILE, N = 256, 256 * 256
STRIDE = 4
TOL = 50.0


def main() -> int:
    import pyogrio
    import shapely
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from scipy.spatial import cKDTree
    full = paths.work("bahamas", "marine") / "marine-full.gpkg"
    pts = []
    for lyr in ("soundg", "depcnt", "drgare"):
        g = pyogrio.read_dataframe(full, layer=lyr, columns=["band"])
        g = g[g.geometry.notna() & (g["band"].fillna(0) >= W.MIN_BAND)].to_crs(3857)
        geoms = g.geometry.values
        if lyr != "soundg":
            geoms = shapely.segmentize(shapely.boundary(geoms) if lyr == "drgare" else geoms, 20.0)
        c = shapely.get_coordinates(geoms)
        print(lyr, len(g), "features", len(c), "points", flush=True)
        pts.append(c)
    tree = cKDTree(np.vstack(pts))
    enc_rd = Reader(MmapSource(open(paths.work("bahamas", "waterroute") / "depth.pmtiles", "rb")))
    f = open(paths.PACKS / "bahamas" / "routing" / "depth.pmtiles", "rb")
    st = Counter()
    worst = []
    hist = Counter()
    for (z, x, y), blob in all_tiles(MmapSource(f)):
        if z != W.Z_FINE:
            continue
        a = np.frombuffer(gzip.decompress(blob), dtype=np.uint8)
        d, c = a[:N].reshape(TILE, TILE), a[N:2 * N].reshape(TILE, TILE)
        m = (c == 7) & (d != W.NODATA) & (d > 0)
        m[np.arange(TILE) % STRIDE != 0, :] = False
        m[:, np.arange(TILE) % STRIDE != 0] = False
        if not m.any():
            continue
        e = enc_rd.get(z, x, y)
        enc = (np.frombuffer(gzip.decompress(e), dtype=np.uint8)[:N].reshape(TILE, TILE) if e is not None
               else np.full((TILE, TILE), W.NODATA, np.uint8))
        b = W.tile_bounds_m(z, x, y)
        cw = (b[2] - b[0]) / TILE
        rr, cc = np.nonzero(m)
        X = b[0] + (cc + 0.5) * cw
        Y = b[3] - (rr + 0.5) * cw
        lat = math.degrees(math.atan(math.sinh((b[1] + b[3]) / 2 / W.R)))
        k = math.cos(math.radians(lat))
        dist, _ = tree.query(np.c_[X, Y], distance_upper_bound=1000.0 / k)
        gdist = dist * k
        near = gdist < 1000.0 - TOL
        charted = enc[rr, cc] != W.NODATA
        st["sampled_code7_cells"] += len(rr)
        st["sampled_charted"] += int(charted.sum())
        st["near_charted"] += int((near & charted).sum())
        st["near_uncharted"] += int((near & ~charted).sum())
        for g in gdist[near]:
            hist[int(g // 100) * 100] += 1
        if near.any():
            i = int(np.argmin(gdist))
            lon, lat2 = W.cell_lonlat(x * TILE + cc[i] + 0.5, y * TILE + rr[i] + 0.5, z)
            worst.append({"lon": round(lon, 5), "lat": round(lat2, 5), "ground_m": round(float(gdist[i]), 1),
                          "charted": bool(charted[i]), "value": int(d[rr[i], cc[i]]), "tile": [z, x, y],
                          "near_cells_in_tile": int(near.sum())})
    f.close()
    worst.sort(key=lambda w: w["ground_m"])
    rep = {"stride": STRIDE, "tol_m": TOL, **st, "near_by_100m": dict(sorted(hist.items())),
           "tiles_with_near": len(worst), "worst": worst[:30]}
    (paths.REPO / "out" / "verify-0117" / "check1b.json").write_text(json.dumps(rep, indent=1), encoding="utf-8",
                                                                     newline="\n")
    print(json.dumps({k: v for k, v in rep.items() if k != "worst"}, indent=1))
    print(json.dumps(worst[:8], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
