"""The pictures of this task: python pairs.py <tiles 0.1.29> <tiles #1259> <tiles new> <out dir>
<out>/*-pair.jpg with names; <out>/reader/<nn>.png without, A left, B right, sides and order by seed 1265; <out>/key.json, which no reader may see."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / n) for n in ("imagery_mayaguana_2026_12_28", "imagery_bahamas_levelling_2026_12_29")]
import shots as S                                                          # noqa: E402

OLD = {"bimini": ((-78.92, 25.45), (9, 11, 13, 15)), "bimini-corner": ((-78.98, 25.36), (11, 13)),
       "south-bank": ((-76.94, 22.42), (9, 11, 13, 15)), "south-bank-corner": ((-76.86, 22.55), (11, 13))}
FINE = ("mayaguana-west", "mayaguana-seam-south", "grand-bahama-nw", "west-end")


def sheet(a, b):
    p = Image.new("RGB", (2 * S.W_ + 20, S.H_), (255, 255, 255))
    p.paste(a, (0, 0))
    p.paste(b, (S.W_ + 20, 0))
    return p


if __name__ == "__main__":
    d29, d59, new, out = sys.argv[1:4] + [Path(sys.argv[4])]
    (out / "reader").mkdir(parents=True, exist_ok=True)
    todo = [(n, z, "0.1.29", d29, S.view(d29, *p, z), S.view(new, *p, z)) for n, (p, zs) in OLD.items() for z in zs]
    todo += [(n, z, "#1259", d59, S.view(d59, *S.PLACES[n][0], z), S.view(new, *S.PLACES[n][0], z)) for n in FINE for z in (13, 14, 15)]
    rng, key = np.random.default_rng(1265), {}
    for i, k in enumerate(rng.permutation(len(todo)), 1):
        n, z, against, _, a, b = todo[k]
        sheet(a, b).save(out / f"{n}-z{z:02d}-pair.jpg", quality=95)
        flip = bool(rng.integers(2))
        sheet(*((b, a) if flip else (a, b))).save(out / "reader" / f"{i:02d}.png")
        key[f"{i:02d}"] = {"place": n, "zoom": z, "against": against, "new": "A" if flip else "B"}
    (out / "key.json").write_text(json.dumps(key, indent=1))
    print(len(todo), "pairs")
