"""Crop a USGS quad GeoTIFF (HTMC scan, data/raw/usgs-htmc/) to the same Web Mercator view as a 1280 x 860 viewer
screenshot, for side-by-side comparison (decision 0030).

Usage: python scripts/quad_view.py <quad.tif> <out.png> <zoom> <lat> <lon>
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path


def main(quad: str, out: str, z: float, lat: float, lon: float, width: int = 1280, height: int = 860) -> None:
    res = 40075016.686 / (512 * 2 ** z)          # MapLibre metres per pixel (512 px tiles) in Web Mercator
    x = lon * 20037508.34 / 180
    y = math.log(math.tan((90 + lat) * math.pi / 360)) * 6378137
    te = [x - width / 2 * res, y - height / 2 * res, x + width / 2 * res, y + height / 2 * res]
    tif = Path(out).with_suffix(".tmp.tif")
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-te", *map(str, te),
                    "-ts", str(width), str(height), "-r", "cubic", quad, str(tif)], check=True)
    subprocess.run(["gdal_translate", "-q", "-of", "PNG", str(tif), out], check=True)
    tif.unlink()
    Path(out + ".aux.xml").unlink(missing_ok=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], float(a[2]), float(a[3]), float(a[4]))
