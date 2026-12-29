"""Which WebP quality for the mended squares: python quality.py <dir of new medians>      (README.md, "Quality Q")
Draws the zoom 14 and 15 tiles of two zoom 12 blocks as draw.py does, encodes them at each quality without the one-colour rule, and measures flat tiles, block edges, detail and size."""
import io
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy.ndimage import gaussian_filter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "imagery_mayaguana_2026_12_28"))
import draw as D                                                           # noqa: E402
from region import changed                                                 # noqa: E402

from gisnav.imagery import composite as K                                  # noqa: E402
from gisnav.imagery import compaction as C                                 # noqa: E402
from gisnav.imagery import tiles as T                                      # noqa: E402
from gisnav.imagery import water as W                                      # noqa: E402
from gisnav.imagery.compact import is_near_uniform                         # noqa: E402

dec = lambda b: np.asarray(Image.open(io.BytesIO(b)).convert("RGBA"))      # noqa: E731


def stat(ts):
    on, off, det, flat = [], [], [], 0
    for t in ts:
        flat += int(np.ptp(t[..., :3].astype(int), axis=(0, 1)).max() <= 2)
        q = t[..., :3].astype(np.float32).mean(-1)
        for d in (np.abs(np.diff(q, axis=0)).mean(1), np.abs(np.diff(q, axis=1)).mean(0)):
            on.append(d[15::16].mean())
            off.append(np.delete(d, np.s_[15::16]).mean())
        det.append((gaussian_filter(q, 1) - gaussian_filter(q, 5)).std())
    return f"flat {flat:3d} of {len(ts)}  block {np.mean(on) / np.mean(off):.2f}  detail {np.mean(det):.2f}"


def z14(b):
    return {(q[0], q[1]): q[3] for q in D.z14_block(b)[0]}


def z15(b):
    out = {}
    for i in (0, 1):
        for j in (0, 1):
            x, y = 2 * b[0] + i, 2 * b[1] + j
            D.O._REF["med"] = D.G["new"]
            rgba = K.compose(x, y, D.G["pieces"].at(x, y, 13))[0]
            if rgba is not None:
                out |= T.cut_tiles(rgba, x << 2, y << 2, drop_empty=False)
    return out


if __name__ == "__main__":
    D.setup(sys.argv[1], ["17RPJ", "18QTK"])
    lon, lat = -76.94, 22.42
    mid = (int((lon + 180) / 360 * 4096), int((1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * 4096))
    g = changed(["17RPJ"])
    shapely.prepare(g)
    import geopandas as gpd
    x0, y0, x1, y1 = T.tile_range(list(gpd.GeoSeries([g], crs=3857).to_crs(4326).total_bounds), 12)
    best = (-1, None, None)
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            if g.contains(shapely.box(*T.tile_bounds_3857(12, x, y))):
                t = z14((x, y))
                n = sum(is_near_uniform(q, W.SNAP_TOL) for q in t.values())
                if n > best[0]:
                    best = (n, (x, y), t)
    print("Bimini block", best[1], "nearly even tiles", best[0], "| bank block", mid, flush=True)
    for nm, b, t in (("Bimini", best[1], best[2]), ("bank", mid, z14(mid))):
        for z, ts, ix in ((14, t, D.G["f"]["imagery-s2"][1]), (15, z15(b), D.G["f"]["imagery-composite"][1])):
            ts = {k: q for k, q in ts.items() if (q[..., 3] == 255).all() and (o := ix.get(z, *k)) is not None and (dec(o)[..., 3] == 255).all()}
            print(f"{nm} zoom {z}\n  old picture    {stat([dec(ix.get(z, *k)) for k in ts])}\n  uncompressed   {stat(list(ts.values()))}")
            print("  as #1259       " + stat([dec(C.reencode(W.encode(q, 90, snap=True), 87)) for q in ts.values()]), flush=True)
            for q in (87, 90, 92, 95, 97):
                e = [W.encode(v, q) for v in ts.values()]
                print(f"  quality {q}     {stat([dec(v) for v in e])}  {np.mean([len(v) for v in e]) / 1000:.1f} kB", flush=True)
