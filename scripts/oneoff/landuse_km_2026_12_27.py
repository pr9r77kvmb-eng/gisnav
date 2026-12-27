"""Kilometres of road and trail per answer before and after the land-use repair (step 0 of #1174, decision 0065).

"Before" is the pack's own data/work/<region>/land/land-full.gpkg. "After" is the same input files (OpenStreetMap extract,
cached agency layers) read again by the repaired code; nothing is written to the work folder and no pack is built.

Run from the repo root: PYTHONPATH=src nice python scripts/oneoff/landuse_km_2026_12_27.py OUT_DIR REGION [REGION ...]
   or, for a finished build: ... OUT_DIR --finished REGION land-full.gpkg
"""
import json
import sys
import tempfile
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from gisnav import land, paths, regions
from gisnav.land import agency, landuse, merge, osm
from gisnav.pipeline import Ctx

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
BLANK = {"<NA>", "nan", "None", "NaN"}


def km(g):
    return g.to_crs(5070).length.to_numpy() / 1000


def flags(g, col, k):
    if col not in g:
        return {"yes": 0, "no": 0, "blank": round(float(k.sum()))}
    v = pd.to_numeric(g[col].astype(object).replace({"yes": 1, "no": 0, "designated": 1, "permissive": 1, "private": 0}), errors="coerce")
    v = v.astype("float64").to_numpy(na_value=np.nan) if hasattr(v, "to_numpy") else v
    return {"yes": round(float(k[v == 1].sum())), "no": round(float(k[v == 0].sum())), "blank": round(float(k[np.isnan(v)].sum()))}


def wilderness(metas):
    gs = [agency._read(metas[k]) for k in ("usfs-edw/wilderness", "nps-arcgis/wilderness", "blm-recreation/wilderness")
          if metas.get(k, {}).get("count")]
    if not gs:
        return None
    g = pd.concat([x[["geometry"]].to_crs(5070) for x in gs])
    parts = g.geometry.make_valid().explode()
    return shapely.union_all([p for p in parts if p.geom_type == "Polygon"], grid_size=0.01)


def inside(g, yes, wild):
    """km of the lines flagged `yes` inside the wilderness polygons: strictly, and more than 25 m inside."""
    if wild is None or not yes.any():
        return [0.0, 0.0]
    ln = g[yes].to_crs(5070).geometry.to_numpy()
    out = []
    for w in (wild, wild.buffer(-landuse.INSIDE_M)):
        w = np.array([p for p in shapely.get_parts(shapely.make_valid(w))])
        t = shapely.STRtree(w)
        i, j = t.query(ln, predicate="intersects")
        out.append(round(float(shapely.length(shapely.intersection(ln[i], w[j])).sum()) / 1000, 2))
    return out


def raw_blanks(layers):
    n = 0
    for g in layers.values():
        for c in g.columns:
            if c != "geometry" and (g[c].dtype == object or str(g[c].dtype) in ("string", "str")):
                n += int(g[c].astype(object).isin(BLANK).sum())
    return n


def measure(layers, wild):
    t, r, p = layers["trails"], layers["transportation"], layers["protected"]
    r = r[r["class"].isin(["motorway", "trunk", "primary", "secondary", "tertiary", "minor", "service", "track"])]
    kt, kr = km(t), km(r)
    motor = pd.to_numeric(t["motor"].astype(object), errors="coerce").astype("float64").to_numpy(na_value=np.nan) == 1
    if "u_mot" in t:
        motor |= t["u_mot"].astype(object).fillna("").str.split("@").str[0].str.contains("[yl]").to_numpy(bool)
    road_yes = r["u_mot"].astype(object).fillna("").str.split("@").str[0].str.contains("[yl]").to_numpy(bool) if "u_mot" in r else np.zeros(len(r), bool)
    out = {"trail_km": round(float(kt.sum())), "road_km": round(float(kr.sum())),
           **{f"trail_{c}": flags(t, c, kt) for c in ("foot", "horse", "bicycle", "motor")},
           "road_motor_vehicle": flags(r, "motor_vehicle", kr),
           "trail_motor_yes_in_wilderness_km": inside(t, motor, wild), "road_motor_yes_in_wilderness_km": inside(r, road_yes, wild),
           "protected_access": {str(k): int(v) for k, v in p["access"].value_counts().items()},
           "state_land_called_open": int((p["manager"].isin(["SLB", "SDOL"]) & (p["access"] == "OA")).sum()),
           "tribal_land_called_open": int(((p["manager"] == "TRIB") & (p["access"] == "OA")).sum()),
           "reservations": sorted(p.loc[p["feat_class"] == "reservation", "name"].dropna().unique().tolist()),
           "raw_blank_words": raw_blanks(layers)}
    if "u_mot" in r:
        cal = r["u_mot"].astype(object).fillna("").str.split("@").str[0]
        out["road_open_some_days"] = round(float(kr[cal.str.contains("[yl]").to_numpy(bool)].sum()))
        out["road_never_open"] = round(float(kr[(cal == "n").to_numpy()].sum()))
        out["road_not_known"] = round(float(kr[(cal == "?").to_numpy()].sum()))
    return out


if len(sys.argv) == 5 and sys.argv[2] == "--finished":     # OUT_DIR --finished REGION land-full.gpkg: a finished build
    w = json.loads((Path(sys.argv[4]).parent / "agency-metas.json").read_text(encoding="utf-8"))
    names = ["trails", "transportation", "protected", "poi", "campsites", "boundaries"]
    rec = measure({n: gpd.read_file(sys.argv[4], layer=n) for n in names}, wilderness(w))
    (OUT / f"km-{sys.argv[3]}-build.json").write_text(json.dumps(rec, indent=1))
    print(json.dumps(rec, indent=1))
    sys.exit()

for region in sys.argv[2:]:
    t0 = time.time()
    ctx = Ctx(regions.get(region))
    w = paths.DATA / "work" / region / "land"
    metas = json.loads((w / "agency-metas.json").read_text(encoding="utf-8"))
    for m in metas.values():                # a pack built on the laptop names its files there
        for k, v in m.items():
            if isinstance(v, str) and "raw" in v.replace("\\", "/").split("/"):
                m[k] = str(paths.DATA / "raw" / v.replace("\\", "/").rsplit("/raw/", 1)[1])
    wild = wilderness(metas)
    names = ["trails", "transportation", "protected", "poi", "campsites", "boundaries"]
    before = {n: gpd.read_file(w / "land-full.gpkg", layer=n) for n in names}
    rec = {"before": measure(before, wild)}
    del before
    print(region, "before", round(time.time() - t0), "s", flush=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        gp = Path(tmp) / "osm.gpkg"
        osm.parse(w / "osm-clip.osm.pbf" if not (w / "osm-land.osm.pbf").exists() else w / "osm-land.osm.pbf", gp, ctx.bbox, region)
        rows = agency.normalise(metas)
        mask = land.load_mask(region) if land.clip_to_mask(ctx.region) else None
        layers, _ = merge.merge(gp, rows, ctx.bbox, mask, lambda *a: None)
        use = landuse.Context(metas, layers.get("protected"), region)
        if use.any:
            landuse.apply(layers, use, lambda *a: None)
        rec["after"] = measure(layers, wild)
    rec["agency_layers"] = {k: m["count"] for k, m in metas.items()}
    (OUT / f"km-{region}.json").write_text(json.dumps(rec, indent=1))
    print(region, "done", round(time.time() - t0), "s", flush=True)
