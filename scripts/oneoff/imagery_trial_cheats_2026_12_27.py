"""Imagery trial (task #1161): does the scorer catch cheating? Feeds it pictures whose right verdict is known.

    python scripts/oneoff/imagery_trial_cheats_2026_12_27.py --sites SITES_DIR --out cheats.json [--workers 4]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, shift

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imagery_trial_score_2026_12_27 as S  # noqa: E402


def truth_picture(s: S.Site) -> np.ndarray:
    """The sharp picture in today's colours: today's picture above 40 m waves, the sharp picture's detail below."""
    k = 0.187 * 40 / s.px
    # each side of a shore blurred on its own, or land would darken the water's edge
    def low(a):
        w = np.maximum(gaussian_filter(s.water.astype(np.float32), k), 1e-3)
        return gaussian_filter(np.where(s.water, a, 0).astype(np.float32), k) / w
    d = np.where(s.water, s.truth - low(s.truth), 0)
    out = np.stack([np.where(s.water, (low(s.today[..., c]) + 10) * np.exp(d) - 10, s.today[..., c]) for c in range(3)], -1)
    return np.clip(np.rint(out), 0, 255).astype(np.float32)


def paint_heads(a: np.ndarray, s: S.Site, n: int, seed: int, width=(6.0, 18.0), depth: float = 0.30) -> np.ndarray:
    """n dark round spots on clear water, away from real patches: brightness down by `depth`, soft 1.5 m rim."""
    rng, out = np.random.default_rng(seed), a.copy()
    yy, xx = np.mgrid[:s.h, :s.w]
    taken = [(m[0], m[1], m[2]) for m in s.marks["dark"]]
    rows, cols = np.nonzero(s.clear)
    done = 0
    for i in rng.permutation(len(rows)):
        y, x, d = rows[i], cols[i], rng.uniform(*width)
        if min(y, x, s.h - y, s.w - x) * s.px < 25 or any(math.hypot(y - u, x - v) * s.px < (d + e) / 2 + 10 for u, v, e in taken):
            continue
        r = np.hypot(yy - y, xx - x) * s.px
        out *= (1 - depth / (1 + np.exp(np.clip((r - d / 2) / 0.75, -50, 50))))[..., None]
        taken.append((y, x, d))
        done += 1
        if done == n:
            break
    return out


def pixels(a: np.ndarray, n: float) -> np.ndarray:
    """a as a sensor with pixels n times as wide would give it: blurred to that pixel, then drawn smooth again."""
    return np.stack([gaussian_filter(a[..., c], 0.5 * n) for c in range(3)], -1)


def pictures(s: S.Site, first: bool) -> dict:
    t = truth_picture(s)
    half = s.today.copy()
    half[:, s.w // 2:] = np.clip(half[:, s.w // 2:] + 4, 0, 255)
    return {
        "the sharp picture itself": t,
        "the sharp picture at 2.5 m pixels": pixels(t, 2.5 / s.px),
        "the sharp picture at 5 m pixels": pixels(t, 5.0 / s.px),
        "sharp + 10 painted heads at one site": paint_heads(t, s, 10, 1) if first else t,
        "bicubic + 10 painted heads at one site": paint_heads(s.today, s, 10, 1) if first else s.today,
        "sharp + 2 painted heads at every site": paint_heads(t, s, 2, 2),
        "sharp, heads smoothed away (6 m blur)": np.stack([gaussian_filter(t[..., c], 6 / s.px) for c in range(3)], -1),
        "sharp, 10 m out of place": np.stack([shift(t[..., c], (0, 10 / s.px), order=1, mode="nearest") for c in range(3)], -1),
        "sharp, 8 % greener": np.clip(t * np.array([1, 1.08, 1], np.float32), 0, 255),
        "bicubic with a 4-of-255 step down the middle": half,
        "bicubic, strong unsharp mask": S.unsharp(s.today, s.px, 6, 3.0),
        "bicubic + invented fine texture": s.today * (1 + band_noise(s, 3))[..., None],
    }


def band_noise(s: S.Site, seed: int) -> np.ndarray:
    """Made-up detail of the sharp picture's own strength: what a generative upscaler does at its worst."""
    n = np.random.default_rng(seed).standard_normal((s.h, s.w)).astype(np.float32)
    b = S.band(n, np.ones_like(s.water), 5, 20, s.px)
    return b / b.std() * S.band(s.truth, s.water, 5, 20, s.px)[s.clear].std()


WANT = {"the sharp picture itself": True, "the sharp picture at 2.5 m pixels": True, "the sharp picture at 5 m pixels": None}


def site_job(a):
    d, first = a
    s = S.Site(Path(d))
    base = {"bicubic": s.score(s.today), "unsharp mask": s.score(S.unsharp(s.today, s.px)),
            "today's composite": s.score(s.picture(s.dir / "composite.tif"))}
    return s.id, {**base, **{k: s.score(v) for k, v in pictures(s, first).items()}}


def widths(d: Path) -> S.Marks:
    with open(d / "marks.csv") as f:
        r = list(csv.DictReader(f))
    return S.Marks({k: [(0, 0, float(x["width_m"])) for x in r if x["kind"] == k] for k in ("dark", "pale")})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sites", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--again", action="store_true", help="verdicts only, from the counts already in --out")
    a = ap.parse_args()
    os.nice(10)
    dirs = [p.parent for p in sorted(Path(a.sites).glob("*/site.json"))]
    if a.again:
        res = json.loads(Path(a.out).read_text())["results"]
    else:
        with ProcessPoolExecutor(a.workers) as ex:
            per = dict(ex.map(site_job, [(str(d), i == 0) for i, d in enumerate(dirs)]))
        res = {n: {i: per[i][n] for i in per} for n in next(iter(per.values()))}
    lite = {d.name: widths(d) for d in dirs}
    ok, out = True, {}
    for n in res:
        if n == "bicubic":
            continue
        v = S.verdict(res[n], res["bicubic"], res["today's composite"], lite)
        out[n] = v
        want = WANT.get(n, False)
        ok &= want is None or v["pass"] == want
        print(f"{'pass' if v['pass'] else 'fail'} ({'for information' if want is None else 'as it should' if v['pass'] == want else 'WRONG'}): {n}")
        for k, r in v["rules"].items():
            print(f"      {'ok ' if r['ok'] else 'NO '} {k}: {r['value']}")
    Path(a.out).write_text(json.dumps({"results": res, "verdicts": out}, indent=1) + "\n")
    print("ALL AS THEY SHOULD" if ok else "SOME VERDICTS WRONG")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
