"""Tracks whose only closure is OpenStreetMap's motor_vehicle=no/private, which the tiles drop (#1174).

Usage: python -I landuse_motor_dropped_2026_12_27.py WORK_DIR PACK   (reads WORK_DIR/PACK/land/land-full.gpkg)
"""
import sys

import pyogrio

t = pyogrio.read_dataframe(f"{sys.argv[1]}/{sys.argv[2]}/land/land-full.gpkg", layer="transportation", where="class = 'track'")
closed = t.motor_vehicle.isin(["no", "private"]) & ~t.access.isin(["no", "private"])
if "mvum" in t:                                    # open on the forest's vehicle map: that map wins
    closed &= t.mvum.isna()
m = t[closed]
print(sys.argv[2], "tracks", len(t), "closed only by motor_vehicle", len(m), "km", round(m.to_crs(5070).length.sum() / 1000))
