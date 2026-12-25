"""Checks of the finished depth rasters that do not use the calibration data (decision 0032):

1. overlap: neighbouring MGRS tiles of one UTM zone share a strip that each tile predicted from its own scenes with
   its own model. The difference there is the method's repeatability (scene choice, atmosphere, model).
2. soundings: NOAA ENC soundings (Cay Sal Bank, Bimini / western Great Bahama Bank, decision 0026) against the raster.
   Charted soundings are old (1950s and earlier for most), shoal-biased by selection and on MLW / MLLW / LAT, so a
   positive offset (raster deeper) is expected; the spread after removing the median is the informative number.

3. 10 m against 20 m (`cross_res`): a tile's 10 m raster, averaged to 20 m pixels, against its 20 m raster. Same
   scenes, different pixel size and model run: what the finer product changes, and whether it reads shoal water
   deeper than the 20 m product does.

4. boat soundings (`boat`, plan of 2026-12-25 step 6): echosounder depths at two places, never used for fitting, against
   the rasters, and against the recorded figures of config/boat_baseline.json (`boat_verdict`). Inputs and their
   sources: data/work/bahamas/boat-soundings/ (SOURCES.json).

    python -m gisnav.sdb check      # writes sdb/check-report.json (the 10 m rasters under "hd")
    python -m gisnav.sdb boat       # check 4 alone: sdb/boat-report.json, exit 1 when it is worse than the baseline
"""
from __future__ import annotations

import itertools
import json

import numpy as np

from .. import paths
from . import grid, model, region


def overlap(log=print, res: int = 20) -> dict:
    import rasterio
    from rasterio.windows import from_bounds
    tiles = {}
    for p in sorted(grid.workdir(res).glob("*.tif")):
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
            with rasterio.open(grid.tile_path(c, res)) as ds:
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


def soundings(log=print, res: int = 20) -> dict:
    import geopandas as gpd
    import pyogrio
    import rasterio
    f = paths.work(region(), "marine") / "marine-full.gpkg"
    sg = pyogrio.read_dataframe(f, layer="soundg", columns=["cell", "band", "depth_m"])
    sg = sg[(sg.band >= 4) & sg.depth_m.notna()].explode(index_parts=False)
    rows = []
    for p in sorted(grid.workdir(res).glob("*.tif")):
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


def cross_res(log=print) -> dict:
    """Per tile with both rasters: 10 m depths averaged over each 20 m pixel (all four water) minus the 20 m depth."""
    import rasterio
    out = {}
    for p in sorted(grid.workdir(10).glob("*.tif")):
        q = grid.tile_path(p.stem, 20)
        if p.stem.endswith(".tmp") or not q.exists():
            continue
        with rasterio.open(p) as a, rasterio.open(q) as b:
            hi, lo = a.read(1), b.read(1)
        h, w = lo.shape
        blk = hi[:2 * h, :2 * w].reshape(h, 2, w, 2).transpose(0, 2, 1, 3).reshape(h, w, 4)
        ok = (blk > 0).all(axis=2) & (blk < grid.CAP_CM).all(axis=2) & (lo > 0) & (lo < grid.CAP_CM)
        if ok.sum() < 2000:
            continue
        d10 = blk[ok].mean(axis=1) / 100.0
        d20 = lo[ok] / 100.0
        d = d10 - d20
        row = {"px": int(ok.sum()), "bias": round(float(np.median(d)), 3), "mad": round(float(np.median(np.abs(d))), 3),
               "p90": round(float(np.percentile(np.abs(d), 90)), 3), "bands": {}}
        for lo_m, hi_m in ((0, 3), (3, 6), (6, 10)):
            k = (d20 >= lo_m) & (d20 < hi_m)
            if k.sum() >= 500:
                row["bands"][f"{lo_m}-{hi_m}"] = {"px": int(k.sum()), "bias": round(float(np.median(d[k])), 3),
                                                  "p90": round(float(np.percentile(np.abs(d[k]), 90)), 3),
                                                  "hd_deeper_by_0.5m": round(float(np.mean(d[k] > 0.5)), 4)}
        out[p.stem] = row
        log(f"  10 m - 20 m {p.stem}: {row['px']:,} px, bias {row['bias']:+.2f}, median |diff| {row['mad']:.2f}, "
            f"p90 {row['p90']:.2f} m; under 3 m: {row['bands'].get('0-3')}")
    return out


# ---------------------------------------------------------------- boat soundings

