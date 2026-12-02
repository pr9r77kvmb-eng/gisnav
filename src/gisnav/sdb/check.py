"""Checks of the finished depth rasters that do not use the calibration data (decision 0032):

1. overlap: neighbouring MGRS tiles of one UTM zone share a strip that each tile predicted from its own scenes with
   its own model. The difference there is the method's repeatability (scene choice, atmosphere, model).
2. soundings: NOAA ENC soundings (Cay Sal Bank, Bimini / western Great Bahama Bank, decision 0026) against the raster.
   Charted soundings are old (1950s and earlier for most), shoal-biased by selection and on MLW / MLLW / LAT, so a
   positive offset (raster deeper) is expected; the spread after removing the median is the informative number.

    python -m gisnav.sdb check      # writes sdb/check-report.json
"""
from __future__ import annotations

import itertools
import json

import numpy as np

from .. import paths
from . import REGION, grid, model


def overlap(log=print) -> dict:
    import rasterio
    from rasterio.windows import from_bounds
    tiles = {}
    for p in sorted(grid.workdir().glob("*.tif")):
        with rasterio.open(p) as ds:
            tiles[p.stem] = (ds.crs.to_epsg(), ds.bounds)
    out, alld = {}, []
    for a, b in itertools.combinations(sorted(tiles), 2):
        (ea, ba), (eb, bb) = tiles[a], tiles[b]
        if ea != eb:
            continue
        w, s, e, n = max(ba.left, bb.left), max(ba.bottom, bb.bottom), min(ba.right, bb.right), min(ba.top, bb.top)
        if e - w < 200 or n - s < 200:
            continue
        arr = []
        for c in (a, b):
            with rasterio.open(grid.tile_path(c)) as ds:
                arr.append(ds.read(1, window=from_bounds(w, s, e, n, ds.transform).round_offsets().round_lengths()))
        if arr[0].shape != arr[1].shape:
            continue
        m = (arr[0] > 0) & (arr[1] > 0) & (arr[0] < grid.CAP_CM) & (arr[1] < grid.CAP_CM)
        if m.sum() < 2000:
            continue
        d = (arr[0][m].astype(np.float32) - arr[1][m]) / 100.0
        mean = (arr[0][m].astype(np.float32) + arr[1][m]) / 200.0
        k = mean < 10
        out[f"{a}-{b}"] = {"px": int(m.sum()), "bias": round(float(np.median(d)), 3),
                           "mad": round(float(np.median(np.abs(d))), 3), "p90": round(float(np.percentile(np.abs(d), 90)), 3),
                           "mad_under_10m": round(float(np.median(np.abs(d[k]))), 3) if k.sum() > 500 else None}
        alld.append(np.abs(d[k]))
        log(f"  overlap {a}-{b}: {m.sum():,} px, bias {out[f'{a}-{b}']['bias']:+.2f}, median |diff| "
            f"{out[f'{a}-{b}']['mad']:.2f}, p90 {out[f'{a}-{b}']['p90']:.2f} m")
    if alld:
        x = np.concatenate(alld)
        out["all_under_10m"] = {"px": int(len(x)), "mad": round(float(np.median(x)), 3),
                                "p90": round(float(np.percentile(x, 90)), 3)}
    return out


def soundings(log=print) -> dict:
    import geopandas as gpd
    import pyogrio
    import rasterio
    f = paths.work(REGION, "marine") / "marine-full.gpkg"
    sg = pyogrio.read_dataframe(f, layer="soundg", columns=["cell", "band", "depth_m"])
    sg = sg[(sg.band >= 4) & sg.depth_m.notna()].explode(index_parts=False)
    rows = []
    for p in sorted(grid.workdir().glob("*.tif")):
        with rasterio.open(p) as ds:
            g = gpd.GeoSeries(sg.geometry, crs=4326).to_crs(ds.crs)
            x, y = g.x.values, g.y.values
            ins = (x > ds.bounds.left) & (x < ds.bounds.right) & (y > ds.bounds.bottom) & (y < ds.bounds.top)
            if not ins.any():
                continue
            v = np.array([s[0] for s in ds.sample(zip(x[ins], y[ins]), indexes=1)])
            sub = sg[ins].assign(sdb=v / 100.0, tile=p.stem)
            rows.append(sub[sub.sdb > 0])
    if not rows:
        return {}
    import pandas as pd
    a = pd.concat(rows).drop_duplicates(["cell", "depth_m", "geometry"])
    out = {}
    for cell, g in a.groupby("cell"):
        for lo, hi in ((0, 3), (3, 6), (6, 10), (10, 14)):
            k = (g.depth_m >= lo) & (g.depth_m < hi) & (g.sdb < grid.CAP_CM / 100)
            if k.sum() < 30:
                continue
            d = (g.sdb - g.depth_m)[k].values
            med = float(np.median(d))
            out[f"{cell} {lo}-{hi} m"] = {"n": int(k.sum()), "sdb_minus_chart": round(med, 2),
                                          "deeper_than_chart_by_1m": round(float(np.mean(d > 1.0)), 3),
                                          "mad_about_median": round(float(np.median(np.abs(d - med))), 2),
                                          "p90_about_median": round(float(np.percentile(np.abs(d - med), 90)), 2)}
            log(f"  soundings {cell} {lo}-{hi} m: n {k.sum()}, raster - chart {med:+.2f} m, spread (MAD) "
                f"{out[f'{cell} {lo}-{hi} m']['mad_about_median']:.2f} m")
    return out


def run(log=print) -> dict:
    rep = {"overlap": overlap(log), "soundings": soundings(log)}
    (model.workdir() / "check-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    return rep
