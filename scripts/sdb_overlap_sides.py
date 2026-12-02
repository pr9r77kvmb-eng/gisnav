"""Which side is wrong where two MGRS tiles' satellite depths disagree in their overlap (decision 0032, check.overlap).

A laser bin inside an overlap is a sample of both tiles (model.samples works per tile extent), each with its own
truth: depth below that tile's median sea surface S0, so the two truths of one bin differ by a constant per pair (the
"datum step"), and each with its own held-out prediction (leave-one-track-out inside the tile). For every bin both
tiles hold, 1-10 m deep by either truth: each side's held-out error against its own truth; the datum step (median of
truth A minus truth B); and the two shipped rasters at the bin (band 1, MLLW; the disagreement check.overlap sees).
Pairs: check-report.json "overlap" with median signed difference over 0.5 m or median absolute difference over 0.5 m.

    python scripts/sdb_overlap_sides.py

Writes data/work/bahamas/sdb/overlap-sides.json. Result of 2026-12-02: decision 0032, "Tile overlaps".
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from gisnav import paths
from gisnav.sdb import REGION, grid


def raster_at(code, lon, lat):
    import rasterio
    from pyproj import Transformer
    with rasterio.open(grid.tile_path(code)) as s:
        x, y = Transformer.from_crs(4326, s.crs, always_xy=True).transform(lon, lat)
        v = np.array([r[0] for r in s.sample(zip(x, y), indexes=1)], np.float32)
    return np.where((v > 0) & (v < grid.CAP_CM), v / 100.0, np.nan)


def stats(d):
    return {"mae": round(float(np.median(np.abs(d))), 3), "bias": round(float(np.median(d)), 3),
            "p90": round(float(np.percentile(np.abs(d), 90)), 3)}


def main() -> None:
    sdb = paths.work(REGION, "sdb")
    ov = json.loads((sdb / "check-report.json").read_text())["overlap"]
    ov.pop("all_under_10m", None)
    fit = json.loads((sdb / "fit-report.json").read_text())["tiles"]
    h = pd.read_csv(sdb / "heldout.csv.gz")
    h = h[h.pred.notna()]
    rep = {}
    for pair, v in sorted(ov.items(), key=lambda kv: -max(abs(kv[1]["bias"]), kv[1]["mad"])):
        if abs(v["bias"]) <= 0.5 and v["mad"] <= 0.5:
            continue
        a, b = pair.split("-")
        m = h[h.tile == a].merge(h[h.tile == b], on=["track", "date", "lon", "lat"], suffixes=("_a", "_b"))
        m = m[((m.y_a >= 1) & (m.y_a < 10)) | ((m.y_b >= 1) & (m.y_b < 10))]
        e = {"overlap": v, "shared_bins_1_10": len(m)}
        if len(m) >= 30:
            ra, rb = raster_at(a, m.lon.values, m.lat.values), raster_at(b, m.lon.values, m.lat.values)
            k = np.isfinite(ra) & np.isfinite(rb)
            st = grid.station_z0()
            z0 = {}
            for t in (a, b):
                import rasterio
                from rasterio.warp import transform_bounds
                with rasterio.open(grid.tile_path(t)) as ds:
                    w, s_, e_, n = transform_bounds(ds.crs, 4326, *ds.bounds)
                z0[t] = grid.z0_at((w + e_) / 2, (s_ + n) / 2, st)
            ras = {a: ra, b: rb}
            e |= {"tracks": int(m.track.nunique()), "dates": sorted(m.date.unique().tolist()),
                  "datum_step_m": round(float(np.median(m.y_a - m.y_b)), 3),
                  "raster_diff_at_bins": stats((ra - rb)[k]) if k.sum() >= 30 else None,
                  "sides": {t: {"verdict": fit[t]["verdict"], "model": fit[t]["model"], "tracks": fit[t].get("tracks"),
                                "samples": fit[t].get("samples"), "z0": round(z0[t], 3),
                                "heldout": stats(m[f"pred_{s}"] - m[f"y_{s}"]),
                                "raster": stats((ras[t] + z0[t] - m[f"y_{s}"].to_numpy())[k]) if k.sum() >= 30
                                else None}
                            for t, s in ((a, "a"), (b, "b"))}}
        rep[pair] = e
        print(pair, json.dumps({k: e[k] for k in e if k not in ("overlap", "dates")}), flush=True)
    (sdb / "overlap-sides.json").write_text(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
