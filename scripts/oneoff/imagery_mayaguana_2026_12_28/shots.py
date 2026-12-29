"""Pictures at phone size (390 x 700 points, 2 pixels per point) of a place, from the picture files alone: what the viewer draws under the lines.
    python shots.py <tiles dir before> <tiles dir after> <out dir>
Zoom 8 to 14 from imagery-s2, 15 from imagery-composite. Per place and zoom <name>-z<zoom>-{before,after}.png and one -pair.jpg.
For the fresh reader: reader/<nn>.png, A left and B right, sides and order by seed 1259, and key.json, which the reader must not see."""
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from gisnav.imagery import composite as K
from gisnav.imagery import tiles as T

PLACES = {"mayaguana": ((-72.93, 22.375), (8, 9, 10, 11)), "mayaguana-seam-north": ((-72.961, 22.425), (12, 13, 14, 15)), "mayaguana-seam-south": ((-72.961, 22.352), (13, 14, 15)),
          "mayaguana-west": ((-73.11, 22.44), (12, 13, 14, 15)), "mayaguana-east": ((-72.70, 22.32), (12, 13, 14, 15)),
          "grand-bahama-nw": ((-78.88, 27.12), (9, 11, 13, 15)), "west-end": ((-78.89, 26.80), (11, 13, 15)), "south-bank": ((-76.94, 22.42), (9, 11, 13, 15))}
W_, H_ = 780, 1400


def view(d, lon, lat, z):
    """780 x 1400 pixels = 390 x 700 points: at map zoom z a 256 px tile is 512 points of zoom z... drawn as MapLibre does, tile z = map zoom + 1."""
    tz = min(max(z + 1, 8), 15)
    lid = "imagery-composite" if tz == 15 else "imagery-s2"
    ix = K.pack_index(Path(d) / f"{lid}.pmtiles")
    s = 2 ** (z + 1 - tz) * 2                                      # screen pixels per tile pixel
    n = 2 ** tz * 256
    cx = (lon + 180) / 360 * n
    cy = (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n
    w, h = W_ / s, H_ / s
    x0, y0 = cx - w / 2, cy - h / 2
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int((x0 + w) // 256), int((y0 + h) // 256)
    im = Image.new("RGBA", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (244, 246, 250, 255))
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            b = ix.get(tz, tx, ty)
            if b:
                t = Image.open(io.BytesIO(b)).convert("RGBA")
                im.alpha_composite(t, ((tx - tx0) * 256, (ty - ty0) * 256))
    a, c = x0 - tx0 * 256, y0 - ty0 * 256
    return im.convert("RGB").resize((W_, H_), Image.BILINEAR, box=(a, c, a + w, c + h))


def main(before, after, out):
    out = Path(out)
    (out / "reader").mkdir(parents=True, exist_ok=True)
    rng, key, todo = np.random.default_rng(1259), {}, []
    for nm, ((lon, lat), zs) in PLACES.items():
        for z in zs:
            a, b = view(before, lon, lat, z), view(after, lon, lat, z)
            a.save(out / f"{nm}-z{z:02d}-before.png")
            b.save(out / f"{nm}-z{z:02d}-after.png")
            p = Image.new("RGB", (2 * W_ + 20, H_), (255, 255, 255))
            p.paste(a, (0, 0))
            p.paste(b, (W_ + 20, 0))
            p.save(out / f"{nm}-z{z:02d}-pair.jpg", quality=90)
            todo.append((nm, z, a, b))
    for i, k in enumerate(rng.permutation(len(todo)), 1):
        nm, z, a, b = todo[k]
        flip = bool(rng.integers(2))
        p = Image.new("RGB", (2 * W_ + 20, H_), (255, 255, 255))
        p.paste(b if flip else a, (0, 0))
        p.paste(a if flip else b, (W_ + 20, 0))
        p.save(out / "reader" / f"{i:02d}.png")
        key[f"{i:02d}"] = {"place": nm, "zoom": z, "new": "A" if flip else "B"}
    (out / "key.json").write_text(json.dumps(key, indent=1))
    print(len(todo), "pairs")


if __name__ == "__main__":
    main(*sys.argv[1:4])
