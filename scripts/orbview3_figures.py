"""Figures for decision 0033: the OrbView-3 footprint map and a side-by-side with the Sentinel-2 picture at z16.

    python scripts/orbview3_figures.py            # writes docs/screenshots/bs-orbview3-footprints.png and
                                                  # docs/screenshots/bs-z16-<place>-orbview3-vs-s2.jpg
The side-by-side reads the built layer (packs/bahamas/tiles/imagery-orbview3.pmtiles), not the scenes.
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image

from gisnav import paths
from gisnav.imagery import orbview3 as O
from gisnav.imagery import tiles as T

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
# place: (lat, lon) centre of a 4 x 3 block of z16 tiles (about 2.2 x 1.7 km)
VIEWS = {"stafford-creek": (24.986, -77.937), "middle-bight": (24.387, -77.805), "freeport-lucaya": (26.53, -78.596)}


def footprints() -> Path:
    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pyogrio
    from shapely import wkt
    table = O.scene_table(lambda *a: None)
    land = pyogrio.read_dataframe(paths.mask_gpkg(O.REGION), layer="land", bbox=(-79.3, 23.2, -76.8, 27.1))
    fig, ax = plt.subplots(figsize=(7.5, 10))
    land.plot(ax=ax, color="#d9d2bf", edgecolor="#8a8370", linewidth=0.3)
    for eid, r in table.items():
        g = gpd.GeoSeries([wkt.loads(r["footprint"])], crs=4326)
        pan = O.drawn(r)
        g.plot(ax=ax, facecolor="#d1495b55" if pan else "#00798c22", edgecolor="#d1495b" if pan else "#00798c", linewidth=1.0)
        c = g.iloc[0].centroid
        ax.annotate(f"{'pan 1 m' if r['kind'] == 'P' else 'colour 4 m'} 20{eid[2:4]}-{eid[4:6]}-{eid[6:8]}",
                    (c.x, c.y), fontsize=6, ha="center", color="#333")
    ax.set_xlim(-79.3, -76.8)
    ax.set_ylim(23.2, 27.1)
    ax.set_aspect(1 / np.cos(np.radians(25)))
    ax.set_title("OrbView-3 scenes downloaded 2026-12-02: red = drawn (pan, 1 m), blue = not drawn (colour, 4 m)", fontsize=8)
    ax.tick_params(labelsize=6)
    f = OUT / "bs-orbview3-footprints.png"
    fig.savefig(f, dpi=150, bbox_inches="tight")
    return f


def side_by_side(name: str, lat: float, lon: float, z: int = 16, nx: int = 4, ny: int = 3) -> Path | None:
    from pmtiles.reader import MmapSource, Reader
    x0, y0 = T.lonlat_to_tile(lon, lat, z)
    x0, y0 = x0 - nx // 2, y0 - ny // 2
    b0, b1 = T.tile_bounds_3857(z, x0, y0), T.tile_bounds_3857(z, x0 + nx - 1, y0 + ny - 1)
    bounds = (b0[0], b1[1], b1[2], b0[3])
    w, h = nx * 256, ny * 256
    s2 = O.reference(bounds, w, h)[..., :3]
    ov = s2.copy()
    hit = 0
    with open(paths.pack(O.REGION) / "tiles" / f"{O.LAYER}.pmtiles", "rb") as fh:
        rd = Reader(MmapSource(fh))
        for j in range(ny):
            for i in range(nx):
                blob = rd.get(z, x0 + i, y0 + j)
                if not blob:
                    continue
                t = np.asarray(Image.open(io.BytesIO(blob)).convert("RGBA")).astype(np.float32)
                a = t[..., 3:4] / 255
                sl = (slice(j * 256, (j + 1) * 256), slice(i * 256, (i + 1) * 256))
                ov[sl] = (t[..., :3] * a + ov[sl] * (1 - a)).astype(np.uint8)
                hit += 1
    if not hit:
        return None
    f = OUT / f"bs-z{z}-{name}-orbview3-vs-s2.jpg"
    Image.fromarray(np.concatenate([s2, np.full((h, 6, 3), 255, np.uint8), ov], axis=1)).save(f, quality=90)
    return f


if __name__ == "__main__":
    print(footprints())
    for k, (lat, lon) in VIEWS.items():
        print(k, side_by_side(k, lat, lon))
