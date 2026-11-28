"""python -m gisnav.imagery extrapolate | table   (after both regions have run `build --layers imagery`)."""
from __future__ import annotations

import sys

from . import SIZING_JSON, run_extrapolation
from . import sizing as S
from ..pipeline import Ctx
from ..regions import get


def table() -> str:
    d = S.read_json(SIZING_JSON, {})
    gb = lambda b: f"{b / 1e9:.2f}" if b >= 1e8 else f"{b / 1e6:.0f} MB"
    out = []
    for sec in ("subboxes", "shallow"):
        for name, m in d.get(sec, {}).items():
            if "sizes_bytes" not in m:
                continue
            out.append(f"\n{sec}/{name}  (z16/z17 = sampled blocks only; see estimate)")
            encs = list(m["sizes_bytes"]["15"])
            out.append("zoom  tiles  " + "  ".join(f"{e:>9}" for e in encs))
            for z, row in m["sizes_bytes"].items():
                out.append(f"{z:>4}  {m['tiles'][z]:>5}  " + "  ".join(f"{row.get(e, 0) / 1e6:>7.1f}MB" for e in encs))
    return "\n".join(out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "table"
    if cmd == "extrapolate":
        run_extrapolation(Ctx(region=get("south-florida")))
    print(table())
