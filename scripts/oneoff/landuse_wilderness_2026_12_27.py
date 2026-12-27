"""Trails the released packs mark as open to bicycles or motors although they lie inside designated wilderness (#1174).

Usage: python -I landuse_wilderness_2026_12_27.py PACKS_DIR PACK [PACK ...]   (needs land.gpkg and PAD-US designations)
"""
import sys
from pathlib import Path

import geopandas as gpd

root = Path(sys.argv[1])
for pack in sys.argv[2:]:
    gpkg = root / pack / "features" / "land.gpkg"
    prot = gpd.read_file(gpkg, layer="protected")
    if pack == sys.argv[2]:
        print("designations", prot["designation"].value_counts().head(12).to_dict())
    wild = prot[prot["designation"].astype(str).str.upper().eq("WA")]
    tr = gpd.read_file(gpkg, layer="trails")
    crs = tr.estimate_utm_crs()
    tr, w = tr.to_crs(crs), wild.to_crs(crs).geometry.make_valid().union_all().buffer(-30)
    inside = tr[tr.intersects(w)].copy()
    inside["km_in"] = inside.geometry.intersection(w).length / 1000
    inside = inside[inside.km_in > 0.05]
    print(pack, "trail km in wilderness", round(inside.km_in.sum()))
    for use in ("bicycle", "motor"):
        num = inside[use].astype(str).str[:1]
        for v in ("1", "0"):
            s = inside[num == v]
            print("  ", use, v, len(s), "lines", round(s.km_in.sum()), "km")
        s = inside[num == "1"].sort_values("km_in", ascending=False)
        print("      examples", [(n, i, round(k, 1)) for n, i, k in zip(s.name, s.id, s.km_in)][:5])
