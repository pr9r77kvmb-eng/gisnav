"""Printed motor vehicle use map (seasonal table in the text of the PDF) against the national MVUM data set (#1174).

Usage: python -I landuse_mvum_print_2026_12_27.py PRINTED.txt fs-mvum-roads.geojson   (text made with pdftotext -layout)
"""
import collections
import json
import re
import sys

ROW = re.compile(r"((?:\b\d{5,6}[A-Z]?,?\s+)+)\d\s.*?(\d\d/\d\d-\d\d/\d\d)(?:\s+(\d+\.\d+)\s+(\d+\.\d+))?")
printed, data = collections.defaultdict(set), collections.defaultdict(set)
for line in open(sys.argv[1]):
    m = ROW.search(line)
    if m:
        for road in re.findall(r"\d{5,6}[A-Z]?", m[1]):
            printed[road].add(m[2])
for f in json.load(open(sys.argv[2]))["features"]:
    p = f["properties"]
    data[p["id"]] |= {p[k] for k in ("passengervehicle_datesopen", "atv_datesopen") if p[k]}
same = [r for r in printed if r in data and printed[r] <= data[r]]
print("roads read from the print", len(printed), "in the data", sum(r in data for r in printed), "same dates", len(same))
for r in sorted(set(printed) - set(same)):
    print(r, "print", sorted(printed[r]), "data", sorted(data.get(r, [])) or "not in the data")
