"""Where the layer is drawn: overview.py <area> <out.png> (red tint = one date, orange = two dates, over the composite)."""
import pickle
import sys

import numpy as np
from gisnav.imagery import cbers as C
from gisnav.imagery import composite as K
from PIL import Image

a, out = sys.argv[1:3]
n = 256
d = {}
for f in (C.workdir() / "blocks" / C.key(a)).glob(f"{a}-one-*.pkl"):
    b, st, al = pickle.loads(f.read_bytes())
    if st:
        d[(st["x"], st["y"])] = al
x0, x1, y0, y1 = min(x for x, _ in d), max(x for x, _ in d), min(y for _, y in d), max(y for _, y in d)
im = np.zeros(((y1 - y0 + 1) * n, (x1 - x0 + 1) * n, 3), np.float32)
for x in range(x0, x1 + 1):
    for y in range(y0, y1 + 1):
        s = np.s_[(y - y0) * n:(y - y0 + 1) * n, (x - x0) * n:(x - x0 + 1) * n]
        for i in (0, 1):
            for j in (0, 1):
                t = K.read_pack_z15("imagery-composite", 2 * x + i, 2 * y + j)
                if t is not None:
                    im[s][j * 128:(j + 1) * 128, i * 128:(i + 1) * 128] = np.asarray(Image.fromarray(t[..., :3]).resize((128, 128), Image.BOX))
        if d.get((x, y)) is not None:
            al, two = (C.down(v.astype(np.float32), 4) for v in d[(x, y)])
            w = (al / 255 * 0.55)[..., None]
            im[s] = im[s] * (1 - w) + w * np.where(two[..., None] > .5, (255, 190, 0), (255, 40, 40))
Image.fromarray(im.clip(0, 255).astype(np.uint8)).save(out)
print(im.shape, "lon", x0 / 4096 * 360 - 180, (x1 + 1) / 4096 * 360 - 180)
