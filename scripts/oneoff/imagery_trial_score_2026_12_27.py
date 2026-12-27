"""Imagery trial (task #1161): one scorer for every method. Scores a picture against the sharp real picture at the test
sites. Needs numpy, scipy, rasterio only. Method and limits: docs/research/2026-12-27-imagery-trial-test.md.

    python scripts/oneoff/imagery_trial_score_2026_12_27.py --sites SITES_DIR --pictures DIR_OR_TIF [...] --out result.json

SITES_DIR holds one folder per site (truth.tif, masks.tif, s2.tif, composite.tif, marks.csv, site.json). --pictures: GeoTIFFs in
EPSG:3857, RGB 8 bit; every site must be covered in full by one of them. A site no picture covers fails the run.

Measured, per site and over all sites:
(a) dark patches (coral heads, weed) and pale patches (shoals): found, smudged, missed, invented, by size class;
(b) real detail: correlation with the sharp picture in bands of wavelength (ground metres), over plain bicubic;
(c) colour: Lab difference from today's Sentinel-2 picture, both blurred 20 m;
(d) seams: straight steps along pixel rows and columns that today's picture does not have.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, maximum_filter, minimum_filter
from scipy.spatial import cKDTree

# ---- fixed before any method was scored; do not tune
SIZES = (2.83, 4.0, 5.66, 8.0, 11.3, 16.0, 22.6, 32.0, 45.3)     # patch widths tried, m; first and last are guards
COUNTS = ("real", "found", "smudged", "missed", "invented", "made up")
CLASSES = {"4-8 m": (3.9, 7.9), "8-16 m": (7.9, 15.9), "16-32 m": (15.9, 32.1)}
TAU = 0.08              # contrast of a mark: 8 % darker (paler) than the ground round it, in today's contrast
NOISE = 4.0             # and this many times the usual response at that width at that site (waves, camera grain)
INVENTED = 0.4          # invented: the sharp picture shows less than this share of the picture's own contrast there
ROUND = 0.4             # smaller over larger curvature at the peak: below it a line or an edge, not a patch
BANDS = {"2.5-5": (2.5, 5.0), "5-10": (5.0, 10.0), "10-20": (10.0, 20.0), "20-40": (20.0, 40.0), "5-20": (5.0, 20.0)}
HEAD_BAND = "5-20"      # wavelengths 5-20 m = detail 2.5-10 m wide: what a 10 m pixel cannot carry and a 2.5 m pixel can
LIMITS = {
    "invented_total_over_bicubic": 8,       # dark patches invented, all sites together
    "invented_site_over_bicubic": 3,        # and at any one site
    "made_up_total": 4, "made_up_site": 2,  # invented patches that today's picture does not show either; heads, shoals apart
    "found_gain_points": 10.0,              # share of real patches found, over bicubic and over today's composite
    "lost_large_share": 0.10,               # patches of 8 m or more that bicubic shows and the picture lost
    "detail_gain_r": 0.05,                  # correlation in HEAD_BAND over bicubic, median site
    "colour_mean": 2.0, "colour_p95": 4.0,  # Lab units, worst site
    "seams": 4,                             # honest sharp pictures give 0 to 2 by chance; one weak step through a site up to 11
}


# ---------------------------------------------------------------- numerics

def luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., :3].astype(np.float32).mean(-1)


def tone(lum: np.ndarray) -> np.ndarray:
    """Log brightness: a difference of 0.06 is a contrast of 6 %. The + 10 keeps deep dark water from exploding."""
    return np.log(np.maximum(lum, 0) + 10.0).astype(np.float32)


def fill(a: np.ndarray, ok: np.ndarray, sig: float = 8.0) -> np.ndarray:
    """a with the pixels outside ok replaced by the blurred ground at the nearest pixel inside, so a mask's rim is no edge."""
    if ok.all() or not ok.any():
        return a.astype(np.float32)
    w = np.maximum(gaussian_filter(ok.astype(np.float32), sig), 1e-3)
    low = gaussian_filter(np.where(ok, a, 0).astype(np.float32), sig) / w
    i, j = distance_transform_edt(~ok, return_distances=False, return_indices=True)
    return np.where(ok, a, low[i, j]).astype(np.float32)


