"""Imagery trial review (#1165): writes the mixes as pictures per site, and counts heads only on ground where C has a real picture.
    python scripts/oneoff/imagery_trial_review_extra_2026_12_27.py CACHE SCORES_ROOT OUT_DIR SITES_DIR=set ..."""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import imagery_trial_review_combine_2026_12_27 as K


def one(a):
    import rasterio
    from rasterio.transform import from_bounds
    from scipy.ndimage import gaussian_filter
    d, st, cache, scores, out = a
    S, s, t0, x = K.load(d, Path(cache))
    w = json.loads((Path(cache) / "linear.json").read_text())
    for n in ("linear", "C-else-linear"):
        f = Path(out) / n / f"{s.id}.tif"
        f.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(f, "w", driver="GTiff", width=s.w, height=s.h, count=3, dtype="uint8", crs="EPSG:3857", compress="deflate",
                           transform=from_bounds(*s.bounds, s.w, s.h)) as o:
            o.write(np.moveaxis(K.picture(s, t0, K.RECIPES[n](s, t0, x, w)).astype(np.uint8), -1, 0))
    real = gaussian_filter((np.abs(x["C"]) > 0.004).astype(np.float32), 10) > 0.35
    m = s.marks["dark"]
    on = [bool(real[int(v[0]), int(v[1])]) for v in m]
    if sum(on) < 30:
        return None
    r = {"site": s.id, "share of clear water": round(float(real[s.clear].mean()), 2), "heads": sum(on)}
    for n in ("bicubic", "todays-composite", "A", "B-mosaic", "linear", "C"):
        q = json.loads((Path(scores) / st / f"{n}.json").read_text())["result"][s.id]
        r[n] = [round(100 * sum(z == "found" for z, k in zip(q["_dark_status"], on) if k) / sum(on), 1),
                sum(bool(real[int(p[0]), int(p[1])]) for p in q["_dark_invented"]), sum(bool(real[int(p[0]), int(p[1])]) and p[4] for p in q["_dark_invented"])]
    return r


if __name__ == "__main__":
    cache, scores, out = sys.argv[1:4]
    jobs = [(str(p.parent), v.split("=")[1], cache, scores, out) for v in sys.argv[4:] for p in sorted(Path(v.split("=")[0]).glob("*/site.json"))]
    with ProcessPoolExecutor(4, get_context("spawn")) as ex:
        for r in ex.map(one, jobs):
            if r:
                print(r)
