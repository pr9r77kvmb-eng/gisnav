"""Imagery trial, method A (task #1162), step 4: strength and the fallback masks.

    flock /data/runner/locks/gpu-sr.lock PY scripts/oneoff/imagery_trial_a_mask_2026_12_27.py WORK FROM --set NAME k=v [k=v ...]
        [--set NAME2 ...] [--areas ...]

FROM = a folder of `tune apply` (its *-parts.npz hold the answer, the members' spread and the expected error), or of a
sampling model of step 2 (the samples' mean, with their spread as the uncertainty).
strength=k  the answer times this (1).
sure=k      where the answer's own size (rms over about 12 m) is under k times its uncertainty (expected error and spread, same
            window) it fades out: the plain picture stays (0 = off).
agree=c     a round patch that the answer adds or deepens stays only where BOTH real pictures, Sentinel-2 (2024 to 2026) and the
            mosaic (2020), show at least the share c of its contrast there, same sign and like width; else a soft disc of the
            plain picture is put back (0 = off).
s2=c        the same, asked of Sentinel-2 alone (0 = off).
keep=c      a round patch that today's picture and the mosaic both show, and that the answer weakened to under c of its contrast,
            is put back (0 = off).
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).parent))
from imagery_trial_a_published_2026_12_27 import base17, up, write  # noqa: E402
from imagery_trial_a_tune_2026_12_27 import gauss, paint  # noqa: E402

RIM, PX = 32, 1.07
WIDTHS = (4.0, 5.66, 8.0, 11.3, 16.0, 22.6, 32.0)
FLOOR = 0.05                         # least contrast (log brightness) of a patch looked at
DEV = "cuda" if torch.cuda.is_available() else "cpu"


def blobs(t: torch.Tensor) -> torch.Tensor:
    """(h, w) -> (widths, h, w): contrast of a round patch of every width at every pixel, dark positive; a disc of contrast c and that
    width gives c at its centre (scaled Laplacian of a Gaussian)."""
    out = []
    for d in WIDTHS:
        s = d / 2 / math.sqrt(2) / PX
        g = gauss(t[None, None], s)[0, 0]
        lap = F.pad(g[None, None], (1, 1, 1, 1), mode="replicate")[0, 0]
        lap = lap[2:, 1:-1] + lap[:-2, 1:-1] + lap[1:-1, 2:] + lap[1:-1, :-2] - 4 * g
        out.append(lap * s * s / 0.7358)
    return torch.stack(out)


def near(b: torch.Tensor) -> torch.Tensor:
    """The strongest value within max(4 m, half the width) and one step of width, for every width and pixel."""
    w = torch.stack([b[max(k - 1, 0):k + 2].amax(0) for k in range(len(WIDTHS))])
    return torch.stack([F.max_pool2d(w[k][None, None], 2 * h + 1, 1, h)[0, 0] for k, d in enumerate(WIDTHS)
                        for h in [max(3, round(max(4.0, d / 2) / PX))]])


def tops(b: torch.Tensor) -> torch.Tensor:
    """True at the tops: strongest in its own width's neighbourhood and against the next widths."""
    out = []
    for k, d in enumerate(WIDTHS):
        h = max(1, round(d / 2 / PX))
        side = torch.stack([b[q] for q in (k - 1, k + 1) if 0 <= q < len(WIDTHS)]).amax(0)
        out.append((b[k] >= FLOOR) & (b[k] >= side) & (b[k] >= F.max_pool2d(b[k][None, None], 2 * h + 1, 1, h)[0, 0]))
    return torch.stack(out)


@torch.no_grad()
def find(t0, t1, tm, rule, n: int = 1536, lap: int = 96):
    """Tops picked by rule(b0, b1, bm) -> bool (widths, h, w), over the picture in tiles: rows (row, col, disc radius px)."""
    H, W = t0.shape
    rows = []
    for i in range(0, H, n):
        for j in range(0, W, n):
            i0, j0, i1, j1 = max(i - lap, 0), max(j - lap, 0), min(i + n + lap, H), min(j + n + lap, W)
            b = [blobs(torch.from_numpy(t[i0:i1, j0:j1]).to(DEV)) for t in (t0, t1, tm)]
            for sg in (1, -1):
                for k, y, x in torch.nonzero(rule(*(v * sg for v in b))).cpu().numpy():
                    if i <= y + i0 < i + n and j <= x + j0 < j + n:
                        rows.append((y + i0, x + j0, max(WIDTHS[k] / 2 / PX * 1.3, 3)))
    return rows


