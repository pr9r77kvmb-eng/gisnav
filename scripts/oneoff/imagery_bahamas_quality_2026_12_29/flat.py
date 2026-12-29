"""Rule g: share of flat one-colour tiles per square. python flat.py <tiles dir> [<tiles dir> ...] -- <square> [...]
Whole opaque tiles inside the square; flat = no channel varies by more than 2 levels (first count) or no channel's spread reaches 1 (second count). One line per square and file: zooms 8 to 14 together, 14 alone, 15."""
import io
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "imagery_mayaguana_2026_12_28"))
from region import changed                                                 # noqa: E402

from gisnav.imagery import composite as K                                  # noqa: E402
from gisnav.imagery import tiles as T                                      # noqa: E402


def count(ix, z, g):
    n = f = e = 0
    x0, y0, x1, y1 = T.tile_range(list(gpd.GeoSeries([g], crs=3857).to_crs(4326).total_bounds), z)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if not g.contains(shapely.box(*T.tile_bounds_3857(z, x, y))) or (b := ix.get(z, x, y)) is None:
                continue
            q = np.asarray(Image.open(io.BytesIO(b)).convert("RGBA")).astype(int)
            if (q[..., 3] < 255).any():
                continue
            n += 1
            f += int(np.ptp(q[..., :3], axis=(0, 1)).max() <= 2)
            e += int(q[..., :3].std((0, 1)).max() < 1)
    return np.array([f, e, n])


if __name__ == "__main__":
    i = sys.argv.index("--")
    for c in sys.argv[i + 1:]:
        g = changed([c])
        shapely.prepare(g)
        for d in sys.argv[1:i]:
            s2, comp = (K._PackIndex(Path(d) / f"{lid}.pmtiles") for lid in ("imagery-s2", "imagery-composite"))
            r = {z: count(s2, z, g) for z in range(8, 15)}
            a, b = sum(r.values()), count(comp, 15, g)
            print(c, d, *(f"{k}: {f} and {e} of {n};" for k, (f, e, n) in (("zoom 8-14", a), ("zoom 14", r[14]), ("zoom 15", b))), flush=True)
