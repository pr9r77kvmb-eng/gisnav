"""The cheap check of decision 0035 before the national bottom-hard build: the Allen Coral Atlas hard bottom
(Coral/Algae, Rock, Rubble) against what the NOAA ENC charts on Cay Sal and Bimini.

A. Charted hazards: underwater/awash rocks (UWTROC) and obstructions (OBSTRN) of the pack's marine layer
   (marine-full.gpkg, the band chosen per place), wrecks left out (not a bottom type). For each, the distance to the
   nearest atlas hard-bottom polygon; the same for random points in the atlas-mapped water within 5 km of a hazard
   (the null). Lift at d = share of hazards within d / share of random points within d.
   Hazards with no atlas polygon of any class within 100 m are "unmapped" (land, deep water) and left out of the lift.
B. Charted bottom (SBDARE, nature of surface NATSUR, read from the raw cells): the atlas class at each charted
   point/area centre, grouped as hard (rock 9, coral 14, boulder 18, stone 5) or sand (4 only).

Pass criteria, set before the run (0035, handoff task 4): lift at 100 m of 2 or more, and charted hard bottom on
atlas hard bottom (within 100 m) clearly more often than charted sand. Near miss (lift 1.5-2): build and record it.
Clear fail: ask the owner before the national build.

    python scripts/benthic_enc_check.py [--random 1500]

Writes data/work/bahamas/benthic-enc-check/report.json.
"""
from __future__ import annotations

import argparse
import json
import warnings

import numpy as np

from gisnav import paths

ATLAS = paths.DATA / "work" / "allen-coral-atlas" / "benthic.gpkg"
ATLAS_LAYER = "Northern Caribbean, Florida & Bahamas"
MARINE = paths.work("bahamas", "marine") / "marine-full.gpkg"
OUT = paths.work("bahamas", "benthic-enc-check")
HARD = {"Coral/Algae", "Rock", "Rubble"}
DISTS = [0, 50, 100, 250, 500]
REACH_M = 600.0
UTM = "EPSG:32617"
NATSUR = {"9": "rock", "14": "coral", "18": "boulder", "5": "stone", "4": "sand", "1": "mud", "17": "shells",
          "6": "gravel", "7": "pebbles", "8": "cobbles", "2": "clay", "3": "silt"}
HARD_NATSUR = {"9", "14", "18", "5"}


def atlas_near(lon: float, lat: float):
    """Atlas polygons within about REACH_M of a point, in UTM metres."""
    import pyogrio
    d = REACH_M / 111_000 * 1.2
    g = pyogrio.read_dataframe(ATLAS, layer=ATLAS_LAYER, bbox=(lon - d / np.cos(np.radians(lat)), lat - d,
                                                              lon + d / np.cos(np.radians(lat)), lat + d))
    return g.to_crs(UTM) if len(g) else g


def measure(pt_utm, lon: float, lat: float) -> dict:
    g = atlas_near(lon, lat)
    if not len(g):
        return {"mapped": False, "d_hard": None, "class": None}
    d_all = g.distance(pt_utm)
    hard = g[g["class"].isin(HARD)]
    inside = g[g.contains(pt_utm)]
    return {"mapped": bool(d_all.min() <= 100.0),
            "d_hard": float(hard.distance(pt_utm).min()) if len(hard) else None,
            "class": inside["class"].iloc[0] if len(inside) else None}


def shares(rows: list[dict]) -> dict:
    m = [r for r in rows if r["mapped"]]
    out = {"n": len(rows), "mapped": len(m)}
    for d in DISTS:
        k = sum(1 for r in m if r["d_hard"] is not None and r["d_hard"] <= d)
        out[f"within_{d}m"] = round(k / len(m), 4) if m else None
    return out


def hazards():
    import geopandas as gpd
    import pyogrio
    parts = []
    for layer in ("uwtroc", "obstrn"):
        g = pyogrio.read_dataframe(MARINE, layer=layer)
        g["kind"] = layer
        parts.append(g[["kind", "cell", "watlev", "geometry"]])
    h = gpd.GeoDataFrame(__import__("pandas").concat(parts, ignore_index=True), crs=parts[0].crs)
    h["geometry"] = h.geometry.representative_point()
    return h