BOAT_BASELINE = paths.REPO / "src" / "gisnav" / "config" / "boat_baseline.json"
BOAT_DAY_H = 4.0                    # the Andros soundings are in local summer time (UTC-4): hours to add for UTC
FC_RANGE_M = 0.93                   # tide range at Fresh Creek in the paper behind the maps (Geyman and Maloof 2020)
INNER_LAG_H = 3.0                   # plan step 1: the maps apply where the tide lags Fresh Creek by 3 h or more
BOAT_BANDS = {"andros": ((0, 1), (1, 2), (2, 3), (3, 7)), "glass-window": ((0, 3), (3, 6), (6, 12))}
# Limits against the baseline (plan step 6). Medians, spreads and shares are compared at the precision given here.
BOAT_LIMITS = {"median_shift_m": 0.10, "mad_step_m": 0.01, "over_1m": 0.005, "share_step": 0.001}


def boat_dir():
    return paths.work(region(), "boat-soundings")


def tide_curve(t_min: np.ndarray, h: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Height at times t from extremes (t_min, h): the cosine between a high and the next low (tides.py)."""
    k = np.clip(np.searchsorted(t_min, t) - 1, 0, len(t_min) - 2)
    w = (t - t_min[k]) / (t_min[k + 1] - t_min[k])
    return h[k] + (h[k + 1] - h[k]) * (1 - np.cos(np.pi * w)) / 2


def _sample(f, lon, lat, band: int = 1) -> np.ndarray:
    """Nearest pixel of a raster at lon / lat; NaN outside it."""
    import rasterio
    from pyproj import Transformer
    with rasterio.open(f) as ds:
        x, y = Transformer.from_crs(4326, ds.crs, always_xy=True).transform(lon, lat)
        c = np.floor((np.asarray(x) - ds.transform.c) / ds.transform.a).astype(np.int64)
        r = np.floor((np.asarray(y) - ds.transform.f) / ds.transform.e).astype(np.int64)
        k = (c >= 0) & (c < ds.width) & (r >= 0) & (r < ds.height)
        out = np.full(len(c), np.nan)
        if k.any():
            c0, r0 = int(c[k].min()), int(r[k].min())
            a = ds.read(band, window=((r0, int(r[k].max()) + 1), (c0, int(c[k].max()) + 1)))
            out[k] = a[r[k] - r0, c[k] - c0]
    return out


def boat_soundings():
    """Both sites as cells of about 20 m per day (site, lon, lat, z m, inner). Andros: the tide about mean level is
    taken out of every reading first (they are not tide-corrected): Fresh Creek's predicted tide, shifted and scaled
    by the lag and range maps where the lag is INNER_LAG_H or more, as it is elsewhere (plan step 1). Glass Window: as
    measured, no tide or wave correction."""
    import pandas as pd
    d = boat_dir()
    with (d / "911254.tab").open(encoding="utf-8") as fh:
        skip = next(i for i, line in enumerate(fh) if line.startswith("*/")) + 1
    a = pd.read_csv(d / "911254.tab", sep="\t", skiprows=skip, names=["t", "lat", "lon", "z"], header=0)
    a = a[(a.lat > 20) & (a.lon < -70)].dropna()
    ex = [p for f in sorted(d.glob("fresh-creek-hilo-*.json"))
          for p in json.loads(f.read_text(encoding="utf-8"))["predictions"]]
    te = pd.to_datetime([p["t"] for p in ex]).to_numpy("datetime64[s]").astype(np.int64) / 3600.0
    he = np.array([float(p["v"]) for p in ex])
    t = pd.to_datetime(a.t).to_numpy("datetime64[s]").astype(np.int64) / 3600.0 + BOAT_DAY_H
    lag, rng = _sample(d / "phase.tif", a.lon.values, a.lat.values), _sample(d / "amplitude.tif", a.lon.values, a.lat.values)
    inner = (lag >= INNER_LAG_H) & (lag < 12) & (rng > 0.1)
    tide = tide_curve(te, he, t - np.where(inner, lag, 0.0)) - he.mean()
    a["z"] = a.z - tide * np.where(inner, rng / FC_RANGE_M, 1.0)
    a["inner"], a["day"], a["site"] = inner, a.t.str[:10], "andros"
    g = pd.read_csv(d / "glass-window-4010529.csv").rename(columns={"file": "day", "depth_m": "z"})
    g["inner"], g["site"] = False, "glass-window"
    g["day"] = g.day.str[:11]
    s = pd.concat([a[["site", "day", "lon", "lat", "z", "inner"]], g[["site", "day", "lon", "lat", "z", "inner"]]])
    s["i"], s["j"] = (s.lat * 5500).round().astype(int), (s.lon * 5000).round().astype(int)
    return s.groupby(["site", "day", "i", "j"]).agg(lon=("lon", "mean"), lat=("lat", "mean"), z=("z", "median"),
                                                    inner=("inner", "max")).reset_index()


def boat_stats(d: np.ndarray, step: float) -> dict:
    """d: raster minus boat (m). step: the fixed datum step taken out before a reading counts as too deep."""
    m = float(np.median(d))
    return {"n": int(len(d)), "median": round(m, 3), "mad": round(float(np.median(np.abs(d - m))), 3),
            "over_1m": round(float(np.mean(d - step > 1.0)), 4), "under_1m": round(float(np.mean(d - step < -1.0)), 4)}


def boat(log=print, steps: dict | None = None) -> dict:
    """Raster minus boat per site, resolution and depth band. The rasters' shoalest depth where tiles overlap, water
    only, capped pixels left out. steps: {site: {res: datum step}} (default: the baseline's; none yet: 0)."""
    s = boat_soundings()
    if steps is None:
        steps = json.loads(BOAT_BASELINE.read_text(encoding="utf-8"))["steps"] if BOAT_BASELINE.exists() else {}
    out = {}
    for res in (20, 10):
        v = np.full(len(s), np.nan)
        for f in sorted(grid.workdir(res).glob("*.tif")):
            if f.stem.endswith(".tmp"):
                continue
            a = _sample(f, s.lon.values, s.lat.values)
            a[~((a >= 0) & (a < grid.CAP_CM))] = np.nan
            v = np.fmin(v, a / 100.0)
        for site, bands in BOAT_BANDS.items():
            k = np.isfinite(v) & (s.site == site).values
            if k.sum() < 50:
                continue
            d, z, inner = v[k] - s.z.values[k], s.z.values[k], s.inner.values[k].astype(bool)
            step = float(steps.get(site, {}).get(str(res), 0.0))
            row = {"step": step, "all": boat_stats(d, step)}
            for lo, hi in bands:
                b = (z >= lo) & (z < hi)
                if b.sum() >= 30:
                    row[f"{lo}-{hi} m"] = boat_stats(d[b], step)
            if inner.any() and (~inner).any():
                row["inner"], row["edge"] = boat_stats(d[inner], step), boat_stats(d[~inner], step)
            out[f"{site} {res} m"] = row
            log(f"  boat {site} {res} m: {row['all']}")
    return out


def boat_verdict(now: dict, base: dict) -> list[str]:
    """Where `now` is worse than the baseline by BOAT_LIMITS (empty = pass). Andros: median within median_shift_m, MAD no
    higher, at most over_1m of the cells over 1 m too deep. Glass Window: no band with a higher share over 1 m too deep
    or a larger spread."""
    lim, bad = BOAT_LIMITS, []

    def worse(a, b, step):
        return round(a / step) > round(b / step)
    for key, b in base.items():
        n = now.get(key)
        if n is None:
            bad.append(f"{key}: no depths left to check")
            continue
        if key.startswith("andros"):
            if abs(n["all"]["median"] - b["all"]["median"]) > lim["median_shift_m"]:
                bad.append(f"{key}: median {n['all']['median']} against {b['all']['median']} m")
            if worse(n["all"]["mad"], b["all"]["mad"], lim["mad_step_m"]):
                bad.append(f"{key}: spread {n['all']['mad']} against {b['all']['mad']} m")
            if n["all"]["over_1m"] > lim["over_1m"]:
                bad.append(f"{key}: {n['all']['over_1m']:.2%} over 1 m too deep")
        else:
            for band in (x for x in b if x.endswith(" m")):
                c = n.get(band)
                if c is None:
                    bad.append(f"{key} {band}: no depths left to check")
                elif worse(c["over_1m"], b[band]["over_1m"], lim["share_step"]):
                    bad.append(f"{key} {band}: {c['over_1m']:.2%} over 1 m too deep against {b[band]['over_1m']:.2%}")
                elif worse(c["mad"], b[band]["mad"], lim["mad_step_m"]):
                    bad.append(f"{key} {band}: spread {c['mad']} against {b[band]['mad']} m")
    return bad


def boat_run(log=print) -> dict:
    """Check 4 with its verdict against the baseline; sdb/boat-report.json."""
    if not (boat_dir() / "911254.tab").exists():
        log("  boat soundings: none on disk for this region, skipped")
        return {}
    base = json.loads(BOAT_BASELINE.read_text(encoding="utf-8"))["figures"] if BOAT_BASELINE.exists() else {}
    now = boat(log)
    bad = boat_verdict(now, base)
    rep = {"figures": now, "worse_than_baseline": bad}
    (model.workdir() / "boat-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    for b in bad:
        log(f"  WORSE THAN BASELINE  {b}")
    if not bad:
        log("  boat soundings: no worse than the baseline")
    return rep


def run(log=print) -> dict:
    rep = {"overlap": overlap(log), "soundings": soundings(log)}
    if region() == "bahamas":
        rep["boat"] = boat_run(log)
    if any(grid.workdir(10).glob("*.tif")):
        log("10 m rasters:")
        rep["hd"] = {"overlap": overlap(log, 10), "soundings": soundings(log, 10), "vs_20m": cross_res(log)}
    (model.workdir() / "check-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    return rep
