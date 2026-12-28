"""Two builds of the land use layer against each other (#1186): did any road or trail change its answer or its shape, and what else differs?

Run from the repo root: PYTHONPATH=src python scripts/oneoff/landuse_b1c_same.py BEFORE_ROOT AFTER_ROOT   (roots as landuse_b1_workroot.sh makes them)
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import pyogrio
import shapely

from gisnav.land import agency

NAME = {"011103": "Gardiner", "011104": "Livingston"}
G = "data/work/greater-yellowstone/land/"
before, after = map(Path, sys.argv[1:3])
f = [r / G / "land-full.gpkg" for r in (before, after)]
names = [sorted(pyogrio.list_layers(p)[:, 0]) for p in f]
assert names[0] == names[1]
road = []
for y in names[0]:
    a, b = (gpd.read_file(p, layer=y) for p in f)
    same = list(a.columns) == list(b.columns) and len(a) == len(b)
    diff = {}
    if same:
        for c in a.columns:
            x, z = (g[c] if c != "geometry" else g.geometry.to_wkb() for g in (a, b))
            n = int((~((x == z) | (x.isna() & z.isna()))).sum())
            if n:
                diff[c] = n
    print(f"{y}: {len(a)} lines before, {len(b)} after;", "every column and shape the same" if same and not diff else f"DIFFERENT {diff}")
    if y == "transportation":
        road = [g.cx[-111.35:-109.2, 44.4:45.25].to_crs(5070) for g in (a, b)]
a, b = (json.loads((r / G / "landuse.json").read_text()) for r in (before, after))
for k in sorted(set(a) | set(b)):
    if a.get(k) != b.get(k):
        for j in a[k] if isinstance(a[k], dict) else []:
            if a[k][j] != b[k].get(j):
                print("landuse.json", k, j, "\n  before", json.dumps(a[k][j])[:330], "\n  after ", json.dumps(b[k].get(j))[:330])
        if set(a[k]) != set(b[k]):
            print("landuse.json", k, "entries differ", set(map(str, a[k])) ^ set(map(str, b[k])))
D = agency._read(json.loads((after / G / "agency-metas.json").read_text())["usfs-edw/districts"]).to_crs(5070)
box = gpd.GeoSeries([shapely.segmentize(shapely.box(-111.30, 42.70, -109.20, 45.20), 0.05)], crs=4326).to_crs(5070).iloc[0]
units = {c: shapely.union_all(D[D.districtorgcode.astype(str) == c].geometry.make_valid().values).intersection(box) for c in NAME}
for t, r in zip(("before", "after"), road):
    k = {}
    for c, area in units.items():
        q = r[r["u_mot"].notna() & (r["u_mot"].astype(str) != "") & r.intersects(area)]
        L = q.geometry.intersection(area).length.values / 1000
        v = q["u_mot"].astype(str).str.split("@").str[0].values           # y cars, l smaller vehicles only, n closed, ? not known
        kind = ["not known" if x.startswith("?") else "open all year" if x in ("y", "l") else "open in season" if "y" in x or "l" in x else "closed all year" for x in v]
        k[NAME[c]] = {w: round(float(sum(m for m, j in zip(L, kind) if j == w)), 1) for w in ("open all year", "open in season", "closed all year", "not known")}
    print(t, "roads, km", json.dumps(k))
