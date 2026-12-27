"""Candidate land-use layers for the discovery of pg-run #1174: count per pack box, fetch greater-yellowstone, fill rate.

Usage: nice -n 10 python -I scripts/oneoff/landuse_fetch_2026_12_27.py OUT_DIR [name ...]
Writes OUT_DIR/<name>.geojson (greater-yellowstone box, all fields) and OUT_DIR/<name>.json (url, date, counts, fill).
Public ArcGIS services, no key, generic client name, at most 4 requests at a time.
"""
import collections
import json
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

E = "https://apps.fs.usda.gov/arcx/rest/services/EDW/"
B = "https://gis.blm.gov/arcgis/rest/services/"
N = "https://mapservices.nps.gov/arcgis/rest/services/NationalDatasets/"
M = "https://services2.arcgis.com/DRQySz3VhPgOv7Bo/arcgis/rest/services/"
F = "https://services3.arcgis.com/Cdxz8r11hT0MGzg1/arcgis/rest/services/"
H = "https://nlsdbpubgis.blm.gov/arcgishub/rest/services/HUB/"
T = "https://services8.arcgis.com/eCLS4f0h0nFFIPhM/arcgis/rest/services/"
W = "https://services6.arcgis.com/cWzdqIyxbijuhPLw/arcgis/rest/services/"
L = {
    "fs-mvum-roads": E + "EDW_MVUM_02/MapServer/1", "fs-mvum-trails": E + "EDW_MVUM_02/MapServer/2",
    "fs-trails": E + "EDW_TrailNFSPublish_01/MapServer/0", "fs-recsites": E + "EDW_RecInfraRecreationSites_02/MapServer/0",
    "fs-recopps": E + "EDW_RecreationOpportunities_01/MapServer/0",
    "fs-mapland-easement": E + "EDW_MAPLandEasement_01/MapServer/0", "fs-rightofway": E + "EDW_RightofWay_01/MapServer/0",
    "fs-allotments": E + "EDW_RangeManagement_01/MapServer/0", "fs-districts": E + "EDW_RangerDistricts_03/MapServer/0",
    "fs-offices": E + "EDW_FSOfficeLocations_01/MapServer/0", "fs-basicownership": E + "EDW_BasicOwnership_02/MapServer/0",
    **{f"blm-gtlf-{i}": B + f"transportation/BLM_Natl_GTLF_Public_Display/MapServer/{i}" for i in range(8)},
    "blm-plad-line": B + "lands/BLM_Natl_PLAD/MapServer/0", "blm-plad-poly": B + "lands/BLM_Natl_PLAD/MapServer/1",
    "blm-allotments": B + "range/BLM_Natl_Grazing_Allotment/MapServer/12",
    "blm-sma": B + "lands/BLM_Natl_SMA_LimitedScale/MapServer/1",
    "blm-oilgas-leases": H + "BLM_Natl_MLRS_Oil_and_Gas_Leases/FeatureServer/0", "blm-row": H + "BLM_Natl_MLRS_LUA_ROW/FeatureServer/0",
    "nps-roads": N + "NPS_Public_Roads_Geographic/MapServer/0", "nps-parking": N + "NPS_Public_ParkingLots_Geographic/FeatureServer/0",
    "bia-lar": "https://biamaps.geoplatform.gov/server/rest/services/DivLTR/BIA_AIAN_National_LAR/MapServer/0",
    "mt-trust": M + "Trust_Lands_Surface_Tracts/FeatureServer/1", "mt-trust-closures": M + "Trust_Lands_Closures_And_Restrictions/FeatureServer/1",
    "mt-bma": F + "FWPLND_BMA_BOUNDARY/FeatureServer/0", "mt-fwp-lands": F + "FWPLND_FWPLANDS_SITES/FeatureServer/0",
    "id-state": "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/State_Ownership/FeatureServer/0",
    "wgfd-whma": W + "WildlifeHabitatManagementAreaBoundaries/FeatureServer/0", "wgfd-paa": W + "PublicAccessAreaBoundaries/FeatureServer/0",
    "wgfd-wia": W + "WalkInHuntingBoundaries/FeatureServer/0", "wgfd-hma": W + "HunterManagementAreaBoundaries/FeatureServer/0",
    "blm-mapland-line": B + "recreation/BLM_Natl_MAPLand/MapServer/0", "blm-mapland-poly": B + "recreation/BLM_Natl_MAPLand/MapServer/1",
    "mt-publiclands": "https://services.arcgis.com/qnjIrwR8z5Izc0ij/arcgis/rest/services/Montana_Cadastral_Framework/FeatureServer/2",
    "yell-trails": "https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/YELL_TRAILS/FeatureServer/0",
    "fs-roadbasic": E + "EDW_RoadBasic_01/MapServer/0", "fs-roads-closed": E + "EDW_RoadBasic_01/MapServer/1",
    "yell-roads": "https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/YELL_ROADS/FeatureServer/0",
    "id-parcels": "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer/0",
    "tcd-winter-zones": T + "InteragencyTravelZones_2025/FeatureServer/8", "tcd-winter-routes": T + "InteragencyTravelRoutes/FeatureServer/1",
    "wgfd-elk-crucial": W + "Elk_Crucial_Range/FeatureServer/0",
}
BOX = {"greater-yellowstone": "-111.3,42.7,-109.2,45.2", "canyon-country": "-113.2,36.0,-109.4,38.9",
       "sierra-tahoe": "-120.3,36.3,-118.0,39.3", "salish-cascades": "-124.8,46.7,-120.6,49.0",
       "south-florida": "-83.15,24.35,-79.95,26.35"}
