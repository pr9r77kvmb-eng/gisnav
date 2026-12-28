"""Sums of the rendered blocks per area, from data/work (no picture is opened)."""
import pickle
import sys

from gisnav.imagery import cbers as C

for a in sys.argv[1:] or C.AREAS:
    d = C.workdir() / "blocks" / C.key(a)
    for mode in ("one", "two"):
        t, n, by = {}, 0, 0
        for f in sorted(d.glob(f"{a}-{mode}-*.pkl")):
            b, st, _ = pickle.loads(f.read_bytes())
            n += len(b)
            by += sum(map(len, b.values()))
            for k, v in st.items():
                if k.endswith("km2"):
                    t[k] = t.get(k, 0) + v
        if t:
            print(a, mode, {k: round(v) for k, v in t.items()}, n, "tiles", round(by / 1e6, 1), "MB")
