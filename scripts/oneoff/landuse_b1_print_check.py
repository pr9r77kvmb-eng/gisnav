"""Printed vehicle maps against our data (#1175, test of step 1): two readers against each other, then against the
vehicle-map data and the answer calendars the pack shows.

Usage: python -I landuse_b1_print_check.py PRINT_DIR mvum_roads.geojson OUT.json
"""
import json
import re
import sys
from pathlib import Path

P = Path(sys.argv[1])
r1, r2, sample = (json.loads((P / f).read_text()) for f in ("reader1.json", "reader2.json", "sample.json"))
MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
CLASSES = ["passengervehicle", "highclearancevehicle", "truck", "bus", "motorhome", "fourwd_gt50inches", "twowd_gt50inches",
           "tracked_ohv_gt50inches", "tracked_ohv_lt50inches", "atv", "motorcycle", "otherwheeled_ohv", "other_ohv_lt50inches",
           "e_bike_class1", "e_bike_class2", "e_bike_class3"]


def windows(text):
    """{(MMDD, MMDD)} of a printed or stored date text; holidays by name stay as words."""
    t = str(text or "")
    out = {(f"{int(a):02d}{int(b):02d}", f"{int(c):02d}{int(d):02d}") for a, b, c, d in
           re.findall(r"(\d{1,2})/(\d{1,2})(?:/\d+)?\s*(?:-|–|to)\s*(\d{1,2})/(\d{1,2})", t)}
    for a, b, c, d in re.findall(r"([A-Za-z]{3})[a-z]*\.? (\d{1,2})\s*(?:-|–|to)\s*([A-Za-z]{3})[a-z]*\.? (\d{1,2})", t):
        if a.lower() in MON and c.lower() in MON:
            out.add((f"{MON[a.lower()]:02d}{int(b):02d}", f"{MON[c.lower()]:02d}{int(d):02d}"))
    if re.search(r"year.?long|all year|yearround|year-round", t, re.I):
        out.add(("0101", "1231"))
    if re.search(r"memorial", t, re.I):
        out.add(("memorial", "labor"))
    return out


def key(r):
    r = r or {}
    return "unreadable" if re.search("unread", str(r.get("classes", "")) + str(r.get("printed_number", "")), re.I) else \
        "not in table" if not r.get("dates") or re.search("not in|absent|not found", str(r.get("dates")), re.I) else "read"


data = {}
for f in json.load(open(sys.argv[2]))["features"]:
    p = f["properties"]
    data.setdefault((p["id"], p["forestname"]), []).append(p)
FOREST = {"BT": "Bridger", "CT": "Caribou", "SHO": "Shoshone", "CG": "Custer"}
rec, tally = {}, {}
for sheet, ids in sample.items():
    forest = FOREST[sheet.split()[0]]
    for i in ids:
        a, b = r1[sheet].get(i), r2[sheet].get(i)
        rows = [p for (k, f), v in data.items() if k == i and forest in f for p in v]
        ours = set().union(*[windows(p.get(c + "_datesopen")) for p in rows for c in CLASSES]) if rows else set()
        if not ours and any(str(p.get("seasonal", "")).lower() == "yearlong" for p in rows):
            ours = {("0101", "1231")}
        wa, wb = windows((a or {}).get("dates")), windows((b or {}).get("dates"))
        res = {"readers": [key(a), key(b)], "readers_agree": key(a) == key(b) and wa == wb, "printed": sorted(wa), "printed2": sorted(wb),
               "ours": sorted(ours), "agree": bool(wa) and wa == ours, "names": sorted({str(p["name"]) for p in rows}),
               "class1": (a or {}).get("classes"), "note": (a or {}).get("note")}
        rec.setdefault(sheet, {})[i] = res
        t = tally.setdefault(sheet, {"n": 0, "read": 0, "readers_disagree": 0, "agree": 0})
        t["n"] += 1
        t["read"] += key(a) == "read"
        t["readers_disagree"] += not res["readers_agree"]
        t["agree"] += res["agree"]
        if not res["agree"] or not res["readers_agree"]:
            print(sheet, i, res["names"], res["readers"], "print", sorted(wa), sorted(wb) if wa != wb else "", "ours", sorted(ours), "|", (a or {}).get("dates"), "|", str((a or {}).get("note"))[:110])
for s, t in tally.items():
    print(s, t)
Path(sys.argv[3]).write_text(json.dumps({"tally": tally, "roads": rec}, indent=1))
