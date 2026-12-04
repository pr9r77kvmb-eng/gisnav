"""verify-bahamas-0117 check 3 screenshots: the worst bench routes in the viewer on the built pack (its own
routing/depth.pmtiles, Imagery preset), via gisnav.routebench.screenshots. Also diffs planes 2-4 (hard bottom,
channels) of the built raster against the 0050 evaluation raster along bh-cat-cay-bimini-east, the one bench leg
whose route differs between them. Writes out/verify-0117/shot-*.png and check3_shots.json."""
from __future__ import annotations

import gzip
import json
import sys

import numpy as np

from gisnav import channel_cases as CC
from gisnav import paths
from gisnav import routebench as RB
from gisnav import waterroute as W

OUT = paths.REPO / "out" / "verify-0117"
N = 256 * 256


def planes_diff(bbox):
    from pmtiles.reader import MmapSource, Reader
    rb = Reader(MmapSource(open(paths.PACKS / "bahamas" / "routing" / "depth.pmtiles", "rb")))
    re_ = Reader(MmapSource(open(paths.work("bahamas", "depthconf") / "depth-channels-0050-eval.pmtiles", "rb")))
    z = W.Z_FINE
    res = {"tiles": 0, "planes_built": {}, "planes_eval": {}, "plane2_cells_differ": 0, "plane3_cells_differ": 0,
           "hard_cells_built": 0, "hard_cells_eval": 0}
    for tx, ty in W.tiles_for_bbox(z, bbox):
        a, b = rb.get(z, tx, ty), re_.get(z, tx, ty)
        if a is None and b is None:
            continue
        a = np.frombuffer(gzip.decompress(a), np.uint8) if a else np.zeros(0, np.uint8)
        b = np.frombuffer(gzip.decompress(b), np.uint8) if b else np.zeros(0, np.uint8)
        res["tiles"] += 1
        na, nb = len(a) // N, len(b) // N
        res["planes_built"][na] = res["planes_built"].get(na, 0) + 1
        res["planes_eval"][nb] = res["planes_eval"].get(nb, 0) + 1
        for p in (2, 3):
            pa = a[p * N:(p + 1) * N] if na > p else np.full(N, 255 if p == 3 else 7, np.uint8)
            pb = b[p * N:(p + 1) * N] if nb > p else np.full(N, 255 if p == 3 else 7, np.uint8)
            res[f"plane{p}_cells_differ"] += int((pa != pb).sum())
        if na > 2:
            res["hard_cells_built"] += int((a[2 * N:3 * N] == 0).sum())
        if nb > 2:
            res["hard_cells_eval"] += int((b[2 * N:3 * N] == 0).sum())
    return res


def main() -> int:
    rep = {}
    pts = CC.CASES["bh-cat-cay-bimini-east"][1]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    rep["cat_cay_planes"] = planes_diff([min(xs) - 0.05, min(ys) - 0.05, max(xs) + 0.05, max(ys) + 0.05])
    print(rep["cat_cay_planes"], flush=True)
    shots = {4: {n: [list(p) for p in CC.CASES[n][1]] for n in ("bh-andros-nicholls", "bh-cat-cay-bimini-east")}
             | {"bh-east-andros-inside-reef": [list(p) for p in CC.OWNER_CASES["bh-east-andros-inside-reef"]["points"]]},
             5: {"bh-east-andros-inside-reef-line":
                 [list(p) for p in CC.OWNER_CASES["bh-east-andros-inside-reef-line"]["points"]]}}
    for dft, cases in shots.items():
        r = RB.screenshots(cases, OUT, f"-built-{dft}ft", raster=None, dft=dft, pack="bahamas", preset="imagery")
        for k, v in r.items():
            rep[f"{k}-{dft}ft"] = v
            print(k, dft, json.dumps(v)[:600], flush=True)
    for p in OUT.glob("*-built-*ft.png"):
        p.rename(p.with_name("shot-" + p.name))
    (OUT / "check3_shots.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