def random_points(h, n: int, seed: int = 7):
    """Points in the atlas-mapped water within 5 km of a hazard."""
    import geopandas as gpd
    import shapely
    rng = np.random.default_rng(seed)
    hu = h.to_crs(UTM)
    zone = shapely.union_all(hu.buffer(5000).values)
    x0, y0, x1, y1 = zone.bounds
    pts, tries = [], 0
    while len(pts) < n and tries < n * 40:
        tries += 1
        p = shapely.Point(rng.uniform(x0, x1), rng.uniform(y0, y1))
        if not zone.contains(p):
            continue
        ll = gpd.GeoSeries([p], crs=UTM).to_crs(4326).iloc[0]
        r = measure(p, ll.x, ll.y)
        if r["class"] is not None:                         # inside an atlas polygon: mapped water
            pts.append(r)
    return pts


def sbdare():
    """Charted nature of surface from the raw cells of cells.json: (natsur codes, lon, lat, cell)."""
    from osgeo import ogr
    ogr.UseExceptions()
    cells = json.loads((paths.work("bahamas", "marine") / "cells.json").read_text(encoding="utf-8"))
    out = []
    for c in cells:
        ds = ogr.Open(c["path"])
        lyr = ds.GetLayerByName("SBDARE") if ds else None
        if lyr is None:
            continue
        for f in lyr:
            geom = f.GetGeometryRef()
            if geom is None:
                continue
            nat = f.GetField("NATSUR")
            codes = [s for s in (nat if isinstance(nat, list) else str(nat or "").split(",")) if s]
            p = geom.PointOnSurface() if geom.GetGeometryType() not in (ogr.wkbPoint, ogr.wkbPoint25D) else geom
            out.append({"codes": codes, "lon": p.GetX(), "lat": p.GetY(), "cell": c["name"], "band": c["band"]})
    return out


def main() -> None:
    import geopandas as gpd
    import shapely
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser()
    ap.add_argument("--random", type=int, default=1500)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    h = hazards()
    hu = h.to_crs(UTM)
    hrows = []
    for (_, r), pu in zip(h.iterrows(), hu.geometry):
        m = measure(pu, r.geometry.x, r.geometry.y)
        hrows.append({**m, "kind": r["kind"], "cell": r["cell"], "watlev": r["watlev"]})
    rnd = random_points(h, a.random)
    sh, sr = shares(hrows), shares(rnd)
    lift = {f"{d}m": (round(sh[f"within_{d}m"] / sr[f"within_{d}m"], 2) if sr[f"within_{d}m"] else None)
            for d in DISTS}
    by_kind = {k: shares([r for r in hrows if r["kind"] == k]) for k in ("uwtroc", "obstrn")}
    # B: charted bottom
    sb = sbdare()
    brow = []
    for s in sb:
        p = gpd.GeoSeries([shapely.Point(s["lon"], s["lat"])], crs=4326).to_crs(UTM).iloc[0]
        m = measure(p, s["lon"], s["lat"])
        grp = "hard" if set(s["codes"]) & HARD_NATSUR else ("sand" if s["codes"] == ["4"] else "other")
        brow.append({**m, "group": grp, "natsur": [NATSUR.get(c, c) for c in s["codes"]], "cell": s["cell"]})
    agree = {}
    for grp in ("hard", "sand", "other"):
        rows = [r for r in brow if r["group"] == grp and r["mapped"]]
        agree[grp] = {"n_mapped": len(rows), "n": sum(1 for r in brow if r["group"] == grp),
                      "on_hard_0m": round(sum(1 for r in rows if r["class"] in HARD) / len(rows), 3) if rows else None,
                      "hard_within_100m": round(sum(1 for r in rows if r["d_hard"] is not None and r["d_hard"] <= 100)
                                                / len(rows), 3) if rows else None,
                      "atlas_class": {c: sum(1 for r in rows if r["class"] == c)
                                      for c in sorted({str(r["class"]) for r in rows})}}
    rep = {"hazards": sh, "hazards_by_kind": by_kind, "random": sr, "lift": lift, "sbdare": agree,
           "criteria": {"lift_100m_pass": 2.0, "lift_100m_near_miss": 1.5},
           "hazard_rows": hrows, "sbdare_rows": brow}
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8", newline="\n")
    print(json.dumps({k: rep[k] for k in ("hazards", "hazards_by_kind", "random", "lift", "sbdare")}, indent=1))


if __name__ == "__main__":
    main()
