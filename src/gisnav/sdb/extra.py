"""Outside depth grids as extra inputs of the satellite depth model (decision 0059).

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

Relief. A 100 m cell cannot show a narrow cut or a steep edge. Where the first grid changes by more than rules.sdb.extra_relief_m within its
own 3 x 3 cells, today's model counts alone (the laser shows no gain there, and the Exuma cuts came out metres too shallow).

    python -m gisnav.sdb extra --res 20|10      # fit all levels and score them (resumable: sdb/extra/parts-*), 4 processes
Then rules.sdb.extra_inputs says which grids `grid` uses, and
    python -m gisnav.sdb confidence --res 20|10 # after grid: the expected error and the source of every cell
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

# Credits in the pack manifest, as for every other input (gisnav.sdb.layers.manifest_part)
CREDITS = {
    "tcarta": {"id": "tcarta-100m", "name": "TCarta Marine LLC, 100 m Satellite Derived Bathymetry - Bahamas (Sentinel-2, 2017-2021)",
               "url": "https://www.arcgis.com/home/item.html?id=ccf82dc40d684d7f86ed1822073d21f4",
               # the owner's approved wording (2026-12-26), verbatim; also in the layer description and the map footer
               "licence": "TCarta satellite-derived bathymetry was used for the verification and enhancement of our own depth models. © TCarta, all rights reserved.",
               "edition": "2022-11-07 file", "edition_date": "2022-11-07", "retrieved": "2026-12-25"},
    "thomas": {"id": "thomas-gbb-sdb", "name": "Thomas and others, Bahamas SDB DEM, 30 m (Landsat 8, ICESat-2)",
               "url": "https://doi.org/10.6084/m9.figshare.22270591",
               "licence": "Apache License 2.0. Used, changed, as one input of the depth model; the grid itself is not in the pack",
               "edition": "2025-04-28", "edition_date": "2025-04-28", "retrieved": "2026-12-25"},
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


def relief(name: str, transform, crs, shape) -> np.ndarray:
    """float32 (h, w): largest minus smallest depth in the grid's 3 x 3 cells around each pixel; NaN = no value."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import array_bounds
    from rasterio.warp import reproject, transform_bounds
    from rasterio.windows import Window, from_bounds
    lo, hi = SOURCES[name][2]
    out = np.full(shape, np.nan, np.float32)
    with rasterio.open(path(name)) as ds:
        b = transform_bounds(crs, ds.crs, *array_bounds(*shape, transform))
        w = from_bounds(*b, ds.transform)
        c0, r0 = max(0, int(w.col_off) - 3), max(0, int(w.row_off) - 3)
        c1, r1 = min(ds.width, int(w.col_off + w.width) + 4), min(ds.height, int(w.row_off + w.height) + 4)
        if c1 <= c0 or r1 <= r0:
            return out
        win = Window(c0, r0, c1 - c0, r1 - r0)
        a, tr, src = ds.read(1, window=win).astype(np.float32), ds.window_transform(win), ds.crs
        nd = SOURCES[name][1] if SOURCES[name][1] is not None else ds.nodata
    if nd is not None:
        a[a == nd] = np.nan
    r = relief_of(np.where((a >= lo) & (a <= hi), a, np.nan))
    reproject(r, out, src_transform=tr, src_crs=src, dst_transform=transform, dst_crs=crs, src_nodata=np.nan, dst_nodata=np.nan,
              resampling=Resampling.nearest)
    return out


def relief_of(a: np.ndarray) -> np.ndarray:
    from scipy.ndimage import maximum_filter, minimum_filter
    ok = np.isfinite(a)
    return np.where(ok, maximum_filter(np.where(ok, a, -1e6), 3) - minimum_filter(np.where(ok, a, 1e6), 3), np.nan).astype(np.float32)


def add_relief(h, res: int, name: str):
    """Column `relief` for held-out rows: the value at each sample's position."""
    import rasterio
    from rasterio.warp import transform
    h["relief"] = np.nan
    for c, g in h.groupby("tile"):
        with rasterio.open(refl.tile_path(c, res)) as ds:
            r = relief(name, ds.transform, ds.crs, ds.shape)
            x, y = transform(4326, ds.crs, g.lon.values, g.lat.values)
            j, i = ~ds.transform * (np.asarray(x), np.asarray(y))
        i, j = np.clip(i.astype(int), 0, r.shape[0] - 1), np.clip(j.astype(int), 0, r.shape[1] - 1)
        h.loc[g.index, "relief"] = r[i, j]
    return h


