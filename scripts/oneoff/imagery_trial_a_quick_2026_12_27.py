"""Imagery trial, method A (task #1162): the common scorer without scoring its three baselines again each time.

    python scripts/oneoff/imagery_trial_a_quick_2026_12_27.py CACHE FOLDER [FOLDER ...]

Uses the scorer's own functions, unchanged; sites and baselines are kept in CACHE (only there: made here, never fetched).
FOLDER/score-quick.json holds the results; one line per folder is printed. The entry itself is scored with the real command.
"""
import json
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import imagery_trial_score_2026_12_27 as S  # noqa: E402

SITES = Path("/data/gisnav/data/work/bahamas/sr-trial/open")


def base(a):
    d, cache = a
    f = Path(cache) / f"{Path(d).name}.pkl"
    if not f.exists():
        s = S.Site(Path(d))
        out = {"bicubic": s.score(s.today), "comp": s.score(s.picture(s.dir / "composite.tif"))}
        f.write_bytes(pickle.dumps((s, out)))


def one(a):
    d, cache, folders = a
    s, out = pickle.loads((Path(cache) / f"{Path(d).name}.pkl").read_bytes())
    res = {}
    for fo in folders:
        for f in sorted(Path(fo).glob("*.tif")):
            pic = s.picture(f)
            if pic is not None:
                res[fo] = s.score(pic)
                break
    return s.id, s.marks, out, res


def main():
    cache, folders = Path(sys.argv[1]), sys.argv[2:]
    cache.mkdir(parents=True, exist_ok=True)
    dirs = [str(p.parent) for p in sorted(SITES.glob("*/site.json"))]
    with ProcessPoolExecutor(3, get_context("spawn")) as ex:
        list(ex.map(base, [(d, str(cache)) for d in dirs]))
        got = list(ex.map(one, [(d, str(cache), folders) for d in dirs]))
    sites = {i: S.Marks(m) for i, m, _, _ in got}
    bic, comp = ({i: o[k] for i, _, o, _ in got} for k in ("bicubic", "comp"))
    for fo in folders:
        res = {i: r[fo] for i, _, _, r in got if fo in r}
        if len(res) < len(sites):
            print(Path(fo).name, "does not cover every site")
            continue
        v = S.verdict(res, bic, comp, sites)
        (Path(fo) / "score-quick.json").write_text(json.dumps({"results": res, "verdict": v}))
        r = {k: x["value"] for k, x in v["rules"].items()}
        g, big = list(r.values()), S.totals(res)["dark"]
        print(f"{Path(fo).name:34s} {'PASS' if v['pass'] else 'fail'} found {S.share(res, list(res)):5.1f} % (+{g[8][0]} bic, {g[9][0]:+} comp"
              f" {g[9][1]}) | invented over bic H {g[0]} (site {g[1]}) S {g[4]} ({g[5]}) | made up H {g[2]} ({g[3]}) S {g[6]} ({g[7]})"
              f" | lost {g[10]} | r +{g[11][0]} {g[11][1]} | col {g[12]} seams {g[13]} | small {big['4-8 m']['found']}", flush=True)


if __name__ == "__main__":
    main()
