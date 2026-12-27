"""Imagery trial, method B (task #1163): list the Sentinel-2 passes over the 12 areas from the Earth Search STAC (AWS open data,
no account). Writes scenes.json: per area, every L2A item (tile and date) under 40 % cloud whose footprint touches the area.

    python scripts/oneoff/imagery_trial_b_scenes_2026_12_27.py AREAS.json OUT.json
"""
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = "https://earth-search.aws.element84.com/v1/search"


def post(body):
    for k in range(3):                                # up to three tries with a pause
        try:
            r = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "offline-pipeline/0.1"})
            with urllib.request.urlopen(r, timeout=60) as f:
                return json.load(f)
        except Exception:
            if k == 2:
                raise
            time.sleep(10 * (k + 1))


def search(coll, bbox, cloud):
    body = {"collections": [coll], "bbox": bbox, "datetime": "2015-06-01T00:00:00Z/2026-12-27T00:00:00Z", "limit": 100,
            "query": {"eo:cloud_cover": {"lt": cloud}}}
    out = []
    while True:
        d = post(body)
        out += d["features"]
        n = [x for x in d.get("links", []) if x.get("rel") == "next"]
        if not n or not d["features"]:
            return out
        body = {**body, **n[0]["body"]}


def one(a):
    f = Path(sys.argv[2]).with_name(f"scenes-{a['id']}.json")      # one file per area: a failed area is not lost work
    if f.exists():
        return a["id"], json.loads(f.read_text())
    w, s, e, n = a["bounds_lonlat"]
    rows = []
    for coll in ("sentinel-2-l2a", "sentinel-2-c1-l2a"):
        for i in search(coll, [w, s, e, n], 40):
            p, q = i["properties"], i["assets"]
            rows.append({"id": i["id"], "coll": coll, "tile": (p.get("grid:code") or "").replace("MGRS-", ""), "time": p["datetime"],
                         "sat": p["platform"], "cloud": p["eo:cloud_cover"], "baseline": p.get("s2:processing_baseline"),
                         "offset": p.get("earthsearch:boa_offset_applied"), "sun_el": p.get("view:sun_elevation"),
                         "sun_az": p.get("view:sun_azimuth"), "geometry": i["geometry"],
                         "href": {k: q[k]["href"] for k in ("blue", "green", "red", "nir", "scl", "visual", "swir16") if k in q}})
    f.write_text(json.dumps(rows))
    print(a["id"], len(rows), sorted({r["tile"] for r in rows}), flush=True)
    return a["id"], rows


def main():
    with ThreadPoolExecutor(4) as ex:
        res = dict(ex.map(one, json.load(open(sys.argv[1]))))
    json.dump(res, open(sys.argv[2], "w"))


if __name__ == "__main__":
    main()
