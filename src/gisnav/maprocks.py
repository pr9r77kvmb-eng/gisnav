"""Rocks from a UK/US military map (MGCP, posted for Hurricane Dorian) that our map does not show (decision 0057).

    python -m gisnav.maprocks build --region bahamas     # data/work/<region>/map-rocks/, copied in at assemble

  map-rocks               z3-14   source-layer map_rocks: points, drawn as unverified hazards
  routing/map-rocks.json  the same points for the router: a caution cost near each, never a closure

The map's hazardous rocks (feature code BD130) were digitised from images of 1972-2012 and land-map sheets. Its cell files
give every rock an absolute position error of 25 m (attribute ACE; circular, 90 %). That is the matching distance here, NEAR_M:
  - a rock is shown when the shallowest depth we draw anywhere within NEAR_M is over SHOWN_M, so that no shoal of ours can be
    the same rock seen a cell away; where the map draws no depth there is nothing to correct, and it is left out;
  - on land, or within NEAR_M of it: left out (the map shows the shore there);
  - drawn already: a chart or OSM rock, wreck or obstruction within DRAWN_M (the rule of gisnav.marine.osm), or inside or
    within NEAR_M of an OSM reef.
Nothing here changes a depth: an unverified rock is a mark and a routing cost, not a sounding.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from . import paths

LAYER = "map-rocks"
SOURCE_LAYER = "map_rocks"
SOURCE_ID = "mgcp-dorian"
RAW = {"bahamas": ("DangerP.geojson", "fb14c68674ea043824121590951ff743c2c060354eadbd294291db1b4fd2ebef")}
CODE = "BD130"            # hazardous rock
NEAR_M = 25.0             # the source's own stated position error (ACE, 90 % circular)
SHOWN_M = 2.0             # rocks where our map shows more water than this (owner, 2026-12-25)
DRAWN_M = 100.0           # as gisnav.marine.osm: one hazard seen by two sources
ATTRIBUTION = "Unverified rocks: MGCP Foundation Feature Data, Public Release, (c) UK MOD Crown copyright 2015"
ROUTE_FILE = "map-rocks.json"


def shallowest(pts: gpd.GeoSeries, folder: Path, near_m: float = NEAR_M) -> np.ndarray:
    """Shallowest depth (m) of the folder's grids (cm, negative = none) in any cell that reaches within near_m of each point."""
    import rasterio
    from rasterio.windows import Window
    out = np.full(len(pts), np.nan)
    for f in sorted(folder.glob("*.tif")):
        with rasterio.open(f) as s:
            p, P = pts.to_crs(s.crs), s.res[0]
            fc, fr = ((p.x - s.transform.c) / P).to_numpy(), ((s.transform.f - p.y) / P).to_numpy()
            n = int(np.ceil(near_m / P)) + 1
            for i in np.flatnonzero((fc > -n) & (fc < s.width + n) & (fr > -n) & (fr < s.height + n)):
                c, r = int(np.floor(fc[i])), int(np.floor(fr[i]))
                c0, c1, r0, r1 = max(0, c - n), min(s.width, c + n + 1), max(0, r - n), min(s.height, r + n + 1)
                if c1 <= c0 or r1 <= r0:
                    continue
                a = s.read(1, window=Window(c0, r0, c1 - c0, r1 - r0)).astype("float32")
                jj, ii = np.mgrid[r0:r1, c0:c1]
                dx = np.maximum(np.maximum(ii - fc[i], fc[i] - ii - 1), 0) * P         # point to cell, 0 inside it
                dy = np.maximum(np.maximum(jj - fr[i], fr[i] - jj - 1), 0) * P
                q = a[(np.hypot(dx, dy) <= near_m) & (a >= 0)]
                if len(q):
                    out[i] = np.nanmin([out[i], q.min() / 100])
    return out


