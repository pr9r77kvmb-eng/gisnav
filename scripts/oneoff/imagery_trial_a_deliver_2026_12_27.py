"""Imagery trial, method A (task #1162): z17 results to the z16 pictures that are delivered (mean of 2 x 2 pixels), with a format check.

    PY scripts/oneoff/imagery_trial_a_deliver_2026_12_27.py OUT_FOLDER=SETTING ...

OUT_FOLDER is under work-A/out, SETTING under deliver/A. Used: e2t-x1.5-k.8=own-x1.5-keep (the entry) and e2t-x1.5=own-x1.5.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds

TRIAL = Path("/data/gisnav/data/work/bahamas/sr-trial")
Z16 = 2.388657133911758


def one(job):
    src, name, area = job
    with rasterio.open(TRIAL / "work-A" / "out" / src / f"{area['id']}.tif") as d:
        x, b, p = d.read(), d.bounds, d.profile
    h, w = x.shape[1] // 2, x.shape[2] // 2
    p.update(width=w, height=h, transform=from_bounds(*b, w, h))
    out = TRIAL / "deliver" / "A" / name / f"{area['id']}.tif"
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", **p) as d:
        d.write(np.rint(x.reshape(3, h, 2, w, 2).mean((2, 4), dtype=np.float32)).astype(np.uint8))
    with rasterio.open(out) as d:
        assert d.count == 3 and d.nodata is None and d.is_tiled and d.compression.name == "deflate", out
        assert np.allclose(d.bounds, area["bounds_3857"], atol=.01) and abs(d.transform.a - Z16) < 1e-6, out


if __name__ == "__main__":
    areas = json.loads((TRIAL / "areas.json").read_text())
    jobs = [(*s.split("="), a) for s in sys.argv[1:] for a in areas]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(one, jobs))
    print(len(jobs), "files ok")
