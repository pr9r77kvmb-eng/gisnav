"""Pack 'horse = 0' against Yellowstone's own trail layer (USESTOCK) and Grand Teton's TRLUSE (pg-run #1174).
Usage: PROJ_DATA=... python -I scripts/oneoff/landuse_yell_stock_2026_12_27.py PACK_land.gpkg yell-trails.geojson NPS_trails.geojson"""
import json
import sys
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

warnings.filterwarnings("ignore")
pack, yell, nps = sys.argv[1:]
g = pyogrio.read_dataframe(pack, layer="trails").to_crs(5070)
g["km"] = g.length / 1000
for c in ("horse", "bicycle"):
    g[c] = pd.to_numeric(g[c], errors="coerce")
y = gpd.read_file(yell).to_crs(5070)
tree = shapely.STRtree(y.geometry.values)


def nearest_use(geom, col, step=25.0, tol=20.0):
    pts = shapely.line_interpolate_point(geom, np.arange(0, max(geom.length, 1), step))
    i, k = tree.query_nearest(pts, max_distance=tol, all_matches=False)
    if len(i) < 0.7 * len(pts):
        return None
    return y[col].values[k][0] if len(set(y[col].values[k])) == 1 else pd.Series(y[col].values[k]).mode().iat[0]


bb = shapely.box(*y.total_bounds)
z = g[g.geometry.intersects(bb)].copy()
z["geometry"] = shapely.line_merge(z.geometry.values)
z = z[z.geom_type == "LineString"]
for use, col in (("horse", "USESTOCK"), ("bicycle", "USEBIKE")):
    z["park"] = [nearest_use(x, col) for x in z.geometry]
    t = z[z.park.notna()].groupby([z[use].fillna(-1), "park"]).km.agg(["count", "sum"]).round(0)
    print(f"pack {use} (1 yes, 0 no, -1 blank) against Yellowstone {col}\n{t.to_string()}")
    if use == "horse":
        w = z[(z.horse == 0) & (z.park == "Yes")]
        print("examples pack says no, park says yes:", sorted(set(w["name"].dropna()))[:15])
raw = {f["properties"]["GEOMETRYID"].strip("{}").lower(): f["properties"]["TRLUSE"] or ""
       for f in json.load(open(nps))["features"] if f["properties"]["GEOMETRYID"]}
use = g.agency_id.fillna("").str.replace("nps-arcgis-trl-", "").map(raw).fillna("")
s = use.str.contains("addle") & (g.horse == 0)
print("lines whose NPS record says Pack and Saddle but the pack says horse = 0:", int(s.sum()), round(g[s].km.sum()), "km")
