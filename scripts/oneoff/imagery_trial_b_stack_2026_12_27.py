"""Imagery trial, method B (task #1163): one 5 m picture from many Sentinel-2 passes, without a learned model.

Model, per band and per window of 2.56 km: pass k = the ground x, blurred by the known blur H of the instrument, moved by the
pass's own sub-pixel shift s_k, times its contrast g_k, taken every 10 m, plus waves and noise of the spectrum N. Solved in the
frequency domain: each 10 m frequency holds four ground frequencies folded on each other (5 m grid); the shifts differ, so the
passes give as many equations. A prior spectrum P (what this window's own coarser waves say, carried on as a power law) keeps
what no pass can tell at nought: the answer turns soft there, it does not invent. Multi-frame Wiener restoration.

Passes are used after taking off their slow part (haze, water colour, tide: waves over about 400 m). Pixels far off the median of
the passes (cloud, glint, boats, moved sand) take the median's value before the solve.

What it can and cannot do: docs/research/2026-12-27-imagery-trial-B.md. STACK_CPU=1 in the environment: no GPU.

As a module: load(), stack(). The command line makes pictures: see main()."""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
from scipy.fft import fftfreq
from scipy.ndimage import gaussian_filter, map_coordinates

try:
    if os.environ.get("STACK_CPU"):
        raise ImportError("processor asked for")
    import cupy as xp
    from cupyx.scipy import fft
    xp.cuda.Device(0).compute_capability
except Exception:                                                     # noqa: BLE001: no GPU: the same on the processor, slowly
    xp = np
    from scipy import fft

LR = 10.0                     # metres per Sentinel-2 pixel
SIGMA = 5.2                   # m; Gaussian blur with a contrast of 0.26 at 20 m waves (ESA: 0.15 to 0.30)
SLOW = 8.0                    # 10 m pixels (sigma): the slow part taken off each pass
WIN, STEP = 256, 160          # window and step, 10 m pixels
SINCE = "2021"                # older passes show an older bottom and do not raise the score
PRIOR, CUT = 0.3, 6.0          # factor on the prior spectrum and spread at which a pixel counts as cloud or glint: set on the open sites
SCALE = 0.115                 # steps of today's 8 bit picture per unit of reflectance x 10000 (measured at four areas: 0.10 to 0.125)
# settings, chosen on the open sites: share of the stack's true contrast shown, share of the Planet composite's fine waves (under
# about 45 m). More contrast finds few more real patches and invents many. The mosaic keeps its licence, CC BY-NC-SA 4.0.
# stack-full is there for the eye only: it breaks the rules on invented patches.
SETTINGS = {"stack": (0.52, 0.0), "stack-mosaic": (0.4, 0.4), "stack-full": (1.0, 0.0)}
KEEP = 20.0                   # m (sigma): today's picture gives the waves over about 100 m
ALIAS = [(i, j) for i in (0, -1) for j in (0, -1)]