def discs(shape, rows) -> np.ndarray:
    """1 on soft discs (row, col, radius px) and 0 elsewhere."""
    m = np.zeros(shape, np.float32)
    for i, j, r in rows:
        k = int(np.ceil(1.6 * r))
        a, b = max(i - k, 0), max(j - k, 0)
        yy, xx = np.ogrid[a:min(i + k + 1, shape[0]), b:min(j + k + 1, shape[1])]
        q = np.sqrt((yy - i) ** 2 + (xx - j) ** 2) / r
        s = np.s_[a:a + yy.size, b:b + xx.size]
        m[s] = np.maximum(m[s], np.clip((1.6 - q) / 0.6, 0, 1))
    return m


def answer(p, t0, tm, strength=1.0, sure=0.0, agree=0.0, s2=0.0, keep=0.0):
    """The masked answer and what the masks did."""
    r, note = p["r"].astype(np.float32) * strength, {}
    if sure > 0:
        def rms(*v):
            q = sum(torch.from_numpy(x.astype(np.float32)).to(DEV)[None, None] ** 2 for x in v)
            return gauss(q, 6 / PX)[0, 0].sqrt().cpu().numpy()
        m = np.clip((rms(p["r"]) / np.maximum(rms(p["err"], p["spread"]), 1e-4) - sure * 0.75) / (sure * 0.5), 0, 1)
        r *= m
        note["share kept by sureness"] = round(float(m.mean()), 3)
    if keep > 0:
        rows = find(t0, t0 + r, tm, lambda b0, b1, bm: tops(b0) & (near(b1) < keep * b0) & (near(bm) >= 0.4 * b0))
        r *= 1 - discs(r.shape, rows)
        note["patches of today's picture put back"] = len(rows)
    if agree > 0 or s2 > 0:
        def lone(b0, b1, bm):
            bad = near(b0) < max(agree, s2) * b1
            return tops(b1) & (b1 > 1.05 * b0) & (bad | (near(bm) < agree * b1) if agree > 0 else bad)
        k = 0
        for _ in range(2):                                          # a disc put back can bare a neighbour: look twice
            rows = find(t0, t0 + r, tm, lone)
            k += len(rows)
            r *= 1 - discs(r.shape, rows)
        note["new patches taken out"] = k
    return r, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("src")
    ap.add_argument("--set", dest="sets", action="append", nargs="+", required=True)
    ap.add_argument("--areas", nargs="*", default=["O1", "O2", "O3", "O4", "O5", "O6"])
    a = ap.parse_args()
    r15 = 6378137 * 2 * np.pi / 256 / 2 ** 15
    for area in a.areas:
        z = dict(np.load(a.work / "area" / f"{area}.npz"))
        base = base17(z)
        if (f := a.work / "out" / a.src / f"{area}-parts.npz").exists():
            p = dict(np.load(f))
        else:                                                       # a sampling model: the samples' mean and their spread
            import rasterio
            with rasterio.open(a.work / "out" / f"{a.src}-mean" / f"{area}.tif") as d:
                m = d.read().astype(np.float32).mean(0)
            sp = np.load(a.work / "out" / a.src / f"{area}-spread.npy")
            p = {"r": np.log(m + 10) - np.log(np.maximum(base.mean(0), 0) + 10), "spread": sp, "err": sp * 0}
        mo = up(np.moveaxis(z["mosaic"][..., :3], -1, 0), 4)[:, RIM * 4:-RIM * 4, RIM * 4:-RIM * 4].mean(0)
        t0, tm = (np.log(np.maximum(v, 0) + 10).astype(np.float32) for v in (base.mean(0), mo))
        for name, *kv in a.sets:
            t = time.time()
            r, note = answer(p, t0, tm, **{k: float(v) for k, v in (x.split("=") for x in kv)})
            write(a.work / "out" / name / f"{area}.tif", paint(base, r), z["bounds"] + np.array([1, 1, -1, -1]) * RIM * r15)
            print(name, area, note, f"{time.time() - t:.1f} s", flush=True)


if __name__ == "__main__":
    main()
