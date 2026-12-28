"""Numbers for the note of build 2 (#1176), read from the built work file and the style: areas and km2 per kind of land, closures shut per month.

Run from the repo root: PYTHONPATH=src python scripts/oneoff/landuse_b2_counts.py LAND_FULL_GPKG PACK
"""
import json
import sys
from pathlib import Path

import geopandas as gpd

from gisnav.land import landrules

f, pack = sys.argv[1], Path(sys.argv[2])
u = gpd.read_file(f, layer="land_units").to_crs(5070)
u["km2"] = u.area / 1e6
R = landrules.rules(sys.argv[3] if len(sys.argv) > 3 else None)
head = {"yell": "national parks", "grte": "national parks", "jodr": "national parks", "private": "not recorded as public", "windriver": "reservation",
        "wystate": "state trust land", "mttrust": "state trust land", "idstate": "state trust land", "whma": "state wildlife land", "mtwma": "state wildlife land",
        "mtfas": "state wildlife land", "idfg": "state wildlife land"}
u["g"] = [head.get(k) or ("national forests" if k[:2] in ("bt", "ct", "cg", "sh") else "BLM" if k.startswith("blm") else "other") for k in u["k"]]
print(u.groupby("g").km2.agg(["size", "sum"]).round(0).sort_values("sum", ascending=False).to_string())
print("areas", len(u), "km2", round(u.km2.sum()), "with a second record", int(u.also.notna().sum()))
c = gpd.read_file(f, layer="closures")
cal = {k: v["cal"].split("@")[0].lstrip("n").split("-") for k, v in R["closures"].items()}
who = {k: v["who"] for k, v in R["closures"].items()}


def shut(k, d):
    a, b = cal[k]
    return a <= d <= b if a <= b else d >= a or d <= b


print("closures", len(c), "km2 of those that shut everyone out", round(c[c.k.map(who) == "all"].to_crs(5070).area.sum() / 1e6))
for m in range(1, 13):
    d = f"{m:02d}15"
    print(d, "closed to everyone", sum(shut(k, d) and who[k] == "all" for k in c.k), "limits", sum(shut(k, d) and who[k] != "all" for k in c.k))
print("rows with a source:", sum(len(e["rows"]) for e in R["entries"].values()), "entries", len(R["entries"]), "sources", len(R["sources"]), "units", len(R["units"]))
t = json.loads((pack / "styles/day.json").read_text())["metadata"]["gisnav:landrules"]
print("table in the pack:", len(t["entries"]), "entries,", len(t["closures"]), "closures,", len(t["sources"]), "sources")