def load(work: Path, area: str, since=SINCE, until="2027", tile=None):
    """Passes of one area on one UTM tile: reflectance x 10000 as float32 (k, 4, h, w), list of dicts, grid."""
    a, meta, grid = [], [], None
    for f in sorted((work / "passes" / area).glob("*.npz")):
        if f.name.endswith(".tmp.npz") or (tile and not f.name.startswith(tile)) or not since <= f.name[6:16] < until:
            continue
        z = np.load(f)
        g = (int(z["epsg"]), tuple(z["transform"]), tuple(int(v) for v in z["win"]))
        grid = grid or g
        if g != grid:
            raise ValueError(f"{f.name}: another grid; give the tile")
        s = z["scale"]
        b = z["bands"].astype(np.float32)
        if s[0, 0] < 0.5:                       # collection 1 keeps the offset of -1000 in the file; the older files have it taken off
            b = (b * s[:, :1, None] + s[:, 1:, None]).astype(np.float32) * 1e4
        b[:, z["bands"].min(0) == 0] = np.nan
        a.append(b)
        meta.append(json.loads(str(z["meta"])))
    a = np.stack(a)
    if np.isnan(a).any():                       # a few pixels without data: the median of the other passes
        med = np.nanmedian(a[::max(1, len(a) // 15)], 0)
        for v in a:
            v[...] = np.where(np.isnan(v), np.nan_to_num(med), v)
    return a, meta, grid


def host(a):
    return a if isinstance(a, np.ndarray) else a.get()


def slow(a: np.ndarray, sig: float = SLOW) -> np.ndarray:
    return gaussian_filter(a, (0,) * (a.ndim - 2) + (sig, sig), mode="nearest")


def fit_all(y, ref, mask=None):
    """Per pass, robust least squares of y (k, h, w) on ref's two slopes and ref: (k, 4) = shift dx, dy in pixels (y shows the
    ground moved by it), contrast against ref, spread of the rest."""
    gy, gx = xp.gradient(ref)
    A = xp.stack([gx.ravel(), gy.ravel(), ref.ravel()])               # (3, m)
    AA = xp.stack([A[i] * A[j] for i in range(3) for j in range(3)])
    v = y.reshape(len(y), -1)
    w = xp.ones_like(v)
    for _ in range(3):
        M = (w @ AA.T).reshape(-1, 3, 3) + 1e-3 * xp.eye(3, dtype=xp.float32)
        c = xp.linalg.solve(M.astype(xp.float64), ((w * v) @ A.T).astype(xp.float64)[..., None])[..., 0].astype(xp.float32)
        r = v - c @ A
        s = 1.4826 * xp.median(xp.abs(r), axis=1) + 1e-6
        w = (xp.abs(r) < 3 * s[:, None]).astype(xp.float32)
    g = xp.maximum(c[:, 2], 1e-3)
    return xp.stack([-c[:, 0] / g, -c[:, 1] / g, c[:, 2], s], 1)


def shift_gain(y: np.ndarray, ref: np.ndarray):
    """fit_all of one picture."""
    return tuple(float(v) for v in host(fit_all(xp.asarray(y, xp.float32)[None], xp.asarray(ref, xp.float32)))[0])


def move(a, sh):
    """Pictures (k, h, w) moved back by their shifts (k, 2: dx, dy), by phase: the value at x + d. The rim wraps round."""
    fy, fx = xp.asarray(fftfreq(a.shape[1]), xp.float32), xp.asarray(fftfreq(a.shape[2]), xp.float32)
    sh = xp.asarray(sh, xp.float32)
    A = fft.fft2(a.astype(xp.float32), axes=(1, 2))
    A = xp.repeat(A, len(sh), 0) if len(A) == 1 else A
    A *= xp.exp(2j * np.pi * fy[None] * sh[:, 1:]).astype(xp.complex64)[:, :, None]
    A *= xp.exp(2j * np.pi * fx[None] * sh[:, :1]).astype(xp.complex64)[:, None, :]
    return fft.ifft2(A, axes=(1, 2)).real


def freqs(n: int):
    """Per 10 m frequency the four ground frequencies on the 5 m grid (cycles per 10 m pixel): fy, fx (4, n, n)."""
    f = fftfreq(n)
    fy, fx = np.meshgrid(f, f, indexing="ij")
    sy, sx = np.where(fy >= 0, 1, -1), np.where(fx >= 0, 1, -1)
    return np.stack([fy + i * sy for i, _ in ALIAS]), np.stack([fx + j * sx for _, j in ALIAS])


def radial(p: np.ndarray, r: np.ndarray, edges: np.ndarray) -> np.ndarray:
    k = np.digitize(r.ravel(), edges)
    n = np.bincount(k, minlength=len(edges) + 1)
    return (np.bincount(k, p.ravel(), minlength=len(edges) + 1) / np.maximum(n, 1))[1:-1]


def lattice(w2: np.ndarray, sh: np.ndarray, sg: np.ndarray) -> np.ndarray:
    """Sum over the passes of w2 * the phase between two folded frequencies, (4, 4, n, n). They lie whole 10 m frequencies apart,
    so the sum depends on the pair and on the frequency's quadrant alone."""
    n, out = len(sg), np.zeros((4, 4, len(sg), len(sg)), np.complex64)
    for a, (i, j) in enumerate(ALIAS):
        for b, (l, m) in enumerate(ALIAS):
            for qy in (1, -1):
                for qx in (1, -1):
                    v = (w2 * np.exp(2j * np.pi * ((i - l) * qy * sh[:, 1] + (j - m) * qx * sh[:, 0]))).sum()
                    out[a, b][np.ix_(sg == qy, sg == qx)] = v
    return out


def solve(y, sh, g, var, sigma: float, prior: float, iters: int, cut: float = CUT, clean: bool = True):
    """One window of one band. y (k, n, n) without slow part, sh (k, 2) dx dy, g contrast, var variance of the rest. Returns the
    5 m window (2n, 2n) and a dict of facts. prior: factor on the prior spectrum (1 = as estimated)."""
    k, n, _ = y.shape
    fy, fx = freqs(n)
    rr = np.hypot(fy, fx)
    f0 = fftfreq(n)
    sg = np.where(f0 >= 0, 1, -1)
    shc, w2 = host(sh), host(g * g / var).astype(np.float64)
    H = xp.asarray(np.exp(-2 * (np.pi * sigma / LR * rr) ** 2), xp.float32)
    py, px = (xp.asarray(np.exp(-2j * np.pi * np.stack([f0 + i * sg for i in (0, -1)])[None] * v[:, None, None]), xp.complex64)
              for v in (shc[:, 1], shc[:, 0]))                        # (k, 2, n): the phase of a shift, rows and columns apart
    C = xp.asarray(lattice(w2, shc, sg))
    edges = np.linspace(0, 0.75, 31)
    mid = (edges[1:] + edges[:-1]) / 2
    h1 = np.exp(-2 * (np.pi * sigma / LR * mid) ** 2)
    w, sw, eff = g / var, float(w2.sum()), 1.0 / float(w2.sum())
    t = np.hanning(n + 2)[1:-1]
    tap = xp.asarray(np.outer(t, t), xp.float32)
    tn = float((tap ** 2).mean()) * n * n
    # cloud, glint, boats, moved sand: pixels far off the median of the passes take its value, before anything is solved
    first = g[:, None, None] * move(xp.median(move(y, sh), axis=0)[None], -xp.asarray(sh, xp.float32))
    y0 = xp.where(xp.abs(y - first) > cut * xp.sqrt(var)[:, None, None], first, y).astype(xp.float32) if clean else y
    for it in range(iters):
        Y = fft.fft2(y0, axes=(1, 2))
        mean = (Y * py[:, 0, :, None].conj() * px[:, 0, None, :].conj() * w[:, None, None]).sum(0) / sw
        Pm = host(xp.abs(fft.fft2(fft.ifft2(mean).real * tap)) ** 2) / tn
        rest = y0 - g[:, None, None] * fft.ifft2(mean[None] * py[:, 0, :, None] * px[:, 0, None, :], axes=(1, 2)).real
        Pn = host((xp.abs(fft.fft2(rest * tap, axes=(1, 2))) ** 2 / var[:, None, None]).mean(0)) / tn
        noise = np.maximum(radial(Pn, rr[0], edges), 1e-3) * k / max(k - 1, 1)
        ps = radial(Pm, rr[0], edges) - noise * eff                   # the ground's own spectrum, still blurred
        use = (mid > 0.10) & (mid < 0.40) & (ps > 0.2 * noise * eff)
        if use.sum() >= 4:
            v = np.log(ps[use] / h1[use] ** 2)
            q = np.clip(np.polyfit(np.log(mid[use]), v, 1)[0], -4.0, -1.5)
            q = (q, np.mean(v - q * np.log(mid[use])))
        else:
            q = (-3.0, np.log(max(1e-3, 0.1 * noise.mean() * eff)) - 3.0 * np.log(4.0))
        P = xp.asarray(prior * np.exp(q[1]) * np.maximum(rr, 0.02) ** q[0], xp.float32)
        N = xp.asarray(np.interp(rr[0], mid, noise), xp.float32)
        A = xp.moveaxis(C * (H[:, None] * H[None]) / N, (0, 1), (2, 3)).astype(xp.complex64)
        A += xp.eye(4, dtype=xp.float32)[None, None] / xp.moveaxis(P, 0, -1)[..., None]
        T = xp.stack([(py[:, i, :, None].conj() * px[:, j, None, :].conj() * w[:, None, None] * Y).sum(0) for i in (0, 1) for j in (0, 1)])
        X = xp.moveaxis(xp.linalg.solve(A, xp.moveaxis(T * H / N, 0, -1)[..., None])[..., 0], -1, 0).astype(xp.complex64)
        if it + 1 < iters:
            Z = sum((X * H)[2 * i + j] * py[:, i, :, None] * px[:, j, None, :] for i in (0, 1) for j in (0, 1))
            pred = g[:, None, None] * fft.ifft2(Z, axes=(1, 2)).real
            y0 = xp.where(xp.abs(y - pred) > cut * xp.sqrt(var)[:, None, None], pred, y).astype(xp.float32)
    B = xp.zeros((2 * n, 2 * n), xp.complex64)
    B[xp.asarray(np.rint(fy * n).astype(int) % (2 * n)), xp.asarray(np.rint(fx * n).astype(int) % (2 * n))] = X
    return fft.ifft2(B).real * 4, {"slope": float(q[0]), "noise_mean": float(np.sqrt(eff)), "replaced": float((y0 != y).mean())}


def place(a: np.ndarray, rounds: int = 3):
    """Shift, contrast and spread of every pass over the middle of the area, from blue and green without the slow part, and its
    correlation with the median of all."""
    h = (a[:, 0] + a[:, 1]) / 2
    i, j = max(0, h.shape[1] // 2 - 256), max(0, h.shape[2] // 2 - 256)
    h = h[:, i:i + 512, j:j + 512]
    h = xp.asarray(h - slow(h), xp.float32)
    ref = xp.median(h, axis=0)
    for _ in range(rounds):
        f = fit_all(h, ref)
        ok = f[:, 2] > 0.3
        f[:, :2] = xp.clip(f[:, :2] - xp.median(f[ok, :2], axis=0), -2, 2)
        mv = move(h, f[:, :2]) / xp.maximum(f[:, 2], 0.3)[:, None, None]
        ref = xp.median(mv[ok], axis=0)
    r = ref - ref.mean()
    m = mv - mv.mean((1, 2), keepdims=True)
    c = (m * r).sum((1, 2)) / xp.sqrt((m * m).sum((1, 2)) * (r * r).sum())
    return host(f), host(c)


def window(y, sh, sigma, prior, iters, most, minr, **kw):
    """One window, all bands. y (k, b, n, n)."""
    y, sh = xp.asarray(y, xp.float32), xp.asarray(sh, xp.float32)
    g0 = move(y[:, :2].mean(1), sh)
    ref = xp.median(g0, axis=0)
    f = fit_all(g0, ref)
    m = g0 - g0.mean((1, 2), keepdims=True)
    r = ref - ref.mean()
    c = host((m * r).sum((1, 2)) / xp.sqrt((m * m).sum((1, 2)) * (r * r).sum() + 1e-6))
    # the window's own shift counts only where its edges are strong against the noise; else the area's
    sh = sh + xp.clip(f[:, :2], -0.3, 0.3) * min(1.0, float(ref.std() / xp.median(f[:, 3])) / 2)
    q = host(f[:, 2] / f[:, 3])
    order = np.argsort(-q)
    good = c[order] > minr * np.sort(c)[-min(5, len(c)):].mean()
    good[:min(6, len(good))] = True
    keep = xp.asarray(order[good][:most])
    out = []
    for b in range(y.shape[1]):
        yb = y[keep, b]
        mv = move(yb, sh[keep])
        gv = fit_all(mv, xp.median(mv, axis=0))
        x, info = solve(yb, sh[keep], xp.clip(gv[:, 2], 0.3, 2.5), xp.maximum(gv[:, 3], 1.0) ** 2, sigma, prior, iters, **kw)
        out.append(x)
    return xp.stack(out), {"n": len(keep), **info}


_Y = None                     # the padded passes, inherited by forked workers


def _job(j):
    r, c, rest = j
    return window(_Y[:, :, r:r + WIN, c:c + WIN], *rest)


def stack(a: np.ndarray, sigma=SIGMA, prior=PRIOR, iters=1, most=200, minr=0.6, sh=None, bands=(0, 1, 2), workers=4):
    """5 m picture (3, 2h, 2w) without its slow part, the 10 m median of the slow part, facts. a from load()."""
    global _Y
    if sh is None:
        sh = place(a)[0][:, :2]
    lo = slow(a[:, list(bands)])
    y = a[:, list(bands)] - lo
    h, w = y.shape[-2:]
    t = np.sin(np.pi * (np.arange(2 * WIN) + 0.5) / (2 * WIN)) ** 2
    t[:48] = t[-48:] = 0                                              # the transform's wrap-around rim never counts
    P = WIN // 2
    y = np.pad(y, ((0, 0), (0, 0), (P, P + STEP), (P, P + STEP)), mode="reflect")
    H, W = y.shape[-2:]
    acc, wt = xp.zeros((len(bands), 2 * H, 2 * W), xp.float32), xp.zeros((2 * H, 2 * W), xp.float32)
    T, facts = xp.asarray(np.outer(t, t), xp.float32), []
    _Y = y
    jobs = [(r, c, (sh, sigma, prior, iters, most, minr)) for r in range(0, H - WIN + 1, STEP) for c in range(0, W - WIN + 1, STEP)]
    ex = ProcessPoolExecutor(workers, get_context("fork")) if xp is np and workers > 1 else None
    for (r, c, _), (x, f) in zip(jobs, ex.map(_job, jobs) if ex else map(_job, jobs)):
        s = np.s_[2 * r:2 * (r + WIN), 2 * c:2 * (c + WIN)]
        acc[(slice(None),) + s] += x * T
        wt[s] += T
        facts.append(f)
    if ex:
        ex.shutdown()
    x = host(acc / xp.maximum(wt, 1e-6))[:, 2 * P:2 * (P + h), 2 * P:2 * (P + w)]
    return x, np.median(lo, 0), {"sh": sh, "windows": facts}


def on_3857(x: np.ndarray, grid, b, w: int, h: int, px: float, d=(0.0, 0.0)) -> np.ndarray:
    """Picture (c, H, W) with pixels of px metres on the area's UTM window, sampled (cubic) on an EPSG:3857 grid. d: metres east,
    north the picture is moved. Pixel centres: the first 5 m sample sits on the centre of the first 10 m pixel."""
    from rasterio.warp import transform
    epsg, tr, win = grid
    ew = b[0] + (np.arange(w) + 0.5) * (b[2] - b[0]) / w
    ns = b[3] - (np.arange(h) + 0.5) * (b[3] - b[1]) / h
    # the map between the two grids is smooth: exact on a coarse mesh, cubic between
    q = 64
    ci, ri = np.arange(0, w + q, q), np.arange(0, h + q, q)
    X, Y = np.meshgrid(np.interp(ci, np.arange(w), ew) + np.maximum(ci - w + 1, 0) * (ew[1] - ew[0]),
                       np.interp(ri, np.arange(h), ns) + np.maximum(ri - h + 1, 0) * (ns[1] - ns[0]))
    e, n = (np.array(v).reshape(X.shape) for v in transform(3857, epsg, X.ravel(), Y.ravel()))
    col = ((e - d[0] - tr[2]) / LR - win[0] - 0.5) * LR / px
    row = ((tr[5] - (n - d[1])) / LR - win[1] - 0.5) * LR / px
    gi, gj = np.meshgrid(np.arange(h) / q, np.arange(w) / q, indexing="ij")
    R, C = (map_coordinates(v, [gi, gj], order=1).astype(np.float32) for v in (row, col))
    return np.stack([map_coordinates(v, [R, C], order=3, mode="nearest") for v in x])


def picture(x: np.ndarray, today: np.ndarray, m: float, amount: float, comp=None, share: float = 0.0):
    """Today's picture (h, w, 3: R G B) for all waves over about 100 m, the stack x (3, h, w: B G R, reflectance x 10000) for the
    shorter ones at `amount` of its true contrast, plus `share` of the finest waves of comp. m: metres of ground per pixel."""
    def low(v, sig):
        return gaussian_filter(v, sig / m, mode="nearest")
    out = np.empty_like(today)
    for c in range(3):
        y = amount * SCALE * x[2 - c]
        if share:
            y = y + share * (comp[..., c] - low(comp[..., c], 8.0))
        out[..., c] = low(today[..., c], KEEP) + y - low(y, KEEP)
    return np.rint(np.clip(out, 0, 255)).astype(np.uint8)


def deliver(work: Path, area: dict, out: Path, tile, zoom: int, n: int, workers: int) -> dict:
    """One area's GeoTIFFs from its passes, on today's colours: one per setting."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_bounds
    t0, b = time.time(), area["bounds_3857"]
    a, meta, grid = load(work, area["id"], tile=tile)
    fit, c = place(a)
    ok = c > 0.6 * np.sort(c)[-10:].mean()
    ok[np.argsort(-c)[n:]] = False
    x, _, info = stack(a[ok][:, :3], sh=fit[ok, :2], workers=workers)
    (work / "solved").mkdir(exist_ok=True)                             # other settings can be drawn from it without a new solve
    np.savez_compressed(work / "solved" / f"{area['id']}.npz", x=np.rint(np.clip(x, -3e4, 3e4)).astype(np.int16), grid=json.dumps(grid))
    k = 2 ** (17 - zoom)
    w, h = (v // k for v in area["size_z17_px"])
    m = (b[2] - b[0]) / w * math.cos(math.radians((area["bounds_lonlat"][1] + area["bounds_lonlat"][3]) / 2))
    src = work.parent / "inputs" / area["id"]

    def read(name, count):
        with rasterio.open(src / name) as d:
            return np.moveaxis(d.read(list(range(1, count + 1)), out_shape=(count, h, w), resampling=Resampling.cubic), 0, -1).astype(np.float32)
    today = read("s2-z15.tif", 3)
    d = np.zeros(2)                                                    # the stack moved on to today's picture, metres on the ground
    f, q = (lambda v: gaussian_filter(v, 15 / m) - gaussian_filter(v, 80 / m)), max(1, round(8 / m))
    for _ in range(3):
        g = on_3857(x[1:2], grid, b, w, h, LR / 2, d)[0]
        dx, dy, _, _ = shift_gain(f(g)[::q, ::q], f(today[..., 1])[::q, ::q])
        d += [-dx * q * m, dy * q * m]
    g, comp = on_3857(x, grid, b, w, h, LR / 2, d), read("composite-mosaic-only-z15.tif", 3)
    for name, (amount, share) in SETTINGS.items():
        (out / name).mkdir(parents=True, exist_ok=True)
        with rasterio.open(out / name / f"{area['id']}.tif", "w", driver="GTiff", width=w, height=h, count=3, dtype="uint8", crs="EPSG:3857",
                           transform=from_bounds(*b, w, h), compress="deflate", predictor=2, tiled=True, blockxsize=256, blockysize=256) as o:
            o.write(np.moveaxis(picture(g, today, m, amount, comp, share), -1, 0))
            o.update_tags(credit="Contains modified Copernicus Sentinel data" + ("; Allen Coral Atlas, Planet, CC BY-NC-SA 4.0" if share else ""),
                          passes=int(ok.sum()))
    days = sorted(v["time"][:10] for v, y in zip(meta, ok) if y)
    return {"area": area["id"], "passes": int(ok.sum()), "read": len(a), "first": days[0], "last": days[-1], "moved_m": d.round(2).tolist(),
            "shift_sd_m": (LR * fit[ok, :2].std(0)).round(2).tolist(),
            "passes_per_window": [int(v) for v in np.percentile([f["n"] for f in info["windows"]], [0, 50, 100])], "seconds": round(time.time() - t0)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("work", type=Path, help="holds passes/ from imagery_trial_b_read; areas.json and inputs/ lie beside it")
    p.add_argument("out", type=Path)
    p.add_argument("areas", nargs="+", help="AREA or AREA:TILE")
    p.add_argument("--zoom", type=int, default=16)
    p.add_argument("--passes", type=int, default=200, help="at most this many, the clearest")
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    work = a.work.resolve()
    box = {v["id"]: v for v in json.loads((work.parent / "areas.json").read_text())}
    for s in a.areas:
        ar, _, tile = s.partition(":")
        r = deliver(work, box[ar], a.out, tile or None, a.zoom, a.passes, a.workers)
        (work / "logs").mkdir(exist_ok=True)
        (work / "logs" / f"deliver-{ar}.json").write_text(json.dumps(r, indent=1))
        print(r, flush=True)


if __name__ == "__main__":
    main()
