"""PAD-US fee owner in the pack against BLM Surface Management Agency at random points (pg-run #1174).
Usage: PROJ_DATA=... python -I scripts/oneoff/landuse_sma_check_2026_12_27.py PACK_land.gpkg w s e n per_class"""
import collections
import json
import sys
import time
import urllib.parse
import urllib.request
import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyogrio
import shapely

warnings.filterwarnings("ignore")
U = "https://gis.blm.gov/arcgis/rest/services/lands/BLM_Natl_SMA_LimitedScale/MapServer/1/query"
pack, w, s, e, n, per = sys.argv[1], *map(float, sys.argv[2:6]), int(sys.argv[6])
g = pyogrio.read_dataframe(pack, layer="protected")
g = g[g.feat_class == "fee"].reset_index(drop=True)
rng = np.random.default_rng(1174)
xy = np.c_[rng.uniform(w, e, 60000), rng.uniform(s, n, 60000)]
pts = shapely.points(xy)
cls = np.full(len(pts), "blank", dtype=object)
i, k = shapely.STRtree(g.geometry.values).query(pts, predicate="within")
cls[i] = g.manager.values[k]
STATE = {"SLB", "SDOL", "SDNR", "SFW", "SPR", "OTHS"}
cls = np.array(["state" if c in STATE else c for c in cls])
pick = [j for c in ("blank", "BLM", "state", "USFS", "NPS") for j in np.flatnonzero(cls == c)[:per]]


def ask(j):
    q = {"f": "json", "geometry": f"{xy[j][0]},{xy[j][1]}", "geometryType": "esriGeometryPoint", "inSR": 4326,
         "spatialRel": "esriSpatialRelIntersects", "outFields": "ADMIN_AGENCY_CODE,ADMIN_UNIT_NAME", "returnGeometry": "false"}
    for t in range(3):
        try:
            r = urllib.request.Request(U + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "python-urllib"})
            d = json.load(urllib.request.urlopen(r, timeout=25))
            return j, "/".join(sorted({str(f["attributes"]["ADMIN_AGENCY_CODE"]) for f in d["features"]})) or "none"
        except Exception as x:
            time.sleep(2)
    return j, "error " + str(x)[:30] if False else "error"


tab = collections.defaultdict(collections.Counter)
with ThreadPoolExecutor(4) as ex:
    for j, a in ex.map(ask, pick):
        tab[cls[j]][a] += 1
for c in tab:
    print(c, dict(tab[c]))
