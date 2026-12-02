"""SDB depth rasters: one per MGRS tile, sdb/depth/<code>.tif (UTM, 20 m), from the reflectance median and the fitted
models (decision 0032).

Band 1  depth in cm below MLLW, int16: 0 = not water (drying sand, mangrove, surf: NDWI under model.NDWI_MIN),
        1..CAP_CM = water, -32768 = no data or OSM land.
Band 2  confidence code on water pixels: the CATZOC-style code the routing raster carries, 4 (C) for a tile that
        passed the validation, 5 (D) for a near miss (model.fit); 0 elsewhere.
A tile whose verdict is fail or no-data is not written.

Datum: the model predicts depth below the mean sea surface (ICESat-2 sea surface, EGM2008). MLLW = that minus Z0,
the height of mean tide level above MLLW at the tile centre, interpolated (inverse distance, the 3 nearest) from the
pack's NOAA tide stations (routing/tides.json: the mean of each station's predicted highs and lows, 2026-2031).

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


def predict_tile(code: str, mdl, zoc: int, z0: float) -> dict:
    import geopandas as gpd
    import pyogrio
    import rasterio
    from rasterio.features import rasterize
    from rasterio.warp import transform_bounds
    from scipy.ndimage import median_filter
    t0 = time.time()
    with rasterio.open(refl.tile_path(code)) as ds:
        B, G, R, N = (ds.read(i) for i in (1, 2, 3, 4))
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
    for i in range(0, len(idx), step):
        j = idx[i:i + step]
        d[i:i + step] = mdl.predict(model.features(B.flat[j], G.flat[j], R.flat[j], N.flat[j]))
    cm = np.clip(np.rint((d - z0) * 100.0), 1, CAP_CM).astype(np.int16)
    out.flat[idx] = cm
    # despeckle: lesser of the pixel and the 3 x 3 median of the water around it
    f = np.where(wat, out, CAP_CM).astype(np.int16)
    med = median_filter(f, size=3, mode="nearest")
    out[wat] = np.minimum(out[wat], med[wat])
    conf = np.where(wat, zoc, 0).astype(np.int16)
    prof.update(count=2, dtype="int16", nodata=NODATA, compress="deflate", predictor=2, sparse_ok=True)
    tmp = tile_path(code).with_suffix(".tmp.tif")
    with rasterio.open(tmp, "w", **prof) as o:
        o.write(out, 1)
        o.write(conf, 2)
    tmp.replace(tile_path(code))
    w = out[wat]
    return {"code": code, "water_km2": round(float(wat.sum()) * 4e-4, 1),
            "dry_km2": round(float((valid & ~wat).sum()) * 4e-4, 1), "z0_m": round(z0, 3), "zoc": zoc,
            "depth_pct_m": [round(float(v) / 100, 2) for v in np.percentile(w, [5, 25, 50, 75, 95])] if len(w) else [],
            "at_cap_share": round(float((w >= CAP_CM).mean()), 4) if len(w) else None,
            "seconds": round(time.time() - t0, 1)}


def build(tiles: list[str] | None = None, workers: int = 1, log=print) -> dict:
    import joblib
    import rasterio
    from rasterio.warp import transform_bounds
    rep = json.loads((model.workdir() / "fit-report.json").read_text(encoding="utf-8"))
    models = joblib.load(model.workdir() / "models.joblib")
    st = station_z0()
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
        out[code] = predict_tile(code, mdl, ZOC[row["verdict"]], z0)
        r = out[code]
        log(f"  {code}: {r['water_km2']:,.0f} km2 water, {r['dry_km2']:,.0f} km2 not water, Z0 {r['z0_m']} m, "
            f"depth pct {r['depth_pct_m']}, at cap {r['at_cap_share']}, {r['seconds']:.0f}s")
    (workdir() / "grid-report.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    return out
