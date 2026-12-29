"""Is the 'seabed detail' of the old Bimini picture there on the single dates? python single.py <dir>
Two windows of 5 km (`bimini` and `bimini-corner`), the five dates of the old picture and five of the new. Detail = green less its 600 m blur, smoothed over 30 m.
If a pattern lies on the bottom, every date shows it: then dates agree with each other (correlation well above 0). Also: is the old picture made of other dates from pixel to pixel?"""
import concurrent.futures as cf
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.windows import Window
from scipy.ndimage import gaussian_filter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "imagery_mayaguana_2026_12_28"))
import fetch as F                                                          # noqa: E402

from gisnav import paths                                                   # noqa: E402

W = paths.DATA / "work" / "bahamas"
OLD = json.loads((W / "imagery/s2-national/17RPJ-median.json").read_text())["scenes"]
NEW = json.loads((W / "picture3-1265/ready/medians/17RPJ.json").read_text())["scenes"][::2]
N = 500


def det(a):
    g = a[..., 1].astype(np.float32)
    return gaussian_filter(g, 1.5) - gaussian_filter(g, 30)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    m0, m1 = W / "imagery/s2-national/17RPJ-median.tif", W / "picture3-1265/ready/medians/17RPJ-median.tif"
    for nm, lon, lat in (("bimini", -78.94, 25.45), ("bimini-corner", -78.98, 25.36)):
        with rasterio.open(m0) as d:
            x, y = Transformer.from_crs(4326, d.crs, always_xy=True).transform(lon, lat)
            r, c = (int(v) // 2 * 2 - N // 2 for v in d.index(x, y))
        dd = out / nm
        dd.mkdir(parents=True, exist_ok=True)
        base = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/17/R/PJ/{}/{}/{}/{}.tif"
        jobs = [{"id": i, **{k: base.format(i.split("_")[2][:4], int(i.split("_")[2][4:6]), i, k.upper()) for k in ("tci", "scl")}, "col": c, "row": r, "w": N, "h": N} for i in OLD + NEW]
        with cf.ThreadPoolExecutor(4) as ex:
            print(nm, [q for q in ex.map(lambda j: F.one(j, dd), jobs) if q[0].startswith("FAILED")])
        a = {}
        for i in OLD + NEW:
            z = np.load(dd / f"{i}.npz")
            t, cl = z["tci"], np.isin(z["scl"].repeat(2, 0).repeat(2, 1), F.s2.CLOUD_SCL)
            a[i] = t
            print("  ", "old" if i in OLD else "new", i, "cloud share", round(float(cl.mean()), 2), "median RGB", np.median(t, axis=(0, 1)).astype(int).tolist(), "detail", round(float(det(t).std()), 2))
        med = []
        for m in (m0, m1):
            with rasterio.open(m) as d:
                med.append(np.moveaxis(d.read(window=Window(c, r, N, N)), 0, -1))
        cor = lambda p, q: float(np.corrcoef(det(p).ravel(), det(q).ravel())[0, 1])                       # noqa: E731
        print("   detail of the old picture", round(float(det(med[0]).std()), 2), "new", round(float(det(med[1]).std()), 2), "| old against new picture", round(cor(*med), 2))
        print("   dates of the old picture with each other", [round(cor(a[p], a[q]), 2) for p, q in itertools.combinations(OLD, 2)])
        print("   dates of the new picture with each other", [round(cor(a[p], a[q]), 2) for p, q in itertools.combinations(NEW, 2)])
        print("   old picture against the old dates", [round(cor(med[0], a[p]), 2) for p in OLD], "| against the new dates", [round(cor(med[0], a[p]), 2) for p in NEW])
        lv = np.stack([np.median(a[p].reshape(-1, 3), 0) for p in OLD])
        print("   the old dates differ in level, mean of RGB:", [round(float(v), 1) for v in lv.mean(1)], flush=True)
        from PIL import Image
        Image.fromarray(np.concatenate([np.concatenate([med[0][..., :3], *[a[p] for p in OLD]], 1), np.concatenate([med[1][..., :3], *[a[p] for p in NEW]], 1)])).save(out / f"{nm}.png")
