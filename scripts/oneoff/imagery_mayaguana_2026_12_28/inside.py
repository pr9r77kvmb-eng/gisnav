"""Rule (c): cloud rests inside a square, only the water drawn from it: python inside.py <imagery-s2.pmtiles> <square> [...]
areas.py's lines 3 and 4 (share of the deep water whose red is more than 12, more than 6 off its own 1.5 km median)."""
import sys

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from rasterio.transform import from_bounds

import areas as A
import survey as V
from region import changed

from gisnav.imagery import tiles as T

if __name__ == "__main__":
    pic = V.Pic(sys.argv[1])
    for c in sys.argv[2:]:
        g = changed([c])
        b = gpd.GeoSeries([g], crs=3857).to_crs(4326).total_bounds
        x0, y0, x1, y1 = T.tile_range(list(b), V.Z)
        # whole tiles, so that the grid is square to the mask
        eps = 1e-9
        lon = lambda x: x / 2 ** V.Z * 360 - 180                                 # noqa: E731
        a, km2 = A.grid(pic, (lon(x0) + eps, b[1], lon(x1 + 1) - eps, b[3]))
        q0, q1 = T.tile_bounds_3857(V.Z, x0, y1), T.tile_bounds_3857(V.Z, x1, y0)
        x0b, y0b, x1b, y1b = q0[0], q0[1], q1[2], q1[3]
        h, w = a.shape[:2]
        m = rasterize([g], out_shape=(h, w), transform=from_bounds(x0b, y0b, x1b, y1b, w, h), fill=0, dtype="uint8").astype(bool)
        d = V.deep(a) & m
        r = np.abs(A.patch(a[..., 0].astype(np.float32), d))
        print(f"{c} deep {d.sum() * km2:7.1f} km2  patch>12 {np.mean(r > 12):.4f}  patch>6 {np.mean(r > 6):.4f}", a.shape, flush=True)
