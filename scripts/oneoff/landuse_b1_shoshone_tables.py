"""Every road in the printed 2025 Shoshone vehicle-map tables against the vehicle-map data (#1175).

Usage: python -I landuse_b1_shoshone_tables.py PRINT_DIR mvum_roads.geojson
sho_tables_a.json and sho_tables_b.json are two transcriptions made without sight of each other. Prints where they differ,
then where our data keeps a road open on a day the printed map closes it ("OPEN TOO LONG") or the other way ("stricter").
Memorial Day is taken as its latest date, 31 May, and Labor Day as its earliest, 1 September: the stricter reading."""
import json
import re
import sys
from pathlib import Path

P = Path(sys.argv[1])
a, b = (json.loads((P / f"sho_tables_{x}.json").read_text()) if (P / f"sho_tables_{x}.json").exists() else None for x in "ab")
norm = lambda r: (r["zone"], r["table"], r["road"].strip(), str(r["from"]).lower().rstrip("0").rstrip("."), str(r["to"]).lower().rstrip("0").rstrip("."),
                  re.sub(r"\b(\d)/", r"0\1/", re.sub(r"\s*([-,])\s*", r"\1", r["dates"])), r["legend"])
if b:
    A, B = {norm(r) for r in a}, {norm(r) for r in b}
    print(len(A), len(B), "rows; only in a:", sorted(A - B), "only in b:", sorted(B - A))
M = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
ORD = {f"{m + 1:02d}/{d + 1:02d}": sum(M[:m]) + d for m in range(12) for d in range(M[m])}


def days(t):
    t = re.sub(r"\s", "", t.replace("Memorial Day", "05/31").replace("Labor Day", "09/01").replace("Year-round", "01/01-12/31"))
    t = re.sub(r"(?<!\d)(\d)/", r"0\1/", t)
    out = set()
    for w in t.split(","):
        x, y = (ORD[v] for v in w.split("-"))
        out |= set(range(x, y + 1)) if x <= y else set(range(x, 366)) | set(range(y + 1))
    return out


D = {}
for f in json.load(open(sys.argv[2]))["features"]:
    p = f["properties"]
    if "Shosh" in str(p["forestname"]):
        D.setdefault(p["id"], []).append(p)
camp = {r["road"] for r in a if r["table"] == "campground"}
n = {"in our data": 0, "same (a day or less)": 0}
for r in a:
    if r["legend"] != "highway" or r["road"] not in D or r["table"] == "seasonal" and r["road"] in camp:
        continue                               # a campground road that stands in both tables: the campground dates are the shorter
    n["in our data"] += 1
    want = days(r["dates"])
    got = [(p["bmp"], (p["passengervehicle_datesopen"] or "").strip(), p["atv_datesopen"], p["fourwd_gt50_datesopen"]) for p in D[r["road"]]]
    seg = [g for g in got if g[1]]
    best = min(seg, key=lambda g: len(days(g[1]) ^ want), default=None)
    if best is None:
        print(r["road"], r["dates"], "no car dates in our data", got)
        continue
    more, less = len(days(best[1]) - want), len(want - days(best[1]))
    if more <= 1 and less <= 1:
        n["same (a day or less)"] += 1
    else:
        print("OPEN TOO LONG" if more > 1 else "stricter", r["table"], r["road"], D[r["road"]][0]["name"], r["from"], "printed", r["dates"], "ours", seg, f"+{more} -{less} days")
print(n, "printed but not in our box or data:", sorted({r["road"] for r in a if r["road"] not in D}))
