"""SDB model: Sentinel-2 reflectance -> depth, trained and checked on ICESat-2 ATL24 (decision 0032).

Samples: every ATL24 bin (atl24.py) that falls on a 20 m reflectance pixel (refl.py), one sample per pixel and pass
(median of the pass's bins in the pixel). Target: depth below the mean sea surface, S0 - ortho_h, where S0 is the
tile's median of the per-pass sea-surface heights (ATL24 surface_h, EGM2008): single passes ride the tide (sd about
0.2 m between passes), their median over the mission is close to mean sea level.

Features: ln(B - N), ln(G - N), ln(R - N) with N the near-infrared band (sun glint and haze add the same amount to
every band; water returns almost nothing in the NIR), floored at FLOOR. A pixel is water when its NIR reflectance is
under N_LAND (deep water is dark in every band, so its NDWI is noise) or its NDWI (G - N) / (G + N) is at least
NDWI_MIN; anything else (land, mangrove, breaking surf, drying sand: bright in the NIR) gets depth 0.

Model: gradient-boosted trees (scikit-learn HistGradientBoostingRegressor, absolute-error loss), depth forced to
fall as green and red rise. One model per MGRS tile (its scenes, its water) where the tile has enough ATL24
(MIN_TRACKS tracks, MIN_SAMPLES samples); a pooled model of all tiles elsewhere.

Validation (fit): leave-one-track-out inside each tile for the tile models, leave-one-tile-out for the pooled model,
GEBCO 2026 at the same samples as the baseline. Criteria (set 2026-12-01 after the Cay Sal and Exuma pilots, before
the national run), on samples 1-10 m deep:
  pass       MAE <= 0.50 m, p90 <= 1.50 m, |bias| <= 0.30 m, and "true under 3 m, predicted over 5 m" <= 2 %
  near miss  MAE <= 0.60 m, p90 <= 1.80 m, |bias| <= 0.40 m, same 2 %: ships, flagged low confidence
  fail       anything else: the tile gets no depth layer and no routing depths
Depths are reported relative to mean sea level here; grid.py moves them to MLLW with the pack's tide stations.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .. import paths
from . import REGION, atl24, refl

NDWI_MIN = 0.3
N_LAND = 500.0                # reflectance x 10000
FLOOR = 3.0
MIN_TRACKS, MIN_SAMPLES = 3, 3000
POOL_PER_TILE = 40000
MAX_DEPTH = 25.0
BANDS_M = [(0, 1), (1, 2), (2, 3), (3, 5), (5, 8), (8, 12), (12, 20)]
PASS = {"mae": 0.50, "p90": 1.50, "bias": 0.30, "danger": 0.02}
NEAR = {"mae": 0.60, "p90": 1.80, "bias": 0.40, "danger": 0.02}
GBM = dict(max_iter=300, learning_rate=0.06, max_leaf_nodes=24, min_samples_leaf=100, l2_regularization=1.0,
           loss="absolute_error", monotonic_cst=[0, -1, -1], random_state=0)


def workdir() -> Path:
    return paths.work(REGION, "sdb")


def water(G, N):
    G = np.asarray(G, np.float32)
    N = np.asarray(N, np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (G > 0) & ((N < N_LAND) | ((G - N) / (G + N) >= NDWI_MIN))


def features(B, G, R, N) -> np.ndarray:
    n = np.asarray(N, np.float32)
    return np.stack([np.log(np.maximum(np.asarray(a, np.float32) - n, FLOOR)) for a in (B, G, R)], axis=-1)


def samples(code: str, bins=None):
    """Pixel-pass samples of one tile: columns y (m below mean sea surface), B G R N, lon lat, track date."""
    import pandas as pd
    import rasterio
    from pyproj import Transformer
    from rasterio.warp import transform_bounds
    with rasterio.open(refl.tile_path(code)) as ds:
        arr = ds.read([1, 2, 3, 4])
        tr, crs = ds.transform, ds.crs
        bb = transform_bounds(crs, 4326, *ds.bounds)
    a = bins if bins is not None else atl24.load(bb)
    a = a[(a.lon >= bb[0]) & (a.lon <= bb[2]) & (a.lat >= bb[1]) & (a.lat <= bb[3])]
    a = a.drop_duplicates(["track", "date", "beam", "k"])
    a = a[(a.n >= 5) & (a.sd < 0.6)]
    if not len(a):
        return pd.DataFrame(columns=["y", "B", "G", "R", "N", "lon", "lat", "track", "date"]), None
    x, y = Transformer.from_crs(4326, crs, always_xy=True).transform(a.lon.values, a.lat.values)
    c = np.floor((x - tr.c) / tr.a).astype(np.int64)
    r = np.floor((y - tr.f) / tr.e).astype(np.int64)
    ins = (c >= 0) & (c < arr.shape[2]) & (r >= 0) & (r < arr.shape[1])
    a, c, r = a[ins].copy(), c[ins], r[ins]
    for j, k in enumerate("BGRN"):
        a[k] = arr[j][r, c]
    a["pix"] = r * 100000 + c
    a = a[a.B > 0]
    if not len(a):
        return pd.DataFrame(columns=["y", "B", "G", "R", "N", "lon", "lat", "track", "date"]), None
    ps = a.groupby(["track", "date"]).surface_h.median()
    s0 = float(ps.median())
    a["y"] = s0 - a.ortho_h
    g = a.groupby(["pix", "track", "date"]).agg(y=("y", "median"), B=("B", "first"), G=("G", "first"),
                                                 R=("R", "first"), N=("N", "first"), lon=("lon", "median"),
                                                 lat=("lat", "median")).reset_index()
    g = g[(g.y > 0.0) & (g.y < MAX_DEPTH) & water(g.G.values, g.N.values)]
    return g, {"s0": round(s0, 3), "passes": int(len(ps)), "surface_sd": round(float(ps.std()), 3) if len(ps) > 1 else None}


def train(g):
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(**GBM).fit(features(g.B.values, g.G.values, g.R.values, g.N.values), g.y.values)


def predict(model, g) -> np.ndarray:
    return model.predict(features(g.B.values, g.G.values, g.R.values, g.N.values))


def metrics(pred: np.ndarray, y: np.ndarray) -> dict:
    """Error statistics, overall on 1-10 m (the range the criteria use) and per depth band."""
    def st(m):
        if m.sum() < 30:
            return None
        d = pred[m] - y[m]
        return {"n": int(m.sum()), "bias": round(float(np.median(d)), 3), "mae": round(float(np.median(np.abs(d))), 3),
                "rmse": round(float(np.sqrt(np.mean(d * d))), 3), "p90": round(float(np.percentile(np.abs(d), 90)), 3)}
    ok = np.isfinite(pred)
    out = {"1-10": st(ok & (y >= 1) & (y < 10)), "all": st(ok),
           "bands": {f"{lo}-{hi}": st(ok & (y >= lo) & (y < hi)) for lo, hi in BANDS_M}}
    sh = ok & (y < 3)
    out["danger"] = round(float(np.mean(pred[sh] > 5)), 4) if sh.sum() >= 30 else None
    out["n_shoal"] = int(sh.sum())
    return out


def verdict(m: dict) -> str:
    s = m.get("1-10")
    if not s:
        return "no-data"
    for name, lim in (("pass", PASS), ("near", NEAR)):
        if (s["mae"] <= lim["mae"] and s["p90"] <= lim["p90"] and abs(s["bias"]) <= lim["bias"]
                and (m["danger"] is None or m["danger"] <= lim["danger"])):
            return name
    return "fail"


def gebco_at(lon, lat) -> np.ndarray:
    import rasterio
    from scipy.ndimage import map_coordinates
    with rasterio.open(paths.raw("gebco") / "gebco_2026_bahamas_elev.tif") as e:
        ge, t = e.read(1).astype(np.float32), e.transform
    return -map_coordinates(ge, [(np.asarray(lat) - t.f) / t.e - 0.5, (np.asarray(lon) - t.c) / t.a - 0.5], order=1)


def fit(log=print) -> dict:
    """Train and validate; writes sdb/models.joblib and sdb/fit-report.json."""
    import joblib
    import pandas as pd
    codes = sorted(p.stem for p in refl.workdir().glob("*.tif") if not p.stem.endswith(".tmp"))
    bins = atl24.load()
    log(f"fit: {len(codes)} reflectance tiles, {len(bins):,} ATL24 bins")
    S, info = {}, {}
    for c in codes:
        g, meta = samples(c, bins)
        info[c] = {"samples": int(len(g)), "tracks": int(g.track.nunique()) if len(g) else 0, **(meta or {})}
        if len(g):
            S[c] = g.assign(tile=c)
    rng = np.random.default_rng(0)
    pool = pd.concat([g if len(g) <= POOL_PER_TILE else g.iloc[rng.choice(len(g), POOL_PER_TILE, replace=False)]
                      for g in S.values()], ignore_index=True)
    models, report = {}, {"criteria": {"pass": PASS, "near": NEAR, "range_m": [1, 10]}, "tiles": {}}
    for c in codes:
        row = info[c]
        g = S.get(c)
        if g is None:
            row["model"], row["verdict"] = "pooled", "no-data"
            report["tiles"][c] = row
            continue
        y = g.y.values
        row["gebco"] = metrics(gebco_at(g.lon.values, g.lat.values), y)
        # pooled model that has not seen this tile
        others = pool[pool.tile != c]
        pp = predict(train(others), g) if len(others) >= MIN_SAMPLES else np.full(len(g), np.nan)
        row["pooled_loto"] = metrics(pp, y)
        row["pooled_verdict"] = verdict(row["pooled_loto"])
        local_ok = row["tracks"] >= MIN_TRACKS and len(g) >= MIN_SAMPLES
        if local_ok:
            pl = np.full(len(g), np.nan)
            for tk in sorted(g.track.unique()):
                te = (g.track == tk).values
                if te.sum() < 30 or (~te).sum() < MIN_SAMPLES // 2:
                    continue
                pl[te] = predict(train(g[~te]), g[te])
            row["local_loto"] = metrics(pl, y)
            row["local_verdict"] = verdict(row["local_loto"])
        lv, pv = row.get("local_verdict", "no-data"), row["pooled_verdict"]
        rank = {"pass": 0, "near": 1, "fail": 2, "no-data": 3}
        if local_ok and rank[lv] <= rank[pv]:
            row["model"], row["verdict"] = "local", lv
            models[c] = train(g)
        else:
            row["model"], row["verdict"] = "pooled", pv
        report["tiles"][c] = row
        s = row.get("local_loto" if row["model"] == "local" else "pooled_loto", {}).get("1-10") or {}
        gb = (row["gebco"].get("1-10") or {})
        log(f"  {c}: {len(g):>7,} samples {row['tracks']:>2} tracks -> {row['model']:6s} {row['verdict']:7s} "
            f"MAE {s.get('mae')} p90 {s.get('p90')} bias {s.get('bias')} danger {row.get('local_loto' if row['model'] == 'local' else 'pooled_loto', {}).get('danger')}"
            f" | GEBCO MAE {gb.get('mae')} bias {gb.get('bias')}")
    models["pooled"] = train(pool)
    report["pooled_samples"] = int(len(pool))
    joblib.dump(models, workdir() / "models.joblib", compress=3)
    (workdir() / "fit-report.json").write_text(json.dumps(report, indent=1), encoding="utf-8", newline="\n")
    v = [r["verdict"] for r in report["tiles"].values()]
    log("fit: " + ", ".join(f"{k} {v.count(k)}" for k in ("pass", "near", "fail", "no-data")))
    return report
