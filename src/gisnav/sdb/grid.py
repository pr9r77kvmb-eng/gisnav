"""SDB depth rasters: one per MGRS tile, sdb/depth/<code>.tif (UTM, 20 m), from the reflectance median and the fitted
models (decision 0032).

Band 1  depth in cm below MLLW, int16: 0 = not water (drying sand, mangrove, surf: NDWI under model.NDWI_MIN),
        1..CAP_CM = water, -32768 = no data or OSM land.
Band 2  confidence code on water pixels: the CATZOC-style code the routing raster carries, 4 (C) for a tile that
        passed the validation, 5 (D) for a near miss (model.fit) and for pixels built from fewer than MIN_SCENES
        clear scenes; 0 elsewhere.
Band 3  routing depth in cm below MLLW from the quantile model (model.Q_ROUTE: a depth the water exceeds about 9
        times in 10), same coding; -32768 where the tile failed the routing gate, where the pixel's features lie
        outside the range the model was trained on, or where it has fewer than MIN_SCENES scenes. 0 = not water.
        Since decision 0050 the router reads band 1 (the estimate the map shows, less a margin: sdb.layers) and
        band 3 serves only as the routable mask (its -32768 pixels stay unrouted).
A tile whose verdict is fail or no-data is not written.

Datum: the model predicts depth below the mean sea surface (ICESat-2 sea surface, EGM2008). MLLW = that minus Z0,
the height of mean tide level above MLLW at the tile centre, interpolated (inverse distance, the 3 nearest) from the
pack's NOAA tide stations (routing/tides.json: the mean of each station's predicted highs and lows, 2026-2031).
That is rules.sdb.z0 = tile (bahamas). z0 = pixel (south-florida, decision 0052 question g default: MTL - MLLW spans
0.07-0.68 m over its 229 stations, Florida Bay to the Atlantic side of the Keys): each pixel takes the value of its
nearest station (`z0_grid`, on a lattice of Z0_STEP pixels).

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
# and call it good enough"; docs/screenshots/owner-validate).
# The Bahamas lists live in regions.yaml (bahamas rules.sdb.route_only, owner_gate); settings() gives any region's.
ROUTE_ONLY = settings(REGION).route_only                    # ("17RPJ", "17RQL")
# Owner-validated routing gate (decision 0051 item 6): 17RQK (Little Bahama Bank, West End - Great Sale) is drawn but
# missed its routing gate (2.3 % false-open at 3 ft against 2 %); the owner validated its satellite bands on the same
# screenshots, so it routes as a tile through its gate, at both resolutions.
OWNER_GATE = settings(REGION).owner_gate                    # ("17RQK",)
Z0_STEP = 32                        # z0 = pixel: the nearest-station value is looked up every 32 pixels (640 m at 20 m)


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


def z0_grid(transform, crs, shape: tuple[int, int], stations, step: int = Z0_STEP) -> np.ndarray:
    """float32 (h, w): the mean tide level above MLLW of the nearest station, per pixel (looked up every `step`
    pixels at the lattice cell's centre, repeated over the cell). Z0_DEFAULT_M without stations."""
    from pyproj import Transformer
    h, w = shape
    if not stations:
        return np.full(shape, Z0_DEFAULT_M, np.float32)
    rows, cols = np.arange(0, h, step) + step / 2, np.arange(0, w, step) + step / 2
    cc, rr = np.meshgrid(cols, rows)
    t = transform
    x, y = t.c + cc.ravel() * t.a + rr.ravel() * t.b, t.f + cc.ravel() * t.d + rr.ravel() * t.e
    lon, lat = Transformer.from_crs(crs, 4326, always_xy=True).transform(np.asarray(x), np.asarray(y))
    a = np.asarray(stations, np.float64)
    k = np.cos(np.radians(np.asarray(lat)))[:, None]
    d = np.hypot((a[None, :, 0] - np.asarray(lon)[:, None]) * k, a[None, :, 1] - np.asarray(lat)[:, None])
    z = a[np.argmin(d, axis=1), 2].reshape(len(rows), len(cols)).astype(np.float32)
    return z.repeat(step, axis=0).repeat(step, axis=1)[:h, :w]


def unique_features(B, G, R, N) -> tuple[np.ndarray, np.ndarray]:
    """(features of the distinct pixels, index of each pixel into them): model.features(B, G, R, N) == f[inv]."""
    n = np.asarray(N, np.int64)
    d = [np.maximum(np.asarray(a, np.int64) - n, int(model.FLOOR)) for a in (B, G, R)]
    key, inv = np.unique((d[0] << 34) | (d[1] << 17) | d[2], return_inverse=True)
    f = np.stack([np.log(((key >> s) & 0x1FFFF).astype(np.float32)) for s in (34, 17, 0)], axis=-1)
    return f, inv


def predict_tile(code: str, mdl: dict, zoc: int, z0, routing: bool, pooled: dict | None = None,
                 res: int = 20, out_path: Path | None = None) -> dict:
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
    idx = np.flatnonzero(wat)
    step = 2_000_000
    fu, inv = unique_features(B.flat[idx], G.flat[idx], R.flat[idx], N.flat[idx])
    du = np.empty(len(fu), np.float32)
    qu = np.empty(len(fu), np.float32)
    for i in range(0, len(fu), step):
        f = fu[i:i + step]
        du[i:i + step] = mdl["median"].predict(f)
        qu[i:i + step] = mdl["route"].predict(f)
        if pooled is not None:                         # shoalest of the tile model and the pooled model
            du[i:i + step] = np.minimum(du[i:i + step], pooled["median"].predict(f))
            qu[i:i + step] = np.minimum(qu[i:i + step], pooled["route"].predict(f))
    d, q, inr = du[inv], qu[inv], model.in_range(fu, mdl["range"])[inv]
    del inv
    q = np.minimum(q, d)                               # the routing depth never exceeds the best estimate
    if np.ndim(z0):                                     # z0 = pixel: one value per pixel (z0_grid)
        z0 = np.asarray(z0, np.float32).flat[idx]
    out.flat[idx] = np.clip(np.rint((d - z0) * 100.0), 1, CAP_CM).astype(np.int16)
    # despeckle: lesser of the pixel and the 3 x 3 median of the water around it
    med = median_filter(np.where(wat, out, CAP_CM).astype(np.int16), size=3, mode="nearest")
    out[wat] = np.minimum(out[wat], med[wat])
    few = wat & (nsc < MIN_SCENES)
    conf = np.where(wat, zoc, 0).astype(np.int16)
    conf[few] = ZOC["near"]
    route = np.full(B.shape, NODATA, np.int16)
    if routing:
        route[valid] = 0
        route.flat[idx] = np.where(inr, np.clip(np.rint((q - z0) * 100.0), 1, CAP_CM), NODATA).astype(np.int16)
        route[few] = NODATA
        ok = route > 0
        route[ok] = np.minimum(route[ok], out[ok])
    prof.update(count=3, dtype="int16", nodata=NODATA, compress="deflate", predictor=2, sparse_ok=True)
    dst = out_path or tile_path(code, res)
    tmp = dst.with_suffix(".tmp.tif")
    with rasterio.open(tmp, "w", **prof) as o:
        o.write(out, 1)
        o.write(conf, 2)
        o.write(route, 3)
    tmp.replace(dst)
    w = out[wat]
    rw = route[wat]
    return {"code": code, "res_m": res, "water_km2": round(float(wat.sum()) * km2, 1),
            "dry_km2": round(float((valid & ~wat).sum()) * km2, 1), "zoc": zoc,
            "z0_m": round(float(np.median(z0)), 3) if np.size(z0) else None,
            **({"z0_range_m": [round(float(np.min(z0)), 3), round(float(np.max(z0)), 3)]}
               if np.ndim(z0) and np.size(z0) else {}),
            "depth_pct_m": [round(float(v) / 100, 2) for v in np.percentile(w, [5, 25, 50, 75, 95])] if len(w) else [],
            "at_cap_share": round(float((w >= CAP_CM).mean()), 4) if len(w) else None,
            "few_scenes_share": round(float(few.sum() / max(1, wat.sum())), 4),
            "out_of_range_share": round(float((~inr).mean()), 4) if len(inr) else None,
            "routing_km2": round(float((rw > 0).sum()) * km2, 1),
            "route_minus_median_m": round(float(np.median((rw[rw > 0].astype(np.float32) - w[rw > 0]) / 100)), 2)
            if (rw > 0).any() else None,
            "seconds": round(time.time() - t0, 1)}


def tile_z0(code: str, res: int, stations):
    """The MLLW shift of a tile: one value at its centre (rules.sdb.z0 = tile, 3 nearest stations) or a per-pixel
    grid of the nearest station's value (z0 = pixel)."""
    import rasterio
    from rasterio.warp import transform_bounds
    with rasterio.open(refl.tile_path(code, res)) as ds:
        if settings().z0 == "pixel":
            if not stations:                            # a flat default would hide a 0.6 m datum spread
                raise RuntimeError(f"{region()}: no tide stations (tides.json) for the per-pixel MLLW shift")
            return z0_grid(ds.transform, ds.crs, (ds.height, ds.width), stations)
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
    out = {}
    for code, row in sorted(rep["tiles"].items()):
        if tiles and code not in tiles:
            continue
        if (res == 20 and code in settings().route_only and row["verdict"] not in ZOC and row["model"] == "local"
                and (row.get("route_gate") or {}).get("ok")):
            with rasterio.open(refl.tile_path(code, res)) as ds:
                bb = transform_bounds(ds.crs, 4326, *ds.bounds)
            r = predict_tile(code, models[code], ZOC["near"], tile_z0(code, res, st), True, guard, res,
                             route_only_path(code))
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
                                 guard if row["model"] == "local" else None, res)
        r = out[code]
        log(f"  {code}: {r['water_km2']:,.0f} km2 water, {r['dry_km2']:,.0f} km2 not water, Z0 {r['z0_m']} m, "
            f"depth pct {r['depth_pct_m']}, at cap {r['at_cap_share']}, routing {r['routing_km2']:,.0f} km2 "
            f"({r['route_minus_median_m']} m under the estimate), out of range {r['out_of_range_share']}, "
            f"few scenes {r['few_scenes_share']}, {r['seconds']:.0f}s")
    f = workdir(res) / "grid-report.json"                 # a run of some tiles (--tiles) keeps the others' rows
    old = json.loads(f.read_text(encoding="utf-8")) if tiles and f.exists() else {}
    keep = {c: r for c, r in old.items() if tile_path(c, res).exists()}
    f.write_text(json.dumps({**keep, **out}, indent=1, sort_keys=True), encoding="utf-8", newline="\n")
    return out
