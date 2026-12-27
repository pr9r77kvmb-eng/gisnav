"""Random sample of vehicle-map roads per forest to look up on the printed sheets (#1175, test of step 1).

Usage: python -I landuse_b1_sample_2026_12_27.py fs-mvum-roads.geojson OUT_DIR
Writes sample.json (road numbers per sheet, no dates: this is what the two readers get). Seed fixed before any look-up.
"""
import json
import random
import sys
from pathlib import Path

SHEETS = {   # sheet: (districts in the data, how many)
    "BT Pinedale 2025": (["Pinedale Ranger District"], 10),
    "BT Jackson and Blackrock 2023": (["Jackson Ranger District", "Blackrock Ranger District"], 10),
    "CT Teton Basin 2023": (["Teton Basin Ranger District"], 7),
    "CT Palisades 2021": (["Palisades Ranger District"], 7),
    "CT Ashton/Island Park 2021": (["Ashton/Island Park Ranger District"], 6),
    "SHO South 2025": (["Wind River Ranger District"], 10),
    "SHO North 2025": (["Clarks Fork Ranger District", "Wapiti Ranger District", "Greybull Ranger District"], 10),
    "CG Beartooth 2025": (["Beartooth Ranger District"], 20),
}
rows = [f["properties"] for f in json.load(open(sys.argv[1]))["features"]]
rng = random.Random(1175)
out = {}
for sheet, (districts, n) in SHEETS.items():
    # the printed tables list seasonal and special roads (Pinedale: all); year-long roads show only as a line on the map
    want = {p["id"] for p in rows if p["districtname"] in districts and p["id"]}
    dated = {p["id"] for p in rows if p["districtname"] in districts and p["id"] and p["symbol"] in ("2", "4", "11", "12")}
    pool = sorted(dated) if len(dated) >= n else sorted(dated) + rng.sample(sorted(want - dated), min(n - len(dated), len(want - dated)))
    out[sheet] = sorted(rng.sample(pool, min(n, len(pool))))
    print(sheet, len(want), "roads,", len(dated), "seasonal or special, sample", out[sheet])
Path(sys.argv[2], "sample.json").write_text(json.dumps(out, indent=1))
