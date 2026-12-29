"""Rules (a), (b), (c), (e) for a square: python judge.py <level dir> <old> <mended by 1259> <new> <square> [...]
A picture file (imagery-s2) or survey.py's .json of it. Seams of survey.py, clouds of inside.py.
Borders and sums are taken exactly as #1259 took them."""
import concurrent.futures as cf
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "imagery_mayaguana_2026_12_28"))
import survey as V                                                         # noqa: E402

KEYS = ("tile", "side", "lon", "lat")


def seams(f):
    """A picture file, or survey.py's own output (.json) for one already measured."""
    r = json.loads(Path(f).read_text()) if f.endswith(".json") else {"file": f, "seams": V.seams(V.Pic(f))}
    return r["file"], {tuple(q[k] for k in KEYS): q for q in r["seams"]}


# the borders of each square as #1259 judged them. A border belongs whole to the square it is drawn from; of a neighbour's border only the pieces that touch the square.
BORDERS = {"17QNG": ("17QNG E", "17QNF N"), "17RPJ": ("17RPJ E", "17RPH N"), "18QTK": ("18QTK E", "18QTK N", "17QRE E", "17QRF E")}
TWICE = {"18QTK": "18QTL E"}               # survey.py lists the north end of 18QTK's east border a second time under 18QTL (same line, same pixels): shown, not judged, as in #1259


def main(lev, files, codes):
    with cf.ThreadPoolExecutor(3) as th, cf.ProcessPoolExecutor(3) as ex:
        s = list(ex.map(seams, files))
        files, s = [q[0] for q in s], [q[1] for q in s]
        cl = {f: th.submit(subprocess.run, [sys.executable, str(Path(V.__file__).with_name("inside.py")), f, *codes], capture_output=True, text=True) for f in (files[0], files[2])}
        cl = {f: q.result().stdout.strip().splitlines() for f, q in cl.items()}
    old, mid, new = s
    out = {}
    for c in codes:
        of = lambda b: [k for k in old if " ".join(k[:2]) == b and (k[0] == c or abs(old[k]["step"] - new[k]["step"]) > 0.01)]      # noqa: E731, B023
        over = lambda t, ks: float(sum(max(abs(t[k]["step"]) - 5, 0) for k in ks))                                                    # noqa: E731
        rep, every = {"borders": {}}, []
        for b in (*BORDERS[c], *((TWICE[c],) if c in TWICE else ())):
            ks = of(b)
            rep["borders"][b] = {"pieces": len(ks), **{n: round(float(np.median([t[k]["step"] for k in ks])), 1) for n, t in (("old", old), ("after1259", mid), ("new", new))},
                                 "over_5_new": [(k[2], k[3], round(old[k]["step"], 1), round(new[k]["step"], 1)) for k in ks if abs(new[k]["step"]) > 5]}
            every += ks if b in BORDERS[c] else []
        rep["sum_over_5"] = {"old": round(over(old, every)), "new": round(over(new, every), 1), "falls_percent": round(100 * (1 - over(new, every) / over(old, every)), 1)}
        rep["clouds"] = {n: next(x for x in cl[f] if x.startswith(c)) for n, f in (("old", files[0]), ("new", files[2]))}
        rep["slope"] = json.loads((Path(lev) / f"{c}-level.json").read_text())["slope_grey_per_km"]
        rep["rules"] = {"a": all(abs(rep["borders"][b]["new"]) <= 5 for b in BORDERS[c] if abs(rep["borders"][b]["old"]) > 5),
                        "b": rep["sum_over_5"]["falls_percent"] >= 70, "e": rep["slope"]["max"] <= 4}
        out[c] = rep
        print(c, json.dumps(rep), flush=True)
    rest = [(*k, round(old[k]["step"], 1), round(new[k]["step"], 1)) for k in old if abs(new[k]["step"]) > 5 and abs(new[k]["step"]) > abs(old[k]["step"]) + 2]
    print("border pieces anywhere that are over 5 and worse than in the old picture:", rest)
    return out


if __name__ == "__main__":
    r = main(sys.argv[1], sys.argv[2:5], sys.argv[5:])
    Path(sys.argv[1], "judge.json").write_text(json.dumps(r, indent=1))
