"""Web Mercator tile grid helpers and GDAL network-stat capture.

Every raster product is computed on a "zoom grid": an EPSG:3857 raster aligned to the XYZ tile grid at zoom z,
256 px per tile, covering every tile at z that intersects the bbox. Cutting tiles is then array slicing.
"""
from __future__ import annotations

import contextlib
import json
import math
from dataclasses import dataclass

import mercantile

TILE = 256
ORIGIN = 20037508.342789244   # half the Web Mercator world width, metres
R = 6378137.0


def res(z: int) -> float:
    """Pixel size in EPSG:3857 metres at zoom z (256-px tiles)."""
    return 2 * ORIGIN / (TILE * 2 ** z)


def ground_res(z: int, lat: float) -> float:
    return res(z) * math.cos(math.radians(lat))


@dataclass(frozen=True)
class ZoomGrid:
    z: int
    x0: int
    y0: int
    nx: int      # tiles across
    ny: int      # tiles down

    @property
    def width(self) -> int:
        return self.nx * TILE

    @property
    def height(self) -> int:
        return self.ny * TILE

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """xmin, ymin, xmax, ymax in EPSG:3857."""
        ts = TILE * res(self.z)
        return (-ORIGIN + self.x0 * ts, ORIGIN - (self.y0 + self.ny) * ts,
                -ORIGIN + (self.x0 + self.nx) * ts, ORIGIN - self.y0 * ts)

    @property
    def transform(self):
        from affine import Affine
        xmin, _, _, ymax = self.bounds
        r = res(self.z)
        return Affine(r, 0, xmin, 0, -r, ymax)

    def row_lats(self, row0: int, nrows: int):
        """Latitude (deg) at the centre of each pixel row row0..row0+nrows-1."""
        import numpy as np
        ymax = self.bounds[3]
        y = ymax - (np.arange(row0, row0 + nrows) + 0.5) * res(self.z)
        return np.degrees(2 * np.arctan(np.exp(y / R)) - math.pi / 2)


def zoom_grid(bbox, z: int) -> ZoomGrid:
    w, s, e, n = bbox
    eps = 1e-9
    t0 = mercantile.tile(w + eps, n - eps, z)
    t1 = mercantile.tile(e - eps, s + eps, z)
    return ZoomGrid(z, t0.x, t0.y, t1.x - t0.x + 1, t1.y - t0.y + 1)


def tiles_in(bbox, z: int):
    return list(mercantile.tiles(*bbox, zooms=[z]))


# ---------------------------------------------------------------- GDAL network stats (bytes really transferred)
@contextlib.contextmanager
def network_stats():
    """Yields a dict that receives {'bytes': n} after the block: bytes GDAL fetched over /vsicurl/ (CPL stats)."""
    from osgeo import gdal
    gdal.SetConfigOption("CPL_VSIL_NETWORK_STATS_ENABLED", "YES")
    gdal.NetworkStatsReset()
    out: dict = {"bytes": 0}
    try:
        yield out
    finally:
        try:
            st = json.loads(gdal.NetworkStatsGetAsSerializedJSON() or "{}")
            out["bytes"] = int(st.get("methods", {}).get("GET", {}).get("downloaded_bytes", 0))
        except Exception:
            out["bytes"] = -1
        gdal.NetworkStatsReset()


def gdal_http_defaults() -> None:
    from osgeo import gdal
    for k, v in {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.tiff,.gpkg,.vrt",
                 "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES", "GDAL_HTTP_MULTIPLEX": "YES", "GDAL_HTTP_VERSION": "2",
                 "GDAL_HTTP_MAX_RETRY": "5", "GDAL_HTTP_RETRY_DELAY": "2", "VSI_CACHE": "TRUE",
                 "GDAL_CACHEMAX": "4096", "GDAL_NUM_THREADS": "ALL_CPUS"}.items():
        gdal.SetConfigOption(k, v)
    gdal.UseExceptions()
