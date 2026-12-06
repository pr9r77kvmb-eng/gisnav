"""salish-cascades lake imagery store (decision 0040 D7; 0017 scope): NAIP over inland water >= 0.5 km2 at z18.

The long job `salish-imagery-store` (docs/status/long_jobs.yaml). It plans first and refuses to read NAIP when the plan
is over the read budget: 0028 capped NAIP reads at 60 GB; for salish-cascades the owner raised that to about 90 GB
(0028 amendment 1, 2026-12-05: the plan is 6,021 blocks, 89.7 GB, lakes and rivers). sierra-tahoe read 14.9 MB per z15
block (52.1 GB for 3,510 blocks, 2026-12-01). A plan over MAX_BLOCKS exits 3 without reading: that is an owner item
(budget guard), not a retry.

Resumable: build_full skips finished blocks, so a rerun continues. Run from the repository root:
    python scripts/salish_imagery_store.py [--plan-only] [--workers 3] [--max-blocks 6300]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

REGION = "salish-cascades"
MB_PER_BLOCK = 14.9           # sierra-tahoe NAIP reads per z15 block (water-sierra-tahoe-q90.sqlite, table done)
MAX_BLOCKS = 6300             # 6,300 x 14.9 MB = 93.9 GB: the 6,021-block plan + 4.6 %, under 95 GB (0028 amendment 1)


def main(argv=None) -> int:
    from gisnav.imagery import water as W
    from gisnav.regions import get, setting
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--max-blocks", type=int, default=MAX_BLOCKS)
    a = ap.parse_args(argv)
    cfg = setting(W.BUILDS, REGION)          # the template's (greater-yellowstone) lake build: z18, >= 0.5 km2
    bbox = get(REGION).box.bbox
    _, todo = W.plan(REGION, bbox, cfg["min_km2"], cfg["inland"])
    est = {"blocks": len(todo), "est_read_gb": round(len(todo) * MB_PER_BLOCK / 1000, 1), "max_blocks": a.max_blocks,
           "layer": cfg["layer"], "zmax": cfg["zmax"], "min_km2": cfg["min_km2"]}
    print(json.dumps(est), flush=True)
    if len(todo) > a.max_blocks:
        print(f"BLOCKED: {len(todo)} blocks (about {est['est_read_gb']} GB of NAIP reads) is over {a.max_blocks}; "
              "the owner decides (budget guard). Check the inland water mask first: salt water counted as inland "
              "would inflate it.", flush=True)
        return 3
    if a.plan_only:
        return 0
    res = W.build_full(REGION, bbox, zmax=cfg["zmax"], min_km2=cfg["min_km2"], workers=a.workers, inland=cfg["inland"])
    print(json.dumps(res), flush=True)
    return 0 if not res.get("remaining_blocks") else 1


if __name__ == "__main__":
    sys.exit(main())
