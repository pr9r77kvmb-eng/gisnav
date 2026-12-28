"""What changed between two builds of one pack's land layers (#1206: South Florida 0.1.29 -> 0.1.30, private land outside the land clip).
Per layer: rows equal (attributes and shape, any order) or not; for land_units the area per class and where it differs.

Run from the repo root: python scripts/oneoff/landuse_b3_cmp.py OLD/land-full.gpkg NEW/land-full.gpkg
"""
import collections
import sys

import geopandas as gpd
import pyogrio
import shapely

a, b = sys.argv[1:3]
la, lb = ({x[0] for x in pyogrio.list_layers(p)} for p in (a, b))
print("layers only in one:", sorted(la ^ lb))


def key(g):
    d = g.drop(columns=["geometry", *(["id"] if g.attrs["free"] else [])]).astype(object).fillna("").astype(str).apply("|".join, axis=1)
    return [x + "|" + str(hash(y)) for x, y in zip(d, shapely.to_wkb(g.geometry.values))]


for lyr in sorted(la & lb):
    g = [pyogrio.read_dataframe(p, layer=lyr) for p in (a, b)]
    for x in g:
        x.attrs["free"] = lyr == "land_units"       # its ids are running numbers
    ka, kb = (collections.Counter(key(x)) for x in g)
    print(f"{lyr}: {len(g[0])} -> {len(g[1])} rows; only old {sum((ka - kb).values())}, only new {sum((kb - ka).values())}")
    if lyr == "land_units" and ka != kb:
        m = [x.to_crs(5070) for x in g]
        for n, x in zip(("old", "new"), m):
            print(" ", n, x.area.groupby(x["class"]).sum().div(1e6).round(1).to_dict())
        d = [x[[k not in o for k in key(y)]] for x, y, o in ((m[0], g[0], kb), (m[1], g[1], ka))]
        print("  classes of the rows that differ:", *(sorted(set(x["class"])) for x in d))
        gone = shapely.difference(*(shapely.union_all(x.geometry.values, grid_size=0.01) for x in d))
        new = shapely.difference(*(shapely.union_all(x.geometry.values, grid_size=0.01) for x in d[::-1]))
        print(f"  gone {gone.area / 1e6:.2f} km2, inside", gpd.GeoSeries([gone], crs=5070).to_crs(4326).total_bounds.round(3), f"; added {new.area / 1e6:.4f} km2")