def limited(h, res: int, inputs, limit: float):
    """h without the extra levels where the relief is over the limit, as grid._predict_extra has it."""
    if not limit or not inputs:
        return h
    if "relief" not in h:
        add_relief(h, res, inputs[0])
    h = h.copy()
    cut = h["relief"].values > limit
    for n in levels(inputs)[:-1]:
        for c in ("m", "q", "local_m", "local_q"):
            h.loc[cut, f"{c}_{_name(n)}"] = np.nan
    return h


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


def combine(h, inputs, ramp=(), col: str = "m", alone: bool = False) -> np.ndarray:
    """The depth a pixel would get from `inputs`: the richest level that has one, blended by the ramp over today's estimate.
    alone: from the tile models by themselves (0032 judges a tile that way), else in the shipped form."""
    p = "local_" if alone else ""
    base = h[f"{p}{col}_base"].values.astype(float)
    v = base.copy()
    for n in reversed(levels(inputs)[:-1]):
        x = h[f"{p}{col}_{_name(n)}"].values
        v = np.where(np.isfinite(x), x, v)
    return blend(base, v, h[f"{p}m_base"].values, ramp)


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
    return {"inputs": tuple(s.extra_inputs), "levels": lv, "ramp": tuple(s.extra_ramp_m), "relief": s.extra_relief_m}


def report(res: int = 20, log=print) -> dict:
    """Judge every tile with rules.sdb.extra_inputs by the unchanged limits (model.verdict, model.route_gate) and write what
    grid and layers read: fit-report.json and heldout.csv.gz. The run without extra inputs is kept beside them once
    (fit-report-base.json, heldout-base.csv.gz) and always is the starting point. As in model.fit a tile
    with its own model is judged on that model alone, track by track: the shipped depth, the shallower of it and the shared model, is
    never deeper."""
    import joblib
    import pandas as pd
    s = settings()
    fr, hf = model.run_file("fit-report.json", res), model.run_file("heldout.csv.gz", res)
    fb = fr.with_name(fr.name.replace("fit-report", "fit-report-base"))
    hb = hf.with_name(hf.name.replace("heldout", "heldout-base"))
    if not fb.exists():
        fb.write_bytes(fr.read_bytes())
        hb.write_bytes(hf.read_bytes())
    rep = json.loads(fb.read_text(encoding="utf-8"))
    rep["extra_inputs"], rep["extra_ramp_m"], rep["extra_keep"] = list(s.extra_inputs), list(s.extra_ramp_m), list(s.extra_keep)
    f = workdir() / f"heldout-{res}m.joblib"
    h = limited(joblib.load(f) if f.exists() else heldout(res, log=lambda *a: None), res, s.extra_inputs, s.extra_relief_m)
    rep["extra_relief_m"] = s.extra_relief_m
    out = []
    for c, g in h.groupby("tile"):
        row, use = rep["tiles"][c], () if c in s.extra_keep else s.extra_inputs
        alone = row["model"] == "local"
        m = combine(g, use, s.extra_ramp_m, alone=alone)
        q = combine(g, use, s.extra_ramp_m, "q", alone=alone)
        out.append(g[["tile", "track", "date", "lon", "lat", "y", "nsc"]].assign(pred=m, q=q, model=row["model"]))
        if not use:
            continue
        y, key = g.y.values, "local_loto" if row["model"] == "local" else "pooled_loto"
        row["today"] = {"verdict": row["verdict"], "routing": row["routing"], key: row.get(key), "route_gate": row.get("route_gate")}
        row[key], row["route_gate"] = model.metrics(m, y), model.route_gate(q, y, g.track.values)
        row["verdict"] = model.verdict(row[key], row["tracks"])
        row["routing"] = bool(row["verdict"] in ("pass", "near") and row["route_gate"]["ok"])
        a = row["today"]
        if (a["verdict"], a["routing"]) != (row["verdict"], row["routing"]):
            log(f"  {c}: {a['verdict']}, routing {a['routing']} -> {row['verdict']}, routing {row['routing']}")
    if held_back := model.hold(rep["tiles"]):
        log(f"  held blank (rules.sdb.hold_tiles): {held_back}")
    fr.write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    pd.concat(out, ignore_index=True).round(4).to_csv(hf, index=False)
    return rep


# ---------------------------------------------------------------- source and expected error per cell

ERR_BANDS_M = (1.0, 2.0, 3.0, 5.0, 8.0, 12.0)      # edges of the estimate's bands, m under mean sea level
ERR_MIN_N, ERR_MIN_TRACKS = 200, 3
ERR_NONE = 255


