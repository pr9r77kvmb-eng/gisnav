"""verify-bahamas-0117 check 6 (retry): the owner's Calabash Cay case (decision 0044, tests/test_waterroute_bottom_cases.py)
on the built rasters. Routes at 4 ft on: the pack's routing/depth.pmtiles, data/work depth-bottom.pmtiles and the 0050
evaluation raster; reads planes 1-3 (depth dm, code, hard bottom) of each along the owner's traced line; one viewer
screenshot on the pack. Writes out/verify-0117/check6.json and shot-calabash-built-4ft.png."""
from __future__ import annotations

import gzip
import json
import math
import sys

import numpy as np

from gisnav import paths
from gisnav import routebench as RB
from gisnav import waterroute as W

sys.path.insert(0, str(paths.REPO / "tests"))
import test_waterroute_bottom_cases as T  # noqa: E402

OUT = paths.REPO / "out" / "verify-0117"
N = 256 * 256
RASTERS = {
    "pack": paths.PACKS / "bahamas" / "routing" / "depth.pmtiles",
    "work-bottom": paths.work("bahamas", "waterroute") / "depth-bottom.pmtiles",
    "eval-0050": paths.work("bahamas", "depthconf") / "depth-channels-0050-eval.pmtiles",
}


def along(raster, line, step_m=20.0):
    """Planes 0-2 sampled every step_m along the line: (depth value, code, hard) per sample."""
    from pmtiles.reader import MmapSource, Reader
    rd = Reader(MmapSource(open(raster, "rb")))
    cache, out = {}, []
    for a, b in zip(line, line[1:]):
        d = math.hypot((b[0] - a[0]) * 111320 * math.cos(math.radians(a[1])), (b[1] - a[1]) * 110700)
        for i in range(max(1, int(d // step_m))):
            t = i * step_m / d
            lon, lat = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
            gx, gy = W.global_cell(lon, lat, W.Z_FINE)
            tx, ty = int(gx) // 256, int(gy) // 256
            if (tx, ty) not in cache:
                raw = rd.get(W.Z_FINE, tx, ty)
                cache[(tx, ty)] = np.frombuffer(gzip.decompress(raw), np.uint8) if raw else None
            arr = cache[(tx, ty)]
            k = (int(gy) % 256) * 256 + int(gx) % 256
            if arr is None:
                out.append(None)
                continue
            np_ = len(arr) // N
            out.append([int(arr[p * N + k]) if np_ > p else None for p in range(min(np_, 4))])
    return out


def main() -> int:
    rep = {"owner_km": T._km(T.CALABASH_OWNER), "limit_km": 1.15 * T._km(T.CALABASH_OWNER)}
    for name, r in RASTERS.items():
        if not r.exists():
            rep[name] = "missing"
            continue
        res = {}
        for label, opt in (("hard-off", {"hard": False}), ("default", {})):
            leg = RB.run_legs([tuple(T.CALABASH)], 4, r, opt)[0]
            res[label] = {"found": leg["found"], "km": round(leg["km"], 3), "red_km": round(leg["shallow_km"], 3),
                          "hard_km": round(leg.get("hard_km", 0), 3), "thin_km": round(leg.get("thin_km", 0), 3),
                          "coral_polygon_m": round(T._coral_m(leg["coords"]), 1) if leg["found"] else None}
        s = along(r, T.CALABASH_OWNER)
        vals = [x for x in s if x]
        res["owner_line"] = {"samples": len(s), "nodata": sum(1 for x in s if x is None),
                             "depth_dm_min": min(v[0] for v in vals), "depth_dm_median": float(np.median([v[0] for v in vals])),
                             "under_4ft_need": sum(1 for v in vals if v[0] < W.need(4)),
                             "codes": {str(c): sum(1 for v in vals if v[1] == c) for c in sorted({v[1] for v in vals})},
                             "hard_samples": sum(1 for v in vals if len(v) > 2 and v[2] == 0)}
        rep[name] = res
        print(name, json.dumps(res), flush=True)
    rep["need_4ft"] = W.need(4)
    shot = RB.screenshots({"calabash": [list(p) for p in T.CALABASH]}, OUT, "-built-4ft", raster=None, dft=4,
                          pack="bahamas", preset="imagery")
    rep["shot"] = shot
    for p in OUT.glob("calabash-built-4ft.png"):
        p.rename(p.with_name("shot-" + p.name))
    (OUT / "check6.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
