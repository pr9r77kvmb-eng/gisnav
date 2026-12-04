"""verify-bahamas-0117 checks 2 and 3: routes on the BUILT pack raster (packs/bahamas/routing/depth.pmtiles).

2: owner case east Andros (channel_cases.OWNER_CASES) at 3 / 4 / 5 ft, on the built raster (channel_cases.owner_cases
   defaults to the 0050 evaluation raster, so the raster is passed explicitly).
3: the Bahamas bench legs (channel_cases.CASES, also depthconf.route_cases) at 3 / 4 / 5 ft on the built raster and on
   the 0050 evaluation raster; before = 0.1.16 shipping numbers at 4 ft recorded in decision 0050 item 6 (the 0.1.16
   raster itself was overwritten by the 0.1.17 chain). Writes out/verify-0117/check23.json.
"""
from __future__ import annotations

import json
import sys

from gisnav import channel_cases as CC
from gisnav import paths
from gisnav import routebench as RB

BUILT = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
EVAL = paths.work("bahamas", "depthconf") / "depth-channels-0050-eval.pmtiles"
# decision 0050 item 6, "before" = router at HEAD on the shipping (0.1.16) depth-channels.pmtiles, 4 ft
BEFORE_0116_4FT = {"bh-sweetings-moores": (47.28, 2.67), "bh-cat-cay-bimini-east": (38.90, 33.09),
                   "bh-andros-nicholls": (60.15, 2.13)}
# decision 0050 item 6 east Andros table, "shipping today" (0.1.16), conductor's end points
BEFORE_0116_ANDROS = {"3": 19.38, "4": 25.37, "5": 19.94}


def legrec(out):
    return {"found": all(r["found"] for r in out), "km": round(sum(r["km"] for r in out), 2),
            "shallow_km": round(sum(r["shallow_km"] for r in out), 2),
            "thin_km": round(sum(r.get("thin_km") or 0 for r in out), 2),
            "hard_km": round(sum(r["hard_km"] or 0 for r in out), 2),
            "coords": [p for r in out for p in (r["coords"] or [])]}


def main() -> int:
    rep = {"raster": str(BUILT)}
    owner = CC.owner_cases(raster=BUILT, write=False)
    rep["owner"] = {n: {"drafts": {ft: {k: v for k, v in d.items() if k != "coords"} for ft, d in r["drafts"].items()}}
                    for n, r in owner.items()}
    rep["owner_coords"] = {n: {ft: d["coords"] for ft, d in r["drafts"].items()} for n, r in owner.items()}
    bench = {}
    for name, (reg, pts) in CC.CASES.items():
        if reg != CC.BH:
            continue
        legs = list(zip(pts, pts[1:]))
        rec = {}
        for ft in (3, 4, 5):
            b = legrec(RB.run_legs(legs, ft, BUILT, {}))
            e = legrec(RB.run_legs(legs, ft, EVAL, {})) if EVAL.exists() else None
            rec[str(ft)] = {"built": b, "eval": {k: v for k, v in e.items() if k != "coords"} if e else None}
            print(name, ft, {k: v for k, v in b.items() if k != "coords"}, "eval", rec[str(ft)]["eval"], flush=True)
        if name in BEFORE_0116_4FT:
            km0, red0 = BEFORE_0116_4FT[name]
            rec["before_0116_4ft"] = {"km": km0, "shallow_km": red0,
                                      "change_pct": round(100 * (rec["4"]["built"]["km"] - km0) / km0, 1)}
        bench[name] = rec
    rep["bench"] = bench
    (paths.REPO / "out" / "verify-0117" / "check23.json").write_text(json.dumps(rep, indent=1), encoding="utf-8",
                                                                     newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
