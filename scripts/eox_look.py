"""EOX Sentinel-2 cloudless against the pack's own imagery, at a few places (owner request 2026-12-02, 0036).

EOX serves 10 m Sentinel-2 mosaics by year as JPEG WMTS tiles, native to z14 (cloudless.eox.at product list):
2016 and 2017 CC BY 4.0, 2018 onward CC BY-NC-SA 4.0. Bulk GeoTIFFs are a paid product, so the only free route is the
tile service. This script fetches a 4 x 3 block of z14 tiles per place and year (cached in data/raw/eox-s2cloudless/,
logged in the download log) and writes side-by-sides at z14: imagery-s2 | EOX years | Planet mosaic | composite pilot,
to docs/screenshots/bs-z14-<place>-eox.jpg.

    python scripts/eox_look.py
"""
from __future__ import annotations

import io
import urllib.request

import numpy as np
from PIL import Image

import composite_pilot as CP
import planet_mosaic_look as LOOK
from gisnav import fetch, paths

YEARS = {"2017": "s2cloudless-2017_3857", "2024": "s2cloudless-2024_3857"}
URL = "https://tiles.maps.eox.at/wmts/1.0.0/{layer}/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg"
RAW = paths.raw("eox-s2cloudless")
PLACES = {"bimini": (25.73, -79.28), "bimini-s2-cloud": (25.222, -78.99), "marsh-harbour": (26.55, -77.08),
          "fresh-creek": (24.707, -77.893)}
Z = 14


def tile(layer, z, x, y):
    f = RAW / layer / str(z) / str(x) / f"{y}.jpg"
    if not f.exists():
        url = URL.format(layer=layer, z=z, x=x, y=y)
        req = urllib.request.Request(url, headers={"User-Agent": fetch.UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
        fetch.log_download("eox-s2cloudless", url, len(b), "http", "bahamas", "sample tile for the 0036 look")
    return np.asarray(Image.open(f).convert("RGB"))


def block_eox(layer, x0, y0, nx=4, ny=3):
    out = np.zeros((ny * 256, nx * 256, 3), np.uint8)
    for j in range(ny):
        for i in range(nx):
            out[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = tile(layer, Z, x0 + i, y0 + j)
    return out


def flat(a):
    if a.shape[-1] == 3:
        return a
    bg = np.full_like(a[..., :3], 200)
    al = a[..., 3:4] / 255
    return (a[..., :3] * al + bg * (1 - al)).astype(np.uint8)


def main():
    out_dir = CP.PNC.OUT_DOCS
    comp_files = [f for f in sorted(CP.OUT.glob("imagery-composite-*.pmtiles")) if "no-noaa" not in f.name]
    for place, (lat, lon) in PLACES.items():
        x0, y0, bounds = LOOK.block(Z, lat, lon)
        panels = []
        s2 = LOOK.pack_layer("bahamas", "imagery-s2", Z, x0, y0)
        if s2 is not None:
            panels.append(LOOK.label(flat(s2), "pack: imagery-s2"))
        for yr, layer in YEARS.items():
            panels.append(LOOK.label(block_eox(layer, x0, y0), f"EOX S2 cloudless {yr}"))
        m = LOOK.mosaic("bahamas", bounds, 1024, 768)
        panels.append(LOOK.label(m[..., :3], "Planet 2020 mosaic"))
        for f in comp_files:
            c = CP.read_pm(f, Z, x0, y0)
            if c is not None:
                panels.append(LOOK.label(flat(c), "composite (pilot)"))
                break
        sep = np.full((768, 6, 3), 255, np.uint8)
        img = panels[0]
        for p in panels[1:]:
            img = np.concatenate([img, sep, p], axis=1)
        f = out_dir / f"bs-z14-{place}-eox.jpg"
        Image.fromarray(img).save(f, quality=88)
        print(f)


if __name__ == "__main__":
    main()
