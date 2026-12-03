"""Side-by-sides at z15 from the pack (decision 0036, "National build"): imagery-s2 (overzoomed) | imagery-composite.

    python scripts/composite_national_figures.py <repo or worktree root>
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

wt = Path(sys.argv[1])
sys.path.insert(0, str(wt / "scripts"))
import planet_mosaic_look as LOOK  # noqa: E402

PLACES = {"bimini": (25.73, -79.28), "marsh-harbour": (26.55, -77.08), "fresh-creek": (24.707, -77.893),
          "staniel-cay": (24.172, -76.44), "great-harbour-cay": (25.748, -77.845)}
OUT = wt / "docs" / "screenshots"


def put(a, text):
    bg = np.full_like(a[..., :3], 200)
    al = a[..., 3:4] / 255
    return LOOK.label((a[..., :3] * al + bg * (1 - al)).astype(np.uint8), text)


for place, (lat, lon) in PLACES.items():
    x0, y0, _ = LOOK.block(15, lat, lon)
    s2 = LOOK.pack_layer("bahamas", "imagery-s2", 15, x0, y0)
    comp = LOOK.pack_layer("bahamas", "imagery-composite", 15, x0, y0)
    if s2 is None or comp is None:
        print(place, "missing", s2 is None, comp is None)
        continue
    sep = np.full((768, 6, 3), 255, np.uint8)
    img = np.concatenate([put(s2, "pack: imagery-s2 (z14 overzoomed)"), sep, put(comp, "pack: imagery-composite")],
                         axis=1)
    f = OUT / f"bs-z15-{place}-composite-national.jpg"
    Image.fromarray(img).save(f, quality=88)
    print(f)