def error_table(h, inputs, ramp) -> dict:
    """{tile or "all": {level: [90 % error per band or None]}} of the shipped depth on the held-out samples h (heldout), by the
    band the estimate itself falls in: that is what is known at a pixel. Level: how many outside grids the depth rests on."""
    v = combine(h, inputs, ramp)
    lev = np.zeros(len(h), int)
    for n in reversed(levels(inputs)[:-1]):
        lev[np.isfinite(h[f"m_{_name(n)}"].values)] = len(n)
    if ramp:
        lev[h["m_base"].values <= ramp[0]] = 0
    e, b, t, tr = np.abs(v - h.y.values), np.digitize(v, ERR_BANDS_M), h.tile.values, h.track.values
    ok = np.isfinite(e)

    def row(k):
        r = []
        for i in range(len(ERR_BANDS_M) + 1):
            j = k & (b == i)
            r.append(round(float(np.percentile(e[j], 90)), 2)
                     if j.sum() >= ERR_MIN_N and len(np.unique(tr[j])) >= ERR_MIN_TRACKS else None)
        return r
    out = {}
    for c in ["all"] + sorted(set(t)):
        k = ok & ((t == c) | (c == "all"))
        out[c] = {n: row(k & (lev == n)) for n in range(len(inputs) + 1)}
    return out


def error_of(est: np.ndarray, lev: np.ndarray, table: dict, code: str) -> np.ndarray:
    """uint8, 0.1 m steps: the 90 % error to expect at estimates est (m under mean sea level) of level lev in tile code. A band
    the tile has too few laser points for takes the larger of the region's value and the tile's own worst band. ERR_NONE: neither."""
    out = np.full(est.shape, ERR_NONE, np.uint8)
    b = np.digitize(est, ERR_BANDS_M)
    for n, reg in table["all"].items():
        own = table.get(code, {}).get(n) or [None] * len(reg)
        worst = max((x for x in own if x is not None), default=0.0)
        for i, r in enumerate(reg):
            v = own[i] if own[i] is not None else (max(r, worst) if r is not None else None)
            if v is not None:
                out[(lev == int(n)) & (b == i)] = min(int(np.ceil(v * 10 - 1e-6)), ERR_NONE - 1)
    return out


def confidence(res: int = 20, log=print) -> dict:
    """One raster per depth raster: sdb/confidence[10]/<code>.tif, uint8. Band 1: the error (0.1 m steps) that 9 of 10 held-out
    laser depths of the same tile, source and depth band stay under; 255 = no value. Band 2: the source, 0 our model alone,
    1, 2 = with the first one, two of rules.sdb.extra_inputs. Built after `grid`; nothing in the pack reads it yet."""
    import joblib
    import rasterio
    from . import grid
    s = settings()
    f = workdir() / f"heldout-{res}m.joblib"
    h = limited(joblib.load(f) if f.exists() else heldout(res, log=lambda *a: None), res, s.extra_inputs, s.extra_relief_m)
    tab = error_table(h, s.extra_inputs, s.extra_ramp_m)
    today = error_table(h, (), ())                     # tiles kept on today's model
    dst = model.workdir() / ("confidence" if res == 20 else f"confidence{res}")
    dst.mkdir(exist_ok=True)
    st = grid.station_z0()
    for p in sorted(grid.workdir(res).glob("*.tif")):
        if p.stem.endswith(".tmp"):
            continue
        with rasterio.open(p) as ds:
            d, prof = ds.read(1), ds.profile
            lev = ds.read(4).astype(np.uint8) if ds.count > 3 else np.zeros(d.shape, np.uint8)
        wet = d > 0
        e = np.full(d.shape, ERR_NONE, np.uint8)
        z0 = grid.tile_z0(p.stem, res, st)
        z = z0[wet] if np.ndim(z0) else z0
        e[wet] = error_of(d[wet] / 100.0 + z, lev[wet], today if p.stem in s.extra_keep else tab, p.stem)
        lev[~wet] = ERR_NONE
        prof.update(count=2, dtype="uint8", nodata=ERR_NONE, predictor=1)
        tmp = dst / f"{p.stem}.tmp.tif"
        with rasterio.open(tmp, "w", **prof) as o:
            o.write(e, 1)
            o.write(lev, 2)
        tmp.replace(dst / p.name)
        log(f"  {p.stem}: median {np.median(e[wet & (e < ERR_NONE)]) / 10 if (wet & (e < ERR_NONE)).any() else None} m")
    (dst / "error-table.json").write_text(json.dumps(tab, indent=1), encoding="utf-8", newline="\n")
    return tab
