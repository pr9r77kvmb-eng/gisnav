"""A tile's depth fitted to laser and to the charted soundings of a lidar survey (decision 0063, amends 0032).

For the tiles of rules.sdb.charted_fit (17QNG, west of Cay Sal Bank). The laser tracks there cross almost no shoal, so the model
of `sdb.model` never saw one. NOAA's chart carries 7,600 soundings of an airborne lidar survey on the same bank. Three things
differ from `sdb.model` and `sdb.extra`; each was chosen on charted depths of 3-6 m and on laser, before any shoal was scored:

soundings   join the fit, those under 6 m counted WEIGHT times. shift() brings them from low water to mean level;
context     the mean colour of the 100 m and the 300 m around a pixel are inputs beside its own colour (CTX);
window      where the drawn depths of the 7 x 7 cells differ by more than UNEVEN_M, the shallowest of them is drawn: a charted
            sounding is the shallowest spot of its surroundings. The shared model of all tiles counts fully where it reads up
            to SHARED_M[0], not at all from SHARED_M[1] on (elsewhere: the shallower of the two, always).

Inputs, not in the repo: sdb/charted/<tile>-laser.pkl (pixel samples as sdb.model.samples gives them, checked) and
<tile>-soundings.pkl (columns r, c, depth_m, wat: soundings inside a lidar survey area of the chart's own quality layer).

    python -m gisnav.sdb.charted fit 17QNG       # -> sdb/charted/<tile>.joblib; `grid` then draws the tile with it
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from . import extra, model, settings

WEIGHT, WEIGHT_UNDER_M = 50, 6.0
CTX = (5, 15)                       # cells of 20 m
SHARED_M = (6.0, 8.0)
WINDOW, UNEVEN_M = 7, 3.0
CAP_CM = 1500                       # grid.CAP_CM (not imported: grid imports this module)
OUTSIDE = "tcarta"                  # the outside grid that covers these tiles


def workdir() -> Path:
    p = model.workdir() / "charted"
    p.mkdir(parents=True, exist_ok=True)
    return p


def path(code: str) -> Path:
    return workdir() / f"{code}.joblib"


def shift(depth_m: np.ndarray, z0: float, full: float) -> np.ndarray:
    """What to add to a charted depth to get metres under mean level: the tile's own step z0 (grid.tile_z0) up to 3 m, so that a
    shoal is not moved deeper by the average, `full` (the middle of laser less chart) from 6 m on, a blend between."""
    return z0 + (full - z0) * np.clip((np.asarray(depth_m, float) - 3) / 3, 0, 1)


def context(arr: np.ndarray, wat: np.ndarray) -> np.ndarray:
    """(h, w, 6) of a reflectance block (B, G, R, N, ...): the means of the first two model features over CTX cells of water, and
    the pixel's own against the wider ones."""
    from scipy.ndimage import uniform_filter
    f, w = model.features(*arr[:4]), wat.astype(np.float32)
    o = []
    for i in (0, 1):
        v = np.where(wat, f[..., i], 0)
        o += [uniform_filter(v, k) / np.maximum(uniform_filter(w, k), 1e-3) for k in CTX]
    return np.stack(o + [f[..., 1] - o[3], f[..., 0] - o[1]], -1).astype(np.float32)


def lower(own: np.ndarray, shared: np.ndarray) -> np.ndarray:
    """The shallower of the tile's and the shared model, the shared one fading out between the two depths of SHARED_M."""
    k = np.clip((shared - SHARED_M[0]) / (SHARED_M[1] - SHARED_M[0]), 0, 1)
    return np.minimum(own, shared) * (1 - k) + own * k


def shallowest_where_uneven(cm: np.ndarray, wat: np.ndarray) -> np.ndarray:
    """cm (drawn depths) with the least of the WINDOW x WINDOW water cells where these differ by more than UNEVEN_M."""
    from scipy.ndimage import maximum_filter, minimum_filter
    lo = minimum_filter(np.where(wat, cm, 32767), WINDOW)
    hi = maximum_filter(np.where(wat, cm, -32767), WINDOW)
    return np.where(wat & (hi.astype(int) - lo > UNEVEN_M * 100), lo, cm).astype(cm.dtype)


def _gbm(x, y, mono):
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(**dict(model.GBM, monotonic_cst=mono)).fit(x, y)


def _predict(m, x: np.ndarray) -> np.ndarray:
    return np.concatenate([m.predict(x[i:i + 500_000]) for i in range(0, len(x), 500_000)]) if len(x) else np.zeros(0)


