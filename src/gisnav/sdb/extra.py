"""Outside depth grids as extra inputs of the satellite depth model (decision 0059, PROPOSED).

A depth grid made by someone else is never copied into the pack and never drawn. It is one more number per pixel, beside the
three reflectances, from which the trees learn against the same ICESat-2 laser depths. Reasons: used alone each of these grids is worse than our
own depths or closes water the owner has vouched for; as an input it lowers the error (research note 2026-12-25-bahamas-tcarta.md).

SOURCES names the grids (files under GISNAV_DATA, never in the repo). `raster` puts one on a tile's own pixels: bilinear, rounded to
0.1 m (STEP_M), NaN where the grid has no value. It adds no detail finer than its own cells: detail comes from the reflectance.

Levels. A pixel uses the richest model whose inputs all exist there and lie inside the range that model was trained on: for inputs (a, b)
the levels are (a, b), then (a,), then today's model without extra input. Each level is a tile model where the tile has the laser for
it (model.MIN_TRACKS, MIN_SAMPLES) and always a shared model, and as in grid.py the shallower of the two counts.

Ramp. Below rules.sdb.extra_ramp_m[0] (today's estimate, m under mean sea level) today's depth stands; from extra_ramp_m[1] on
the new one; between them a straight blend. An empty list: the new one everywhere.

    python -m gisnav.sdb extra --res 20|10      # fit all levels and score them (resumable: sdb/extra/parts-*), 4 processes
Then rules.sdb.extra_inputs says which grids `grid` uses.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .. import paths
from . import model, refl, settings

STEP_M = 0.1
RANGE_PAD_M = 0.5
FOLD_TILES = 4                      # tiles left out together when the shared model is tested
_T100 = "SDB_Bahamas_S2100m_2017_2021_GCS4326_WGS84_TCarta22018.tif"
# name: file under GISNAV_DATA, value that means no data, valid range (m, positive down)
SOURCES = {
    "tcarta": (f"work/bahamas/tcarta/raw/pkg100/x/commondata/raster_data/{_T100}", None, (-5.0, 40.0)),
    "thomas": ("work/bahamas/sources-review-1078/ext/thomas-andros/med.tif", 0.0, (0.05, 40.0)),
}


def path(name: str) -> Path:
    return paths.DATA / SOURCES[name][0]


def raster(name: str, transform, crs, shape) -> np.ndarray:
    """float32 (h, w): the grid on the given pixels, m positive down, steps of STEP_M; NaN = no value."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject
    f, (lo, hi) = path(name), SOURCES[name][2]
    out = np.full(shape, np.nan, np.float32)
    with rasterio.open(f) as ds:
        nd = SOURCES[name][1] if SOURCES[name][1] is not None else ds.nodata
        # shape and transform of the tile: read only the part of the grid it touches (reproject clips by itself)
        reproject(rasterio.band(ds, 1), out, dst_transform=transform, dst_crs=crs, src_nodata=nd, dst_nodata=np.nan,
                  resampling=Resampling.bilinear)
    with np.errstate(invalid="ignore"):
        out[~((out >= lo) & (out <= hi))] = np.nan
    return (np.rint(out / STEP_M) * STEP_M).astype(np.float32)


def levels(inputs) -> list[tuple]:
    """Richest first: (a, b), (a,), ()."""
    return [tuple(inputs[:k]) for k in range(len(inputs), -1, -1)]


def columns(g, names) -> np.ndarray:
    f = model.features(g.B.values, g.G.values, g.R.values, g.N.values)
    return np.column_stack([f] + [g[n].values.astype(np.float32) for n in names])


def train(g, names, quantile: float | None = None):
    from sklearn.ensemble import HistGradientBoostingRegressor
    kw = dict(model.GBM, monotonic_cst=list(model.GBM["monotonic_cst"]) + [1] * len(names))
    if quantile is not None:
        kw.update(loss="quantile", quantile=quantile)
    return HistGradientBoostingRegressor(**kw).fit(columns(g, names), g.y.values)


def input_range(g, names) -> list[list[float]]:
    r = model.feature_range(g)
    for n in names:
        a, b = np.percentile(g[n].values, [0.5, 99.5])
        r.append([float(a) - RANGE_PAD_M, float(b) + RANGE_PAD_M])
    return r


