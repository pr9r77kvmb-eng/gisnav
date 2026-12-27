"""Imagery trial review (#1165): many pictures through the unchanged scorer in one pass (baselines once), open or sealed sites.
    python scripts/oneoff/imagery_trial_review_score_2026_12_27.py SITES_DIR OUT_DIR NAME=FOLDER [NAME=FOLDER ...]"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import imagery_trial_score_2026_12_27 as S


def job(a):
    d, pics = a
    s = S.Site(Path(d))
    out = {"bicubic": s.score(s.today), "unsharp mask": s.score(S.unsharp(s.today, s.px)),
           "today's composite": s.score(s.picture(s.dir / "composite.tif"))}
    for nm, folder in pics.items():
        a = next((a for a in (s.picture(f) for f in sorted(Path(folder).glob("*.tif"))) if a is not None), None)
        if a is None:
            raise ValueError(f"{nm}: no picture covers {s.id}")
        out[nm] = s.score(a)
    return s.id, s.marks, out


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    pics = dict(v.split("=", 1) for v in sys.argv[3:])
    dirs = sorted((str(p.parent) for p in src.glob("*/site.json")))
    with ProcessPoolExecutor(4, get_context("spawn")) as ex:
        got = list(ex.map(job, [(d, pics) for d in dirs]))
    sites = {i: S.Marks(m) for i, m, _ in got}
    res = {k: {i: o[k] for i, _, o in got} for k in got[0][2]}
    out.mkdir(parents=True, exist_ok=True)
    for k, r in res.items():
        v = S.verdict(r, res["bicubic"], res["today's composite"], sites)
        f = out / k.replace(" ", "-").replace("'", "")
        f.with_name(f.name + ".json").write_text(json.dumps({"result": r, "verdict": v}))
        f.with_name(f.name + ".md").write_text(S.table(k, r, v))


if __name__ == "__main__":
    main()
