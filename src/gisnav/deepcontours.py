"""Deep contours for the overview zooms, 50 to 5,000 m, from the GEBCO 2026 grid (decision 0057, plan step 5).

    python -m gisnav.deepcontours build --region bahamas     # data/work/<region>/deep-contours/, copied in at assemble

  deep-contours   z4-10   source-layer deep_contours: depth_m, depth_ft, predicted (0 | 1), src
                          source-layer deep_labels: points every LABEL_KM along each line (text cannot follow lines so ragged)

GEBCO's source grid (TID) says cell by cell how a depth was got. Where it was sounded (10-17) the line is a published
contour. Where it is predicted from satellite gravity, interpolated or of unknown origin (40 and over) the line is an
inferred feature: its own dashed style, drawn only with "Include inferred features" on (decision 0049). Sounded patches
of fewer than MIN_PATCH cells inside predicted ground (a ship's track), and sounded runs of a line under MIN_RUN_KM, count as
predicted.

Nothing is drawn on the banks: there GEBCO is wrong by metres, so the lines start at 50 m and stop at the edge of our own
depth layers, of any chart and of land. Lines under MIN_KM are left out, except at 50 and 100 m, where the short ones are
the shoals and pinnacles.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from . import paths

LAYER = "deep-contours"
SOURCE_LAYER = "deep_contours"
LABEL_LAYER = "deep_labels"
SOURCE_ID = "gebco-2026"
LEVELS_M = [50, 100, 200, 500, 1000, 2000, 3000, 4000, 5000]
KEEP_SHORT_M = {50, 100}
MIN_KM = 5.0
MIN_PATCH = 20            # grid cells (about 460 m)
CLEAR_M = 150.0           # kept clear of our depth layers and charts, so that tile rounding cannot carry a line in
SLIVER_KM = 1.0           # a piece this short left by the clipping is dropped
SIMPLIFY_M = 130.0        # the grid cell is about 460 m
LABEL_KM, LABEL_MIN_KM = 60.0, 12.0
MIN_RUN_KM = 1.0          # a sounded run shorter than this inside predicted ground counts as predicted
STEP_M = 200.0            # step at which a line is tested against the closed ground and the source grid
ZOOMS = (4, 10)
ATTRIBUTION = "Deep contours: GEBCO Compilation Group (2026) GEBCO 2026 Grid"
GRID = {"bahamas": ("gebco_2026_bahamas_elev.tif", "gebco_2026_bahamas_tid.tif")}


def predicted_mask(tid: np.ndarray, min_patch: int = MIN_PATCH) -> np.ndarray:
    """True where the depth was not sounded; small sounded patches inside such ground count as not sounded."""
    from scipy import ndimage
    sounded = (tid >= 10) & (tid <= 17)
    lab, n = ndimage.label(sounded)
    size = np.bincount(lab.ravel(), minlength=n + 1)
    small = size < min_patch
    small[0] = False
    return ~sounded | small[lab]


def contour_lines(elev: np.ndarray, x: np.ndarray, y: np.ndarray, levels=LEVELS_M) -> list[tuple[int, shapely.LineString]]:
    import contourpy
    gen = contourpy.contour_generator(x, y, -elev.astype("float32"))
    out = []
    for lv in levels:
        out += [(lv, shapely.LineString(ln)) for ln in gen.lines(lv + .01) if len(ln) > 2]   # whole-metre cells: off the ties
    return out


def closed_ground(region_id: str, crs) -> gpd.GeoSeries:
    """Where no line may run: our satellite depths, any chart, land."""
    import pyogrio
    W = paths.DATA / "work" / region_id
    g = [pyogrio.read_dataframe(W / "marine" / "marine-full.gpkg", layer="m_covr").geometry,
         pyogrio.read_dataframe(W / "mask" / "mask.gpkg", layer="land").geometry]
    f = W / "sdb" / "depth-sdb.gpkg"
    if f.exists():
        g.append(pyogrio.read_dataframe(f, layer="sdb_area", columns=[]).geometry)
    return gpd.GeoSeries(pd.concat([x.to_crs(crs) for x in g], ignore_index=True), crs=crs)


def split(lines: gpd.GeoDataFrame, closed: gpd.GeoSeries, is_predicted, clear_m: float = CLEAR_M, step_m: float = STEP_M) -> gpd.GeoDataFrame:
    """Lines (metric crs, depth_m) cut into steps of step_m; steps within clear_m of the closed ground go; the rest are
    joined again into runs that are all sounded or all predicted. is_predicted: function (x, y arrays) -> bool array."""
    geoms = shapely.segmentize(lines.geometry.values, step_m)
    xy, ix = shapely.get_coordinates(geoms, return_index=True)
    same = ix[1:] == ix[:-1]
    A, B, L = xy[:-1][same], xy[1:][same], ix[:-1][same]
    segs = shapely.linestrings(np.stack([A, B], axis=1))
    near = np.zeros(len(segs), bool)
    near[np.unique(shapely.STRtree(segs).query(closed.values, predicate="dwithin", distance=clear_m)[1])] = True
    pred = np.array(is_predicted(*((A + B) / 2).T))
    km = np.r_[0, np.cumsum(np.hypot(*(B - A).T))] / 1000

    def runs():
        start = np.flatnonzero(np.r_[True, (L[1:] != L[:-1]) | (near[1:] != near[:-1]) | (pred[1:] != pred[:-1])])
        return start, np.r_[start[1:], len(segs)]
    start, end = runs()
    nb = lambda i, k: 0 <= k < len(segs) and L[k] == L[i] and not near[k] and pred[k]                  # noqa: E731
    for i, j in [(i, j) for i, j in zip(start, end) if not near[i] and not pred[i] and km[j] - km[i] < MIN_RUN_KM and (nb(i, i - 1) or nb(i, j))]:
        pred[i:j] = True
    start, end = runs()
    cut = set(L[near].tolist())
    rows = [{"depth_m": int(lines["depth_m"].iloc[L[i]]), "predicted": int(pred[i]), "line": int(L[i]),
             "geometry": shapely.LineString(np.vstack([A[i:j], B[j - 1]]))} for i, j in zip(start, end) if not near[i]]
    g = gpd.GeoDataFrame(rows, geometry="geometry", crs=lines.crs)
    left = g.length.groupby(g["line"]).transform("sum")       # what the clipping left of a line: no slivers
    return g[~(g["line"].isin(cut) & (left < SLIVER_KM * 1000))].drop(columns="line").reset_index(drop=True)


def inside_m(g: gpd.GeoDataFrame, closed: gpd.GeoSeries) -> float:
    """Metres of line inside the closed ground (acceptance: none)."""
    q = shapely.STRtree(g.geometry.values).query(closed.values, predicate="intersects")
    return float(shapely.length(shapely.intersection(g.geometry.values[q[1]], closed.values[q[0]])).sum())


def label_points(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Points at LABEL_KM steps along each line of LABEL_MIN_KM or more, the first half a step in (or the middle)."""
    rows = []
    for ln, dep, ft, p in zip(g.geometry, g["depth_m"], g["depth_ft"], g["predicted"]):
        k = ln.length / 1000
        if k >= LABEL_MIN_KM:
            n = max(1, round(k / LABEL_KM))
            rows += [{"depth_m": dep, "depth_ft": ft, "predicted": p, "geometry": ln.interpolate((i + .5) / n, normalized=True)} for i in range(n)]
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=g.crs)


