"""Routing false-open by bottom type for the surface that ships: the lesser of the tile model and the pooled model.

sdb_error_by_bottom.py measures the tile model's held-out routing depth alone. grid.py ships, pixel by pixel, the
lesser of the tile model and the pooled model (both bands). This script rebuilds, for every routed tile, the pooled
routing model exactly as model.fit validates it (the same pool, seed and exclusion: no sample of the tile or inside
its extent), predicts the tile's samples, and takes min(tile held-out q, pooled q) per sample. Every number is then
held out twice over: the tile model has not seen the sample's track, the pooled model has not seen the tile.
Not applied (so the figures are pessimistic): the feature-range rule (out-of-range pixels are not routed), the
one-scene rule and the 3 x 3 minimum of sdb.layers.

Needs bottom-samples.csv.gz from sdb_error_by_bottom.py (20 m run).

    python scripts/sdb_route_guard_by_bottom.py

Writes data/work/bahamas/sdb/route-guard-by-bottom.json and route-guard-samples.csv.gz. Result of 2026-12-02:
decision 0032, "Error by bottom type".
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from gisnav import paths
from gisnav.sdb import REGION, atl24, model, refl


def main() -> None:
    t0 = time.time()
    sdb = paths.work(REGION, "sdb")
    fit = json.loads((sdb / "fit-report.json").read_text())["tiles"]
    bs = pd.read_csv(sdb / "bottom-samples.csv.gz")
    routed = sorted(c for c, r in fit.items() if r.get("routing"))
    codes = sorted(p.stem for p in refl.workdir(20).glob("*.tif") if not p.stem.endswith(".tmp"))
    bins = atl24.load()
    S = {}
    for c in codes:                                   # the same samples and pool as model.fit
        g, _ = model.samples(c, bins, 20)
        if len(g):
            S[c] = g.assign(tile=c)
    rng = np.random.default_rng(0)
    pool = pd.concat([g if len(g) <= model.POOL_PER_TILE else g.iloc[rng.choice(len(g), model.POOL_PER_TILE,
                                                                                 replace=False)]
                      for g in S.values()], ignore_index=True)
    print(f"samples of {len(S)} tiles, pool {len(pool):,}, {time.time() - t0:.0f} s", flush=True)
    key = ["tile", "track", "date", "lon", "lat", "y"]
    out = []
    for c in routed:
        g = S[c]
        x0, y0, x1, y1 = model._extent(g)
        others = pool[(pool.tile != c) & ~((pool.lon >= x0) & (pool.lon <= x1) & (pool.lat >= y0) & (pool.lat <= y1))]
        pq = model.predict(model.train(others, model.Q_ROUTE), g)
        k = g[key[:-1] + ["y"]].assign(tile=c).round(4).assign(pq=pq)
        m = bs[bs.tile == c].merge(k, on=key, how="inner")
        m = m.drop_duplicates(key)
        m["q_ship"] = np.fmin(m.q, m.pq)
        out.append(m)
        print(f"{c}: {len(g):,} samples, {len(m):,} matched to bottom-samples, {time.time() - t0:.0f} s", flush=True)
    s = pd.concat(out, ignore_index=True)
    s.to_csv(sdb / "route-guard-samples.csv.gz", index=False)
    rep = {"tiles": routed, "n": len(s), "classes": {}}
    print(f"\n{'class':12s} {'n sh':>7s}  false-open 1.0..3.0 tile model  |  lesser of tile and pooled  "
          f"| opened at 2.5 m (lesser)")
    for c in ["Sand", "Seagrass", "Coral/Algae", "Rock", "Rubble", "unmapped", "all"]:
        g = s if c == "all" else s[s.bottom == c]
        tile = model.route_gate(g.q.to_numpy(), g.y.to_numpy(), g.track.to_numpy())
        ship = model.route_gate(g.q_ship.to_numpy(), g.y.to_numpy(), g.track.to_numpy())
        op = g[g.q_ship >= 2.5]
        rep["classes"][c] = {"tile_model": tile, "lesser": ship, "opened_2_5": int(len(op)),
                             "false_open_2_5": int((op.y < 2.2).sum())}
        print(f"{c:12s} {tile['n_shoal']:7d}  {list(tile['false_open'].values())}  |  "
              f"{list(ship['false_open'].values())}  | {len(op)} / {int((op.y < 2.2).sum())}")
    (sdb / "route-guard-by-bottom.json").write_text(json.dumps(rep, indent=1))
    print(f"({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
