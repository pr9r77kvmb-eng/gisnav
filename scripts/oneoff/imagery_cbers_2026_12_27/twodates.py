"""Acklins, water clear on both dates: of the dark patches a one-date picture shows, how many does the other date show too?
Patches and the 0.4 rule are the trial's scorer. Chance: the other date moved 130 m."""
import math
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import imagery_trial_score_2026_12_27 as S                                       # noqa: E402
from gisnav.imagery import cbers as C                                              # noqa: E402

PX = 2.21


def one(a):
    x, y = a
    arr, st = C.render("acklins", x, y, full=True)
    ts = C.tone(st["s2"])
    v = [st["dates"][k] for k in sorted(st["dates"])]
    if len(v) < 2:
        return None
    ok = C.up(st["two"]) > 0.99
    ok &= (C.up(np.minimum(v[0]["trust"], v[1]["trust"])) > C.TRUST_MIN)
    if ok.mean() < 0.002:
        return None
    out = {}
    s2 = S.curvature(ts, ok, PX)[0] * 2
    for n, (p, q) in {"8 March": (v[0], v[1]), "13 March": (v[1], v[0])}.items():
        rows = S.patches(S.curvature(ts + p["d"], ok, PX), ok, PX, 1, S.TAU)[0]
        other = 2 * S.curvature(ts * 0 + q["d"], ok, PX)[0]
        own = 2 * S.curvature(p["d"], ok, PX)[0]
        two = S.patches(S.curvature(ts + C.both(p["d"], q["d"]), ok, PX), ok, PX, 1, S.TAU)[0]
        new = hit = by = 0
        for i, j, d, c in rows:
            i, j = int(i), int(j)
            k = [m for m, e in enumerate(S.SIZES) if 0.7 <= e / d <= 1.42]
            r = max(1, math.ceil(max(4, 0.5 * d) / PX))
            get = lambda z, o=0: z[np.s_[k, max(0, i - r):i + r + 1, max(0, (j + o) % z.shape[2] - r):(j + o) % z.shape[2] + r + 1]].max()   # noqa: E731
            if get(s2) >= S.INVENTED * c:                    # Sentinel-2 shows it already
                continue
            new += 1
            w = get(own)
            hit += get(other) >= S.INVENTED * w
            by += get(other, 59) >= S.INVENTED * w
        out[n] = np.array([len(rows), new, hit, by, len(two)])
    out["km2"] = ok.sum() * PX * PX / 1e6
    out["s2"] = len(S.patches(s2 / 2, ok, PX, 1, S.TAU)[0]) if 0 else len(S.patches(S.curvature(ts, ok, PX), ok, PX, 1, S.TAU)[0])
    return out


if __name__ == "__main__":
    bl = []
    for f in (C.workdir() / "blocks" / C.key("acklins")).glob("acklins-one-*.pkl"):
        st = pickle.loads(f.read_bytes())[1]
        if st.get("drawn_two_dates_km2", 0) > 0.3:
            bl.append((st["drawn_two_dates_km2"], st["x"], st["y"]))
    bl = [b[1:] for b in sorted(bl, reverse=True)[:9]]
    with ProcessPoolExecutor(3) as ex:
        got = [g for g in ex.map(one, bl) if g]
    print(len(got), "blocks", round(sum(g["km2"] for g in got), 1), "km2 clear on both dates; patches in Sentinel-2", sum(g["s2"] for g in got))
    for n in ("8 March", "13 March"):
        a = sum(g[n] for g in got)
        print(n, "patches", a[0], "| not in Sentinel-2", a[1], "| of these on the other date too", a[2], round(a[2] / a[1], 2), "| by chance", round(a[3] / a[1], 2), "| drawn with the two-date rule", a[4])
