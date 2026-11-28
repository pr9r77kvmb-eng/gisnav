"""Encoding comparison on a sub-box (decision 0009): python -m gisnav.terrain.compare <region> <sub-box>.

Reads the region's zoom-grid DEMs (built by terrain.dem), crops the sub-box, and encodes hillshade, slope classes and
terrain-RGB at z10/z12/z14 in each candidate format. Lossy formats report RMSE / max error against the lossless image
(grey levels of 255). Contours-only size for the same tiles is read from the built contours.pmtiles.
Writes data/work/<region>/terrain/encoding-compare-<sub-box>.json.
"""
from __future__ import annotations

import json
import sys

import numpy as np

from .. import paths
from ..regions import get
from . import build, masks, raster
from .grid import TILE, zoom_grid

ZOOMS = (10, 12, 14)
HS_FORMATS = [("png", 0), ("webp", 0), ("webpq", 70), ("webpq", 80), ("webpq", 90), ("jpg", 75), ("jpg", 85),
              ("jpg", 90)]


def _crop(path, g_reg, g_sub, halo=1):
    a = raster.read_rows(path, (g_sub.y0 - g_reg.y0) * TILE, g_sub.height, halo=halo)
    c0 = (g_sub.x0 - g_reg.x0) * TILE
    return a[:, c0:c0 + g_sub.width + 2 * halo] if halo else a[:, c0:c0 + g_sub.width]


def _err(a, b):
    b = b[..., 0] if b.ndim == 3 else b
    e = b.astype(float) - a.astype(float)
    return float(np.sqrt((e ** 2).mean())), float(np.abs(e).max())


def run(region: str, sub_box: str) -> dict:
    r = get(region)
    sb = r.sub_boxes[sub_box].bbox
    w = paths.work(region, "terrain")

    class _C:   # minimal ctx for build helpers
        tiny_bbox = None
        bbox = r.box.bbox
        region = r

        def work(self, g):
            return paths.work(region, g)
    ctx = _C()
    reg_bb = build.data_bbox(ctx)
    cfg = build.config(region)
    land = build.land_clip(ctx, 3857)
    out = {"region": region, "sub_box": sub_box, "bbox": sb, "zooms": {}}
    bands = cfg.get("slope_bands_deg")
    for z in ZOOMS:
        g_reg, g_sub = zoom_grid(reg_bb, z), zoom_grid(sb, z)
        dem = _crop(w / f"dem_z{z}.tif", g_reg, g_sub)
        lats = g_sub.row_lats(0, g_sub.height)
        zf = cfg["hillshade"].get("z_factor", 1.0) * (cfg["hillshade"].get("z_factor_lowzoom", 1) if z <= 10 else 1)
        hs = raster.hillshade(dem, lats, z, z_factor=zf)
        core = dem[1:-1, 1:-1]
        alpha = np.isfinite(core)
        if land is not None:
            alpha &= masks.rasterize(land, g_sub)
        res: dict = {}
        tiles = list(raster.tiles_from_array(hs, g_sub, alpha=alpha, skip_value=None))
        res["tiles"] = len(tiles)
        for fmt, q in HS_FORMATS:
            if fmt == "jpg" and land is not None:
                continue                      # no alpha in JPEG: cannot keep hillshade off the water
            tot, errs = 0, []
            for _, _, t, a in tiles:
                aa = None if a.all() else a.astype(np.uint8) * 255
                b = raster.encode(np.ascontiguousarray(t), fmt, quality=q or 80, alpha=aa)
                tot += len(b)
                if fmt in ("webpq", "jpg"):
                    d = raster.decode(b)
                    d = d[..., 0] if d.ndim == 3 else d
                    errs.append(_err(t[a], d[a]))
            key = f"hillshade.{fmt}{q or ''}"
            res[key] = {"bytes": tot}
            if errs:
                res[key] |= {"rmse": round(float(np.mean([e[0] for e in errs])), 2),
                             "max_err": float(np.max([e[1] for e in errs]))}
        for qm in (0.1, 1.0):
            rgb = raster.mapbox_rgb(np.where(alpha, core, 0.0), qm)
            for fmt in ("png", "webp"):
                tot = sum(len(raster.encode(np.ascontiguousarray(t), fmt))
                          for _, _, t, _ in raster.tiles_from_array(rgb, g_sub, alpha=alpha, skip_value=None))
                res[f"terrain-rgb-{qm}m.{fmt}"] = {"bytes": tot}
        if bands:
            sc = raster.slope_classes(raster.slope_deg(dem, lats, z), bands)
            pal = [tuple(int(b["color"][i:i + 2], 16) for i in (1, 3, 5)) for b in bands]
            for fmt in ("png", "webp"):
                tot = sum(len(raster.encode(np.ascontiguousarray(t), fmt, palette=pal))
                          for _, _, t, _ in raster.tiles_from_array(sc, g_sub, skip_value=0))
                res[f"slope.{fmt}"] = {"bytes": tot}
        cp = paths.PACKS / region / "tiles" / "contours.pmtiles"
        if cp.exists():
            keys = {(z, x, y) for x in range(g_sub.x0, g_sub.x0 + g_sub.nx) for y in range(g_sub.y0, g_sub.y0 + g_sub.ny)}
            res["contours.mvt"] = {"bytes": sum(len(b) for zz, x, y, b in raster.iter_pmtiles(cp)
                                                if (zz, x, y) in keys)}
        out["zooms"][z] = res
        print(z, json.dumps(res), flush=True)
    (w / f"encoding-compare-{sub_box}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
