"""Decision 0030, pass criterion 1: likeness of the built vegetation layer to a printed USGS line quad.

Usage: python scripts/quad_check.py <region> <quad GeoTIFF (HTMC scan)> <W,S,E,N of the quad's map area>

Samples 5,000 random points inside the quad's map area (inset 0.004 deg from the neatline). At each point the quad's
printed woodland green is read from a 9 x 9 pixel window: green pixels against paper pixels, so contour and text ink
do not count; windows with fewer than 15 green or paper pixels are skipped. The map side is the region's built
cover polygons (data/work/<region>/vegetation/cover.gpkg): woodland or closed woodland, and dense-brush dots.
Prints precision and recall of map woodland against quad green, and the share of points under dots. The quad's
datum (NAD27) is converted by PROJ (EPSG:1175 in the West, about 7 m).
"""
from __future__ import annotations

import sys

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from pyproj import Transformer

from gisnav import paths


def quad_green(q, lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(green, valid) per point from the scan colours."""
    qx, qy = Transformer.from_crs(4326, q.crs, always_xy=True).transform(lon, lat)
    rows, cols = rasterio.transform.rowcol(q.transform, qx, qy)
    a = q.read([1, 2, 3]).astype(int)
    green = np.zeros(len(lon), bool)
    valid = np.zeros(len(lon), bool)
    for i, (r0, c0) in enumerate(zip(rows, cols)):
        r, g, b = a[:, r0 - 4:r0 + 5, c0 - 4:c0 + 5].reshape(3, -1)
        gr = (g - b > 45) & (g - r > 8) & (g > 170)
        paper = (r > 220) & (g > 220) & (b > 200) & ~gr
        if gr.sum() + paper.sum() >= 15:
            valid[i], green[i] = True, gr.sum() > paper.sum()
    return green, valid


def main(region: str, quad: str, bbox: list[float], n: int = 5000, inset: float = 0.004) -> dict:
    bb = [bbox[0] + inset, bbox[1] + inset, bbox[2] - inset, bbox[3] - inset]
    cov = gpd.read_file(paths.DATA / "work" / region / "vegetation" / "cover.gpkg", bbox=tuple(bb)).to_crs(5070)
    wood = shapely.union_all(cov[cov["class"] != "shrubland"].geometry.values)
    dots = shapely.union_all(cov[cov["class"] == "shrubland"].geometry.values)
    rng = np.random.default_rng(7)
    lon, lat = rng.uniform(bb[0], bb[2], n), rng.uniform(bb[1], bb[3], n)
    x, y = Transformer.from_crs(4326, 5070, always_xy=True).transform(lon, lat)
    mw, md = shapely.contains_xy(wood, x, y), shapely.contains_xy(dots, x, y)
    with rasterio.open(quad) as q:
        green, valid = quad_green(q, lon, lat)
    m, g, d = mw[valid], green[valid], md[valid]
    tp = int((m & g).sum())
    out = {"points": int(valid.sum()), "quad_green": float(g.mean()), "map_woodland": float(m.mean()),
           "precision": tp / max(int(m.sum()), 1), "recall": tp / max(int(g.sum()), 1), "dots": float(d.mean())}
    print(region, quad, {k: round(v, 3) if isinstance(v, float) else v for k, v in out.items()})
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], [float(v) for v in a[2].split(",")])