def usable(x: np.ndarray, rng) -> np.ndarray:
    """Rows whose extra inputs exist and lie in the trained range (columns from the 4th on)."""
    if x.shape[1] == 3:
        return np.ones(len(x), bool)
    r = np.asarray(rng, np.float32)[3:]
    with np.errstate(invalid="ignore"):
        return ((x[:, 3:] >= r[:, 0]) & (x[:, 3:] <= r[:, 1])).all(axis=1)


def blend(base: np.ndarray, new: np.ndarray, by: np.ndarray, ramp) -> np.ndarray:
    """base where `by` (today's estimate, m) is at most ramp[0], new from ramp[1] on, linear between; ramp empty: new."""
    if not ramp:
        return new
    w = np.clip((by - ramp[0]) / (ramp[1] - ramp[0]), 0.0, 1.0)
    return base + (new - base) * w


# ---------------------------------------------------------------- fit and score

def workdir() -> Path:
    p = model.workdir() / "extra"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _name(names) -> str:
    return "+".join(names) or "base"


def _dump(obj, f: Path) -> None:
    import joblib
    tmp = f.with_suffix(".tmp")
    joblib.dump(obj, tmp, compress=3)
    tmp.replace(f)


def folds(codes, extents) -> list[list[str]]:
    """Groups of FOLD_TILES tiles, spread out: every n-th tile from west to east. The shared model of a group sees no sample
    inside any of its tiles' extents."""
    order = sorted(codes, key=lambda c: (extents[c][0], extents[c][1]))
    n = -(-len(order) // FOLD_TILES)
    return [order[i::n] for i in range(n)]


def _has(g, names):
    k = np.ones(len(g), bool)
    for n in names:
        k &= np.isfinite(g[n].values)
    return g[k]


def _pool_job(pool_f, out: Path, names, group, ext) -> str:
    """The shared model of one level without a group of tiles (group empty: the final one)."""
    import joblib
    if out.exists():
        return f"{out.name}: there"
    p = _has(joblib.load(pool_f), names)
    k = ~p.tile.isin(group)
    for c in group:
        x0, y0, x1, y1 = ext[c]
        k &= ~((p.lon >= x0) & (p.lon <= x1) & (p.lat >= y0) & (p.lat <= y1))
    p = p[k]
    _dump({"median": train(p, names), "route": train(p, names, model.Q_ROUTE), "range": input_range(p, names)}, out)
    return f"{out.name}: {len(p):,} samples"


def _tile_job(g_f, out: Path, names) -> str:
    """One tile, one level: held-out predictions track by track, and the final tile model."""
    import joblib
    if out.exists():
        return f"{out.name}: there"
    g0 = joblib.load(g_f)
    g = _has(g0, names)
    res = {"index": g.index.values, "pred": np.full(len(g), np.nan), "q": np.full(len(g), np.nan), "models": None}
    if g.track.nunique() >= model.MIN_TRACKS and len(g) >= model.MIN_SAMPLES:
        x = columns(g, names)
        for t in sorted(g.track.unique()):
            te = (g.track == t).values
            if te.sum() < 30 or (~te).sum() < model.MIN_SAMPLES // 2:
                continue
            a = g[~te]
            ok = usable(x[te], input_range(a, names))
            i = np.flatnonzero(te)[ok]
            if len(i):
                res["pred"][i] = train(a, names).predict(x[i])
                res["q"][i] = train(a, names, model.Q_ROUTE).predict(x[i])
        res["models"] = {"median": train(g, names), "route": train(g, names, model.Q_ROUTE), "range": input_range(g, names)}
    _dump(res, out)
    return f"{out.name}: {len(g):,} samples"


def fit(res: int = 20, inputs=tuple(SOURCES), workers: int = 4, log=print) -> None:
    """All levels of `inputs`: tile models with held-out predictions, shared models with held-out tile groups. The 10 m run
    uses the 20 m run's shared models (as grid.build does)."""
    import joblib
    from joblib import Parallel, delayed
    parts = workdir() / f"parts-{res}m"
    parts.mkdir(exist_ok=True)
    codes = sorted(p.stem for p in refl.workdir(res).glob("*.tif") if not p.stem.endswith(".tmp"))
    if not (parts / "pool.joblib").exists():
        S, _, pool = model.gather(codes, res, log, extra=inputs)
        for c, g in S.items():
            _dump(g, parts / f"samples-{c}.joblib")
        _dump(pool, parts / "pool.joblib")
    have = sorted((p.stem[8:] for p in parts.glob("samples-*.joblib")),
                  key=lambda c: -(parts / f"samples-{c}.joblib").stat().st_size)
    jobs = [delayed(_tile_job)(parts / f"samples-{c}.joblib", parts / f"tile-{_name(n)}-{c}.joblib", n)
            for c in have for n in levels(inputs)]
    if res == 20:
        ext = {c: model._extent(joblib.load(parts / f"samples-{c}.joblib")) for c in have}
        gr = folds(have, ext)
        (parts / "folds.json").write_text(json.dumps(gr), encoding="utf-8")
        jobs = [delayed(_pool_job)(parts / "pool.joblib", parts / f"pool-{_name(n)}-{i}.joblib", n, g, ext)
                for n in levels(inputs) for i, g in enumerate(gr + [[]])] + jobs
    for i, r in enumerate(Parallel(workers, return_as="generator_unordered")(jobs)):
        log(f"  {i + 1}/{len(jobs)} {r}")


def heldout(res: int = 20, inputs=tuple(SOURCES), log=print):
    """One row per laser sample with, per level, the shipped form of both models: the shallower of the tile model (track held
    out) and the shared model (tile held out). Columns m_<level> (median) and q_<level> (routing), local_<level> alone."""
    import joblib
    import pandas as pd
    parts, p20 = workdir() / f"parts-{res}m", workdir() / "parts-20m"
    gr = json.loads((p20 / "folds.json").read_text(encoding="utf-8"))
    today = {c: r["model"] for c, r in
             json.loads(model.run_file("fit-report.json", res).read_text(encoding="utf-8"))["tiles"].items()}
    out = []
    for c in sorted(p.stem[8:] for p in parts.glob("samples-*.joblib")):
        g = joblib.load(parts / f"samples-{c}.joblib")
        i = next(k for k, t in enumerate(gr) if c in t)
        for n in levels(inputs):
            nm = _name(n)
            t, s = joblib.load(parts / f"tile-{nm}-{c}.joblib"), joblib.load(p20 / f"pool-{nm}-{i}.joblib")
            x = columns(g, n)
            ok = usable(x, s["range"]) & np.isfinite(x).all(axis=1)
            for col, key, src in (("m", "median", "pred"), ("q", "route", "q")):
                v = np.full(len(g), np.nan)
                if ok.any():
                    v[ok] = s[key].predict(x[ok])
                lo = pd.Series(t[src], index=t["index"]).reindex(g.index).values
                # a tile model exists: the shallower of the two, none without both. Today's depth: as grid.build has it
                if t["models"] is not None and (n or today.get(c) == "local"):
                    v = np.minimum(v, lo)
                g[f"{col}_{nm}"], g[f"local_{col}_{nm}"] = v, lo
        out.append(g.drop(columns=["pix"], errors="ignore"))
        log(f"  {c}: {len(g):,}")
    h = pd.concat(out, ignore_index=True)
    joblib.dump(h, workdir() / f"heldout-{res}m.joblib", compress=3)
    return h


def combine(h, inputs, ramp=(), col: str = "m") -> np.ndarray:
    """The depth a pixel would get from `inputs`: the richest level that has one, blended by the ramp over today's estimate."""
    v = h[f"{col}_base"].values.astype(float).copy()
    for n in reversed(levels(inputs)[:-1]):
        x = h[f"{col}_{_name(n)}"].values
        v = np.where(np.isfinite(x), x, v)
    return blend(h[f"{col}_base"].values, v, h["m_base"].values, ramp)


# ---------------------------------------------------------------- what grid.py uses

def bundle(code: str, res: int = 20) -> dict | None:
    """The fitted levels of a tile for grid._predict_extra; None without rules.sdb.extra_inputs or for a tile kept as it is
    (rules.sdb.extra_keep: it would lose its verdict or its routing gate)."""
    import joblib
    s = settings()
    if not s.extra_inputs or code in s.extra_keep:
        return None
    parts, p20 = workdir() / f"parts-{res}m", workdir() / "parts-20m"
    last = len(json.loads((p20 / "folds.json").read_text(encoding="utf-8")))       # the shared model of all tiles
    lv = []
    for n in levels(s.extra_inputs)[:-1]:
        f = parts / f"tile-{_name(n)}-{code}.joblib"
        t = joblib.load(f)["models"] if f.exists() else None
        lv.append({"inputs": n, "tile": t, "pooled": joblib.load(p20 / f"pool-{_name(n)}-{last}.joblib")})
    return {"inputs": tuple(s.extra_inputs), "levels": lv, "ramp": tuple(s.extra_ramp_m)}
