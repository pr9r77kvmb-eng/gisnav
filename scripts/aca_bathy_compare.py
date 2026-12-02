"""Allen Coral Atlas bathymetry (decision 0034) against ICESat-2 and against the 0032 satellite depths, per MGRS tile.

The atlas grid (data/work/allen-coral-atlas/bahamas-bathy/bathymetry_0.tif, unzipped from the "Bahamas gisnav"
package of 2026-12-02) is 10 m, EPSG:4326, int16 depth in centimetres, 0 = no data; built from Sentinel-2 with a
global blue/green ratio model, no ICESat-2 and no tide datum (Methods-Bathymetry.pdf). So every ICESat-2 bin is
independent truth for it. The samples are those of the 0032 run (heldout.csv.gz, or heldout-10m.csv.gz with
--res 10): truth y = depth below the mean sea surface; "ours" = the held-out prediction of that run, on the same
samples, so the two columns compare like with like.

Per tile, on samples 1-10 m deep where the atlas has a value: model.metrics and model.verdict (the 0032 display
criteria) for the atlas and for ours; the atlas's coverage of the samples; model.route_gate with the atlas depth in
place of the routing prediction (what the atlas would open if it were routed on). "aca_offset_loto" adds one
constant per tile to the atlas, the median of truth minus atlas on the tile's other tracks (leave-one-track-out), to
show how much of the atlas error is a plain offset (datum, tide at acquisition).

    python scripts/aca_bathy_compare.py [--res 10]

Writes data/work/bahamas/sdb/aca-compare[-10m].json. Result of 2026-12-02: decision 0034, "Bathymetry check".
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from gisnav import paths
from gisnav.sdb import REGION, model

TIF = paths.DATA / "work" / "allen-coral-atlas" / "bahamas-bathy" / "bathymetry_0.tif"
FILL = ["17RPJ", "17RPH", "17RQL", "17RPL", "18RTN", "18RVN"]


def sample(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Atlas depth in metres at each point (nan where no data), one window read per call."""
    import rasterio
    from rasterio.windows import Window
    with rasterio.open(TIF) as s:
        t = s.transform
        c = np.floor((lon - t.c) / t.a).astype(int)
        r = np.floor((lat - t.f) / t.e).astype(int)
        c0, c1, r0, r1 = c.min(), c.max() + 1, r.min(), r.max() + 1
        a = s.read(1, window=Window(c0, r0, c1 - c0, r1 - r0))
    v = a[r - r0, c - c0].astype(np.float32)
    v[v == 0] = np.nan
    return v / 100.0


def loto_offset(y, a, track) -> np.ndarray:
    """Atlas + the median of (truth - atlas) on the tile's other tracks, sample by sample."""
    out = np.full(len(y), np.nan)
    d = y - a
    for t in np.unique(track):
        m = track == t
        if (~m).sum() >= 30:
            out[m] = a[m] + np.nanmedian(d[~m])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", type=int, default=20, choices=(10, 20))
    a = ap.parse_args()
    t0 = time.time()
    sdb = paths.work(REGION, "sdb")
    sfx = "" if a.res == 20 else f"-{a.res}m"
    fit = json.loads((sdb / f"fit-report{sfx}.json").read_text())["tiles"]
    held = pd.read_csv(sdb / f"heldout{sfx}.csv.gz")
    out = {"res_m": a.res, "tiles": {}}
    allrows = []
    for code, g in held.groupby("tile"):
        aca = sample(g.lon.to_numpy(), g.lat.to_numpy())
        y, p, tr = g.y.to_numpy(), g.pred.to_numpy(), g.track.to_numpy()
        has = np.isfinite(aca)
        m110 = (y >= 1) & (y < 10)
        fix = loto_offset(y[has], aca[has], tr[has])
        ma, mo = model.metrics(aca[has], y[has]), model.metrics(p[has], y[has])
        mf = model.metrics(fix, y[has])
        row = fit.get(code, {})
        e = {"verdict_ours": row.get("verdict"), "routing_ours": bool(row.get("routing")),
             "n": int(len(g)), "n_1_10": int(m110.sum()), "aca_cover_1_10": round(float(has[m110].mean()), 4)
             if m110.any() else None, "tracks": int(len(np.unique(tr))),
             "aca": {k: ma[k] for k in ("1-10", "danger", "n_shoal")} | {"shoal_over_1.0": ma.get("shoal_over_1.0"),
                                                                         "verdict": model.verdict(ma, len(np.unique(tr)))},
             "ours": {k: mo[k] for k in ("1-10", "danger")} | {"shoal_over_1.0": mo.get("shoal_over_1.0"),
                                                               "verdict": model.verdict(mo, len(np.unique(tr)))},
             "aca_offset_loto": {k: mf[k] for k in ("1-10", "danger")} | {"verdict": model.verdict(mf, len(np.unique(tr)))},
             "aca_route_gate": model.route_gate(aca[has], y[has], tr[has])}
        out["tiles"][code] = e
        allrows.append(pd.DataFrame({"tile": code, "y": y[has], "aca": aca[has], "pred": p[has]}))
        s1, o1 = e["aca"]["1-10"] or {}, e["ours"]["1-10"] or {}
        print(f"{code} {str(row.get('verdict')):7s} n1-10 {e['n_1_10']:7d} cover {e['aca_cover_1_10'] or 0:5.3f} | "
              f"ACA mae {s1.get('mae', np.nan):5.2f} bias {s1.get('bias', np.nan):+6.2f} p90 {s1.get('p90', np.nan):5.2f} "
              f"danger {e['aca']['danger']} -> {e['aca']['verdict']:7s} | ours mae {o1.get('mae', np.nan):5.2f} "
              f"bias {o1.get('bias', np.nan):+6.2f} p90 {o1.get('p90', np.nan):5.2f} -> {e['ours']['verdict']:7s} | "
              f"ACA+offset -> {e['aca_offset_loto']['verdict']:7s} | ACA gate {e['aca_route_gate']['ok']}", flush=True)
    s = pd.concat(allrows, ignore_index=True)
    for name, sel in (("all", s), ("fill", s[s.tile.isin(FILL)]),
                      ("shipped", s[s.tile.map(lambda c: fit.get(c, {}).get("verdict") in ("pass", "near"))])):
        out[name] = {"aca": model.metrics(sel.aca.to_numpy(), sel.y.to_numpy())["1-10"],
                     "ours": model.metrics(sel.pred.to_numpy(), sel.y.to_numpy())["1-10"]}
        print(name, out[name])
    dst = sdb / f"aca-compare{sfx}.json"
    dst.write_text(json.dumps(out, indent=1))
    print(f"{dst}  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
