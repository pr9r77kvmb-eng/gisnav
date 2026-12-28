"""Five places per built area for the phone pictures: places.py <out.json> [area ...]. Fixed before any picture was looked at:
a, b, c = the first three spots of the drawn list (random); d, e = the two tiles with the most bytes (most detail), wholly drawn, 3 km apart."""
import json
import math
import pickle
import sys
from pathlib import Path

import numpy as np
from gisnav.imagery import cbers as C

NAME = {"acklins": "acklins-one", "grand-bahama": "grand-bahama", "exuma": "exuma"}
S = json.loads((Path(__file__).parent / "spots.json").read_text())
out = []
for a in sys.argv[2:] or list(NAME):
    sp = [s["lonlat"] for s in S[NAME[a]]["spots"] if s["kind"] == "spot"]
    out += [{"id": f"{a}-{k}", "lat": s[1], "lon": s[0]} for k, s in zip("abc", sp)]
    t = []
    for f in (C.workdir() / "blocks" / C.key(a)).glob(f"{a}-one-*.pkl"):
        b, st, al = pickle.loads(f.read_bytes())
        for (z, x, y), v in b.items():
            i, j = x % 16, y % 16
            n = al[0].shape[0] // 16
            if (al[0][j * n:(j + 1) * n, i * n:(i + 1) * n] > 250).all():
                q = C.T.tile_lonlat_bbox(z, x, y)
                t.append((len(v), (q[1] + q[3]) / 2, (q[0] + q[2]) / 2))
    got = []
    for n, la, lo in sorted(t, reverse=True):
        if all(math.hypot((la - g[0]) * 111.2, (lo - g[1]) * 111.2 * math.cos(math.radians(la))) > 3 for g in got):
            got.append((la, lo))
        if len(got) == 2:
            break
    out += [{"id": f"{a}-{k}", "lat": round(la, 5), "lon": round(lo, 5)} for k, (la, lo) in zip("de", got)]
Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
print(json.dumps(out))