def drawn(pts: gpd.GeoSeries, files, near_m: float = NEAR_M) -> np.ndarray:
    """True where a depth area of the map (layer sdb_area) reaches within near_m: the grids go past the mask the map stops at."""
    import pyogrio
    out = np.zeros(len(pts), bool)
    for f in files:
        crs = pyogrio.read_info(f, layer="sdb_area")["crs"]
        for i, p in enumerate(pts.buffer(near_m).to_crs(crs)):
            if not out[i]:
                a = pyogrio.read_dataframe(f, layer="sdb_area", bbox=p.bounds, columns=[])
                out[i] = bool(len(a)) and bool(a.intersects(p).any())
    return out


def distance_to(pts: gpd.GeoSeries, geoms) -> np.ndarray:
    if not len(geoms):
        return np.full(len(pts), np.inf)
    i, d = shapely.STRtree(np.asarray(geoms)).query_nearest(pts.values, return_distance=True, all_matches=False)
    out = np.full(len(pts), np.inf)
    out[i[0]] = d
    return out


def select(rocks: gpd.GeoDataFrame, land, chart, osm_points, reefs, is_drawn=None) -> tuple[gpd.GeoDataFrame, dict]:
    """rocks (metric crs, column depth_m = shallowest depth of our grids near, NaN = none) -> those to draw, and the counts.
    is_drawn(points) -> bool array: whether the map draws a depth there (slow: asked last, for the few left)."""
    g = rocks.assign(land_m=distance_to(rocks.geometry, land), chart_m=distance_to(rocks.geometry, chart),
                     osm_m=distance_to(rocks.geometry, osm_points), reef_m=distance_to(rocks.geometry, reefs))
    n = {"rocks": len(g)}
    g = g[g["land_m"] > NEAR_M]
    n["off_land"] = len(g)
    g = g[g["depth_m"].notna()]
    n["with_a_depth"] = len(g)
    g = g[g["depth_m"] > SHOWN_M]
    n["over_2_m"] = len(g)
    if is_drawn is not None:
        g = g[is_drawn(g.geometry)]
    n["map_shows_over_2_m"] = len(g)
    on = {"chart": g["chart_m"] <= DRAWN_M, "osm_rock_or_wreck": g["osm_m"] <= DRAWN_M, "osm_reef": g["reef_m"] <= NEAR_M}
    n["drawn_already"] = {k: int(v.sum()) for k, v in on.items()}
    g = g[~(on["chart"] | on["osm_rock_or_wreck"] | on["osm_reef"])].reset_index(drop=True)
    n["kept"] = len(g)
    return g, n


def source_entry() -> dict:
    return {"id": SOURCE_ID, "name": "MGCP Foundation Feature Data, Bahamas (posted for Hurricane Dorian, 2019): hazardous rocks",
            "url": "https://services1.arcgis.com/cc7nIINtrZ67dyVJ/arcgis/rest/services/MGCP_Layer/FeatureServer/10",
            "licence": "as stated by the publisher: Public Release; (c) UK MOD Crown copyright 2015", "edition": "images and sheets of 1972-2012",
            "edition_date": "2015", "retrieved": "2026-12-25"}


