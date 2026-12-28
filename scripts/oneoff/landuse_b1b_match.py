"""Which printed lines of the Custer Gallatin tables found a drawn road, and where the closed-road list contradicts them (#1184).

Run from the repo root: PYTHONPATH=src GISNAV_DATA=<work data> python scripts/oneoff/landuse_b1b_match.py [OUT.json]
"""
import json
import re
import sys

import geopandas as gpd
import shapely

from gisnav import paths
from gisnav.land import agency, landuse, printed

STOP = {"ROAD", "RD", "TRAIL", "CREEK", "CR", "THE", "OF", "NO", "NORTH", "SOUTH", "EAST", "WEST", "UPPER", "LOWER", "SPUR", "MOUNTAIN"}


def same_name(a, b):
    k = [(lambda w: w - STOP or w)(set(re.findall(r"[A-Z0-9]+", str(x or "").upper().replace("'", "")))) for x in (a, b)]
    return bool(k[0] & k[1])


W = paths.DATA / "work" / "greater-yellowstone" / "land"
M = json.loads((W / "agency-metas.json").read_text())
layer = lambda k: agency._read(M[k])
rules = landuse.rules()["printed"]
d = layer("usfs-edw/districts")
rec, codes = printed.load(rules, landuse.RULES_PATH.parent, layer, d)
t = rules[0]
rows = printed.read(landuse.RULES_PATH.parent / t["file"])
print("records", len(rec), "km roads", round(rec[rec.code == "pr"].length.sum() / 1000, 1), "km trails", round(rec[rec.code == "pt"].length.sum() / 1000, 1))
got = {(c, printed.number(n)) for c, n in zip(rec.code, rec.num)}
miss = [r for r in rows if ("pt" if printed.family(r) == "trail" else "pr", printed.number(r["number"])) not in got]
area = shapely.union_all(d[d.districtorgcode.isin(t["districts"])].to_crs(5070).geometry.make_valid().values)
osm = gpd.read_file(W / "osm.gpkg", layer="transportation").to_crs(5070)
osm = osm[osm.intersects(area)]
osm["n"] = osm["ref"].map(printed.number)
print("printed lines", len(rows), "with a drawn piece", len(rows) - len(miss))
print("--- in no Forest Service line, but an OpenStreetMap line has the number:")
for r in miss:
    if printed.family(r) == "road" and (q := osm[osm.n == printed.number(r["number"])]).size:
        print(r["sheet"], r["section"], r["number"], r["name"], r["dates"], r["from"], r["to"], "| OSM", sorted(set(q["name"].dropna())), "miles", round(q.length.sum() / 1609.344, 2))
print("--- roads of the tables without any drawn line:", " ".join(f"{r['sheet']}:{r['number']}" for r in miss if printed.family(r) == "road"))
print("--- trails:", " ".join(f"{r['sheet']}:{r['number']}" for r in miss if printed.family(r) == "trail"))
print("--- names that share no word:")
for _, r in rec.drop_duplicates(["code", "num"]).iterrows():
    if not same_name(r["name"], r["drawn"]):
        print(r["code"], r["num"], "| print", r["name"], "| data", r["drawn"])
cl = layer("usfs-edw/roads_closed").to_crs(5070)
cl["n"] = cl["id"].map(printed.number)
pr = rec[rec.code == "pr"].copy()
pr["n"] = pr.num.map(printed.number)
tot, hit = 0.0, []
c4 = cl[cl.geometry.interpolate(0.5, normalized=True).within(area)]
for _, c in c4.iterrows():
    q = pr[pr.n == c.n]
    k = c.geometry.intersection(shapely.union_all(q.geometry.buffer(1).values)).length / 1000 if len(q) else 0
    if k > 0.01:
        hit.append((c["id"], c["name"], round(k, 2), str(c["oper_maint_level"])[:1]))
print("--- closed-road list, km in the districts", round(c4.length.sum() / 1000, 1), "of them printed as open", round(sum(h[2] for h in hit), 1))
print(hit)
if len(sys.argv) > 1:
    json.dump({"numbers": sorted({printed.number(n) for n in pr.num}), "closed_but_printed_open": hit}, open(sys.argv[1], "w"))
