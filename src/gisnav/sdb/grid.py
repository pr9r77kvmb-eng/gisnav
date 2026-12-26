"""SDB depth rasters: one per MGRS tile, sdb/depth/<code>.tif (UTM, 20 m), from the reflectance median and the fitted
models (decision 0032).

Band 1  depth in cm below MLLW, int16: 0 = not water (drying sand, mangrove, surf: NDWI under model.NDWI_MIN),
        1..CAP_CM = water, -32768 = no data or OSM land.
Band 2  confidence code on water pixels: the CATZOC-style code the routing raster carries, 4 (C) for a tile that
        passed the validation, 5 (D) for a near miss (model.fit) and for pixels built from fewer than MIN_SCENES
        clear scenes; 0 elsewhere. With rules.sdb.chart_gate (south-florida) also 5 in sub-areas the ENC soundings rate
        near or cannot check, and every band is no data in sub-areas they fail (chart_gate, CHART_LIMITS).
Band 3  routing depth in cm below MLLW from the quantile model (model.Q_ROUTE: a depth the water exceeds about 9
        times in 10), same coding; -32768 where the tile failed the routing gate, where the pixel's features lie
        outside the range the model was trained on, or where it has fewer than MIN_SCENES scenes. 0 = not water.
        Since decision 0050 the router reads band 1 (the estimate the map shows, less a margin: sdb.layers) and
        band 3 serves only as the routable mask (its -32768 pixels stay unrouted).
Band 4  only with rules.sdb.extra_inputs (decision 0059, sdb.extra): how many outside depth grids the pixel's depth used.
A tile whose verdict is fail or no-data is not written.

Datum: the model predicts depth below the mean sea surface (ICESat-2 sea surface, EGM2008). MLLW = that minus Z0,
the height of mean tide level above MLLW at the tile centre, interpolated (inverse distance, the 3 nearest) from the
pack's NOAA tide stations (routing/tides.json: the mean of each station's predicted highs and lows, 2026-2031).
That is rules.sdb.z0 = tile (bahamas). z0 = pixel (south-florida, decision 0052 question g default: MTL - MLLW spans
0.07-0.68 m over its 229 stations, Florida Bay to the Atlantic side of the Keys): each pixel takes the value of the
station nearest over water, the highest of those about as near, on a lattice of Z0_STEP pixels (`z0_grid`; review #153
finding 1: the straight-line nearest station sits across an island in the Keys).

A tile with its own model takes, pixel by pixel, the lesser of its model's depth and the pooled model's (both
bands). A tile model has only seen the depths ICESat-2 sampled in that tile: Cay Sal's had nothing under 6 m and
read the charted 0-3 m soundings 6.3 m too deep; the lesser of the two reads them 1.2 m too deep and the 6-10 m
soundings 0.2 m too deep (NOAA US5PP2U4, 2026-12-01). The shipped depth is therefore never deeper than the surface
the held-out check validated.

Predictions over CAP_CM are stored as CAP_CM: beyond about 15 m the bottom signal is too weak to tell depths apart,
so CAP_CM reads "this deep or deeper". Speckle: a pixel takes the lesser of its own depth and the 3 x 3 median, so a
lone deep pixel is filled in and a lone shoal pixel stays.

10 m tiles (`build(res=10)`, sdb/depth10/<code>.tif, the priority tiles refl.P10M): same bands from the 10 m
reflectance and the 10 m run of model.fit. A tile is written at 10 m only if its 10 m verdict is pass or near miss
and no worse than its 20 m verdict (`use_hd`); otherwise the 20 m raster stands alone there. Its shoal guard (the
"lesser of" above) is the pooled model of the 20 m run, the one fitted on all 46 tiles: the pool of the 15 priority
tiles alone reads dark deep water as 2.9 m where the tile models and the national pool read 10.8 m (18RTQ, check of
2026-12-02: a fifth of that tile's water came out at 8 ft).

Speed: reflectances are integers, so many pixels share one feature triple; the models are run once per distinct
triple (`unique_features`), which gives the same numbers as running them on every pixel.
Memory: the prediction runs in row strips (STRIP_PX), each with its own distinct triples, so a 10 m tile (121 M
pixels) fits in about 4 GB; per pixel the numbers are those of the whole tile at once.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from .. import paths
from . import REGION, model, refl, region, settings

CAP_CM = 1500
NODATA = -32768
ZOC = {"pass": 4, "near": 5}
Z0_DEFAULT_M = 0.40
MIN_SCENES = 2                      # a pixel seen clear by one scene has no median behind it
# Routing-only rasters (decision 0051, owner 2026-12-04): a tile that failed the display check but passed its routing
# gate gives the router depths that are never drawn (sdb/depth-route/<code>.tif, 20 m, same bands; band 2 = 5). Owner:
# "Yes, routing only" for the Bimini tile; 17RQL (Little Bahama Bank N) after the owner validated its satellite bands
# on annotated screenshots (2026-12-04, chat: "all validated except for B on Grand Cays. move that point sw 5 meters
# and call it good enough"; docs/screenshots/owner-validate). 17RQL left the list on 2026-12-25: with the rough pass of
# 2024-10-10 out of it (decision 0058) it passes the display check and its routing gate on its own.
# The Bahamas lists live in regions.yaml (bahamas rules.sdb.route_only, owner_gate); settings() gives any region's.
ROUTE_ONLY = settings(REGION).route_only                    # ("17RPJ",)
# Owner-validated routing gate (decision 0051 item 6): 17RQK (Little Bahama Bank, West End - Great Sale) is drawn but
# missed its routing gate (2.3 % false-open at 3 ft against 2 %); the owner validated its satellite bands on the same
# screenshots, so it routes as a tile through its gate, at both resolutions.
OWNER_GATE = settings(REGION).owner_gate                    # ("17RQK",)
Z0_STEP = 32                        # z0 = pixel: the nearest-station value is looked up every 32 pixels (640 m at 20 m)
STRIP_PX = 8_000_000                # predict_tile works in row strips of about this many pixels (a 10 m tile: 121 M)


def routes(code: str, row: dict) -> bool:
    """The tile gives routing depths: through its 0032 routing gate, or owner-validated (OWNER_GATE)."""
    return bool(row.get("routing")) or code in settings().owner_gate


RANK = {"pass": 0, "near": 1, "fail": 2, "no-data": 3}


def workdir(res: int = 20) -> Path:
    p = paths.work(region(), "sdb") / ("depth" if res == 20 else f"depth{res}")
    p.mkdir(parents=True, exist_ok=True)
    return p


def tile_path(code: str, res: int = 20) -> Path:
    return workdir(res) / f"{code}.tif"


def route_only_path(code: str) -> Path:
    p = paths.work(region(), "sdb") / "depth-route"
    p.mkdir(parents=True, exist_ok=True)
    return p / f"{code}.tif"


def use_hd(v10: str, v20: str | None) -> bool:
    """The 10 m raster replaces the 20 m one in the display: it ships (pass, near) and is no worse than the 20 m."""
    return v10 in ZOC and RANK[v10] <= RANK.get(v20 or "no-data", 3)


def station_z0() -> list[tuple[float, float, float]]:
    """(lon, lat, mean tide level above MLLW in m) per tide station of the pack."""
    for f in (paths.work(region(), "tides") / "tides.json", paths.pack(region()) / "routing" / "tides.json"):
        if f.exists():
            d = json.loads(f.read_text(encoding="utf-8"))
            return [(s["lon"], s["lat"], float(np.mean(s["h"])) / 1000.0) for s in d["stations"] if s.get("h")]
    return []


def z0_at(lon: float, lat: float, stations=None) -> float:
    st = station_z0() if stations is None else stations
    if not st:
        return Z0_DEFAULT_M
    a = np.array(st)
    d = np.hypot((a[:, 0] - lon) * np.cos(np.radians(lat)), a[:, 1] - lat) + 1e-6
    k = np.argsort(d)[:3]
    w = 1.0 / d[k] ** 2
    return float((a[k, 2] * w).sum() / w.sum())


Z0_MARGIN_M = 80_000               # the over-water search reaches stations this far outside the tile (furthest pixel
                                    # of the Florida shelf: 68.6 km from any station, review #153)
Z0_SNAP_CELLS = 3                   # a station on a land cell takes the nearest water cell within 3 lattice cells
Z0_TIE_ABS_M = 3_000                # stations within dmin + max(3 km, 30 % of dmin) over water count as equally near:
Z0_TIE_REL = 0.30                   # the pixel takes the highest MTL - MLLW of them (shoal side)


def _straight_nearest(lon, lat, a: np.ndarray, k: int = 1) -> np.ndarray:
    """Per point, the highest MTL - MLLW among its k nearest stations in a straight line (k = 1: the nearest)."""
    c = np.cos(np.radians(np.asarray(lat)))[:, None]
    d = np.hypot((a[None, :, 0] - np.asarray(lon)[:, None]) * c, a[None, :, 1] - np.asarray(lat)[:, None])
    if k == 1:
        return a[np.argmin(d, axis=1), 2]
    kk = min(k, len(a))
    return a[np.argpartition(d, kk - 1, axis=1)[:, :kk], 2].max(axis=1)


def _over_water(water: np.ndarray, cell_m: float, src: list[int], z: np.ndarray, limit: float) -> np.ndarray:
    """Per lattice cell (flat), the MTL - MLLW of the station nearest over water (8-connected water cells; a diagonal
    step needs both side cells to be water, so it cannot slip between two land cells), the highest of the stations
    tied with it (Z0_TIE_*); NaN where no station lies within `limit` metres over water. src: flat cell of each
    station (water), z: its value."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    h, w = water.shape
    idx = np.arange(h * w).reshape(h, w)
    ii, jj, ww = [], [], []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        r0, r1, c0, c1 = max(0, -dr), h - max(0, dr), max(0, -dc), w - max(0, dc)
        ok = water[r0:r1, c0:c1] & water[r0 + dr:r1 + dr, c0 + dc:c1 + dc]
        if dr and dc:                                   # both side cells water
            ok &= water[r0:r1, c0 + dc:c1 + dc] & water[r0 + dr:r1 + dr, c0:c1]
        u = idx[r0:r1, c0:c1][ok]
        ii.append(u)
        jj.append(u + dr * w + dc)
        ww.append(np.full(len(u), cell_m * (np.sqrt(2.0) if dr and dc else 1.0)))
    i, j, v = np.concatenate(ii), np.concatenate(jj), np.concatenate(ww)
    g = coo_matrix((v, (i, j)), shape=(h * w, h * w)).tocsr()
    best = np.full(h * w, np.inf)
    dist = []
    for k in range(0, len(src), 32):                     # chunks keep the distance matrix small
        d = dijkstra(g, directed=False, indices=src[k:k + 32], limit=limit).astype(np.float32)
        dist.append(d)
        best = np.minimum(best, d.min(axis=0))
    tol = np.maximum(Z0_TIE_ABS_M, Z0_TIE_REL * np.where(np.isfinite(best), best, 0.0))
    out = np.full(h * w, -np.inf)
    k = 0
    for d in dist:
        for row in d:
            near = row <= best + tol
            out[near] = np.maximum(out[near], z[k])
            k += 1
    out[~np.isfinite(best)] = np.nan
    return out


