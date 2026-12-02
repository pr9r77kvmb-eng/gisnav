"""Held-out error of the satellite depths (decision 0032) by bottom type of the Allen Coral Atlas benthic map (0034).

For every shipped tile (verdict pass or near miss) the benthic polygons are burnt onto the tile's own depth raster
grid (sdb/depth/<code>.tif, or sdb/depth10 with --res 10), one class per pixel, decided at the pixel centre. A
held-out sample takes the class of the pixel it falls in; "unmapped" = no benthic polygon there (the atlas maps only
the reef and bank area it calls shallow). Per class:
- the error figures of model.metrics on samples 1-10 m deep (the range of the pass criteria; "mae" and "bias" are
  medians, "p90" the 90th percentile of the absolute error), plus the signed 90th percentile of pred - truth
  (p90_signed; positive = the raster shows deeper water than there is);
- one-sided rates on samples 0.5-3 m deep (shoal_over_0.5, shoal_over_1.0 of model.metrics);
- the routing gate figures of model.route_gate on samples of the tiles that passed the gate;
- sample share against water share: share of the 1-10 m samples in the class, and share of the raster's water
  pixels 1-10 m deep (band 1, cm below MLLW) in the class.

The held-out prediction is the tile model's (or the pooled model's for pooled tiles), as in the 0032 check; the
shipped surface also takes the lesser of tile and pooled model, so its too-deep figures can only be lower.

    python scripts/sdb_error_by_bottom.py [--res 10]

Writes data/work/bahamas/sdb/bottom-type-report[-10m].json and bottom-samples[-10m].csv.gz (each held-out sample
with its class). Result of 2026-12-02: decision 0032, "Error by bottom
type".
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from gisnav import paths
from gisnav.sdb import REGION, grid, model

GPKG = paths.DATA / "work" / "allen-coral-atlas" / "benthic.gpkg"   # unzipped from data/raw/allen-coral-atlas/package
CLASSES = ["Sand", "Seagrass", "Coral/Algae", "Rock", "Rubble", "Microalgal Mats"]
UNMAPPED = "unmapped"


def tile_classes(tif, layer: str, field: str):
    """(class raster with 0 = unmapped and i+1 = CLASSES[i], depth band 1, the raster's open dataset profile)."""
    import pyogrio
    import rasterio
    from rasterio.features import rasterize
    from rasterio.warp import transform_bounds

    with rasterio.open(tif) as src:
        dep = src.read(1)
        crs, tr, shape = src.crs, src.transform, (src.height, src.width)
        bb = transform_bounds(crs, "EPSG:4326", *src.bounds)
    gdf = pyogrio.read_dataframe(GPKG, layer=layer, bbox=bb, columns=[field])
    cls = np.zeros(shape, np.uint8)
    if len(gdf):
        gdf = gdf[gdf[field].isin(CLASSES)].to_crs(crs)
        code = gdf[field].map({c: i + 1 for i, c in enumerate(CLASSES)}).astype(np.uint8)
        cls = rasterize(zip(gdf.geometry, code), out_shape=shape, transform=tr, fill=0, dtype=np.uint8)
    return cls, dep, tr, crs, len(gdf)


def signed_p90(pred, y):
    d = pred - y
    return round(float(np.percentile(d, 90)), 3) if len(d) >= 30 else None


def main() -> None:
    import pyogrio
    from pyproj import Transformer

    ap = argparse.ArgumentParser()
    ap.add_argument("--res", type=int, default=20, choices=(10, 20))
    a = ap.parse_args()
    t0 = time.time()
    sdb = paths.work(REGION, "sdb")
    sfx = "" if a.res == 20 else f"-{a.res}m"
    fit = json.loads((sdb / f"fit-report{sfx}.json").read_text())["tiles"]
    held = pd.read_csv(sdb / f"heldout{sfx}.csv.gz")
    held = held[np.isfinite(held.pred)]
    ddir = grid.workdir(a.res)

    info = pyogrio.list_layers(GPKG)
    layer = info[0][0]
    cols = pyogrio.read_info(GPKG, layer=layer)["fields"]
    field = next(c for c in cols if c.lower() in ("class_name", "class"))
    print(f"{GPKG.name}: layer {layer}, field {field}", flush=True)

    names = CLASSES + [UNMAPPED]
    parts, water = [], {n: 0 for n in names}
    for code, row in sorted(fit.items()):
        tif = ddir / f"{code}.tif"
        if row["verdict"] not in ("pass", "near") or not tif.exists():
            continue
        cls, dep, tr, crs, npoly = tile_classes(tif, layer, field)
        w = (dep >= 100) & (dep <= 1000)
        cnt = np.bincount(cls[w], minlength=len(CLASSES) + 1)
        for i, c in enumerate(CLASSES):
            water[c] += int(cnt[i + 1])
        water[UNMAPPED] += int(cnt[0])
        g = held[held.tile == code].copy()
        x, yy = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(g.lon.values, g.lat.values)
        col, rw = ~tr * (np.asarray(x), np.asarray(yy))
        col, rw = np.floor(col).astype(int), np.floor(rw).astype(int)
        inside = (rw >= 0) & (rw < cls.shape[0]) & (col >= 0) & (col < cls.shape[1])
        k = np.zeros(len(g), np.uint8)
        k[inside] = cls[rw[inside], col[inside]]
        g["bottom"] = np.array(["outside"] + CLASSES, dtype=object)[np.where(inside, k, 0)]
        g.loc[inside & (k == 0), "bottom"] = UNMAPPED
        g["routing"] = bool(row.get("routing"))
        parts.append(g)
        print(f"{code} {row['verdict']:5s} {npoly:7d} polygons, {len(g):7d} samples, water 1-10 m "
              f"{int(w.sum()) * (a.res / 1000) ** 2:8.0f} km2, {time.time() - t0:5.0f} s", flush=True)

    s = pd.concat(parts, ignore_index=True)
    s = s[s.bottom != "outside"]
    m110 = (s.y >= 1) & (s.y < 10)
    n110, wtot = int(m110.sum()), sum(water.values())
    out = {"res_m": a.res, "tiles": sorted(s.tile.unique().tolist()), "samples_1_10": n110,
           "water_1_10_km2": round(wtot * (a.res / 1000) ** 2, 1), "classes": {}}
    for c in names + ["all"]:
        g = s if c == "all" else s[s.bottom == c]
        if not len(g):
            continue
        p, y = g.pred.to_numpy(), g.y.to_numpy()
        mm = model.metrics(p, y)
        r = g[g.routing]
        e = {"n_1_10": mm["1-10"]["n"] if mm["1-10"] else int(((y >= 1) & (y < 10)).sum()),
             "sample_share": round(float(((g.y >= 1) & (g.y < 10)).sum()) / n110, 4),
             "water_share": round((wtot if c == "all" else water[c]) / wtot, 4),
             "water_km2": round((wtot if c == "all" else water[c]) * (a.res / 1000) ** 2, 1),
             "tracks": int(g.track.nunique()), "tiles": int(g.tile.nunique()),
             "1-10": mm["1-10"], "p90_signed": signed_p90(p[(y >= 1) & (y < 10)], y[(y >= 1) & (y < 10)]),
             "bands": mm["bands"], "danger": mm["danger"], "n_shoal": mm["n_shoal"],
             "shoal_over_0.5": mm.get("shoal_over_0.5"), "shoal_over_1.0": mm.get("shoal_over_1.0"),
             "route_gate": model.route_gate(r.q.to_numpy(), r.y.to_numpy(), r.track.to_numpy()) if len(r) else None}
        out["classes"][c] = e
    s[["tile", "track", "date", "lon", "lat", "y", "pred", "q", "routing", "bottom"]].round(4).to_csv(
        sdb / f"bottom-samples{sfx}.csv.gz", index=False)
    dst = sdb / f"bottom-type-report{sfx}.json"
    dst.write_text(json.dumps(out, indent=1))
    print(f"\n{'class':12s} {'n 1-10':>9s} {'smp %':>6s} {'wat %':>6s} {'mae':>5s} {'bias':>6s} {'p90':>5s} "
          f"{'p90s':>5s} {'sh>.5':>6s} {'sh>1':>6s} {'n sh':>7s}  false-open 1.0..3.0")
    for c, e in out["classes"].items():
        m = e["1-10"] or {}
        fo = (e["route_gate"] or {}).get("false_open", {})
        print(f"{c:12s} {e['n_1_10']:9d} {100 * e['sample_share']:6.1f} {100 * e['water_share']:6.1f} "
              f"{m.get('mae', float('nan')):5.2f} {m.get('bias', float('nan')):+6.2f} {m.get('p90', float('nan')):5.2f} "
              f"{e['p90_signed'] if e['p90_signed'] is not None else float('nan'):5.2f} "
              f"{e['shoal_over_0.5'] if e['shoal_over_0.5'] is not None else float('nan'):6.3f} "
              f"{e['shoal_over_1.0'] if e['shoal_over_1.0'] is not None else float('nan'):6.3f} {e['n_shoal']:7d}  "
              f"{[v for v in fo.values()]}")
    print(f"\n{dst}  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
