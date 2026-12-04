"""Land-layer tiling coverage check (owner item 1; same test as decision 0030 'tiling fix').

Random points inside the built land polygons (features/land.gpkg: landcover, protected) are looked up in the decoded
z13 tiles of tiles/land.pmtiles. A point is covered if it lies inside (or within TOL_M of) a tile polygon of the same
source-layer. Misses beyond TOL_M are real loss; misses within it are quantisation / presimplification.

python scripts/land_coverage_check.py <region> [<region> ...] [--n 4000] [--seed 1] [--packs DIR]
Writes out/land-check/<region>.json.
"""
from __future__ import annotations

import argparse
import gzip
import warnings
import json
import math
from pathlib import Path

import geopandas as gpd
import mapbox_vector_tile
import numpy as np
import shapely
from pmtiles.reader import MmapSource, Reader

warnings.filterwarnings("ignore", message="Geometry is in a geographic CRS")
Z = 13
EXTENT = 4096
TOL_M = 2.0
LAYERS = ("landcover", "protected")
R = 6378137.0


def lonlat_to_tile(lon, lat, z=Z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    lat_r = np.radians(lat)
    y = (1 - np.arcsinh(np.tan(lat_r)) / math.pi) / 2 * n
    return x, y   # fractional tile coords


def sample_points(g: gpd.GeoDataFrame, n: int, rng, mode: str = "area"):
    """n points inside polygons. mode "area": area-weighted (big polygons dominate); "polygon": one draw per polygon
    with equal weight (small polygons dominate). Returns (points, source polygon index, exploded frame)."""
    g = g.explode(index_parts=False).reset_index(drop=True)
    g = g[g.geom_type == "Polygon"].reset_index(drop=True)
    if mode == "cw":        # only polygons whose exterior ring is clockwise (the 0030 trigger), one weight each
        g = g[[not q.exterior.is_ccw for q in g.geometry.values]].reset_index(drop=True)
    elif mode == "large":   # polygons over 100 ha, one weight each (the 0030 loss was in parts of 100+ ha patches)
        lat0 = g.geometry.bounds[["miny", "maxy"]].mean(axis=1).values
        ha = shapely.area(g.geometry.values) * np.cos(np.radians(lat0)) * 111320 ** 2 / 1e4
        g = g[ha > 100].reset_index(drop=True)
    if g.empty:
        return None
    bb = g.geometry.bounds
    lat = ((bb.miny + bb.maxy) / 2).values
    area = shapely.area(g.geometry.values) * np.cos(np.radians(lat))
    p = area / area.sum() if mode in ("area",) else np.full(len(g), 1 / len(g))
    pick = rng.choice(len(g), size=n, p=p)
    geoms = g.geometry.values
    pts = np.empty(n, dtype=object)
    for k, i in enumerate(pick):
        poly = geoms[i]
        minx, miny, maxx, maxy = poly.bounds
        for _ in range(200):
            x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
            pt = shapely.Point(x, y)
            if poly.contains(pt):
                break
        else:
            pt = poly.representative_point()
        pts[k] = pt
    return pts, pick, g


def decode_tile(reader_get, z, x, y):
    data = reader_get(z, x, y)
    if data is None:
        return {}
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return mapbox_vector_tile.decode(data, default_options={"y_coord_down": True})


def check_layer(get, g, lyr, n, rng, mode="area"):
    sp = sample_points(g, n, rng, mode)
    if sp is None:
        return None
    pts, pick, gx = sp
    xs = np.array([p.x for p in pts])
    ys = np.array([p.y for p in pts])
    fx, fy = lonlat_to_tile(xs, ys)
    tx, ty = np.floor(fx).astype(int), np.floor(fy).astype(int)
    # tolerance in tile units at this latitude: ground metres per unit
    cache = {}
    covered = np.zeros(n, bool)
    within_tol = np.zeros(n, bool)
    no_tile = np.zeros(n, bool)
    for k in range(n):
        key = (int(tx[k]), int(ty[k]))
        if key not in cache:
            t = decode_tile(get, Z, *key)
            layer = t.get(lyr)
            geoms = []
            if layer:
                for f in layer["features"]:
                    geoms.append(shapely.geometry.shape(f["geometry"]))
            tree = shapely.STRtree(geoms) if geoms else None
            cache[key] = (geoms, tree)
        geoms, tree = cache[key]
        if tree is None:
            no_tile[k] = True
            continue
        px = (fx[k] - tx[k]) * EXTENT
        py = (fy[k] - ty[k]) * EXTENT   # y_coord_down: MVT y grows downward like tile y
        pt = shapely.Point(px, py)
        hit = tree.query(pt, predicate="intersects")
        if len(hit):
            covered[k] = True
            continue
        unit_m = 2 * math.pi * R / (2 ** Z) / EXTENT * math.cos(math.radians(ys[k]))
        tol = TOL_M / unit_m
        near = tree.query(pt, predicate="dwithin", distance=tol)
        within_tol[k] = len(near) > 0
    miss = ~covered & ~within_tol
    area_ha = np.array([shapely.area(gx.geometry.iloc[i]) * math.cos(math.radians(ys[k])) * (111320 ** 2) / 1e4
                        for k, i in enumerate(pick)])
    # fraction of sampled points whose polygon is entirely missing is the polygon-level loss in "polygon" mode
    res = {
        "points": n,
        "covered_pct": round(100 * covered.mean(), 3),
        "covered_within_2m_pct": round(100 * (covered | within_tol).mean(), 3),
        "missed_beyond_2m": int(miss.sum()),
        "no_tile_features": int(no_tile.sum()),
        "missed_polygon_area_ha": sorted({round(float(a), 1) for a in area_ha[miss]}, reverse=True)[:10],
    }
    if "class" in g.columns:
        cls = gx["class"].values[pick]
        res["by_class"] = {str(c): {"n": int((cls == c).sum()),
                                    "covered_2m_pct": round(100 * (covered | within_tol)[cls == c].mean(), 2)}
                           for c in sorted({str(c) for c in cls})}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("regions", nargs="+")
    ap.add_argument("--n", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--packs", default=None)
    a = ap.parse_args()
    from gisnav import paths
    packs = Path(a.packs) if a.packs else paths.PACKS
    out = Path(__file__).resolve().parents[1] / "out" / "land-check"
    out.mkdir(parents=True, exist_ok=True)
    for region in a.regions:
        rng = np.random.default_rng(a.seed)
        gp = packs / region / "features" / "land.gpkg"
        pm = packs / region / "tiles" / "land.pmtiles"
        res = {"region": region, "tile_zoom": Z, "tolerance_m": TOL_M, "seed": a.seed, "layers": {}}
        with open(pm, "rb") as f:
            src = MmapSource(f)
            get = Reader(src).get
            for lyr in LAYERS:
                g = gpd.read_file(gp, layer=lyr)
                if g.empty:
                    continue
                for mode in ("area", "polygon", "cw", "large"):
                    r = check_layer(get, g, lyr, a.n, rng, mode)
                    if r is None:
                        continue
                    res["layers"][f"{lyr}/{mode}"] = r
                    print(region, lyr, mode, json.dumps({k: v for k, v in r.items() if k != "by_class"}))
        (out / f"{region}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
