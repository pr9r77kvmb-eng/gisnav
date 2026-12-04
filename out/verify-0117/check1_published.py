"""verify-bahamas-0117 check 1: no published (charted) figure changed in the built 0.1.17 routing raster.

Compares every z14 and z11 tile of the ENC-only raster (data/work/bahamas/waterroute/depth.pmtiles) with the built
pack's routing/depth.pmtiles. A charted cell (ENC value != 255) may differ only by the decision 0049 band fill:
deeper, plane-1 code 7 / 8, cell centre inside a wide DEPARE band, old value == band DRVAL1 value, new value <= band
DRVAL2 value and <= the shoalest charted sounding in the cell and its 8 neighbours. Everything else is a violation.
Also compares against the 0050 evaluation raster (data/work/bahamas/depthconf/depth-channels-0050-eval.pmtiles).
Writes out/verify-0117/check1.json.
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from gisnav import paths
from gisnav import waterroute as W

TILE = 256
N = TILE * TILE


def tiles(path: Path) -> dict:
    from pmtiles.reader import MmapSource, Reader, all_tiles
    f = path.open("rb")
    src = MmapSource(f)
    out = {}
    for (z, x, y), blob in all_tiles(src):
        out[(z, x, y)] = blob
    f.close()
    return out


def planes(blob):
    a = np.frombuffer(gzip.decompress(blob), dtype=np.uint8)
    return a[:N].reshape(TILE, TILE), a[N:2 * N].reshape(TILE, TILE), len(a) // N


def tile_transform(z, x, y):
    from rasterio.transform import from_bounds
    b = W.tile_bounds_m(z, x, y)
    return from_bounds(*b, TILE, TILE), b


def main() -> int:
    region = "bahamas"
    enc_p = paths.work(region, "waterroute") / "depth.pmtiles"
    built_p = paths.PACKS / region / "routing" / "depth.pmtiles"
    eval_p = paths.work(region, "depthconf") / "depth-channels-0050-eval.pmtiles"
    out_dir = paths.REPO / "out" / "verify-0117"
    enc, built = tiles(enc_p), tiles(built_p)
    ev = tiles(eval_p) if eval_p.exists() else {}
    rep = {"enc": str(enc_p), "built": str(built_p), "enc_tiles": Counter(k[0] for k in enc),
           "built_tiles": Counter(k[0] for k in built)}
    missing = [k for k in enc if k not in built]
    rep["enc_tiles_missing_in_built"] = len(missing)
    changed_tiles = []
    stats = Counter()
    for k, blob in enc.items():
        z = k[0]
        d0, c0, _ = planes(blob)
        if k in built:
            d1, c1, npl = planes(built[k])
        else:
            d1 = np.full((TILE, TILE), 255, np.uint8)
            c1 = np.zeros((TILE, TILE), np.uint8)
        charted = d0 != W.NODATA
        stats[f"z{z}_charted_cells"] += int(charted.sum())
        dif = charted & (d0 != d1)
        if z == W.Z_COARSE:
            # coarse = deepest fine value of 8x8 cells, satellite fill beside the chart may raise it legitimately;
            # count only, the fine level is the published-figure test
            stats["z11_changed_cells"] += int(dif.sum())
            stats["z11_lowered_cells"] += int((dif & (d1.astype(int) < d0)).sum())
            continue
        stats["z14_land0_changed"] += int((charted & (d0 == 0) & (d0 != d1)).sum())
        zoc_dif = charted & ~dif & (c0 != c1)
        stats["z14_zoc_changed_same_depth"] += int(zoc_dif.sum())
        if dif.any():
            changed_tiles.append((k, d0, c0, d1, c1, dif))
            stats["z14_changed_cells"] += int(dif.sum())

    # classify changed cells against the wide bands and soundings
    import geopandas as gpd
    import pyogrio
    import rasterio.features as RF
    from gisnav import depthconf as D
    full = paths.work(region, "marine") / "marine-full.gpkg"
    wide = D.wide_bands(full)
    wide = wide[wide["wide"]].to_crs(3857)
    snd = pyogrio.read_dataframe(full, layer="soundg")
    snd = snd[snd.geometry.notna()]
    print("soundg columns", list(snd.columns), flush=True)
    dcol = [c for c in snd.columns if c.lower() in ("depth_m", "valsou_m", "depth", "valsou")]
    snd = snd.to_crs(3857)
    sx, sy = snd.geometry.x.values, snd.geometry.y.values
    sv = np.array([W.enc_ft(W.charted_ft(v)) for v in snd[dcol[0]].values]) if dcol else None
    viol = Counter()
    examples = []
    for (z, x, y), d0, c0, d1, c1, dif in changed_tiles:
        tr, b = tile_transform(z, x, y)
        sub = wide.cx[b[0]:b[2], b[1]:b[3]]
        lo = np.zeros((TILE, TILE), np.int16)
        hi = np.zeros((TILE, TILE), np.int16)
        if len(sub):
            # centre rule; where bands overlap keep the smallest hi / check against any band (conservative: max lo)
            hi_s = sub.sort_values("hi", ascending=False)
            hi = RF.rasterize(zip(hi_s.geometry, hi_s["hi"]), out_shape=(TILE, TILE), transform=tr, fill=0,
                              all_touched=False, dtype="int16")
            lo_s = sub.sort_values("lo")
            lo = RF.rasterize(zip(lo_s.geometry, lo_s["lo"]), out_shape=(TILE, TILE), transform=tr, fill=0,
                              all_touched=False, dtype="int16")
        cap = np.full((TILE, TILE), 32767, np.int16)
        if sv is not None:
            cw = (b[2] - b[0]) / TILE
            m = (sx >= b[0] - cw) & (sx <= b[2] + cw) & (sy >= b[1] - cw) & (sy <= b[3] + cw)
            for px, py, v in zip(sx[m], sy[m], sv[m]):
                c = int((px - b[0]) // cw)
                r = int((b[3] - py) // cw)
                r0, r1, q0, q1 = max(r - 1, 0), min(r + 2, TILE), max(c - 1, 0), min(c + 2, TILE)
                if r0 < r1 and q0 < q1:
                    cap[r0:r1, q0:q1] = np.minimum(cap[r0:r1, q0:q1], v)
        o, n = d0.astype(np.int16), d1.astype(np.int16)
        bad = {
            "lowered": dif & (n < o),
            "land_or_hazard_opened": dif & (o == 0),
            "code_not_7_8": dif & ~np.isin(c1, (7, 8)),
            "not_in_wide_band": dif & (hi == 0),
            "old_not_band_drval1": dif & (hi > 0) & (o != lo),
            "deeper_than_drval2": dif & (hi > 0) & (n > hi),
            "deeper_than_sounding_3x3": dif & (n > cap),
            "to_nodata": dif & (n == W.NODATA),
        }
        for name, m in bad.items():
            cnt = int(m.sum())
            if cnt:
                viol[name] += cnt
                if len(examples) < 40:
                    rr, cc = np.argwhere(m)[0]
                    gx, gy = x * TILE + cc + 0.5, y * TILE + rr + 0.5
                    lon, lat = W.cell_lonlat(gx, gy, z)
                    examples.append({"kind": name, "lon": round(lon, 5), "lat": round(lat, 5), "enc": int(o[rr, cc]),
                                     "built": int(n[rr, cc]), "code": int(c1[rr, cc]), "band_lo": int(lo[rr, cc]),
                                     "band_hi": int(hi[rr, cc]), "snd_cap": int(cap[rr, cc]), "cells": cnt})
        stats["changed_code7"] += int((dif & (c1 == 7)).sum())
        stats["changed_code8"] += int((dif & (c1 == 8)).sum())
    rep["stats"] = dict(stats)
    rep["violations"] = dict(viol)
    rep["examples"] = examples

    # built vs the 0050 evaluation raster (the planned result), fine depth plane
    if ev:
        diff_cells = diff_tiles = only = 0
        dz = Counter()
        for k, blob in built.items():
            if k[0] != W.Z_FINE:
                continue
            d1, c1, _ = planes(blob)
            if k not in ev:
                only += 1
                continue
            e1, _, _ = planes(ev[k])
            m = d1 != e1
            if m.any():
                diff_tiles += 1
                diff_cells += int(m.sum())
                dd = d1.astype(int)[m] - e1.astype(int)[m]
                dz["built_deeper"] += int((dd > 0).sum())
                dz["built_shoaler"] += int((dd < 0).sum())
        rep["vs_eval_0050"] = {"tiles_only_in_built": only, "tiles_differ": diff_tiles, "cells_differ": diff_cells,
                               **dz, "eval_fine_tiles": sum(1 for k in ev if k[0] == W.Z_FINE)}
    rep["enc_tiles"] = {f"z{k}": v for k, v in rep["enc_tiles"].items()}
    rep["built_tiles"] = {f"z{k}": v for k, v in rep["built_tiles"].items()}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "check1.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in rep.items() if k != "examples"}, indent=1))
    print("examples", json.dumps(examples[:10], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
