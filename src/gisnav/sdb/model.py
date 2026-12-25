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

Validation (fit): leave-one-track-out inside each tile for the tile models, leave-one-tile-out for the pooled model
(pool samples inside the test tile's extent left out too: neighbouring MGRS tiles overlap), GEBCO 2026 at the same
samples as the baseline. Held-out predictions are kept in sdb/heldout.csv.gz.

Display criteria (set 2026-12-01 after the Cay Sal and Exuma pilots, before the national run), on samples 1-10 m deep;
"mae" in the reports is the MEDIAN absolute error and "bias" the median signed error (prediction minus truth):
  pass       mae <= 0.50 m, p90 <= 1.50 m, |bias| <= 0.30 m, and "true under 3 m, predicted over 5 m" <= 2 %
  near miss  mae <= 0.60 m, p90 <= 1.80 m, |bias| <= 0.40 m, same 2 %: ships, flagged low confidence
  fail       anything else: the tile gets no depth layer and no routing depths
A tile also needs MIN_EVAL samples from 2 tracks in that range, else it is no-data.

Routing gate (added 2026-12-01 after the red-team review, before the national run; a median estimate is too deep half
the time and a router seeks out exactly those cells). Routing cells come from a second model of the same form with
quantile loss (Q_ROUTE: the depth the water exceeds about 9 times in 10). A tile's cells are used for routing only if,
on held-out tracks, for every threshold d in ROUTE_D_M the share of samples predicted at least d whose true depth is
under d - ROUTE_TOL_M is at most ROUTE_FALSE_OPEN, and the tile has ROUTE_MIN_SHOAL samples 0.5-3 m deep from 3 tracks.
Pixels whose features lie outside the range the tile's model was trained on are never used for routing.
Depths are reported relative to mean sea level here; grid.py moves them to MLLW with the pack's tide stations.

10 m run (`fit(res=10)`, owner request of 2026-12-01): the same samples, model, validation and criteria on the 10 m
reflectance of the region's 10 m tiles (rules.sdb.tiles_10m; bahamas refl.P10M); its pooled model is the pool of those tiles at 10 m. Written beside
the 20 m run as models-10m.joblib, fit-report-10m.json and heldout-10m.csv.gz. grid.py decides which run a tile uses.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .. import paths
from . import atl24, refl, region, settings

NDWI_MIN = 0.3
N_LAND = 500.0                # reflectance x 10000
FLOOR = 3.0
MIN_TRACKS, MIN_SAMPLES = 3, 3000
POOL_PER_TILE = 40000
MIN_EVAL = 300
MAX_DEPTH = 25.0
Q_ROUTE = 0.10
ROUTE_D_M = (1.0, 1.5, 2.0, 2.5, 3.0)
ROUTE_TOL_M = 0.3
ROUTE_FALSE_OPEN = 0.02
ROUTE_MIN_SHOAL = 300
BANDS_M = [(0, 1), (1, 2), (2, 3), (3, 5), (5, 8), (8, 12), (12, 20)]
PASS = {"mae": 0.50, "p90": 1.50, "bias": 0.30, "danger": 0.02}
NEAR = {"mae": 0.60, "p90": 1.80, "bias": 0.40, "danger": 0.02}
GBM = dict(max_iter=300, learning_rate=0.06, max_leaf_nodes=24, min_samples_leaf=100, l2_regularization=1.0,
           loss="absolute_error", monotonic_cst=[0, -1, -1], random_state=0)


def workdir() -> Path:
    return paths.work(region(), "sdb")


def run_file(name: str, res: int = 20) -> Path:
    """models.joblib, fit-report.json, heldout.csv.gz of the 20 m run; the 10 m run adds -10m to the stem."""
    stem, _, ext = name.partition(".")
    return workdir() / (name if res == 20 else f"{stem}-{res}m.{ext}")


def water(G, N):
    G = np.asarray(G, np.float32)
    N = np.asarray(N, np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (G > 0) & ((N < N_LAND) | ((G - N) / (G + N) >= NDWI_MIN))


def features(B, G, R, N) -> np.ndarray:
    n = np.asarray(N, np.float32)
    return np.stack([np.log(np.maximum(np.asarray(a, np.float32) - n, FLOOR)) for a in (B, G, R)], axis=-1)


def samples(code: str, bins=None, res: int = 20, drop=(), full: bool = False):
    """Pixel-pass samples of one tile: columns y (m below mean sea surface), B G R N, lon lat, track date.
    drop: [(track, date)] passes left out of this tile (decision 0058, passes.dropped). full: return every row with
    `keep` (in the fit) and `held` (in the fit before any pass was dropped or added: pool_part draws from these)."""
    import pandas as pd
    import rasterio
    from pyproj import Transformer
    from rasterio.warp import transform_bounds
    with rasterio.open(refl.tile_path(code, res)) as ds:
        arr = ds.read([1, 2, 3, 4, 5])
        tr, crs = ds.transform, ds.crs
        bb = transform_bounds(crs, 4326, *ds.bounds)
    a = bins if bins is not None else atl24.load(bb)
    a = a[(a.lon >= bb[0]) & (a.lon <= bb[2]) & (a.lat >= bb[1]) & (a.lat <= bb[3])]
    a = a.drop_duplicates(["track", "date", "beam", "k"])
    a = a[(a.n >= 5) & (a.sd < 0.6)]
    if not len(a):
        return pd.DataFrame(columns=["y", "B", "G", "R", "N", "nsc", "lon", "lat", "track", "date"]), None
    x, y = Transformer.from_crs(4326, crs, always_xy=True).transform(a.lon.values, a.lat.values)
    c = np.floor((x - tr.c) / tr.a).astype(np.int64)
    r = np.floor((y - tr.f) / tr.e).astype(np.int64)
    ins = (c >= 0) & (c < arr.shape[2]) & (r >= 0) & (r < arr.shape[1])
    a, c, r = a[ins].copy(), c[ins], r[ins]
    for j, k in enumerate(["B", "G", "R", "N", "nsc"]):
        a[k] = arr[j][r, c]
    a["pix"] = r * 100000 + c
    a = a[a.B > 0]
    if not len(a):
        return pd.DataFrame(columns=["y", "B", "G", "R", "N", "nsc", "lon", "lat", "track", "date"]), None
    if "extra" not in a:
        a["extra"] = False
    a["dropped"] = [(int(t), d) in set(drop) for t, d in zip(a.track, a.date)] if len(drop) else False
    ps = a[~a.dropped.astype(bool)].groupby(["track", "date"]).surface_h.median()
    if not len(ps):
        return pd.DataFrame(columns=["y", "B", "G", "R", "N", "nsc", "lon", "lat", "track", "date"]), None
    s0 = float(ps.median())
    p0 = a[~a.extra.astype(bool)].groupby(["track", "date"]).surface_h.median()
    a["y"], a["y0"] = s0 - a.ortho_h, (float(p0.median()) if len(p0) else s0) - a.ortho_h
    g = a.groupby(["pix", "track", "date"]).agg(y=("y", "median"), y0=("y0", "median"), extra=("extra", "first"),
                                                 dropped=("dropped", "first"), B=("B", "first"), G=("G", "first"),
                                                 R=("R", "first"), N=("N", "first"), nsc=("nsc", "first"),
                                                 lon=("lon", "median"),
                                                 lat=("lat", "median")).reset_index()
    w = water(g.G.values, g.N.values)
    g["keep"] = ~g.dropped.astype(bool) & (g.y > 0.0) & (g.y < MAX_DEPTH) & w
    g["held"] = ~g.extra.astype(bool) & (g.y0 > 0.0) & (g.y0 < MAX_DEPTH) & w
    g = g[g.keep | g.held] if full else g[g.keep]
    g = g.drop(columns=["y0", "dropped"] + ([] if full else ["extra", "keep", "held"]))
    return g, {"s0": round(s0, 3), "passes": int(len(ps)), "surface_sd": round(float(ps.std()), 3) if len(ps) > 1 else None}


def pool_part(g, rng):
    """One tile's share of the pooled samples (at most POOL_PER_TILE): the draw is made over the rows the fit held before any
    pass was dropped or added, so a change in one tile does not reshuffle the draws of the tiles after it; the dropped
    rows then leave. Dates added for a tile stay in that tile's own fit and never enter the pooled sample."""
    h = g[g.held]
    part = h if len(h) <= POOL_PER_TILE else h.iloc[rng.choice(len(h), POOL_PER_TILE, replace=False)]
    return part[part.keep]


def _part_key(g, others) -> str:
    """Fingerprint of one tile's fit inputs: a finished tile is taken from fit-parts/ on a rerun."""
    import hashlib
    k = hashlib.sha1(repr((GBM, Q_ROUTE, sorted(PASS.items()))).encode())
    for d in (g, others):
        for c in ("y", "B", "G", "R", "N", "track"):
            k.update(np.ascontiguousarray(d[c].to_numpy(np.float64)).tobytes())
    return k.hexdigest()


def train(g, quantile: float | None = None):
    """Median model, or with `quantile` the model of that depth quantile (routing)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    kw = dict(GBM, loss="quantile", quantile=quantile) if quantile is not None else GBM
    return HistGradientBoostingRegressor(**kw).fit(features(g.B.values, g.G.values, g.R.values, g.N.values), g.y.values)


def predict(model, g) -> np.ndarray:
    return model.predict(features(g.B.values, g.G.values, g.R.values, g.N.values))


def feature_range(g) -> list[list[float]]:
    """[lo, hi] per feature: the 0.5-99.5 % span of the training samples, widened by 0.1 (10 % in reflectance)."""
    f = features(g.B.values, g.G.values, g.R.values, g.N.values)
    return [[float(np.percentile(f[:, i], 0.5)) - 0.1, float(np.percentile(f[:, i], 99.5)) + 0.1] for i in range(3)]


def in_range(f: np.ndarray, rng) -> np.ndarray:
    r = np.asarray(rng, np.float32)
    return ((f >= r[:, 0]) & (f <= r[:, 1])).all(axis=-1)


def metrics(pred: np.ndarray, y: np.ndarray) -> dict:
    """Error statistics, overall on 1-10 m (the range the criteria use) and per depth band. mae = median absolute
    error, bias = median signed error (prediction minus truth), mean_abs = mean absolute error."""
    def st(m):
        if m.sum() < 30:
            return None
        d = pred[m] - y[m]
        return {"n": int(m.sum()), "bias": round(float(np.median(d)), 3), "mae": round(float(np.median(np.abs(d))), 3),
                "mean_abs": round(float(np.mean(np.abs(d))), 3),
                "rmse": round(float(np.sqrt(np.mean(d * d))), 3), "p90": round(float(np.percentile(np.abs(d), 90)), 3),
                "p95_deep": round(float(np.percentile(d, 95)), 3)}
    ok = np.isfinite(pred)
    out = {"1-10": st(ok & (y >= 1) & (y < 10)), "all": st(ok),
           "bands": {f"{lo}-{hi}": st(ok & (y >= lo) & (y < hi)) for lo, hi in BANDS_M}}
    sh = ok & (y < 3)
    out["danger"] = round(float(np.mean(pred[sh] > 5)), 4) if sh.sum() >= 30 else None
    out["n_shoal"] = int(sh.sum())
    s2 = ok & (y >= 0.5) & (y < 3)
    if s2.sum() >= 30:                                   # one-sided: how often shoal water is shown too deep
        d = pred[s2] - y[s2]
        out["shoal_over_0.5"] = round(float(np.mean(d > 0.5)), 4)
        out["shoal_over_1.0"] = round(float(np.mean(d > 1.0)), 4)
    return out


def verdict(m: dict, tracks: int = 99) -> str:
    s = m.get("1-10")
    if not s or s["n"] < MIN_EVAL or tracks < 2:
        return "no-data"
    for name, lim in (("pass", PASS), ("near", NEAR)):
        if (s["mae"] <= lim["mae"] and s["p90"] <= lim["p90"] and abs(s["bias"]) <= lim["bias"]
                and (m["danger"] is None or m["danger"] <= lim["danger"])):
            return name
    return "fail"


def route_gate(q: np.ndarray, y: np.ndarray, track: np.ndarray) -> dict:
    """False-open rates of the routing (quantile) prediction on held-out samples, and the gate verdict."""
    ok = np.isfinite(q)
    sh = ok & (y >= 0.5) & (y < 3)
    out = {"n_shoal": int(sh.sum()), "shoal_tracks": int(len(np.unique(track[sh]))), "false_open": {}}
    good = out["n_shoal"] >= ROUTE_MIN_SHOAL and out["shoal_tracks"] >= 3
    for d in ROUTE_D_M:
        op = ok & (q >= d)
        fo = float(np.mean(y[op] < d - ROUTE_TOL_M)) if op.sum() >= 100 else None
        out["false_open"][str(d)] = None if fo is None else round(fo, 4)
        good = good and fo is not None and fo <= ROUTE_FALSE_OPEN
    if sh.any():
        out["under_share"] = round(float(np.mean(q[sh] <= y[sh])), 3)     # routing value at or under the truth
    out["ok"] = bool(good)
    return out


def gebco_at(lon, lat) -> np.ndarray:
    """GEBCO depth (m, positive down) at the points: the fit report's baseline. NaN everywhere for a region without a
    GEBCO grid (rules.sdb.gebco null); metrics() then reports none."""
    import rasterio
    from scipy.ndimage import map_coordinates
    name = settings().gebco
    if not name:
        return np.full(np.shape(lon), np.nan, np.float32)
    with rasterio.open(paths.raw("gebco") / name) as e:
        ge, t = e.read(1).astype(np.float32), e.transform
    return -map_coordinates(ge, [(np.asarray(lat) - t.f) / t.e - 0.5, (np.asarray(lon) - t.c) / t.a - 0.5], order=1)


def _extent(g) -> tuple[float, float, float, float]:
    return float(g.lon.min()), float(g.lat.min()), float(g.lon.max()), float(g.lat.max())


def fit(log=print, res: int = 20) -> dict:
    """Train and validate; writes sdb/models.joblib, sdb/fit-report.json and sdb/heldout.csv.gz (run_file)."""
    import joblib
    import pandas as pd
    codes = sorted(p.stem for p in refl.workdir(res).glob("*.tif") if not p.stem.endswith(".tmp"))
    from . import passes
    added = settings().added_dates
    bins = atl24.load(extra=bool(added))
    base = bins[~bins.extra] if added else bins
    out_of = passes.dropped()
    log(f"fit: {len(codes)} reflectance tiles at {res} m, {len(bins):,} ATL24 bins, passes left out: {out_of or 'none'}")
    S, info, pool = {}, {}, []
    rng = np.random.default_rng(0)
    for c in codes:
        f, meta = samples(c, bins if c in added else base, res, out_of.get(c, ()), full=True)
        g = f[f.keep] if len(f) else f
        info[c] = {"samples": int(len(g)), "tracks": int(g.track.nunique()) if len(g) else 0, **(meta or {})}
        if c in out_of:
            info[c]["dropped_passes"] = [f"{t}:{d}" for t, d in out_of[c]]
        if c in added:                                  # the shared sample keeps the tile as it is without the added dates
            f, _ = samples(c, base, res, out_of.get(c, ()), full=True)
        if len(f):
            pool.append(pool_part(f, rng).assign(tile=c))
        if len(g):
            S[c] = g.assign(tile=c)
    pool = pd.concat(pool, ignore_index=True)
    models, held = {}, []
    parts = workdir() / f"fit-parts-{res}m"             # finished tiles, so a run cut short goes on where it stopped
    parts.mkdir(exist_ok=True)
    report = {"res_m": res, "criteria": {"pass": PASS, "near": NEAR, "range_m": [1, 10], "min_eval": MIN_EVAL,
                           "route": {"quantile": Q_ROUTE, "d_m": ROUTE_D_M, "tol_m": ROUTE_TOL_M,
                                     "false_open": ROUTE_FALSE_OPEN, "min_shoal": ROUTE_MIN_SHOAL}}, "tiles": {}}
    rank = {"pass": 0, "near": 1, "fail": 2, "no-data": 3}
    for c in codes:
        row = info[c]
        g = S.get(c)
        if g is None:
            row["model"], row["verdict"], row["routing"] = "pooled", "no-data", False
            report["tiles"][c] = row
            continue
        y, tk = g.y.values, g.track.values
        x0, y0, x1, y1 = _extent(g)
        others = pool[(pool.tile != c) & ~((pool.lon >= x0) & (pool.lon <= x1) & (pool.lat >= y0) & (pool.lat <= y1))]
        key, pf = _part_key(g, others), parts / f"{c}.joblib"
        if pf.exists():
            old = joblib.load(pf)
            if old["key"] == key:
                report["tiles"][c] = old["row"]
                held.append(old["held"])
                if old["models"]:
                    models[c] = old["models"]
                log(f"  {c}: from fit-parts, {old['row']['model']} {old['row']['verdict']}")
                continue
        row["gebco"] = metrics(gebco_at(g.lon.values, g.lat.values), y)
        # pooled models (others) that have seen neither this tile nor any sample inside its extent (tiles overlap)
        if len(others) >= MIN_SAMPLES:
            pp, pq = predict(train(others), g), predict(train(others, Q_ROUTE), g)
        else:
            pp = pq = np.full(len(g), np.nan)
        row["pooled_loto"] = metrics(pp, y)
        row["pooled_verdict"] = verdict(row["pooled_loto"], row["tracks"])
        local_ok = row["tracks"] >= MIN_TRACKS and len(g) >= MIN_SAMPLES
        pl = ql = np.full(len(g), np.nan)
        if local_ok:
            pl, ql = pl.copy(), ql.copy()
            for t in sorted(g.track.unique()):
                te = (tk == t)
                if te.sum() < 30 or (~te).sum() < MIN_SAMPLES // 2:
                    continue
                pl[te] = predict(train(g[~te]), g[te])
                ql[te] = predict(train(g[~te], Q_ROUTE), g[te])
            row["local_loto"] = metrics(pl, y)
            row["local_verdict"] = verdict(row["local_loto"], row["tracks"])
        lv, pv = row.get("local_verdict", "no-data"), row["pooled_verdict"]
        if local_ok and rank[lv] <= rank[pv]:
            row["model"], row["verdict"], hp, hq = "local", lv, pl, ql
            models[c] = {"median": train(g), "route": train(g, Q_ROUTE), "range": feature_range(g)}
        else:
            row["model"], row["verdict"], hp, hq = "pooled", pv, pp, pq
        row["route_gate"] = route_gate(hq, y, tk)
        row["routing"] = bool(row["verdict"] in ("pass", "near") and row["route_gate"]["ok"])
        row["by_scene_count"] = {str(int(n)): metrics(hp[g.nsc.values == n], y[g.nsc.values == n])["all"]
                                 for n in sorted(g.nsc.unique()) if (g.nsc.values == n).sum() >= 200}
        held.append(g[["tile", "track", "date", "lon", "lat", "y", "nsc"]].assign(pred=hp, q=hq, model=row["model"]))
        report["tiles"][c] = row
        tmp = pf.with_suffix(".tmp")
        joblib.dump({"key": key, "row": row, "held": held[-1], "models": models.get(c)}, tmp, compress=3)
        tmp.replace(pf)
        s = row.get("local_loto" if row["model"] == "local" else "pooled_loto", {})
        s1, gb = s.get("1-10") or {}, (row["gebco"].get("1-10") or {})
        log(f"  {c}: {len(g):>7,} smp {row['tracks']:>2} trk -> {row['model']:6s} {row['verdict']:7s} "
            f"mae {s1.get('mae')} p90 {s1.get('p90')} bias {s1.get('bias')} danger {s.get('danger')} "
            f"shoal>0.5 {s.get('shoal_over_0.5')} | route {'yes' if row['routing'] else 'no '} "
            f"fo {list(row['route_gate']['false_open'].values())} | GEBCO mae {gb.get('mae')} bias {gb.get('bias')}")
    models["pooled"] = {"median": train(pool), "route": train(pool, Q_ROUTE), "range": feature_range(pool)}
    # the monotone constraint under absolute-error and quantile loss, checked on the fitted pooled models
    f = features(pool.B.values, pool.G.values, pool.R.values, pool.N.values)[:20000]
    report["monotone_violations"] = {k: int((models["pooled"][k].predict(f + np.array([0, 0.05, 0], np.float32))
                                             > models["pooled"][k].predict(f) + 1e-6).sum()) for k in ("median", "route")}
    report["pooled_samples"] = int(len(pool))
    joblib.dump(models, run_file("models.joblib", res), compress=3)
    run_file("fit-report.json", res).write_text(json.dumps(report, indent=1), encoding="utf-8", newline="\n")
    pd.concat(held, ignore_index=True).round(4).to_csv(run_file("heldout.csv.gz", res), index=False)
    v = [r["verdict"] for r in report["tiles"].values()]
    log("fit: " + ", ".join(f"{k} {v.count(k)}" for k in ("pass", "near", "fail", "no-data"))
        + f"; routing in {sum(r['routing'] for r in report['tiles'].values())} tiles; monotone violations "
        + str(report["monotone_violations"]))
    return report


# ---------------------------------------------------------------- decision 0050: the estimate as the routing depth

EST_RANGE_M = (1.0, 3.0)        # 0050 item 3: estimate depths the false-open rate is measured on
FT_M = 0.3048


def estimate_gate_path(res: int = 20) -> Path:
    """out/sdb/estimate-false-open-{res}m.json for the Bahamas (the file decision 0050 cites), other regions
    estimate-false-open-<region>-{res}m.json, so one region's run never overwrites another's evidence."""
    r = region()
    tag = "" if r == "bahamas" else f"{r}-"
    return paths.REPO / "out" / "sdb" / f"estimate-false-open-{tag}{res}m.json"


def estimate_false_open(res: int = 20, open_ft: float = 1.0, flag_ft: float = 1.5) -> dict:
    """Per tile, on the held-out samples (heldout.csv.gz: leave-one-track-out for tile models, leave-one-tile-out for
    the pooled one), the false-open rate of the displayed estimate (the median model) as the router uses it since
    decision 0050: among samples whose estimate lies in EST_RANGE_M, the share whose true depth is more than open_ft
    shoaler than the estimate (the open margin fails) and more than flag_ft shoaler (even the flag margin fails).
    Also the 0032 gate's form on the estimate less open_ft (for each ROUTE_D_M threshold d, samples with estimate -
    open_ft >= d, share truly under d - ROUTE_TOL_M; the largest), beside the gate's own routing-model value.
    Held-out estimates are the tile's (or pool's) model alone: the shipped raster takes the shoaler of the tile and
    the national pool and a 3 x 3 median despeckle, so these rates lean to the unsafe side."""
    import pandas as pd
    rep = json.loads(run_file("fit-report.json", res).read_text(encoding="utf-8"))["tiles"]
    h = pd.read_csv(run_file("heldout.csv.gz", res), usecols=["tile", "track", "y", "pred"])
    h = h[np.isfinite(h["pred"])]
    lo, hi = EST_RANGE_M
    a, b = open_ft * FT_M, flag_ft * FT_M
    rows = {}
    for code, g in h.groupby("tile"):
        r = rep.get(code, {})
        m = (g["pred"] >= lo) & (g["pred"] <= hi)
        y, p = g["y"].to_numpy(), g["pred"].to_numpy()
        gate = []
        for d in ROUTE_D_M:
            op = p - a >= d
            if op.sum() >= 100:
                gate.append(float(np.mean(y[op] < d - ROUTE_TOL_M)))
        fo = r.get("route_gate", {}).get("false_open", {})
        rows[code] = {"verdict": r.get("verdict"), "routing": bool(r.get("routing")), "model": r.get("model"),
                      "n": int(m.sum()), "tracks": int(g.loc[m, "track"].nunique()),
                      "false_open_1ft": round(float(np.mean(y[m] < p[m] - a)), 4) if m.sum() >= 100 else None,
                      "false_open_1_5ft": round(float(np.mean(y[m] < p[m] - b)), 4) if m.sum() >= 100 else None,
                      "gate_form_max": round(max(gate), 4) if gate else None,
                      "routing_model_gate_max": max([v for v in fo.values() if v is not None], default=None)}
    used = [r for r in rows.values() if r["routing"] and r["false_open_1ft"] is not None]
    med = float(np.median([r["false_open_1ft"] for r in used])) if used else None
    for r in rows.values():
        r["far_worse"] = bool(med is not None and r["routing"] and r["false_open_1ft"] is not None
                              and r["false_open_1ft"] >= max(2 * med, med + 0.05))
    allm = h[(h["pred"] >= lo) & (h["pred"] <= hi) & h["tile"].isin([c for c, r in rows.items() if r["routing"]])]
    out = {"res_m": res, "range_m": list(EST_RANGE_M), "open_ft": open_ft, "flag_ft": flag_ft,
           "routing_tiles": len(used), "median_tile_false_open_1ft": med,
           "all_routing_samples": {"n": int(len(allm)),
                                   "false_open_1ft": round(float(np.mean(allm.y < allm.pred - a)), 4) if len(allm) else None,
                                   "false_open_1_5ft": round(float(np.mean(allm.y < allm.pred - b)), 4) if len(allm) else None},
           "tiles": rows}
    o = estimate_gate_path(res)
    o.parent.mkdir(parents=True, exist_ok=True)
    o.write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    return out