def build(region_id: str, log=print) -> dict:
    import pyogrio

    from . import regions
    from .marine import bands, tiles
    t0 = time.time()
    crs = regions.get(region_id).rules["metric_crs"]
    W = paths.DATA / "work" / region_id
    d = paths.work(region_id, LAYER)
    name, sha = RAW[region_id]
    f = paths.raw(SOURCE_ID) / name
    if hashlib.sha256(f.read_bytes()).hexdigest() != sha:
        raise RuntimeError(f"{f}: not the file this step was checked on (docs/sources/mgcp-dorian.md)")
    r = gpd.read_file(f)
    r = r[r["F_CODE"] == CODE].drop_duplicates("geometry").to_crs(crs).reset_index(drop=True)
    a, b = shallowest(r.geometry, W / "sdb" / "depth"), shallowest(r.geometry, W / "sdb" / "depth10")
    r["depth_m"] = np.where(np.isfinite(b), b, a)         # the 10 m grid is the one drawn where there is one
    full = W / "marine" / "marine-full.gpkg"
    have = set(pyogrio.list_layers(full)[:, 0])
    chart = pd.concat([pyogrio.read_dataframe(full, layer=x, columns=[]).geometry for x in ("uwtroc", "obstrn", "wrecks") if x in have]).to_crs(crs)
    o = gpd.read_file(W / "marine" / "osm" / "osm-hazards.gpkg", layer="kept").to_crs(crs)
    land = pyogrio.read_dataframe(W / "mask" / "mask.gpkg", layer="land").to_crs(crs)
    g, n = select(r, land.geometry.values, chart.values, o[o["kind"] != "reef"].geometry.values, o[o["kind"] == "reef"].geometry.values,
                  lambda p: drawn(p, [W / "sdb" / "depth-sdb-hd.gpkg", W / "sdb" / "depth-sdb.gpkg"]))
    g["year"] = pd.to_datetime(g["SRC_DATE"]).dt.year
    g["name"] = g["NAM"].where(~g["NAM"].isin(["UNK", "N/A"]))
    out = g[["name", "year", "depth_m", "geometry"]].rename(columns={"depth_m": "map_depth_m"})
    out["map_depth_m"] = out["map_depth_m"].round(1)
    out["src"] = SOURCE_ID
    ll = out.to_crs(4326)
    for x in ("rocks.gpkg", "tiling.gpkg"):
        (d / x).unlink(missing_ok=True)
    pyogrio.write_dataframe(ll, d / "rocks.gpkg", layer="rocks")
    pyogrio.write_dataframe(ll, d / "tiling.gpkg", layer="r")
    cfg = bands.config()
    pm = d / f"{LAYER}.pmtiles"
    tiles.write_pmtiles(d / "tiling.gpkg", {"r": {"target_name": SOURCE_LAYER, "minzoom": cfg["tile_minzoom"], "maxzoom": cfg["tile_maxzoom"]}},
                        pm, name=LAYER, description=ATTRIBUTION)
    route = {"source": SOURCE_ID, "near_m": NEAR_M, "rocks": [[round(p.x, 6), round(p.y, 6)] for p in ll.geometry]}
    (d / ROUTE_FILE).write_text(json.dumps(route, separators=(",", ":")), encoding="utf-8")
    rep = {**n, "years": {int(k): int(v) for k, v in g["year"].value_counts().sort_index().items()}, "map_depth_median_m": round(float(g["depth_m"].median()), 1),
           "bytes": pm.stat().st_size, "seconds": round(time.time() - t0, 1)}
    y = (int(g["year"].min()), int(g["year"].max()))
    part = {"layers": [{"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": cfg["tile_minzoom"],
                        "maxzoom": cfg["tile_maxzoom"], "bounds": [round(float(v), 6) for v in ll.total_bounds], "sources": [SOURCE_ID],
                        "vector_layers": [SOURCE_LAYER],
                        "description": "Rocks of a UK/US military map where our map shows over 2 m of water: unverified (decision 0057).",
                        "notes": f"{len(ll)} rocks from images of {y[0]}-{y[1]}; position error stated by the source {NEAR_M:g} m; not surveyed"}],
            "sources": [source_entry()]}
    (d / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    (d / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  {LAYER}: " + json.dumps(rep))
    return rep


def ship(region_id: str, pack_dir: Path) -> dict | None:
    """routing/map-rocks.json beside the layer; the manifest entry routing.rocks, or None without the layer."""
    src, dst = paths.DATA / "work" / region_id / LAYER / ROUTE_FILE, pack_dir / "routing" / ROUTE_FILE
    if not src.exists():
        dst.unlink(missing_ok=True)
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    d = json.loads(src.read_text(encoding="utf-8"))
    return {"file": f"routing/{ROUTE_FILE}", "format": "json", "source": d["source"], "rocks": len(d["rocks"]), "near_m": d["near_m"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.maprocks")
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--region", default="bahamas", choices=sorted(RAW))
    build(ap.parse_args(argv).region)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
