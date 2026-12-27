"""MB that the candidate layers would add (test tiles outside the pack, z6-13). pg-run #1174.
Usage: PROJ_DATA=... GDAL_NUM_THREADS=2 python -I scripts/oneoff/landuse_size_2026_12_27.py DATA_DIR OUT_DIR"""
import os
import sys
import warnings

import geopandas as gpd
import pyogrio

warnings.filterwarnings("ignore")
data, out = sys.argv[1:]
SETS = {
    "closures": [("tcd-winter-zones", ["TravelStat", "NonMotor", "VehTrack", "DATES", "Admin"])],
    "ways-through": [("fs-mapland-easement", ["feature_name"]), ("blm-mapland-line", ["FEATURE_NAME"]),
                     ("wgfd-wia", ["WIH_Name", "AccessDates"]), ("wgfd-hma", ["HMA_NAME"]), ("wgfd-paa", ["PAA_Name"])],
    "land-units": [("bia-lar", ["LARNAME"]), ("fs-districts", ["forestname", "districtname"]), ("wgfd-whma", ["WHMA_Name"]),
                   ("mt-trust", ["TractID"]), ("id-state", ["OWNERTYPE"])],
    "allotments": [("fs-allotments", ["allot_name", "allot_status"]), ("blm-allotments", ["ALLOT_NAME"])],
}
for name, parts in SETS.items():
    p = f"{out}/{name}.gpkg"
    if os.path.exists(p):
        os.remove(p)
    for f, cols in parts:
        g = gpd.read_file(f"{data}/{f}.geojson")[cols + ["geometry"]]
        g = g[g.geometry.notna()]
        g["geometry"] = g.geometry.make_valid()
        g = g.explode(index_parts=False)
        g = g[g.geom_type.isin(["Polygon", "LineString"])]
        pyogrio.write_dataframe(g, p, layer=f.replace("-", "_"), append=os.path.exists(p))
    t = f"{out}/{name}.pmtiles"
    if os.path.exists(t):
        os.remove(t)
    os.system(f"{os.path.dirname(sys.executable)}/ogr2ogr -f PMTiles {t} {p} -dsco MINZOOM=6 -dsco MAXZOOM=13 2>&1 | grep -v Warn")
    print(name, round(os.path.getsize(t) / 1e6, 2), "MB")
