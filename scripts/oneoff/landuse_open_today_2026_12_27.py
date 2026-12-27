"""How many motor-vehicle-map road segments are open to a car on a given day (land-use discovery, #1174).

Usage: python -I landuse_open_today_2026_12_27.py DATA_DIR
"""
import json
import re
import sys
from collections import Counter

RANGE = re.compile(r"(\d{1,2})/(\d{1,2})\s*-\s*(\d{1,2})/(\d{1,2})")


def is_open(text, md):
    """True/False on month-day ``md``; None where the field is blank or cannot be read."""
    spans = RANGE.findall(text or "")
    if not spans:
        return None
    for s in spans:
        a, b = (int(s[0]), int(s[1])), (int(s[2]), int(s[3]))
        if (a <= md <= b) if a <= b else (md >= a or md <= b):
            return True
    return False


def main(folder):
    feats = json.load(open(f"{folder}/fs-mvum-roads.geojson"))["features"]
    rows = [f["properties"] for f in feats]
    field = "passengervehicle_datesopen"
    print("segments", len(rows), "with more than one span",
          sum(len(RANGE.findall(r[field] or "")) > 1 for r in rows))
    for md in ((12, 27), (5, 15), (7, 1), (10, 15)):
        print(md, Counter(is_open(r[field], md) for r in rows))
    print(Counter(r[field] for r in rows).most_common(12))
    print("no car dates, by symbol", Counter(r["mvum_symbol_name"] for r in rows if not r[field]))


main(sys.argv[1])