OUT = Path(sys.argv[1])


def get(u, **p):
    err = None
    for i in range(3):
        try:
            r = urllib.request.Request(u, urllib.parse.urlencode({"f": "json", **p}).encode(), {"User-Agent": "python-urllib"})
            with urllib.request.urlopen(r, timeout=40) as h:
                d = json.load(h)
            if "error" in d:
                raise RuntimeError(str(d["error"])[:160])
            return d
        except Exception as e:
            err = e
            time.sleep(4 * (i + 1))
    raise RuntimeError(str(err))


def one(kv):
    name, url = kv
    rec = {"url": url, "retrieved": "2026-12-27"}
    try:
        info = get(url)
        ed = (info.get("editingInfo") or {}).get("dataLastEditDate") or (info.get("editingInfo") or {}).get("lastEditDate")
        rec.update(title=info.get("name"), copyright=(info.get("copyrightText") or "")[:400],
                   description=(info.get("description") or "")[:900],
                   edited=time.strftime("%Y-%m-%d", time.gmtime(ed / 1000)) if ed else None, n_fields=len(info["fields"]))
        g = {"geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "where": "1=1"}
        rec["count"] = {}
        for k, b in BOX.items():
            try:
                rec["count"][k] = get(url + "/query", geometry=b, returnCountOnly="true", **g)["count"]
            except Exception as e:
                rec["count"][k] = str(e)[:80]
        n = rec["count"]["greater-yellowstone"]
        if isinstance(n, int) and 0 < n <= 9000:
            ids = get(url + "/query", geometry=BOX["greater-yellowstone"], returnIdsOnly="true", **g)["objectIds"]
            feats, step = [], min(200, info.get("maxRecordCount") or 200)
            for i in range(0, len(ids), step):
                feats += get(url + "/query", objectIds=",".join(map(str, ids[i:i + step])), outFields="*", outSR=4326,
                             geometryPrecision=6, **{"f": "geojson"})["features"]
            p = OUT / f"{name}.geojson"
            p.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
            rec["fetched"], rec["mb"] = len(feats), round(p.stat().st_size / 1e6, 2)
            fill, top = collections.Counter(), {}
            for f in feats:
                for k, v in f["properties"].items():
                    if v not in (None, "", " ", "N/A"):
                        fill[k] += 1
                        top.setdefault(k, collections.Counter())[str(v)[:70]] += 1
            rec["fill"] = dict(fill)
            rec["top"] = {k: v.most_common(8) for k, v in top.items() if len(v) <= 60 or k.lower().endswith("datesopen")}
    except Exception as e:
        rec["error"] = str(e)[:200]
    (OUT / f"{name}.json").write_text(json.dumps(rec, indent=1))
    return f"{name}: {rec.get('count')} edited {rec.get('edited')} fetched {rec.get('fetched')} {rec.get('mb')} MB {rec.get('error', '')}"


want = sys.argv[2:]
jobs = [(k, v) for k, v in L.items() if not want or k in want]
with ThreadPoolExecutor(4) as ex:
    for s in ex.map(one, jobs):
        print(s, flush=True)
