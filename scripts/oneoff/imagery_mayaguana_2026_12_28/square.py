"""New picture of a whole Sentinel-2 square: python square.py <tile> <dates.json> <out dir> [number of dates]

Same recipe as median.py. Dates: the clearest with low glint (red10 = the 10th percentile of red over the clear water of the square,
from a 320 m overview). Each date is moved by one number per band (the median difference to the middle of all dates on the
overview). Reads the blocks of the layer's own plan, a block at a time; nothing raw is kept, the scene names are written down."""
import concurrent.futures as cf
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window
from scipy.ndimage import binary_dilation

import median as M
from gisnav.imagery import bahamas as B
from gisnav.imagery import s2

MAX_RED10, BS = 10.0, 1024


def tries(fn, *a):
    for k in range(3):
        try:
            return fn(*a)
        except Exception as e:                                             # noqa: BLE001
            err = e
            time.sleep(10 * (k + 1))
    raise err


def read(href, win=None, shape=None):
    with rasterio.Env(**s2.GDAL_ENV), s2._open(href) as d:
        return d.read(window=win, out_shape=shape)


def main(code, dates, dst, n=10):
    dst = Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    c = [q for q in json.loads(Path(dates).read_text())[code] if "err" not in q and q["nodata"] < 0.02 and q["red10"] <= MAX_RED10]
    pick = sorted(sorted(c, key=lambda q: (round(q["bad"], 2), q["red10"]))[:n], key=lambda q: q["date"])
    row = s2.plan(cache_only=True, job=B.S2_JOB)["tiles"][code]
    m = 343
    with cf.ThreadPoolExecutor(8) as ex:
        t = np.stack(list(ex.map(lambda q: tries(read, q["tci"], None, (3, m, m)), pick))).astype(np.float32)
        s = np.stack(list(ex.map(lambda q: tries(read, q["scl"], None, (1, m, m))[0], pick)))
    wat = (s == 6) & (t.max(1) > 0)
    t[np.repeat(~wat[:, None], 3, 1)] = np.nan
    enough = wat.sum(0) >= max(3, n // 2)
    mid = np.nanmedian(t[:, :, enough], axis=0)
    off = np.nanmedian(t[:, :, enough] - mid[None], axis=2).astype(np.float32)          # (date, band)
    print(code, [(q["date"], q["red10"], o.round(1).tolist()) for q, o in zip(pick, off)], flush=True)
    med = s2.median_path(code, B.S2_JOB)
    out = dst / med.name
    shutil.copy2(med, out)

    def block(cr):
        w = Window(cr[0] * BS, cr[1] * BS, min(BS, 10980 - cr[0] * BS), min(BS, 10980 - cr[1] * BS))
        sw = Window(w.col_off // 2, w.row_off // 2, w.width // 2, w.height // 2)
        tci = np.stack([np.moveaxis(tries(read, q["tci"], w), 0, -1) for q in pick])
        scl = np.stack([tries(read, q["scl"], sw)[0] for q in pick]).repeat(2, 1).repeat(2, 2)
        data = tci.max(-1) > 0
        clear = data & ~np.stack([binary_dilation(np.isin(x, s2.CLOUD_SCL), iterations=M.GROW) for x in scl])
        a, k = M.combine(tci, data, clear, off)
        return w, a, float((k < M.MIN_CLEAR).mean())

    few = []
    with rasterio.open(out, "r+") as o, cf.ThreadPoolExecutor(3) as ex:
        for w, a, f in ex.map(block, row["blocks"]):
            o.write(np.moveaxis(a, -1, 0), window=w)
            few.append(f)
    (dst / f"{code}.json").write_text(json.dumps({"code": code, "scenes": [q["id"] for q in pick], "dates": [q["date"] for q in pick], "red10": [q["red10"] for q in pick],
                                                  "offsets": off.round(2).tolist(), "blocks": row["blocks"], "share_under_min_clear": round(float(np.mean(few)), 4)}, indent=1))
    print(code, "done", len(row["blocks"]), "blocks, share with fewer than", M.MIN_CLEAR, "clear dates", round(float(np.mean(few)), 4), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 10)
