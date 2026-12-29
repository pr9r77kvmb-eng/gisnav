"""Nothing changed outside the areas: python prove.py <old.pmtiles> <new.pmtiles> <area> [...]
Every tile is compared as bytes. A tile whose bytes differ must touch an area; in it every visible pixel more than 45 m outside the areas must decode to
exactly the same colour and transparency as before. Header and metadata must be equal too. Exit 1 if not."""
import io
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from pmtiles.tile import tileid_to_zxy

from gisnav.imagery import bahamas as B
from gisnav.imagery import compaction as C
from gisnav.imagery import s2
from gisnav.imagery import tiles as T
from gisnav.imagery import water as W

BOX = {"mayaguana": (-73.20, 22.20, -72.60, 22.52)}


def main(old, new, areas):
    mask = B.masks(cache_only=True)["s2"]
    codes = sorted(s2.plan(cache_only=True, job=B.S2_JOB)["tiles"])
    parts = s2.owned_parts(mask, {c: s2.median_square(c, B.S2_JOB)[:2] for c in codes})
    area = W.to3857(shapely.union_all([mask.intersection(shapely.box(*BOX[a])) if a in BOX else parts[a] for a in areas])).buffer(45)
    shapely.prepare(area)
    a, b = C.Archive(Path(old)), C.Archive(Path(new))
    dec = lambda q: np.asarray(Image.open(io.BytesIO(q)).convert("RGBA"))                  # noqa: E731
    n = {"tiles old": len(a.ids), "tiles new": len(b.ids), "byte-equal": 0, "differ": 0, "gone": len(set(a.ids) - set(b.ids)), "added": 0,
         "outside pixels compared": 0, "outside pixels changed": 0, "differing tiles away from the areas": 0}
    zs = {}
    for t in sorted(set(a.ids) | set(b.ids)):
        if t in a.ids and t in b.ids and a.blob(t) == b.blob(t):
            n["byte-equal"] += 1
            continue
        if t not in b.ids:
            continue
        z, x, y = tileid_to_zxy(t)
        zs[z] = zs.get(z, 0) + 1
        n["differ"] += 1
        q = T.tile_bounds_3857(z, x, y)
        if not area.intersects(shapely.box(*q)):
            n["differing tiles away from the areas"] += 1
        v = dec(b.blob(t))
        u = dec(a.blob(t)) if t in a.ids else np.zeros_like(v)
        n["added"] += t not in a.ids
        r = T.res(z)
        # a pixel is outside when its whole square is: test the centre against the area grown by half a pixel's diagonal
        cx, cy = np.meshgrid(q[0] + (np.arange(256) + 0.5) * r, q[3] - (np.arange(256) + 0.5) * r)
        vis = ((u[..., 3] > 0) | (v[..., 3] > 0)) & ((u != v).any(-1))
        every = (u[..., 3] > 0) | (v[..., 3] > 0)
        g = area.intersection(shapely.box(*q).buffer(4 * r)).buffer(r * 0.75)
        shapely.prepare(g)
        out = np.zeros((256, 256), bool)
        out[every] = ~shapely.contains_xy(g, cx[every], cy[every])
        n["outside pixels compared"] += int(out.sum())
        n["outside pixels changed"] += int((out & vis).sum())
    same = {k: v for k, v in a.header.items() if k.startswith(("min_", "max_", "center", "tile_t", "tile_c"))} == \
           {k: v for k, v in b.header.items() if k.startswith(("min_", "max_", "center", "tile_t", "tile_c"))} and a.metadata == b.metadata
    ok = same and not (n["gone"] or n["outside pixels changed"] or n["differing tiles away from the areas"])
    print(Path(new).name, n, "differing by zoom", dict(sorted(zs.items())), "header and metadata equal:", same, "->", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1], sys.argv[2], sys.argv[3:]) else 1)