def source_entry() -> dict:
    return {"id": SOURCE_ID, "name": "GEBCO 2026 Grid and its source (TID) grid", "url": "https://www.gebco.net/data-products/gridded-bathymetry-data",
            "licence": "public domain, attribution requested: GEBCO Compilation Group (2026) GEBCO 2026 Grid",
            "edition": "GEBCO 2026", "edition_date": "2026", "retrieved": "2026-11-30"}


def build(region_id: str, log=print) -> dict:
    import pyogrio
    import rasterio
    from pyproj import Transformer

    from . import regions
    from .marine import tiles
    t0 = time.time()
    r = regions.get(region_id)
    crs = r.rules["metric_crs"]
    d = paths.work(region_id, LAYER)
    raw = paths.raw("gebco")
    with rasterio.open(raw / GRID[region_id][0]) as s:
        elev, T = s.read(1), s.transform
    with rasterio.open(raw / GRID[region_id][1]) as s:
        tid = s.read(1)
    x = T.c + T.a * (np.arange(elev.shape[1]) + .5)
    y = T.f + T.e * (np.arange(elev.shape[0]) + .5)
    ls = contour_lines(elev, x, y)
    g = gpd.GeoDataFrame({"depth_m": [a for a, _ in ls]}, geometry=[b for _, b in ls], crs=4326)
    n_all = len(g)
    g = g.clip(shapely.box(*r.box.bbox)).explode(index_parts=False)
    g = g[g.geom_type == "LineString"].to_crs(crs)
    g = g[g["depth_m"].isin(KEEP_SHORT_M) | (g.length > MIN_KM * 1000)].reset_index(drop=True)
    n_long = len(g)
    g["geometry"] = g.simplify(SIMPLIFY_M)
    pred = predicted_mask(tid)
    back = Transformer.from_crs(crs, 4326, always_xy=True)

    def is_predicted(px, py):
        lon, lat = back.transform(px, py)
        return pred[((lat - T.f) / T.e).astype(int).clip(0, pred.shape[0] - 1), ((lon - T.c) / T.a).astype(int).clip(0, pred.shape[1] - 1)]
    closed = closed_ground(region_id, crs)
    g = split(g, closed, is_predicted)
    bad = inside_m(g, closed)
    km = {("predicted" if p else "sounded"): {int(k): round(v / 1000) for k, v in q.length.groupby(q["depth_m"]).sum().items()}
          for p, q in g.groupby("predicted")}
    # one feature per depth and class: smaller tiles, and labels run along whole lines
    g = g.dissolve(["depth_m", "predicted"]).reset_index()
    g["geometry"] = [shapely.line_merge(q) if q.geom_type == "MultiLineString" else q for q in g.geometry]
    g["geometry"] = g.simplify(SIMPLIFY_M / 2)
    g = g.explode(index_parts=False).reset_index(drop=True)
    g["depth_ft"] = (g["depth_m"] / .3048).round().astype(int)
    g["src"] = SOURCE_ID
    f = d / "tiling.gpkg"
    f.unlink(missing_ok=True)
    pyogrio.write_dataframe(g.to_crs(4326), f, layer="c")
    pyogrio.write_dataframe(label_points(g).to_crs(4326), f, layer="l")
    out = d / f"{LAYER}.pmtiles"
    tiles.write_pmtiles(f, {"c": {"target_name": SOURCE_LAYER, "minzoom": ZOOMS[0], "maxzoom": ZOOMS[1]},
                            "l": {"target_name": LABEL_LAYER, "minzoom": 6, "maxzoom": ZOOMS[1]}}, out, name=LAYER,
                        description=ATTRIBUTION, zooms=ZOOMS)
    rep = {"lines_found": n_all, "lines_kept": n_long, "pieces": len(g), "km": km, "inside_our_depths_or_charts_m": round(bad, 1),
           "predicted_share_of_cells": round(float(pred[elev < -50].mean()), 3), "bytes": out.stat().st_size, "seconds": round(time.time() - t0, 1)}
    part = {"layers": [{"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": ZOOMS[0], "maxzoom": ZOOMS[1],
                        "bounds": [round(float(v), 6) for v in g.to_crs(4326).total_bounds], "sources": [SOURCE_ID], "vector_layers": [SOURCE_LAYER, LABEL_LAYER],
                        "description": "Depth contours 50 to 5,000 m off the banks, overview zooms (decision 0057). Display only.",
                        "notes": "predicted 1 = GEBCO's source grid says the depth was not sounded there: an inferred feature (0049)"}],
            "sources": [source_entry()]}
    (d / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    (d / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  {LAYER}: " + json.dumps(rep))
    if bad > 0:
        raise RuntimeError(f"{bad:.0f} m of line inside our depth layers, a chart or land")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.deepcontours")
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--region", default="bahamas", choices=sorted(GRID))
    build(ap.parse_args(argv).region)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