def _tile(code: str):
    import rasterio
    from . import refl
    with rasterio.open(refl.tile_path(code)) as ds:
        a, tr, crs = ds.read([1, 2, 3, 4]).astype(np.float32), ds.transform, ds.crs
    return a, (a[0] > 0) & model.water(a[1], a[3]), extra.raster(OUTSIDE, tr, crs, a.shape[1:])


def fit(code: str, z0: float, full_shift_m: float, log=print) -> dict:
    """Two models, without and with the outside grid, on the tile's laser and soundings; written to path(code)."""
    import joblib
    import pandas as pd
    g = pd.read_pickle(workdir() / f"{code}-laser.pkl")
    j = pd.read_pickle(workdir() / f"{code}-soundings.pkl")
    j = j[j.wat]
    a, wat, tc = _tile(code)
    cx = context(a, wat)
    i = np.repeat(np.arange(len(j)), np.where(j.depth_m < WEIGHT_UNDER_M, WEIGHT, 1))
    r = np.r_[g.pix.values // 100000, j.r.values[i]]
    c = np.r_[g.pix.values % 100000, j.c.values[i]]
    y = np.r_[g.y.values, (j.depth_m.values + shift(j.depth_m.values, z0, full_shift_m))[i]]
    f = model.features(*(a[k][r, c] for k in range(4)))
    out = {"z0_m": z0, "shift_m": full_shift_m, "laser": len(g), "soundings": len(j)}
    for name, cols, mono in (("base", (f, cx[r, c]), [0, -1, -1] + [0] * 6), (OUTSIDE, (f, tc[r, c], cx[r, c]), [0, -1, -1, 1] + [0] * 6)):
        x = np.column_stack(cols)
        ok = np.isfinite(x).all(axis=1)
        out[name] = _gbm(x[ok], y[ok], mono)
        if name == OUTSIDE:
            p = np.percentile(x[ok][:, 3], [0.5, 99.5])
            out["range"] = [float(p[0]) - extra.RANGE_PAD_M, float(p[1]) + extra.RANGE_PAD_M]
    joblib.dump(out, path(code), compress=3)
    log(f"{code}: {len(g):,} laser samples, {len(j):,} soundings, shift {full_shift_m:.3f} m")
    return out


def depth_cm(code: str, arr: np.ndarray, wat: np.ndarray, tc: np.ndarray, relief: np.ndarray, z0: float, shared: dict,
             shared_extra: dict, mdl: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(cm below low water int16, outside grids used uint8) of the tile's water pixels, 0 elsewhere. arr: B, G, R, N; shared,
    shared_extra: the models of all tiles without and with the outside grid."""
    import joblib
    from scipy.ndimage import median_filter
    m = mdl or joblib.load(path(code))
    f, cx = model.features(*(arr[k][wat] for k in range(4))), context(arr.astype(np.float32), wat)[wat]
    t = np.where(relief[wat] > settings().extra_relief_m, np.nan, tc[wat])
    d = lower(_predict(m["base"], np.column_stack([f, cx])), _predict(shared["median"], f))
    ok = np.isfinite(t) & (t >= m["range"][0]) & (t <= m["range"][1]) & (d > settings().extra_ramp_m[0])
    ok &= extra.usable(np.column_stack([f, t]), shared_extra["range"])
    v = lower(_predict(m[OUTSIDE], np.column_stack([f[ok], t[ok], cx[ok]])),
              _predict(shared_extra["median"], np.column_stack([f[ok], t[ok]])))
    d[ok] = extra.blend(d[ok], v, d[ok], settings().extra_ramp_m)
    cm = np.full(wat.shape, CAP_CM, np.int16)
    cm[wat] = np.clip(np.rint((d - z0) * 100.0), 1, CAP_CM)
    cm = np.where(wat, np.minimum(cm, median_filter(cm, size=3, mode="nearest")), 0).astype(np.int16)
    n = np.zeros(wat.shape, np.uint8)
    n[wat] = ok
    return shallowest_where_uneven(cm, wat), n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.sdb.charted")
    ap.add_argument("cmd", choices=["fit"])
    ap.add_argument("tile")
    a = ap.parse_args(argv)
    from . import grid
    fit(a.tile, grid.tile_z0(a.tile, 20, grid.station_z0()), json.loads((workdir() / f"{a.tile}.json").read_text(encoding="utf-8"))["shift_m"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
