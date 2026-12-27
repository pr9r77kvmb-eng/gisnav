"""How much of what the pack leaves blank the Forest Service's "roads closed to motorized uses" layer answers (#1174).

Usage: python -I landuse_roads_closed_2026_12_27.py DATA_DIR LAND_GPKG
"""
import sys

import geopandas as gpd

c = gpd.read_file(f"{sys.argv[1]}/fs-roads-closed.geojson").to_crs(32612)
d = gpd.read_file(f"{sys.argv[1]}/fs-districts.geojson").to_crs(32612)
print("closed pieces", len(c), "km", round(c.length.sum() / 1000))
mid = gpd.GeoDataFrame({"km": c.length / 1000}, geometry=c.interpolate(0.5, normalized=True), crs=32612)
j = gpd.sjoin(mid, d[["districtname", "geometry"]])
print(j.groupby("districtname").km.agg(["size", "sum"]).round().to_dict("index"))
t = gpd.read_file(sys.argv[2], layer="transportation").to_crs(32612)
t = t[(t["class"] == "track") & t.mvum.isna() & ~t.access.isin(["no", "private"])]
near = t[t.interpolate(0.5, normalized=True).within(c.buffer(25).union_all())]
print("open or blank tracks in the pack", len(t), round(t.length.sum() / 1000), "km; on a closed forest road",
      len(near), round(near.length.sum() / 1000), "km")
