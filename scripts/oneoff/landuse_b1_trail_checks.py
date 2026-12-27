"""Trail checks of #1175 on the finished work files.

1. Every stock closure the Yellowstone compendium names (36 CFR 2.16) reads "no" for horses, all year.
2. No motor "yes" inside wilderness.  3. A random sample of 20 trails (seed 1175) for the look-up on agency pages.

Usage: PYTHONPATH=src python scripts/oneoff/landuse_b1_trail_checks.py land-full.gpkg OUT_DIR
"""
import json
import random
import re
import sys
from pathlib import Path

import geopandas as gpd

# the compendium's list, its own words -> pattern for our line names (None: the place has no trail line of its own)
CLOSED = {"Artist Paint Pot": r"artists?'? paint", "Artist Point to Point Sublime": r"point sublime|artist point", "Avalanche Peak": r"avalanche peak",
          "Beaver Pond Loop": r"beaver pond", "Boardwalks": r"boardwalk", "Bunsen Peak": r"^bunsen peak", "Clear Lake": r"^clear lake", "Duck Lake": r"^duck lake",
          "Dunanda Falls": r"dunanda", "Elephant Back": r"elephant back", "Fairy Falls": r"fairy falls", "Ferris Fork": r"ferris", "Harlequin Lake": r"harlequin",
          "Lava Creek": r"^lava creek", "Lost Lake": r"^lost lake", "Monument Geyser Basin": r"monument geyser", "Natural Bridge": r"natural bridge",
          "North and South Rim": r"north rim|south rim|uncle tom", "Osprey Falls": r"osprey", "Pelican Creek Nature": r"pelican (creek|valley) nature",
          "Purple Mountain": r"purple mountain", "Riverside Trails": r"riverside", "Sheepeater": r"sheepeater", "North Fork Trail": r"^north fork", "Firehole Swimming Area": r"firehole swim", "Seven Mile Hole": r"seven ?mile hole", "Shoshone Geyser Basin": r"shoshone geyser", "Storm Point": r"storm point",
          "Tower Fall": r"tower fall", "Trout Lake": r"^trout lake", "Union Falls Overlook": r"union falls", "Upper Terrace": r"upper terrace",
          "Washburn Hot Springs Overlook": r"washburn hot spring", "West Thumb Overlook": r"west thumb overlook|yellowstone lake overlook", "Wraith Falls": r"wraith"}
g = gpd.read_file(sys.argv[1], layer="trails")
r = gpd.read_file(sys.argv[1], layer="transportation")
g["km"] = g.to_crs(5070).length / 1000
y = g[g["u_unit"] == "YELL"]
bad = 0
for what, pat in CLOSED.items():
    m = y[y["name"].astype(str).str.contains(pat, case=False, regex=True)]
    v = {str(k): round(float(q), 1) for k, q in m.groupby(m["u_horse"].fillna("blank"))["km"].sum().items()}
    ok = bool(v) and all(k.startswith("n@") for k in v)
    bad += not ok
    print("ok " if ok else "LOOK", what, v, sorted(m.loc[~m["u_horse"].astype(str).str.startswith("n@"), "name"].unique())[:6])
print("closures to look at:", bad, "of", len(CLOSED))
for n, d in (("trails", g), ("roads", r)):
    w = d[d["u_car"].astype(str).str.contains("wa") | d["u_mc"].astype(str).str.contains("wa")]
    mot = w["u_mot"].astype(object).fillna("").astype(str).astype(object).str.split("@").str[0].str.contains("[yl]")
    print(n, "in wilderness", len(w), "with a motor yes", int(mot.sum()))
rng, out = random.Random(1175), []
for unit, n, ok in (("YELL", 5, None), ("GRTE", 5, None), ("0403", 4, 1), ("0415", 2, 1), ("0111", 2, 1), ("0214", 2, 1)):
    s = g[g["u_unit"].astype(str).str.startswith(unit) & g["name"].notna() & (g["src"].isin(["usfs-edw", "nps-arcgis"]) | (unit in ("YELL", "GRTE")))]
    tot = s.groupby(["name", "u_unit"])["km"].sum()
    pool = sorted(k for k, q in tot.items() if q >= 3 and re.search(r"[a-z]{4}", k[0], re.I))
    for name, u in rng.sample(pool, n):
        rows = s[(s["name"] == name) & (s["u_unit"] == u)].sort_values("km", ascending=False)
        out.append({"name": name, "unit": u, "ref": rows.iloc[0]["ref"], "km": round(float(rows["km"].sum()), 1),
                    "answers": [{k: x[k] for k in ("u_foot", "u_horse", "u_bike", "u_eb", "u_mc", "u_car", "u_dog", "u_note") if isinstance(x[k], str)} | {"km": round(float(x["km"]), 1)}
                                for _, x in rows.drop_duplicates(["u_foot", "u_horse", "u_bike", "u_mc", "u_dog"]).head(4).iterrows()]})
Path(sys.argv[2], "trails20.json").write_text(json.dumps(out, indent=1))
Path(sys.argv[2], "trails20-names.json").write_text(json.dumps([{k: t[k] for k in ("name", "unit", "ref", "km")} for t in out], indent=1))
for t in out:
    print(t["unit"], t["name"], t["ref"], t["km"], t["answers"][0])
