"""Does every park, forest district and reservation reach its lines? (#1177: Olympic National Park did not, its outline was read as empty.)

Per unit: km of trails and roads whose middle lies inside the outline, and how many of them carry the unit's office or a note or answer.
A unit with 5 km and more and nothing on them is a fault. Run: PYTHONPATH=src python scripts/oneoff/landuse_b3_units.py REGION LAND_DIR
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

from gisnav.land import agency

region, land = sys.argv[1], Path(sys.argv[2])
metas = json.loads((land / "agency-metas.json").read_text())
g = pd.concat([gpd.read_file(land / "land-full.gpkg", layer=x).to_crs(5070) for x in ("trails", "transportation")], ignore_index=True)
g["km"] = g.length / 1000
u = [c for c in g if c.startswith("u_") and c != "u_unit"]
g["any"] = g[u].notna().any(axis=1)
mid = shapely.line_interpolate_point(g.geometry.values, 0.5, normalized=True)
tree, bad = shapely.STRtree(mid), 0
for key, code, name in (("nps-arcgis/boundary", "UNIT_CODE", "UNIT_NAME"), ("bia-lar/reservations", "LARID", "LARNAME"), ("usfs-edw/districts", "districtorgcode", "districtname")):
    if not metas.get(key, {}).get("count"):
        continue
    for r in agency._read(metas[key]).to_crs(5070).itertuples():
        q = shapely.make_valid(r.geometry).buffer(-100)
        x = g.iloc[tree.query(q, predicate="contains")] if not q.is_empty else g.iloc[:0]
        c = str(getattr(r, code))
        has, some = x.km[x["u_unit"].astype(str) == c].sum(), x.km[x["any"]].sum()
        flag = "  <-- FAULT" if x.km.sum() >= 5 and has == 0 else ""
        bad += bool(flag)
        print(f"{region} {c:8} {str(getattr(r, name))[:44]:44} {x.km.sum():9.0f} km, office on {has:8.0f}, any answer or note {some:8.0f}{flag}")
print("faults", bad)
