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
A tile whose verdict is fail or no-data is not written.

Datum: the model predicts depth below the mean sea surface (ICESat-2 sea surface, EGM2008). MLLW = that minus Z0,
the height of mean tide level above MLLW at the tile centre, interpolated (inverse distance, the 3 nearest) from the
pack's NOAA tide stations (routing/tides.json: the mean of each station's predicted highs and lows, 2026-2031).

A tile with its own model takes, pixel by pixel, the lesser of its model's depth and the pooled model's (both
bands). A tile model has only seen the depths ICESat-2 sampled in that tile: Cay Sal's had nothing under 6 m and
read the charted 0-3 m soundings 6.3 m too deep; the lesser of the two reads them 1.2 m too deep and the 6-10 m
soundings 0.2 m too deep (NOAA US5PP2U4, 2026-12-01). The shipped depth is therefore never deeper than the surface
the held-out check validated.

Predictions over CAP_CM are stored as CAP_CM: beyond about 15 m the bottom signal is too weak to tell depths apart,
so CAP_CM reads "this deep or deeper". Speckle: a pixel takes the lesser of its own depth and the 3 x 3 median, so a
lone deep pixel is filled in and a lone shoal pixel stays.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from .. import paths
from . import REGION, model, refl

CAP_CM = 1500
NODATA = -32768
ZOC = {"pass": 4, "near": 5}
Z0_DEFAULT_M = 0.40
MIN_SCENES = 2                      # a pixel seen clear by one scene has no median behind it


def workdir() -> Path:
    p = paths.work(REGION, "sdb") / "depth"
    p.mkdir(parents=True, exist_ok=True)
    return p


def tile_path(code: str) -> Path:
    return workdir() / f"{code}.tif"


def station_z0() -> list[tuple[float, float, float]]:
    """(lon, lat, mean tide level above MLLW in m) per tide station of the pack."""
    for f in (paths.work(REGION, "tides") / "tides.json", paths.pack(REGION) / "routing" / "tides.json"):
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


def predict_tile(code: str, mdl: dict, zoc: int, z0: float, routing: bool, pooled: dict | None = None) -> dict:
    import geopandas as gpd
    import pyogrio
    import rasterio
    from rasterio.features import rasterize
    from rasterio.warp import transform_bounds
    from scipy.ndimage import median_filter
    t0 = time.time()
    with rasterio.open(refl.tile_path(code)) as ds:
        B, G, R, N, nsc = (ds.read(i) for i in (1, 2, 3, 4, 5))
        prof, tr, crs = ds.profile, ds.transform, ds.crs
        bb = transform_bounds(crs, 4326, *ds.bounds)
    valid = B > 0
    land = pyogrio.read_dataframe(paths.mask_gpkg(REGION), layer="land", bbox=bb)
    if len(land):
        lm = rasterize(((g, 1) for g in gpd.GeoSeries(land.geometry, crs=4326).to_crs(crs).values), out_shape=B.shape,
                       transform=tr, fill=0, dtype="uint8").astype(bool)
        valid &= ~lm
    wat = valid & model.water(G, N)
    out = np.full(B.shape, NODATA, np.int16)
    out[valid] = 0
    idx = np.flatnonzero(wat)
    step = 2_000_000
    d = np.empty(len(idx), np.float32)
    q = np.empty(len(idx), np.float32)
    inr = np.empty(len(idx), bool)
    for i in range(0, len(idx), step):
        j = idx[i:i + step]
        f = model.features(B.flat[j], G.flat[j], R.flat[j], N.flat[j])
        d[i:i + step] = mdl["median"].predict(f)
        q[i:i + step] = mdl["route"].predict(f)
        if pooled is not None:                         # shoalest of the tile model and the pooled model
            d[i:i + step] = np.minimum(d[i:i + step], pooled["median"].predict(f))
            q[i:i + step] = np.minimum(q[i:i + step], pooled["route"].predict(f))
        inr[i:i + step] = model.in_range(f, mdl["range"])
    q = np.minimum(q, d)                               # the routing depth never exceeds the best estimate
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
    tmp = tile_path(code).with_suffix(".tmp.tif")
    with rasterio.open(tmp, "w", **prof) as o:
        o.write(out, 1)
        o.write(conf, 2)
        o.write(route, 3)
    tmp.replace(tile_path(code))
    w = out[wat]
    rw = route[wat]
    return {"code": code, "water_km2": round(float(wat.sum()) * 4e-4, 1),
            "dry_km2": round(float((valid & ~wat).sum()) * 4e-4, 1), "z0_m": round(z0, 3), "zoc": zoc,
            "depth_pct_m": [round(float(v) / 100, 2) for v in np.percentile(w, [5, 25, 50, 75, 95])] if len(w) else [],
            "at_cap_share": round(float((w >= CAP_CM).mean()), 4) if len(w) else None,
            "few_scenes_share": round(float(few.sum() / max(1, wat.sum())), 4),
            "out_of_range_share": round(float((~inr).mean()), 4) if len(inr) else None,
            "routing_km2": round(float((rw > 0).sum()) * 4e-4, 1),
            "route_minus_median_m": round(float(np.median((rw[rw > 0].astype(np.float32) - w[rw > 0]) / 100)), 2)
            if (rw > 0).any() else None,
            "seconds": round(time.time() - t0, 1)}


def build(tiles: list[str] | None = None, workers: int = 1, log=print) -> dict:
    import joblib
    import rasterio
    from rasterio.warp import transform_bounds
    rep = json.loads((model.workdir() / "fit-report.json").read_text(encoding="utf-8"))
    models = joblib.load(model.workdir() / "models.joblib")
    st = station_z0()
    if not st:
        log(f"  no tide table found: Z0 = {Z0_DEFAULT_M} m everywhere (build marine.tides first)")
    out = {}
    for code, row in sorted(rep["tiles"].items()):
        if tiles and code not in tiles:
            continue
        if row["verdict"] not in ZOC:
            tile_path(code).unlink(missing_ok=True)
            log(f"  {code}: {row['verdict']}, no depth raster")
            continue
        with rasterio.open(refl.tile_path(code)) as ds:
            bb = transform_bounds(ds.crs, 4326, *ds.bounds)
        z0 = z0_at((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2, st)
        mdl = models[code] if row["model"] == "local" else models["pooled"]
        out[code] = predict_tile(code, mdl, ZOC[row["verdict"]], z0, bool(row.get("routing")),
                                 models["pooled"] if row["model"] == "local" else None)
        r = out[code]
        log(f"  {code}: {r['water_km2']:,.0f} km2 water, {r['dry_km2']:,.0f} km2 not water, Z0 {r['z0_m']} m, "
            f"depth pct {r['depth_pct_m']}, at cap {r['at_cap_share']}, routing {r['routing_km2']:,.0f} km2 "
            f"({r['route_minus_median_m']} m under the estimate), out of range {r['out_of_range_share']}, "
            f"few scenes {r['few_scenes_share']}, {r['seconds']:.0f}s")
    (workdir() / "grid-report.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    return out
