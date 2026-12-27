"""How the Forest Service / Park Service use fields agree with OpenStreetMap tags on the same line (pg-run #1174).
Usage: PROJ_DATA=... python -I scripts/oneoff/landuse_agree_2026_12_27.py WORK_DIR RAW_DIR region MVUM_TRAILS.geojson
Lines are paired by the pack's own conflation (agency_id on an OSM line); OSM tags from osm.gpkg (before the merge)."""
import json
import sys
import warnings

import pandas as pd
import pyogrio

warnings.filterwarnings("ignore")
work, raw, r, mt = sys.argv[1:]
P = f"{work}/{r}/land/"


def props(p):
    return pd.DataFrame([f["properties"] for f in json.load(open(p))["features"]])


full = pyogrio.read_dataframe(P + "land-full.gpkg", layer="trails", columns=["id", "agency_id", "name"])
full["km"] = full.to_crs(5070).length / 1000
osm = pyogrio.read_dataframe(P + "osm.gpkg", layer="trails", read_geometry=False)
osm = osm[["id", "foot", "horse", "bicycle", "motor", "access"]].merge(full[["id", "agency_id", "name", "km"]], on="id")
fs = props(f"{raw}/usfs-edw/{r}/trails.geojson").drop_duplicates("trail_cn")
fs["key"] = "usfs-edw-trl-" + fs.trail_cn.astype(str)
j = osm.merge(fs[["key", "allowed_terra_use", "trail_no"]], left_on="agency_id", right_on="key")
j = j[j.allowed_terra_use.fillna("").str.fullmatch(r"\d+")]
print("paired trail lines", len(j), round(j.km.sum()), "km")
for use, code in (("horse", "2"), ("bicycle", "3"), ("motor", "[456]")):
    x = j[j[use].notna()].copy()
    x["o"], x["a"] = x[use].astype(float) == 1, x.allowed_terra_use.str.contains(code)
    print(f"{use}: OSM says something on {len(x)} lines; agree {100 * (x.o == x.a).mean():.0f} %")
    print("   OSM yes / FS no:", int((x.o & ~x.a).sum()), " OSM no / FS yes:", int((~x.o & x.a).sum()))
    for lab, y in (("OSM yes / FS no", x[x.o & ~x.a]), ("OSM no / FS yes", x[~x.o & x.a])):
        print("    ", lab, "; ".join(f"{n} [{t}]" for n, t in y.drop_duplicates("trail_no")[["name", "trail_no"]].head(6).values))
# roads
rd = pyogrio.read_dataframe(P + "land-full.gpkg", layer="transportation", columns=["id", "agency_id", "mvum", "access", "motor_vehicle", "class", "name", "ref"])
rd["km"] = rd.to_crs(5070).length / 1000
x = rd[rd.mvum.notna() & rd.id.str.startswith("geofabrik")]
shut = x.access.isin(["private", "no"]) | x.motor_vehicle.isin(["private", "no"])
print("roads with an MVUM class", len(x), round(x.km.sum()), "km; OSM closed to motors:", int(shut.sum()), round(x[shut].km.sum(), 1), "km")
print(x[shut].drop_duplicates("ref")[["name", "ref", "access", "motor_vehicle", "mvum"]].head(12).to_string())
y = rd[rd.mvum.isna() & (rd["class"] == "track")]
s2 = y.motor_vehicle.isin(["private", "no"]) & ~y.access.isin(["private", "no"])
print("tracks closed to motors only by motor_vehicle (dropped by the pipeline):", int(s2.sum()), round(y[s2].km.sum()), "km")
