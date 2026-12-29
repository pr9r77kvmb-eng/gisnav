"""The new picture of the Mayaguana water: python median.py <fetched dir> <out dir> [max red in deep water]

Recipe of the layer (gisnav.imagery.s2.median: per pixel the median of the dates that are clear there) with three additions:
- only dates without sun glint: red in clear deep water at most MAX_RED (glint lifts R, G, B alike, by 2 to 90 here; it is why the
  two squares differed: each had its own few dates);
- each date moved by one number per band onto the common deep-water level, so that a hole in one date leaves no edge;
- the cloud mask grown by GROW pixels, and a pixel flagged in nearly every date (bright sand, surf) takes the median of all dates.
Both squares use the same dates, so they are one picture. Writes copies of the two medians with the Mayaguana window replaced."""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window
from scipy.ndimage import binary_dilation

from gisnav.imagery import bahamas as B
from gisnav.imagery import s2

MAX_RED, GROW, MIN_CLEAR = 12.0, 4, 5
WIN = {"18QXK": (8704, 1024, 2276, 2200), "18QYK": (0, 1500, 4420, 2100)}     # col, row, w, h (10 m), as fetched


def load(f):
    z = np.load(f)
    scl = z["scl"].repeat(2, 0).repeat(2, 1)
    data = z["tci"].max(-1) > 0
    bad = binary_dilation(np.isin(scl, s2.CLOUD_SCL), iterations=GROW)
    return z["tci"], data, data & ~bad, scl == 6


def combine(stack, data, clear, off):
    """(h, w, 4): median of the clear dates after levelling; of all dates where fewer than MIN_CLEAR are clear."""
    f = stack.astype(np.float32) - off[:, None, None, :]
    n = clear.sum(0)
    use = np.where((n >= MIN_CLEAR)[None], clear, data)
    f[~use] = np.nan
    med = np.nanmedian(f, axis=0)
    has = use.any(0)
    out = np.zeros(stack.shape[1:3] + (4,), np.uint8)
    out[..., :3] = np.clip(np.rint(np.nan_to_num(med)), 1, 255)
    out[~has] = 0
    out[..., 3] = has * 255
    return out, n


def main(src, dst, max_red=MAX_RED):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    dates = {}
    for f in sorted(src.glob("*.npz")):
        dates.setdefault(f.name.split("_")[2], {})[f.name.split("_")[1]] = f
    lev, keep = {}, []
    for d, fs in sorted(dates.items()):                       # deep-water level of the date, both squares together
        px = []
        for t, f in fs.items():
            tci, _, clear, wat = load(f)
            dark = clear & wat & (tci[..., 2].astype(int) - tci[..., 0] > 8) & (tci[..., 1].astype(int) - tci[..., 0] < 14)
            px.append(tci[dark][::7])
        px = np.concatenate(px)
        lev[d] = np.median(px, axis=0) if len(px) > 2000 else np.full(3, 255.0)
        if lev[d][0] <= max_red:
            keep.append(d)
    base = np.median([lev[d] for d in keep], axis=0)
    print(len(keep), "of", len(dates), "dates without glint:", {d: lev[d].tolist() for d in keep}, "common level", base.tolist())
    off = np.array([lev[d] - base for d in keep], np.float32)
    rec = {}
    for t, (c, r, w, h) in WIN.items():
        L = [load(dates[d][t]) for d in keep]
        out = np.zeros((h, w, 4), np.uint8)
        nn = []
        for y in range(0, h, 300):                            # strips: the stack of floats stays small
            s = np.s_[y:y + 300]
            out[s], n = combine(np.stack([q[0][s] for q in L]), np.stack([q[1][s] for q in L]), np.stack([q[2][s] for q in L]), off)
            nn.append(n)
        n = np.concatenate(nn)
        med = s2.median_path(t, B.S2_JOB)
        shutil.copy2(med, dst / med.name)
        with rasterio.open(dst / med.name, "r+") as o:
            o.write(np.moveaxis(out, -1, 0), window=Window(c, r, w, h))
        rec[t] = {"window": [c, r, w, h], "scenes": [dates[d][t].stem for d in keep], "clear_dates_median": float(np.median(n)),
                  "share_under_min_clear": round(float((n < MIN_CLEAR).mean()), 4)}
    a, b = (rasterio.open(dst / f"{t}-median.tif") for t in WIN)                # the overlap of the squares must agree
    x0, x1 = b.bounds.left, a.bounds.right
    y1, y0 = b.xy(1500, 0)[1] - 5, b.xy(3220, 0)[1] + 5
    wa, wb = (rasterio.windows.from_bounds(x0, y0, x1, y1, q.transform).round_offsets().round_lengths() for q in (a, b))
    pa, pb = a.read(window=wa).astype(int), b.read(window=wb).astype(int)
    ok = (pa[3] > 0) & (pb[3] > 0)
    rec["overlap_abs_diff"] = {"mean": float(np.abs(pa - pb)[:3][:, ok].mean()), "p99": float(np.percentile(np.abs(pa - pb)[:3][:, ok], 99))}
    rec |= {"level": {d: lev[d].tolist() for d in keep}, "common": base.tolist(), "max_red": max_red, "grow": GROW, "min_clear": MIN_CLEAR}
    (dst / "mayaguana.json").write_text(json.dumps(rec, indent=1))
    print({k: v for k, v in rec.items() if k not in ("level",)})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], *(float(v) for v in sys.argv[3:]))
