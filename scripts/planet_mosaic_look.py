"""First look at an Allen Coral Atlas "Coral Reefs 2020 Visual V1" Planet mosaic (CC BY-NC-SA 4.0, decision 0034).

For each place: a side-by-side at one zoom of the pack's own imagery layers (read from the built PMTiles, overzoomed
where a layer stops below that zoom) and the mosaic (read from its GeoTIFF, EPSG:3857, 4.777 m = the z15 pixel),
written to docs/screenshots/<prefix>-z<z>-<place>-planet-vs-pack.jpg; and the mosaic's WebP bytes per km2 at z15
over the same block (quality 75, the q of the imagery layers' default encoder in imagery.tiles).

    python scripts/planet_mosaic_look.py --region south-florida
    python scripts/planet_mosaic_look.py --region bahamas          (when the Bahamas mosaic is unpacked)

Result of 2026-12-02: decision 0034, "Mosaic, first look".
"""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from gisnav import paths
from gisnav.imagery import tiles as T

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
MOSAIC = {"south-florida": paths.DATA / "work" / "allen-coral-atlas" / "florida-mosaic" / "satellite_imagery_0.tif",
          "bahamas": paths.DATA / "work" / "allen-coral-atlas" / "bahamas-mosaic" / "satellite_imagery_0.tif"}
PREFIX = {"south-florida": "sf", "bahamas": "bs"}
# place: (lat, lon, z); a 4 x 3 block of tiles around it
VIEWS = {
    "south-florida": {
        "naples-gordon-pass": (26.09, -81.81, 15),       # Sentinel-2 only in the pack
        "cape-sable": (25.13, -81.17, 15),               # Sentinel-2 only
        "marquesas": (24.56, -82.12, 15),                # Sentinel-2 only
        "key-largo": (25.10, -80.43, 15),                # NAIP 2025 / NOAA 2019 in the pack
        "florida-bay-east": (25.02, -80.72, 15),         # NAIP 2025
    },
    "bahamas": {
        "fresh-creek": (24.70, -77.76, 15),
        "bimini": (25.73, -79.28, 15),
        "great-harbour-cay": (25.75, -77.86, 15),
    },
}
LAYERS = {"south-florida": ["imagery-shallow-s2", "imagery-shallow"],
          "bahamas": ["imagery-s2", "imagery-orbview3", "imagery-noaa"]}


def block(z, lat, lon, nx=4, ny=3):
    x0, y0 = T.lonlat_to_tile(lon, lat, z)
    x0, y0 = x0 - nx // 2, y0 - ny // 2
    b0, b1 = T.tile_bounds_3857(z, x0, y0), T.tile_bounds_3857(z, x0 + nx - 1, y0 + ny - 1)
    return x0, y0, (b0[0], b1[1], b1[2], b0[3])


def pack_layer(region, layer, z, x0, y0, nx=4, ny=3):
    """RGBA block of a pack raster layer at zoom z, overzoomed from its maxzoom if it stops lower; None if empty."""
    from pmtiles.reader import MmapSource, Reader
    man = json.loads((paths.pack(region) / "manifest.json").read_text())
    ent = next((l for l in man["layers"] if l["id"] == layer), None)
    if ent is None or not (paths.pack(region) / ent["file"]).exists():
        return None
    zz = min(z, ent["maxzoom"])
    f = 2 ** (z - zz)
    out = np.zeros((ny * 256, nx * 256, 4), np.uint8)
    hit = 0
    with open(paths.pack(region) / ent["file"], "rb") as fh:
        rd = Reader(MmapSource(fh))
        for j in range(ny):
            for i in range(nx):
                x, y = x0 + i, y0 + j
                blob = rd.get(zz, x // f, y // f)
                if not blob:
                    continue
                t = Image.open(io.BytesIO(blob)).convert("RGBA")
                if f > 1:
                    s = 256 // f
                    t = t.crop(((x % f) * s, (y % f) * s, (x % f + 1) * s, (y % f + 1) * s)).resize((256, 256),
                                                                                                   Image.BILINEAR)
                out[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = np.asarray(t)
                hit += 1
    return out if hit and out[..., 3].any() else None


def mosaic(region, bounds, w, h):
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds
    with rasterio.open(MOSAIC[region]) as s:
        a = s.read(window=from_bounds(*bounds, s.transform), out_shape=(4, h, w), resampling=Resampling.bilinear,
                   boundless=True, fill_value=0)
    return np.moveaxis(a, 0, -1)


def label(img, text):
    im = Image.fromarray(img[..., :3])
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 9 * len(text) + 10, 22), fill=(255, 255, 255))
    d.text((5, 5), text, fill=(0, 0, 0))
    return np.asarray(im)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="south-florida", choices=sorted(MOSAIC))
    a = ap.parse_args()
    rep = {}
    for place, (lat, lon, z) in VIEWS[a.region].items():
        x0, y0, bounds = block(z, lat, lon)
        w, h = 4 * 256, 3 * 256
        panels = []
        for layer in LAYERS[a.region]:
            t = pack_layer(a.region, layer, z, x0, y0)
            if t is not None:
                bg = np.full_like(t[..., :3], 200)
                al = t[..., 3:4] / 255
                panels.append(label((t[..., :3] * al + bg * (1 - al)).astype(np.uint8), f"pack: {layer}"))
        m = mosaic(a.region, bounds, w, h)
        cover = float((m[..., 3] > 0).mean())
        panels.append(label(m[..., :3], "Planet 2020 mosaic (Allen Coral Atlas)"))
        sep = np.full((h, 6, 3), 255, np.uint8)
        img = panels[0]
        for p in panels[1:]:
            img = np.concatenate([img, sep, p], axis=1)
        f = OUT / f"{PREFIX[a.region]}-z{z}-{place}-planet-vs-pack.jpg"
        Image.fromarray(img).save(f, quality=88)
        nbytes = sum(len(T.encode(np.ascontiguousarray(m[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256]), "webp75"))
                     for j in range(3) for i in range(4))
        km2 = sum(T.tile_area_km2(z, y0 + j) for j in range(3)) * 4
        rep[place] = {"z": z, "mosaic_cover": round(cover, 3), "webp75_kb_per_km2_z15": round(nbytes / 1e3 / km2, 1),
                      "panels": len(panels), "file": f.name}
        print(place, rep[place], flush=True)
    out = paths.work(a.region, "planet-mosaic") / "look.json"
    out.write_text(json.dumps(rep, indent=1))
    print(out)


if __name__ == "__main__":
    main()
