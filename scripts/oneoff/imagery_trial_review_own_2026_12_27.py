"""Imagery trial review (#1165): the main numbers by a second route. Shares no code with the scorer.
Heads: dark blobs of the sharp picture = connected pixels at least 8 % darker than the ground round them (median filter of 41 m), 12 to
800 m2, compact. A picture SHOWS a head if the middle disc (0.5 width) is at least 4 % darker than the ring round it (1 to 1.6 widths).
FALSE = the same test at 3000 random places where the sharp picture's own disc and ring agree within 2 %. The two together: AUC, the chance that a
real head looks darker than a bare place (0.5 = guessing), which no contrast stretch can change.
Detail: coherence with the sharp picture (FFT, 128 px tiles, Hann, only tiles at least 90 % clear), by wavelength on the ground.
    python scripts/oneoff/imagery_trial_review_own_2026_12_27.py SITES_DIR OUT.json NAME=FOLDER ..."""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import from_bounds
from scipy import ndimage as nd

BANDS = ((5, 8), (8, 12), (12, 20), (20, 30), (30, 60))


def grey(path, bounds, w, h):
    with rasterio.open(path) as d:
        b = d.bounds
        if b.left > bounds[0] + 1 or b.right < bounds[2] - 1 or b.bottom > bounds[1] + 1 or b.top < bounds[3] - 1:
            return None
        a = d.read((1, 2, 3), window=from_bounds(*bounds, d.transform), out_shape=(3, h, w), resampling=Resampling.cubic, boundless=False)
    return np.log(a.astype(np.float64).mean(0) + 10)


def contrast(lum, rc, wid, px):
    """ring mean less disc mean at places rc with widths wid (m), by integral of small windows."""
    out = np.zeros(len(rc))
    for n, ((r, c), w) in enumerate(zip(rc, wid)):
        k = int(np.ceil(0.8 * w / px)) + 1
        cut = lum[r - k:r + k + 1, c - k:c + k + 1]
        if cut.shape != (2 * k + 1, 2 * k + 1):
            out[n] = np.nan
            continue
        yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
        d = np.hypot(yy, xx) * px / w
        out[n] = cut[(d >= 0.5) & (d <= 0.8)].mean() - cut[d <= 0.25].mean()
    return out


def job(a):
    d, pics = a
    d = Path(d)
    meta = json.loads((d / "site.json").read_text())
    px = meta["px_m"]
    with rasterio.open(d / "truth.tif") as f:
        t = f.read().astype(np.float64)[:3].mean(0)
        bounds, w, h = tuple(f.bounds), f.width, f.height
    with rasterio.open(d / "masks.tif") as f:
        water, clear = f.read(1) > 0, f.read(2) > 0
    t = np.log(np.maximum(t - meta["dark"], 0) + 10) * meta["gain"]
    t2 = nd.gaussian_filter(t, 0.8)
    step = 4                                       # the median ground on a coarse grid, then smooth
    low = nd.zoom(nd.median_filter(t2[::step, ::step], size=int(41 / px / step) | 1), step, order=1)[:h, :w]
    blob, n = nd.label((t2 < low - 0.08) & water)
    area = np.bincount(blob.ravel())[1:] * px * px
    rc, wid = [], []
    for i, s in enumerate(nd.find_objects(blob)):
        if not 12 <= area[i] <= 800:
            continue
        hh, ww = s[0].stop - s[0].start, s[1].stop - s[1].start
        if min(hh, ww) / max(hh, ww) < 0.5 or area[i] / (hh * ww * px * px) < 0.45:
            continue
        r, c = (s[0].start + s[0].stop) // 2, (s[1].start + s[1].stop) // 2
        if clear[r, c]:
            rc.append((r, c)); wid.append(2 * np.sqrt(area[i] / np.pi))
    wid = np.array(wid)
    ct = contrast(t2, rc, wid, px)
    ok = ct > 0.08
    rc, wid = [v for v, k in zip(rc, ok) if k], wid[ok]
    rng = np.random.default_rng(7)
    cand = np.argwhere(nd.binary_erosion(clear, iterations=12))
    cand = [tuple(v) for v in cand[rng.integers(0, len(cand), 9000)]]
    cw = rng.choice(wid, len(cand))
    bare = np.abs(contrast(t2, cand, cw, px)) < 0.02
    crc, cwid = [v for v, k in zip(cand, bare) if k][:3000], cw[bare][:3000]
    P = {"bicubic": grey(d / "s2.tif", bounds, w, h), "composite": grey(d / "composite.tif", bounds, w, h)}
    for nm, folder in pics.items():
        P[nm] = next((g for g in (grey(f, bounds, w, h) for f in sorted(Path(folder).glob("*.tif"))) if g is not None))
    # tiles for the coherence
    N, win = 128, np.outer(np.hanning(128), np.hanning(128))
    tiles = [(r, c) for r in range(0, h - N + 1, N // 2) for c in range(0, w - N + 1, N // 2) if clear[r:r + N, c:c + N].mean() > 0.9]
    fr = np.hypot(*np.meshgrid(np.fft.fftfreq(N, px), np.fft.fftfreq(N, px)))

    def spec(g):
        return np.stack([np.fft.fft2((g[r:r + N, c:c + N] - g[r:r + N, c:c + N].mean()) * win) for r, c in tiles])
    T = spec(t)
    out = {"heads": len(rc), "bare": len(crc), "tiles": len(tiles), "pics": {}}
    for nm, g in P.items():
        a, b = contrast(g, rc, wid, px), contrast(g, crc, cwid, px)
        a, b = a[~np.isnan(a)], np.sort(b[~np.isnan(b)])
        o = {"shown": float((a > 0.04).mean() * 100), "false": float((b > 0.04).mean() * 100),
             "auc": float((np.searchsorted(b, a) / len(b)).mean()), "part": float(np.median(a / contrast(t2, rc, wid, px)[:len(a)]))}
        Q = spec(g)
        for lo, hi in BANDS:
            k = (1 / fr.clip(1e-9) >= lo) & (1 / fr.clip(1e-9) < hi)
            x, y = Q[:, k], T[:, k]
            o[f"r{lo}-{hi}"] = float((x * y.conj()).real.sum() / np.sqrt((abs(x) ** 2).sum() * (abs(y) ** 2).sum() + 1e-12))
        out["pics"][nm] = o
    return d.name, out


def main():
    pics = dict(v.split("=", 1) for v in sys.argv[3:])
    with ProcessPoolExecutor(4) as ex:
        res = dict(ex.map(job, [(str(p.parent), pics) for p in sorted(Path(sys.argv[1]).glob("*/site.json"))]))
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
    names, ids = list(next(iter(res.values()))["pics"]), list(res)
    keys = list(res[ids[0]]["pics"]["bicubic"])
    print("heads", {i: res[i]["heads"] for i in ids})
    print("| picture | " + " | ".join(keys) + " | auc by site |")
    for nm in names:
        v = {k: np.array([res[i]["pics"][nm][k] for i in ids]) for k in keys}
        n = np.array([res[i]["heads"] for i in ids])
        print(f"| {nm} | " + " | ".join(f"{(np.average(v[k], weights=n) if k in ('shown', 'false', 'auc') else np.median(v[k])):.3g}" for k in keys)
              + " | " + " ".join(f"{x:.3f}" for x in v["auc"]) + " |")


main()
