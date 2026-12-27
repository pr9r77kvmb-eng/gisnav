from __future__ import annotations

import argparse
import json
import sys

from . import REGION, REGIONS, settings, use


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.sdb")
    ap.add_argument("step", choices=["mask", "size", "refl", "atl24", "fit", "grid", "check", "boat", "passes", "layers", "overview", "retile",
                                       "estimate-gate", "routing", "extra", "confidence"])
    ap.add_argument("--region", default=REGION, choices=list(REGIONS),
                    help="region with satellite depths (regions.yaml rules.sdb; default bahamas)")
    ap.add_argument("--tiles", nargs="*", help="MGRS tile codes (default: all planned tiles; at 10 m the region's "
                                               "rules.sdb.tiles_10m)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--res", type=int, default=20, choices=[20, 10],
                    help="pixel size in metres for size, refl, fit and grid (10: the region's 10 m tiles)")
    a = ap.parse_args(argv)
    use(a.region)

    def log(*x):
        print(*x, flush=True)

    if a.step == "mask":
        from . import mask
        mask.build(log)
    elif a.step == "size":                   # default: the 10 m tiles where the region has them, else every planned tile
        from . import refl
        refl.size(a.tiles or list(settings().tiles_10m) or sorted(refl.plan(log)["tiles"]), a.res, log)
    elif a.step == "refl":
        from . import refl
        refl.build(a.tiles, a.workers, log, a.res)
    elif a.step == "atl24":
        from . import atl24
        atl24.build(a.tiles, a.workers, log)
    elif a.step == "fit":
        from . import model
        model.fit(log=log, res=a.res)
    elif a.step == "extra":                  # decision 0059: models with outside depth grids as extra inputs
        from . import extra
        extra.fit(a.res, workers=min(a.workers, 4), log=log)
        extra.report(a.res, log)
    elif a.step == "confidence":             # after grid: expected error and source per cell (sdb/confidence)
        from . import extra
        extra.confidence(a.res, log)
    elif a.step == "grid":
        from . import grid
        grid.build(a.tiles, a.workers, log, a.res)
    elif a.step == "check":
        from . import check
        check.run(log)
    elif a.step == "passes":                 # decision 0058: rough passes judged against other dates (writes a report)
        from . import passes
        passes.run(log)
    elif a.step == "boat":                   # check 4 alone (boat soundings against the recorded baseline)
        from . import check
        return 1 if check.boat_run(log).get("worse_than_baseline") else 0
    elif a.step == "layers":
        from . import layers
        layers.build_all(log, workers=a.workers)
    elif a.step == "overview":               # the spot depths under z10 alone (depth-sdb-overview; last step of layers too)
        from . import overview
        overview.build(log, workers=min(a.workers, 4))
    elif a.step == "routing":                # decision 0050: depth-merged.pmtiles only (vector layers unchanged)
        from . import layers
        layers.routing_only(log)
    elif a.step == "estimate-gate":          # decision 0050: held-out false-open rate of the estimate per tile
        from . import model
        r = model.estimate_false_open(a.res)
        log(json.dumps({k: v for k, v in r.items() if k != "tiles"}))
    elif a.step == "retile":                 # PMTiles only, from the layers run's GeoPackages (compaction, 0041)
        from . import layers
        layers.retile(log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