def z0_grid(transform, crs, shape: tuple[int, int], stations, step: int = Z0_STEP, land=None) -> np.ndarray:
    """float32 (h, w): the mean tide level above MLLW (MTL - MLLW, m) per pixel, looked up every `step` pixels at the
    lattice cell's centre and repeated over the cell. Z0_DEFAULT_M without stations.

    land (shapely geometries, EPSG:4326; south-florida: layer land of mask.gpkg): the station nearest over water on
    the lattice, out to Z0_MARGIN_M beyond the tile (review #153 finding 1: in the Keys the station nearest in a straight
    line is often across an island, on the bay side, with a smaller tide, so ocean water was shown up to 0.37 m too
    deep). Land is burnt with all_touched, so channels narrower than a lattice cell are closed and the sides of the
    Keys stay apart except through the wide passes. Safe side where the choice is uncertain (the shift is subtracted,
    so a higher shift reads shoaler): stations about as near over water as the nearest (Z0_TIE_*) give their highest
    value; water no station reaches over water takes the highest of the 3 nearest in a straight line; a land cell
    (all_touched: it holds shore water) takes the highest of its water neighbours.
    land None: the nearest station in a straight line (the rule before the review)."""
    from pyproj import Transformer
    h, w = shape
    if not stations:
        return np.full(shape, Z0_DEFAULT_M, np.float32)
    a = np.asarray(stations, np.float64)
    t = transform
    to_ll = Transformer.from_crs(crs, 4326, always_xy=True)
    if land is None:
        rows, cols = np.arange(0, h, step) + step / 2, np.arange(0, w, step) + step / 2
        cc, rr = np.meshgrid(cols, rows)
        x, y = t.c + cc.ravel() * t.a + rr.ravel() * t.b, t.f + cc.ravel() * t.d + rr.ravel() * t.e
        lon, lat = to_ll.transform(np.asarray(x), np.asarray(y))
        z = _straight_nearest(lon, lat, a).reshape(len(rows), len(cols)).astype(np.float32)
        return z.repeat(step, axis=0).repeat(step, axis=1)[:h, :w]
    import geopandas as gpd
    import shapely
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    from scipy.ndimage import distance_transform_edt, grey_dilation
    if t.b or t.d:
        raise ValueError("z0_grid: rotated grids are not supported")
    cell_x, cell_y = t.a * step, t.e * step                # lattice cell size in CRS units (y negative: north up)
    cell_m = abs(cell_x)
    pad = int(np.ceil(Z0_MARGIN_M / cell_m))
    nr, nc = -(-h // step), -(-w // step)
    H, W = nr + 2 * pad, nc + 2 * pad
    lt = Affine(cell_x, 0, t.c - pad * cell_x, 0, cell_y, t.f - pad * cell_y)
    x0, y1 = lt.c, lt.f
    x1, y0 = x0 + W * cell_x, y1 + H * cell_y
    land_c = np.zeros((H, W), bool)
    geoms = [g for g in np.asarray(land, dtype=object) if g is not None and not g.is_empty]
    if geoms:
        g3 = gpd.GeoSeries(geoms, crs=4326).to_crs(crs)
        g3 = g3[g3.intersects(shapely.box(x0, y0, x1, y1))]
        if len(g3):
            land_c = rasterize(((g, 1) for g in g3.values), out_shape=(H, W), transform=lt, fill=0, all_touched=True,
                               dtype="uint8").astype(bool)
    water = ~land_c
    # stations on the lattice, snapped to water
    sx, sy = Transformer.from_crs(4326, crs, always_xy=True).transform(a[:, 0], a[:, 1])
    sc, sr = np.floor((np.asarray(sx) - x0) / cell_x).astype(int), np.floor((np.asarray(sy) - y1) / cell_y).astype(int)
    _, (nr_i, nc_i) = distance_transform_edt(land_c, return_indices=True) if land_c.any() else \
        (None, np.indices((H, W)))
    # a station on a land cell (a key narrower than a cell, burnt with all_touched) goes to the water cell nearest its
    # true position within Z0_SNAP_CELLS, not to the nearest in cell index: an index tie would pick a side by row order
    src, zs = [], []
    R = Z0_SNAP_CELLS
    for r, c, px_, py_, zv in zip(sr, sc, np.asarray(sx), np.asarray(sy), a[:, 2]):
        if not (0 <= r < H and 0 <= c < W):
            continue
        if water[r, c]:
            src.append(r * W + c)
            zs.append(zv)
            continue
        r0, r1, c0, c1 = max(0, r - R), min(H, r + R + 1), max(0, c - R), min(W, c + R + 1)
        wr, wc = np.nonzero(water[r0:r1, c0:c1])
        if not len(wr):
            continue                                    # inland station: no water within reach
        wr, wc = wr + r0, wc + c0
        dd = np.hypot(x0 + (wc + 0.5) * cell_x - px_, y1 + (wr + 0.5) * cell_y - py_)
        j = int(np.argmin(dd))
        src.append(int(wr[j]) * W + int(wc[j]))
        zs.append(zv)
    cr, cc = np.indices((H, W))
    gx, gy = x0 + (cc.ravel() + 0.5) * cell_x, y1 + (cr.ravel() + 0.5) * cell_y
    out = (_over_water(water, cell_m, src, np.asarray(zs), np.inf) if src
           else np.full(H * W, np.nan)).reshape(H, W)
    # water no station reaches over water: highest of the 3 nearest in a straight line
    miss = water & ~np.isfinite(out)
    if miss.any():
        lon, lat = to_ll.transform(gx.reshape(H, W)[miss], gy.reshape(H, W)[miss])
        out[miss] = _straight_nearest(lon, lat, a, k=3)
    # land cells: the highest of their water neighbours (3 x 3), else the nearest water cell
    if land_c.any():
        wv = np.where(water, out, -np.inf)
        dil = grey_dilation(wv, size=3, mode="nearest")
        lc = land_c & np.isfinite(dil)
        out[lc] = dil[lc]
        rest = land_c & ~np.isfinite(dil)
        if rest.any() and water.any():
            out[rest] = out[nr_i[rest], nc_i[rest]]
        elif rest.any():
            lon, lat = to_ll.transform(gx.reshape(H, W)[rest], gy.reshape(H, W)[rest])
            out[rest] = _straight_nearest(lon, lat, a, k=3)
    z = out[pad:pad + nr, pad:pad + nc].astype(np.float32)
    return z.repeat(step, axis=0).repeat(step, axis=1)[:h, :w]


# Second gate (rules.sdb.chart_gate, south-florida; review #153 finding 2): a tile's verdict and code come from the
# ICESat-2 samples, which lie mostly in its clear water, so a tile holding both clear Atlantic water and turbid Florida
# Bay (17RNH, 17RMH) can pass on its clear part. ENC soundings (US charts are on MLLW, like the raster) are compared
# with the raster per CHART_CELL_M sub-area: raster minus chart on soundings 0-CHART_MAX_M m deep where the raster
# shows water (a capped pixel counts at CAP_CM: its error is at least that). Only the unsafe direction gates (raster
# deeper than the chart). Soundings inside dredged areas (DRGARE) are left out: the raster is not asked to see a
# maintained channel, and a channel's many soundings, read shoaler, would dilute the share of flats read too deep:
#   pass  median <= 0.5 m and at most 25 % of soundings more than 1 m deeper  -> the tile's code stands
#   near  median <= 1.0 m and at most 40 %                                     -> code 5 (D) at most
#   fail  otherwise                                                            -> the sub-area is cut (no data)
#   fewer than CHART_MIN_N soundings: unchecked                                -> code 5 at most
# Anchors (sdb check, Bahamas 20 m, check-report.json): on Great Bahama Bank, where the held-out check passed, 6-14 m
# soundings read +0.10/+0.11 m with 10-14 % over 1 m deeper; Cay Sal 0-6 m, the known too-deep case the shoal guard was
# added for, read +1.02/+1.15 m with 51-56 % over 1 m deeper and fails here. Charted soundings are old and shoal-biased
# by selection, so the limits leave room for a positive offset; a near miss is shown (code 5), a fail is not shown.
CHART_CELL_M = 5000
CHART_MIN_N = 10
CHART_MAX_M = 14.0
CHART_LIMITS = {"pass": {"median_m": 0.5, "deeper_1m": 0.25}, "near": {"median_m": 1.0, "deeper_1m": 0.40}}


def chart_soundings() -> np.ndarray:
    """(n, 3) lon, lat, depth m of the region's ENC soundings (marine-full.gpkg soundg, band 4 and up: harbour and
    approach charts). Raises without them: a chart-gated region does not ship ungated."""
    import pyogrio
    import shapely
    f = paths.work(region(), "marine") / "marine-full.gpkg"
    if not f.exists() or "soundg" not in set(pyogrio.list_layers(f)[:, 0]):
        raise RuntimeError(f"{region()}: no ENC soundings ({f} layer soundg) for the chart gate (rules.sdb.chart_gate)")
    sg = pyogrio.read_dataframe(f, layer="soundg", columns=["band", "depth_m"])
    sg = sg[(sg.band >= 4) & sg.depth_m.notna()].explode(index_parts=False)
    if "drgare" in set(pyogrio.list_layers(f)[:, 0]):
        dr = pyogrio.read_dataframe(f, layer="drgare", columns=[])
        if len(dr):
            tree = shapely.STRtree(dr.geometry.values)
            inside = tree.query(sg.geometry.values, predicate="intersects")[0]
            sg = sg[~np.isin(np.arange(len(sg)), inside)]
    xy = shapely.get_coordinates(sg.geometry.values)
    return np.column_stack([xy[:, 0], xy[:, 1], sg.depth_m.values.astype(np.float64)])


def chart_verdict(d: np.ndarray) -> tuple[str, dict]:
    """Verdict of one sub-area from raster minus chart (m) at its soundings (CHART_LIMITS)."""
    if len(d) < CHART_MIN_N:
        return "unchecked", {"n": int(len(d))}
    st = {"n": int(len(d)), "median_m": round(float(np.median(d)), 3), "deeper_1m": round(float(np.mean(d > 1.0)), 3)}
    for name in ("pass", "near"):
        lim = CHART_LIMITS[name]
        if st["median_m"] <= lim["median_m"] and st["deeper_1m"] <= lim["deeper_1m"]:
            return name, st
    return "fail", st


def chart_gate(out: np.ndarray, conf: np.ndarray, route: np.ndarray, tr, crs, sg: np.ndarray, res: int) -> dict:
    """Apply the second gate in place to one tile's bands (1 depth, 2 code, 3 routing) and return its summary."""
    from pyproj import Transformer
    h, w = out.shape
    cpx = max(1, int(round(CHART_CELL_M / res)))
    nr, nc = -(-h // cpx), -(-w // cpx)
    x, y = Transformer.from_crs(4326, crs, always_xy=True).transform(sg[:, 0], sg[:, 1]) if len(sg) else ([], [])
    c = np.floor((np.asarray(x) - tr.c) / tr.a).astype(np.int64)
    r = np.floor((np.asarray(y) - tr.f) / tr.e).astype(np.int64)
    ins = (r >= 0) & (r < h) & (c >= 0) & (c < w)
    r, c, dep = r[ins], c[ins], sg[ins, 2] if len(sg) else np.empty(0)
    v = out[r, c]
    k = (v > 0) & (dep >= 0) & (dep < CHART_MAX_M)       # capped pixels count: a lower bound of the error
    r, c, d = r[k], c[k], v[k] / 100.0 - dep[k]
    cell = (r // cpx) * nc + c // cpx
    verdicts = np.full(nr * nc, "unchecked", dtype=object)
    for ci in np.unique(cell):
        verdicts[ci] = chart_verdict(d[cell == ci])[0]
    vg = verdicts.reshape(nr, nc).repeat(cpx, axis=0).repeat(cpx, axis=1)[:h, :w]
    wat = out > 0
    km2 = res * res / 1e6
    fail = vg == "fail"
    lower = (vg == "near") | (vg == "unchecked")
    rep = {"cell_m": CHART_CELL_M, "soundings": int(len(d)), **chart_verdict(d)[1],
           "verdict": chart_verdict(d)[0],
           "cells": {k_: int((verdicts == k_).sum()) for k_ in ("pass", "near", "fail", "unchecked")},
           "water_km2": {k_: round(float((wat & (vg == k_)).sum()) * km2, 1)
                         for k_ in ("pass", "near", "fail", "unchecked")}}
    conf[lower & wat] = np.maximum(conf[lower & wat], ZOC["near"])
    out[fail] = NODATA
    conf[fail] = 0
    route[fail] = NODATA
    return rep


def unique_features(B, G, R, N) -> tuple[np.ndarray, np.ndarray]:
    """(features of the distinct pixels, index of each pixel into them): model.features(B, G, R, N) == f[inv]."""
    n = np.asarray(N, np.int64)
    d = [np.maximum(np.asarray(a, np.int64) - n, int(model.FLOOR)) for a in (B, G, R)]
    key, inv = np.unique((d[0] << 34) | (d[1] << 17) | d[2], return_inverse=True)
    f = np.stack([np.log(((key >> s) & 0x1FFFF).astype(np.float32)) for s in (34, 17, 0)], axis=-1)
    return f, inv


def _predict(B, G, R, N, mdl: dict, pooled: dict | None, step: int = 2_000_000):
    """Estimate, routing depth (m below the sea surface) and in-range flag per pixel, the models run once per distinct
    feature triple (unique_features); pooled: the shoalest of the tile model and the pooled model."""
    fu, inv = unique_features(B, G, R, N)
    du = np.empty(len(fu), np.float32)
    qu = np.empty(len(fu), np.float32)
    for i in range(0, len(fu), step):
        f = fu[i:i + step]
        du[i:i + step] = mdl["median"].predict(f)
        qu[i:i + step] = mdl["route"].predict(f)
        if pooled is not None:                         # shoalest of the tile model and the pooled model
            du[i:i + step] = np.minimum(du[i:i + step], pooled["median"].predict(f))
            qu[i:i + step] = np.minimum(qu[i:i + step], pooled["route"].predict(f))
    return du[inv], qu[inv], model.in_range(fu, mdl["range"])[inv]


def _predict_extra(B, G, R, N, xs: np.ndarray, d: np.ndarray, q: np.ndarray, ext: dict, step: int = 2_000_000):
    """Decision 0059: (estimate, routing depth, level) with outside depth grids as extra inputs. xs (n, k): the grids at the
    pixels in the order of ext["inputs"]; d, q: today's estimate and routing depth. Level 0 = today's model, i = the first i
    inputs were used. ext["levels"]: richest first, {"inputs", "tile": model or None, "pooled": model}; the shallower of the two
    counts, as in _predict. Distinct (reflectance triple, inputs) rows are predicted once."""
    from . import extra
    fu, inv = unique_features(B, G, R, N)
    lev = np.zeros(len(d), np.uint8)
    dn, qn = d.astype(np.float32).copy(), q.astype(np.float32).copy()
    todo = d > ext["ramp"][0] if ext["ramp"] else np.ones(len(d), bool)     # the ramp leaves the rest at today's depth
    for lv in ext["levels"]:
        k = len(lv["inputs"])
        ms = [m for m in (lv["tile"], lv["pooled"]) if m is not None]
        ok = todo & np.isfinite(xs[:, :k]).all(axis=1)
        if not ok.any():
            continue
        key = inv[ok].astype(np.int64)
        for j in range(k):
            key = key * 1024 + (np.rint(xs[ok, j] / extra.STEP_M).astype(np.int64) + 100)     # -10 .. 92 m in steps of 0.1 m
        _, first, back = np.unique(key, return_index=True, return_inverse=True)
        xu = np.column_stack([fu[inv[ok][first]], xs[ok, :k][first]]).astype(np.float32)
        fine = np.logical_and.reduce([extra.usable(xu, m["range"]) for m in ms])
        du, qu = np.full(len(xu), np.nan, np.float32), np.full(len(xu), np.nan, np.float32)
        rows = np.flatnonzero(fine)
        for i in range(0, len(rows), step):
            r = rows[i:i + step]
            du[r] = np.minimum.reduce([m["median"].predict(xu[r]) for m in ms])
            qu[r] = np.minimum.reduce([m["route"].predict(xu[r]) for m in ms])
        idx = np.flatnonzero(ok)
        got = np.isfinite(du[back])
        idx, v, w = idx[got], du[back][got], qu[back][got]
        dn[idx], qn[idx] = extra.blend(d[idx], v, d[idx], ext["ramp"]), extra.blend(q[idx], w, d[idx], ext["ramp"])
        lev[idx], todo[idx] = k, False
    return dn, qn, lev


def predict_tile(code: str, mdl: dict, zoc: int, z0, routing: bool, pooled: dict | None = None,
                 res: int = 20, out_path: Path | None = None, soundings: np.ndarray | None = None,
                 ext: dict | None = None) -> dict:
    """Write one tile's depth raster (bands in the module docstring). soundings (chart_soundings): apply the second
    gate (chart_gate) before writing. ext (extra.bundle): outside depth grids as inputs; band 4 then says per water pixel how
    many of them the depth rests on (0 = today's model alone)."""
    import geopandas as gpd
    import pyogrio
    import rasterio
    from rasterio.features import rasterize
    from rasterio.warp import transform_bounds
    from scipy.ndimage import median_filter
    t0 = time.time()
    km2 = res * res / 1e6
    with rasterio.open(refl.tile_path(code, res)) as ds:
        B, G, R, N, nsc = (ds.read(i) for i in (1, 2, 3, 4, 5))
        prof, tr, crs = ds.profile, ds.transform, ds.crs
        bb = transform_bounds(crs, 4326, *ds.bounds)
    valid = B > 0
    land = pyogrio.read_dataframe(paths.mask_gpkg(region()), layer="land", bbox=bb)
    if len(land):
        lm = rasterize(((g, 1) for g in gpd.GeoSeries(land.geometry, crs=4326).to_crs(crs).values), out_shape=B.shape,
                       transform=tr, fill=0, dtype="uint8").astype(bool)
        valid &= ~lm
    wat = valid & model.water(G, N)
    out = np.full(B.shape, NODATA, np.int16)
    out[valid] = 0
    route = np.full(B.shape, NODATA, np.int16)
    if routing:
        route[valid] = 0
    src = None
    if ext is not None:
        from . import extra
        xg = [extra.raster(n, tr, crs, B.shape) for n in ext["inputs"]]
        if ext.get("relief"):                          # steep edges and narrow cuts: today's model alone
            xg[0][extra.relief(ext["inputs"][0], tr, crs, B.shape) > ext["relief"]] = np.nan
        src = np.zeros(B.shape, np.uint8)
    z0a = np.asarray(z0, np.float32) if np.ndim(z0) else None     # z0 = pixel: one value per pixel (z0_grid)
    n_wat = n_out = 0
    rows = max(1, STRIP_PX // B.shape[1])
    for r0 in range(0, B.shape[0], rows):              # row strips: the same numbers as the whole tile at once
        sl = slice(r0, r0 + rows)
        idx = np.flatnonzero(wat[sl])
        if not len(idx):
            continue
        d, q, inr = _predict(*(a[sl].ravel()[idx] for a in (B, G, R, N)), mdl, pooled)
        if ext is not None:
            px = tuple(a[sl].ravel()[idx] for a in (B, G, R, N))
            d, q, lv = _predict_extra(*px, np.column_stack([a[sl].ravel()[idx] for a in xg]), d, q, ext)
            src[sl].flat[idx] = lv
        q = np.minimum(q, d)                           # the routing depth never exceeds the best estimate
        zz = z0a[sl].ravel()[idx] if z0a is not None else z0
        o = out[sl]                                    # views: contiguous whole rows
        o.flat[idx] = np.clip(np.rint((d - zz) * 100.0), 1, CAP_CM).astype(np.int16)
        if routing:
            rt = route[sl]
            rt.flat[idx] = np.where(inr, np.clip(np.rint((q - zz) * 100.0), 1, CAP_CM), NODATA).astype(np.int16)
        n_wat += len(idx)
        n_out += int((~inr).sum())
        del d, q, inr, idx
    zw = z0a[wat] if z0a is not None else z0           # the shift over the water pixels, for the report
    # despeckle: lesser of the pixel and the 3 x 3 median of the water around it
    med = median_filter(np.where(wat, out, CAP_CM).astype(np.int16), size=3, mode="nearest")
    out[wat] = np.minimum(out[wat], med[wat])
    del med
    if res == 20 and code in settings().charted_fit:           # fitted to the charted lidar soundings as well (0063)
        from . import charted, extra
        tc = next(x["pooled"] for x in ext["levels"] if x["inputs"] == (charted.OUTSIDE,))
        cm, used = charted.depth_cm(code, np.stack([B, G, R, N]), wat, extra.raster(charted.OUTSIDE, tr, crs, B.shape),
                                    extra.relief(charted.OUTSIDE, tr, crs, B.shape), z0, pooled, tc)
        out[wat], src[wat] = cm[wat], used[wat]
        route[wat] = NODATA                                    # no routing gate passed (0063 item 4)
    few = wat & (nsc < MIN_SCENES)
    conf = np.where(wat, zoc, 0).astype(np.int16)
    conf[few] = ZOC["near"]
    if routing:
        route[few] = NODATA
        ok = route > 0
        route[ok] = np.minimum(route[ok], out[ok])
    from . import corrections
    n_fix = corrections.apply(code, out, route, tr, crs)       # places a laser track contradicts (rules.sdb.depth_corrections)
    valid &= out != NODATA                                     # blanked ones (kind blank)
    wat &= valid
    few &= wat
    conf[~valid] = 0
    gate = None
    if soundings is not None:
        gate = chart_gate(out, conf, route, tr, crs, soundings, res)
        valid &= out != NODATA
        wat &= valid
        few &= wat
    prof.update(count=3 if src is None else 4, dtype="int16", nodata=NODATA, compress="deflate", predictor=2, sparse_ok=True)
    dst = out_path or tile_path(code, res)
    tmp = dst.with_suffix(".tmp.tif")
    with rasterio.open(tmp, "w", **prof) as o:
        o.write(out, 1)
        o.write(conf, 2)
        o.write(route, 3)
        if src is not None:
            o.write(src.astype(np.int16), 4)
    tmp.replace(dst)
    w = out[wat]
    rw = route[wat]
    return {"code": code, "res_m": res, "water_km2": round(float(wat.sum()) * km2, 1),
            "dry_km2": round(float((valid & ~wat).sum()) * km2, 1), "zoc": zoc,
            "z0_m": round(float(np.median(zw)), 3) if np.size(zw) else None,
            **({"z0_range_m": [round(float(np.min(zw)), 3), round(float(np.max(zw)), 3)]}
               if np.ndim(zw) and np.size(zw) else {}),
            "depth_pct_m": [round(float(v) / 100, 2) for v in np.percentile(w, [5, 25, 50, 75, 95])] if len(w) else [],
            "at_cap_share": round(float((w >= CAP_CM).mean()), 4) if len(w) else None,
            "few_scenes_share": round(float(few.sum() / max(1, wat.sum())), 4),
            "out_of_range_share": round(n_out / n_wat, 4) if n_wat else None,
            "routing_km2": round(float((rw > 0).sum()) * km2, 1),
            "route_minus_median_m": round(float(np.median((rw[rw > 0].astype(np.float32) - w[rw > 0]) / 100)), 2)
            if (rw > 0).any() else None,
            **({"chart_gate": gate} if gate is not None else {}),
            **({"corrected_px": n_fix} if n_fix else {}),
            **({"extra_km2": {"+".join(ext["inputs"][:k]) or "none": round(float((src[wat] == k).sum()) * km2, 1)
                              for k in range(len(ext["inputs"]) + 1)}} if ext is not None else {}),
            "seconds": round(time.time() - t0, 1)}


def z0_land(bb) -> np.ndarray:
    """Land polygons (EPSG:4326) of mask.gpkg around bounds bb, out to Z0_MARGIN_M: the barrier of z0_grid. A region
    without the layer raises: straight-line stations would cross the Keys again."""
    import pyogrio
    f = paths.mask_gpkg(region())
    if not f.exists() or "land" not in set(pyogrio.list_layers(f)[:, 0]):
        raise RuntimeError(f"{region()}: no land layer in {f} for the over-water MLLW shift (z0 = pixel)")
    m = Z0_MARGIN_M / 111_000 * 1.2                     # degrees, with room for cos(latitude)
    g = pyogrio.read_dataframe(f, layer="land", bbox=(bb[0] - m, bb[1] - m, bb[2] + m, bb[3] + m), columns=[])
    return g.geometry.values


def tile_z0(code: str, res: int, stations):
    """The MLLW shift of a tile: one value at its centre (rules.sdb.z0 = tile, 3 nearest stations) or a per-pixel
    grid from the stations nearest over water (z0 = pixel; z0_grid with the land layer of mask.gpkg)."""
    import rasterio
    from rasterio.warp import transform_bounds
    with rasterio.open(refl.tile_path(code, res)) as ds:
        if settings().z0 == "pixel":
            if not stations:                            # a flat default would hide a 0.6 m datum spread
                raise RuntimeError(f"{region()}: no tide stations (tides.json) for the per-pixel MLLW shift")
            bb = transform_bounds(ds.crs, 4326, *ds.bounds)
            return z0_grid(ds.transform, ds.crs, (ds.height, ds.width), stations, land=z0_land(bb))
        bb = transform_bounds(ds.crs, 4326, *ds.bounds)
    return z0_at((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2, stations)


def build(tiles: list[str] | None = None, workers: int = 1, log=print, res: int = 20) -> dict:
    import joblib
    import rasterio
    from rasterio.warp import transform_bounds
    rep = json.loads(model.run_file("fit-report.json", res).read_text(encoding="utf-8"))
    models = joblib.load(model.run_file("models.joblib", res))
    v20, guard = {}, models["pooled"]
    if res != 20:
        v20 = {c: r["verdict"] for c, r in
               json.loads(model.run_file("fit-report.json").read_text(encoding="utf-8"))["tiles"].items()}
        guard = joblib.load(model.run_file("models.joblib"))["pooled"]       # the national pool (docstring)
    st = station_z0()
    if not st:
        log(f"  no tide table found: Z0 = {Z0_DEFAULT_M} m everywhere (build marine.tides first)")
    sg = chart_soundings() if settings().chart_gate else None
    if sg is not None:
        log(f"  chart gate: {len(sg):,} ENC soundings, {CHART_CELL_M / 1000:g} km sub-areas")
    from . import extra
    out = {}
    for code, row in sorted(rep["tiles"].items()):
        if tiles and code not in tiles:
            continue
        if res != 20 and code not in settings().tiles_10m:       # fitted at 10 m, but the region draws it at 20 m only
            tile_path(code, res).unlink(missing_ok=True)
            log(f"  {code}: not in rules.sdb.tiles_10m, no {res} m raster")
            continue
        ext = extra.bundle(code, res)
        if (res == 20 and code in settings().route_only and row["verdict"] not in ZOC and row["model"] == "local"
                and (row.get("route_gate") or {}).get("ok")):
            with rasterio.open(refl.tile_path(code, res)) as ds:
                bb = transform_bounds(ds.crs, 4326, *ds.bounds)
            r = predict_tile(code, models[code], ZOC["near"], tile_z0(code, res, st), True, guard, res,
                             route_only_path(code), sg, ext)
            log(f"  {code}: {row['verdict']}, routing only (0051): routing {r['routing_km2']:,.0f} km2, "
                f"{r['seconds']:.0f}s")
        if row["verdict"] not in ZOC or (res != 20 and not use_hd(row["verdict"], v20.get(code))):
            tile_path(code, res).unlink(missing_ok=True)
            log(f"  {code}: {row['verdict']}" + (f" (20 m: {v20.get(code)})" if res != 20 else "") + ", no depth raster")
            continue
        z0 = tile_z0(code, res, st)
        mdl = models[code] if row["model"] == "local" else models["pooled"]
        if res != 20 and row["model"] != "local":       # a 10 m tile on the 15-tile pool alone: not drawn
            tile_path(code, res).unlink(missing_ok=True)
            log(f"  {code}: {row['verdict']} on the pooled 10 m model only, no depth raster")
            continue
        out[code] = predict_tile(code, mdl, ZOC[row["verdict"]], z0, routes(code, row),
                                 guard if row["model"] == "local" else None, res, soundings=sg, ext=ext)
        r = out[code]
        log(f"  {code}: {r['water_km2']:,.0f} km2 water, {r['dry_km2']:,.0f} km2 not water, Z0 {r['z0_m']} m, "
            f"depth pct {r['depth_pct_m']}, at cap {r['at_cap_share']}, routing {r['routing_km2']:,.0f} km2 "
            f"({r['route_minus_median_m']} m under the estimate), out of range {r['out_of_range_share']}, "
            f"few scenes {r['few_scenes_share']}, {r['seconds']:.0f}s")
        if "chart_gate" in r:
            gt = r["chart_gate"]
            log(f"    chart gate: {gt['verdict']} (n {gt['n']}, median {gt.get('median_m')} m, deeper by 1 m "
                f"{gt.get('deeper_1m')}); sub-areas {gt['cells']}; water km2 {gt['water_km2']}")
    f = workdir(res) / "grid-report.json"                 # a run of some tiles (--tiles) keeps the others' rows
    old = json.loads(f.read_text(encoding="utf-8")) if tiles and f.exists() else {}
    keep = {c: r for c, r in old.items() if tile_path(c, res).exists()}
    f.write_text(json.dumps({**keep, **out}, indent=1, sort_keys=True), encoding="utf-8", newline="\n")
    return out
