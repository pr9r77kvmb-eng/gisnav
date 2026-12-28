"""Checks of one built pack of land use build 3 (#1177), any region.

1. Every file present and equal to its manifest (size, sha256), nothing extra. 2. Bytes of the pack against the released one, and which
files differ. 3. Motor vehicles: km answered "yes" on some day inside a wilderness (limit fixed before: 0.00 km more than 25 m inside).
4. Land: areas and km2 per entry, share of the box covered, overlaps. 5. Answers of roads and trails in km, before and after.

Run from the repo root: PYTHONPATH=src python scripts/oneoff/landuse_b3_check.py REGION NEW_PACK OLD_PACK NEW_LAND_DIR OLD_LAND_FULL
"""
import hashlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from gisnav import regions
from gisnav.land import agency, landrules, landuse

region, new, old, land, before = sys.argv[1], *map(Path, sys.argv[2:6])


def sha(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def files(root):
    return {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()} - {"manifest.json"}


m = json.loads((new / "manifest.json").read_text())
ff = m["files"] if isinstance(m["files"], dict) else {f["path"]: f for f in m["files"]}
disk = files(new)
bad = [k for k, f in ff.items() if k not in disk or (new / k).stat().st_size != f.get("size_bytes", f.get("bytes")) or sha(new / k) != f["sha256"]]
size = lambda r: sum(p.stat().st_size for p in r.rglob("*") if p.is_file())      # noqa: E731
print(f"{region} {m['pack_version']}: {len(ff)} files in the manifest, {len(disk)} on disk, extra {sorted(disk - set(ff))}, bad {bad}")
print(f"bytes {size(new):,} (released {size(old):,}, {size(new) - size(old):+,})")
om = json.loads((old / "manifest.json").read_text())
of = om["files"] if isinstance(om["files"], dict) else {f["path"]: f for f in om["files"]}
print("only new", sorted(set(ff) - set(of)), "only old", sorted(set(of) - set(ff)))
for k in sorted(set(ff) & set(of)):
    if ff[k]["sha256"] != of[k]["sha256"]:
        print("  differs:", k, f"{(old / k).stat().st_size:,} -> {(new / k).stat().st_size:,}")

metas = json.loads((land / "agency-metas.json").read_text())
gs = [agency._read(metas[k]) for k in ("usfs-edw/wilderness", "nps-arcgis/wilderness", "blm-recreation/wilderness") if metas.get(k, {}).get("count")]
wild = shapely.union_all([p for g in gs for p in shapely.get_parts(shapely.get_parts(shapely.make_valid(g.to_crs(5070).geometry.values))) if p.geom_type == "Polygon"], grid_size=0.01) if gs else None


def cals(g):
    return g["u_mot"].astype(object).fillna("").str.split("@").str[0] if "u_mot" in g else pd.Series("", index=g.index)


def table(f, name):
    out = {}
    for lyr in ("trails", "transportation"):
        g = gpd.read_file(f, layer=lyr).to_crs(5070)
        if lyr == "transportation":
            g = g[g["class"].isin(["motorway", "trunk", "primary", "secondary", "tertiary", "minor", "service", "track"])]
        km, c = g.length.values / 1000, cals(g)
        flag = pd.to_numeric(g["motor"].astype(object), errors="coerce").astype("float64").values == 1 if lyr == "trails" and "motor" in g else np.zeros(len(g), bool)
        yes = c.str.contains("[yl]").values | flag
        r = {"km": km.sum(), "motor yes": km[yes].sum(), "motor no": km[(c == "n").values].sum(), "asked": km[(c == "?").values].sum()}
        for u in ("u_car", "u_foot", "u_horse", "u_bike", "u_eb", "u_dog"):
            if u in g:
                r[f"{u[2:]} answered"] = km[g[u].notna().values].sum()
        if wild is not None:
            for nm, w in (("in wilderness", wild), (">25 m inside", wild.buffer(-landuse.INSIDE_M))):
                parts = shapely.get_parts(shapely.make_valid(w))
                ln = g.geometry.values[yes]
                i, j = shapely.STRtree(parts).query(ln, predicate="intersects")
                r[f"motor yes {nm}"] = float(shapely.length(shapely.intersection(ln[i], parts[j])).sum()) / 1000
        out[lyr] = {k: round(float(v), 2 if "wild" in k or "25" in k else 0) for k, v in r.items()}
    print(name, json.dumps(out, indent=1))


table(before, "BEFORE")
table(land / "land-full.gpkg", "AFTER")
u = gpd.read_file(land / "land-full.gpkg", layer="land_units").to_crs(5070)
u["km2"] = u.area / 1e6
ent = landrules.entries(landrules.rules(region))
print(u.assign(title=[ent[k]["title"] for k in u["k"]]).groupby(["k", "title"]).km2.agg(["size", "sum"]).round(1).sort_values("sum", ascending=False).to_string())
box = gpd.GeoSeries([shapely.segmentize(shapely.box(*regions.get(region).box.bbox), 0.01)], crs=4326).to_crs(5070).area.iloc[0] / 1e6
print(f"areas {len(u)}, {u.km2.sum():.1f} km2 of a box of {box:.1f}; union {shapely.union_all(u.geometry.values, grid_size=0.01).area / 1e6:.1f}; no office {u.loc[u.unit.isna() & (u['class'] != 'private'), 'km2'].sum():.0f} km2")
print("overlays", u.groupby("over").km2.sum().round(0).to_dict(), "second record", u.groupby("also").km2.sum().round(0).to_dict())
if "closures" in set(gpd.list_layers(land / "land-full.gpkg")["name"]):
    c = gpd.read_file(land / "land-full.gpkg", layer="closures")
    print("closures", len(c), sorted(set(c["k"])))
else:
    print("closures 0")
