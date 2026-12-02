from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.sdb")
    ap.add_argument("step", choices=["refl", "atl24", "fit", "grid", "check", "layers"])
    ap.add_argument("--tiles", nargs="*", help="MGRS tile codes (default: all planned tiles)")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args(argv)

    def log(*x):
        print(*x, flush=True)

    if a.step == "refl":
        from . import refl
        refl.build(a.tiles, a.workers, log)
    elif a.step == "atl24":
        from . import atl24
        atl24.build(a.tiles, a.workers, log)
    elif a.step == "fit":
        from . import model
        model.fit(log=log)
    elif a.step == "grid":
        from . import grid
        grid.build(a.tiles, a.workers, log)
    elif a.step == "check":
        from . import check
        check.run(log)
    elif a.step == "layers":
        from . import layers
        layers.build(log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