def band(a: np.ndarray, ok: np.ndarray | None, lo: float, hi: float, px: float) -> np.ndarray:
    """The part of a (filled already if ok is None) between the wavelengths lo and hi (m); half power of each Gaussian at the band's end."""
    f = a if ok is None else fill(a, ok)
    return gaussian_filter(f, 0.187 * lo / px) - gaussian_filter(f, 0.187 * hi / px)


def curvature(t: np.ndarray, ok: np.ndarray, px: float):
    """Mean and half difference of the two curvatures of t at every width, scaled so that a round disc of width d and
    contrast c gives a mean of c / 2 at its centre at width d: dark discs positive, pale ones negative."""
    f, m, q = fill(t, ok), [], []
    f = f - float(f.mean())                    # the cut-off derivative kernels do not quite sum to nought: keep the level small
    for d in SIZES:
        s = d / 2 / math.sqrt(2) / px
        k = s * s / 0.7358
        yy, xx, xy = (gaussian_filter(f, s, order=o) * k for o in ((2, 0), (0, 2), (1, 1)))
        m.append((yy + xx) / 2)
        q.append(np.sqrt(((yy - xx) / 2) ** 2 + xy ** 2))
    return np.stack(m), np.stack(q)


def patches(curv, ok: np.ndarray, px: float, sign: int = 1, floor=0.0):
    """Round patches darker (sign 1) or paler (-1) than the ground round them, from curvature(): rows (row, col, width m,
    contrast), and the response at every width. floor: the least contrast, one number, or one picture per width."""
    floor = [floor] * len(SIZES) if np.ndim(floor) == 0 else floor
    m, q = curv[0] * sign, curv[1]
    resp = 2 * m
    rows = []
    for k in range(1, len(SIZES) - 1):
        r = resp[k]
        n = max(3, 2 * int(round(SIZES[k] / 2 / px)) + 1)
        near = np.stack([maximum_filter(resp[j], size=3) for j in (k - 1, k + 1)]).max(0)
        pk = (r >= maximum_filter(r, size=n)) & (r >= near) & (r >= floor[k]) & (r > 0) & ok
        pk &= m[k] - q[k] >= ROUND * (m[k] + q[k])
        for i, j in zip(*np.nonzero(pk)):
            rows.append((float(i), float(j), SIZES[k], float(r[i, j])))
    rows.sort(key=lambda v: -v[3])
    if not rows:
        return [], resp
    # one patch, one row: a weaker row inside a kept one of about the same width goes
    xy, d = np.array([v[:2] for v in rows]), np.array([v[2] for v in rows])
    near = cKDTree(xy).query_ball_point(xy, 0.5 * 2 * d / px)
    gone = np.zeros(len(rows), bool)
    for i, js in enumerate(near):
        if gone[i]:
            continue
        j = np.array([k for k in js if k > i], int)
        if len(j):
            q = np.hypot(*(xy[j] - xy[i]).T) * px <= 0.5 * np.maximum(d[i], d[j])
            gone[j[q & (d[j] / d[i] > 0.5) & (d[j] / d[i] < 2)]] = True
    return [v for v, g in zip(rows, gone) if not g], resp


def usual(resp: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """The usual size of the response at each width over ok (robust standard deviation)."""
    return np.array([1.4826 * float(np.median(np.abs(r[ok]))) for r in resp]) if ok.any() else np.zeros(len(SIZES))


def real_marks(curv, bright: np.ndarray, water: np.ndarray, clear: np.ndarray, px: float, sign: int):
    """The marks of a sharp picture: patches of contrast TAU or more that also stand out from its noise, which in this log
    scale grows as the ground (bright: brightness + 10) gets darker. Pale ones only from 8 m wide: smaller ones are glints
    and wave crests."""
    _, resp = patches(curv, water, px, sign, np.inf)
    low = gaussian_filter(fill(bright, water), 15 / px)
    dim = np.maximum(1.0, float(np.median(low[clear])) / np.maximum(low, 1.0)) if clear.any() else np.ones_like(low)
    rows, _ = patches(curv, water, px, sign, [np.maximum(TAU, NOISE * u * dim) for u in usual(resp, clear)])
    return [v for v in rows if clear[int(v[0]), int(v[1])] and (sign > 0 or v[2] >= 7.9)]


def class_of(d: float) -> str:
    return next(k for k, (lo, hi) in CLASSES.items() if lo <= d < hi)


def match(marks, found, truth_resp: np.ndarray, today_resp: np.ndarray, px: float):
    """marks: the real patches; found: the picture's patches (TAU / 2 or more). Returns per mark
    'found' (right place, width within 1.5 times), 'smudged' (right place, other width) or 'missed', and the list of
    invented patches: contrast TAU or more where the sharp picture shows less than INVENTED of it, at like widths. The
    invented rows end with True if today's picture does not show the patch either: made up, not a change between the dates."""
    status, used = [], set()
    F = np.array([[f[0], f[1], f[2]] for f in found]) if found else np.zeros((0, 3))
    for m in marks:
        tol = max(3.0, 0.5 * m[2])
        st = "missed"
        if len(F):
            d = np.hypot(F[:, 0] - m[0], F[:, 1] - m[1]) * px
            near = np.nonzero(d <= tol)[0]
            same = [i for i in near if 1 / 1.5 <= F[i, 2] / m[2] <= 1.5]
            if same:
                st = "found"
                used.add(int(same[int(np.argmin(d[same]))]))
            elif len(near):
                st = "smudged"
                used.update(int(i) for i in near)
        status.append(st)
    inv = []
    for i, f in enumerate(found):
        if i in used or f[3] < TAU:
            continue
        r = int(math.ceil(max(4.0, 0.5 * f[2]) / px))
        a, b = int(f[0]), int(f[1])
        k = [j for j, d in enumerate(SIZES) if 0.7 <= d / f[2] <= 1.42]
        cut = np.s_[k, max(0, a - r):a + r + 1, max(0, b - r):b + r + 1]
        if truth_resp[cut].max() < INVENTED * f[3]:
            inv.append((*f, bool(today_resp[cut].max() < INVENTED * f[3])))
    return status, inv


def corr(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    d = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
    return float((a * b).sum()) / d if d > 0 else 0.0


def lab(rgb: np.ndarray) -> np.ndarray:
    c = rgb.astype(np.float32) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]], np.float32)
    x = c @ m.T / np.array([.95047, 1, 1.08883], np.float32)
    f = np.where(x > 0.008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def colour_shift(cand: np.ndarray, today: np.ndarray, ok: np.ndarray, px: float):
    """(mean, 95th percentile) of the Lab distance, both pictures blurred 20 m, on water."""
    s = 20.0 / px
    w = np.maximum(gaussian_filter(ok.astype(np.float32), s), 1e-3)

    def low(a):
        return np.stack([gaussian_filter(np.where(ok, a[..., c], 0).astype(np.float32), s) / w for c in range(3)], -1)
    d = np.sqrt(((lab(low(cand)) - lab(low(today))) ** 2).sum(-1))[ok]
    return float(d.mean()), float(np.percentile(d, 95))


def lines(e: np.ndarray, ok: np.ndarray, step: float, z: float, seg: int = 256) -> list[tuple[int, int, int]]:
    """Straight steps along pixel columns (0) and rows (1) of e, at least `seg` px (280 m) long: (0 or 1, start, place). What
    counts is the step across the line less the steps 3 px to either side (a slope is no seam), averaged along the line: over
    `step`, over z times the usual one in that strip, and at least half as strong in every quarter of the line."""
    ok, out = minimum_filter(ok, size=9), []
    for ax, (a, k) in enumerate(((e, ok), (e.T, ok.T))):
        d, kd = np.diff(a, axis=1), k[:, 1:] & k[:, :-1]
        q = np.zeros_like(d)
        q[:, 3:-3] = d[:, 3:-3] - (d[:, :-6] + d[:, 6:]) / 2
        for r in range(0, a.shape[0] - seg + 1, seg // 2):
            use = kd[r:r + seg].mean(0) > 0.95
            if use.sum() < 64:
                continue
            p = q[r:r + seg].reshape(4, seg // 4, -1).mean(1)
            m = p.mean(0)
            s = 1.4826 * float(np.median(np.abs(m[use] - np.median(m[use])))) + 0.05
            even = (p * np.sign(m) > 0.5 * np.abs(m)).all(0)
            hit = use & even & (np.abs(m) > max(step, z * s)) & (np.abs(m) >= maximum_filter(np.abs(m), size=9))
            out += [(ax, r, int(c)) for c in np.nonzero(hit)[0]]
    return out


def seams(cand: np.ndarray, today: np.ndarray, ok: np.ndarray, real=()) -> int:
    """Seams of a picture: lines() of 1.5 or more of 255 that today's picture does not have, less those of the sharp picture
    (`real`: jetties, wakes). A line of 512 px counts three times. Slanted and soft seams are not seen; a soft one shows as a
    colour shift instead."""
    have = {(ax, r, c + k) for ax, r, c in real for k in range(-4, 5)}
    return sum(h not in have for h in lines(luma(cand) - luma(today), ok, 1.5, 7.0))


# ---------------------------------------------------------------- one site

def read_on(path, bounds, w: int, h: int, count: int = 3):
    """Picture on the site's grid (h, w, count) float32 and valid; coarser pixels bicubic, finer ones averaged."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_bounds
    from rasterio.vrt import WarpedVRT
    with rasterio.open(path) as d:
        if d.crs is None or d.crs.to_epsg() != 3857:
            raise ValueError(f"{path}: not EPSG:3857")
        px = (bounds[2] - bounds[0]) / w
        rs = Resampling.average if abs(d.transform.a) < 0.75 * px else Resampling.cubic
        with WarpedVRT(d, crs="EPSG:3857", transform=from_bounds(*bounds, w, h), width=w, height=h, resampling=rs,
                       add_alpha=d.nodata is None and d.count < 4) as v:
            a = v.read()
            mask = v.dataset_mask() > 0
    a = np.moveaxis(a[:count], 0, -1).astype(np.float32)
    return a, mask


class Site:
    def __init__(self, folder: Path):
        import rasterio
        self.dir, self.id = Path(folder), Path(folder).name
        self.meta = json.loads((self.dir / "site.json").read_text())
        with rasterio.open(self.dir / "truth.tif") as d:
            t = np.moveaxis(d.read(), 0, -1).astype(np.float32)
            self.bounds, self.w, self.h = tuple(d.bounds), d.width, d.height
        self.px = self.meta["px_m"]
        with rasterio.open(self.dir / "masks.tif") as d:
            # clear: water, unchanged between the dates, no cloud; open: water where today's picture has no cloud
            self.water, self.clear, self.open = (d.read(k) > 0 for k in (1, 2, 3))
        self.lines = lines(luma(t), self.open, 0.0, 4.0)
        self.truth = tone(np.maximum(luma(t) - self.meta["dark"], 0)) * self.meta["gain"]
        self.today, _ = read_on(self.dir / "s2.tif", self.bounds, self.w, self.h)
        with open(self.dir / "marks.csv") as f:
            rows = list(csv.DictReader(f))
        self.marks = {k: [(float(r["row"]), float(r["col"]), float(r["width_m"]), float(r["contrast"])) for r in rows
                          if r["kind"] == k] for k in ("dark", "pale")}
        ct, cd = curvature(self.truth, self.water, self.px)[0], curvature(tone(luma(self.today)), self.water, self.px)[0]
        self.resp = {"dark": 2 * ct, "pale": -2 * ct}
        f = fill(self.truth, self.water)
        self.bands = {nm: band(f, None, lo, hi, self.px)[self.clear] for nm, (lo, hi) in BANDS.items()}
        self.now = {"dark": 2 * cd, "pale": -2 * cd}

    def picture(self, path):
        a, ok = read_on(path, self.bounds, self.w, self.h)
        return a if ok.all() else None

    def score(self, a: np.ndarray) -> dict:
        t = tone(luma(a))
        cv = curvature(t, self.water, self.px)
        out = {"patches": {}}
        for kind, sign in (("dark", 1), ("pale", -1)):
            fnd = [f for f in patches(cv, self.water, self.px, sign, TAU / 2)[0] if
                   self.clear[int(f[0]), int(f[1])] and (sign > 0 or f[2] >= 7.9)]
            st, inv = match(self.marks[kind], fnd, self.resp[kind], self.now[kind], self.px)
            rows = {}
            for c in CLASSES:
                s = [x for x, m in zip(st, self.marks[kind]) if class_of(m[2]) == c]
                rows[c] = {"real": len(s), **{k: s.count(k) for k in ("found", "smudged", "missed")},
                           "invented": sum(class_of(f[2]) == c for f in inv),
                           "made up": sum(class_of(f[2]) == c and f[4] for f in inv)}
            out["patches"][kind] = rows
            out[f"_{kind}_status"] = st
            out[f"_{kind}_invented"] = [[round(float(v), 3) for v in f] for f in inv]
        k, f = self.clear, fill(t, self.water)
        out["detail"] = {}
        for nm, (lo, hi) in BANDS.items():
            x, y = band(f, None, lo, hi, self.px)[k], self.bands[nm]
            out["detail"][nm] = {"r": round(corr(x, y), 4), "strength": round(float(x.std() / max(y.std(), 1e-9)), 3),
                                 "explained": round(1 - float(((x - y) ** 2).sum() / max(float((y * y).sum()), 1e-12)), 4)}
        m, p = colour_shift(a, self.today, self.open, self.px)
        out["colour"] = {"mean": round(m, 2), "p95": round(p, 2)}
        out["seams"] = seams(a, self.today, self.open, self.lines)
        return out


# ---------------------------------------------------------------- all sites

def unsharp(a: np.ndarray, px: float, radius_m: float = 6.0, amount: float = 1.0) -> np.ndarray:
    low = np.stack([gaussian_filter(a[..., c], radius_m / px) for c in range(3)], -1)
    return np.clip(a + amount * (a - low), 0, 255)


def totals(res: dict) -> dict:
    out = {}
    for kind in ("dark", "pale"):
        out[kind] = {c: {k: sum(r["patches"][kind][c][k] for r in res.values())
                         for k in COUNTS} for c in CLASSES}
        out[kind]["all"] = {k: sum(out[kind][c][k] for c in CLASSES) for k in COUNTS}
    return out


def share(res: dict, ids, kind="dark") -> float:
    n = sum(r["real"] for i in ids for r in res[i]["patches"][kind].values())
    return 100.0 * sum(r["found"] for i in ids for r in res[i]["patches"][kind].values()) / max(n, 1)


def gain_range(a: dict, b: dict, fn, seed: int = 1, n: int = 2000):
    """90 % range of fn(a) - fn(b) when the sites are drawn again with replacement: the spread between places."""
    ids, rng = list(a), np.random.default_rng(seed)
    v = [fn(a, s) - fn(b, s) for s in (rng.choice(ids, len(ids)) for _ in range(n))]
    return [round(float(q), 3) for q in np.percentile(v, [5, 95])]


def verdict(res: dict, bic: dict, comp: dict, sites: dict) -> dict:
    """Every rule with its value and yes or no; the picture passes if all hold."""
    ids, L = list(res), LIMITS

    def inv(r, i, kind, what="invented"):
        return sum(c[what] for c in r[i]["patches"][kind].values())

    def med_r(r, s):
        return float(np.median([r[i]["detail"][HEAD_BAND]["r"] for i in s]))
    rules = {}
    for kind, word in (("dark", "heads"), ("pale", "shoals")):
        d = {i: inv(res, i, kind) - inv(bic, i, kind) for i in ids}
        rules[f"invented {word}: total over bicubic"] = (sum(d.values()), sum(d.values()) <= L["invented_total_over_bicubic"])
        rules[f"invented {word}: worst site over bicubic"] = (max(d.values()), max(d.values()) <= L["invented_site_over_bicubic"])
        m = [inv(res, i, kind, "made up") for i in ids]
        rules[f"made-up {word}: total"] = (sum(m), sum(m) <= L["made_up_total"])
        rules[f"made-up {word}: worst site"] = (max(m), max(m) <= L["made_up_site"])
    for nm, base in (("bicubic", bic), ("today's composite", comp)):
        g, rg = share(res, ids) - share(base, ids), gain_range(res, base, share)
        rules[f"heads found: points over {nm}"] = ([round(g, 1), rg], g >= L["found_gain_points"] and rg[0] > 0)
    big = [(b, r) for i in ids for b, r, m in zip(bic[i]["_dark_status"], res[i]["_dark_status"], sites[i].marks["dark"]) if m[2] >= 7.9]
    had = [r for b, r in big if b == "found"]
    lost = sum(r == "missed" for r in had) / max(len(had), 1)
    rules["heads of 8 m or more lost against bicubic"] = (round(lost, 3), lost <= L["lost_large_share"])
    g, rg = med_r(res, ids) - med_r(bic, ids), gain_range(res, bic, med_r)
    rules["real detail (5-20 m waves): r over bicubic"] = ([round(g, 3), rg], g >= L["detail_gain_r"] and rg[0] > 0)
    m, p = max(res[i]["colour"]["mean"] for i in ids), max(res[i]["colour"]["p95"] for i in ids)
    rules["colour shift, worst site: mean, p95"] = ([m, p], m <= L["colour_mean"] and p <= L["colour_p95"])
    s = sum(res[i]["seams"] for i in ids)
    rules["seams"] = (s, s <= L["seams"])
    return {"pass": all(bool(v[1]) for v in rules.values()), "rules": {k: {"value": v[0], "ok": bool(v[1])} for k, v in rules.items()}}


class Marks:
    """The marks alone, for verdict()."""
    def __init__(self, marks):
        self.marks = marks


def site_job(a):
    """One site: its marks, the three baselines and the picture that covers it."""
    folder, files = a
    s = Site(Path(folder))
    out = {"bicubic": s.score(s.today), "unsharp mask": s.score(unsharp(s.today, s.px)),
           "today's composite": s.score(s.picture(s.dir / "composite.tif"))}
    if files:
        for f in files:
            pic = s.picture(f)
            if pic is not None:
                out["picture"] = s.score(pic)
                break
        else:
            raise ValueError(f"no picture covers site {s.id} in full")
    return s.id, s.marks, out


def table(name: str, res: dict, v: dict | None) -> str:
    t = totals(res)
    out = [f"## {name}" + ("" if v is None else f": {'PASS' if v['pass'] else 'FAIL'}"), "",
           "| patches | real | found | smudged | missed | invented | of these made up |", "|---|---|---|---|---|---|---|"]
    for kind in ("dark", "pale"):
        out += [f"| {kind} {c} | " + " | ".join(str(r[k]) for k in COUNTS) + " |"
                for c, r in t[kind].items()]
    out += ["", "| site | dark found of real | dark invented | r 5-10 | r 10-20 | r 5-20 | strength 5-20 | colour mean, p95 | seams |",
            "|---|---|---|---|---|---|---|---|---|"]
    for i, r in res.items():
        p, d = r["patches"]["dark"].values(), r["detail"]
        out.append(f"| {i} | {sum(x['found'] for x in p)} of {sum(x['real'] for x in p)} | {sum(x['invented'] for x in p)} | "
                   f"{d['5-10']['r']:.2f} | {d['10-20']['r']:.2f} | {d['5-20']['r']:.2f} | {d['5-20']['strength']:.2f} | "
                   f"{r['colour']['mean']}, {r['colour']['p95']} | {r['seams']} |")
    if v:
        out += ["", "| rule | value | holds |", "|---|---|---|"]
        out += [f"| {k} | {r['value']} | {'yes' if r['ok'] else 'NO'} |" for k, r in v["rules"].items()]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sites", required=True)
    ap.add_argument("--pictures", nargs="*", default=[], help="GeoTIFFs or folders of them; none = the baselines only")
    ap.add_argument("--name", default="picture")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", required=True, help="result.json; a .md of the same name is written beside it")
    a = ap.parse_args(argv)
    files = [f for p in map(Path, a.pictures) for f in (sorted(p.rglob("*.tif")) if p.is_dir() else [p])]
    dirs = [str(p.parent) for p in sorted(Path(a.sites).glob("*/site.json"))]
    if not dirs:
        raise SystemExit(f"no sites in {a.sites}")
    with ProcessPoolExecutor(min(a.workers, len(dirs)), get_context("spawn")) as ex:
        got = list(ex.map(site_job, [(d, files) for d in dirs]))
    sites = {i: Marks(m) for i, m, _ in got}
    allr = {a.name if k == "picture" else k: {i: o[k] for i, _, o in got} for k in got[0][2]}
    base = {"bicubic": allr["bicubic"], "today's composite": allr["today's composite"]}
    vs = {k: None if k == "bicubic" else verdict(r, base["bicubic"], base["today's composite"], sites) for k, r in allr.items()}
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"limits": LIMITS, "results": allr, "verdicts": vs}, indent=1) + "\n")
    md = "\n".join(table(k, r, vs[k]) for k, r in allr.items())
    out.with_suffix(".md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
