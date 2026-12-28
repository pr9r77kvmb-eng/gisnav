"""The five waters of South Florida that the satellite-depth check reports on (docs/research/2026-12-28-sf-satellite-depths-check.md).

Fixed before any result was looked at. Hand-drawn lines, EPSG:4326; the Keys line runs along the islands (US 1). A point takes
the first area that holds it; the rest is the Gulf side (Naples, Marco and the shelf north of the Keys).
"""
from __future__ import annotations

import numpy as np

KEYS_LINE = [(-80.87, 24.81), (-80.82, 24.82), (-80.72, 24.85), (-80.63, 24.92), (-80.56, 24.97), (-80.52, 25.01), (-80.44, 25.09),
             (-80.40, 25.185), (-80.33, 25.24), (-80.27, 25.32)]
AREAS = {
    "Florida Bay": [(-81.10, 25.12), *KEYS_LINE[:8], (-80.45, 25.26), (-80.90, 25.26), (-81.10, 25.20)],
    "Ten Thousand Islands": [(-81.72, 25.97), (-81.72, 25.80), (-81.50, 25.66), (-81.35, 25.40), (-81.30, 25.10), (-81.10, 25.12),
                             (-81.10, 25.20), (-80.90, 25.26), (-80.90, 26.00)],
    "Biscayne": [*KEYS_LINE[7:], (-79.90, 25.32), (-79.90, 26.40), (-80.50, 26.40), (-80.50, 25.21)],
    "Keys": [(-83.30, 24.85), (-82.00, 24.80), (-81.60, 24.86), (-81.10, 24.86), *KEYS_LINE, (-79.90, 25.32), (-79.90, 24.20),
             (-83.30, 24.20)],
}
REST = "Gulf side"
NAMES = [*AREAS, REST]              # code = index + 1 in the rasters


def codes(transform, crs, shape) -> np.ndarray:
    """uint8 raster of area codes (index in NAMES + 1)."""
    import geopandas as gpd
    import shapely
    from rasterio.features import rasterize
    out = np.full(shape, len(NAMES), np.uint8)
    geo = gpd.GeoSeries([shapely.Polygon(p) for p in AREAS.values()], crs=4326).segmentize(0.02).to_crs(crs)
    for i in reversed(range(len(geo))):
        m = rasterize([(geo.iloc[i], 1)], out_shape=shape, transform=transform, fill=0, dtype="uint8").astype(bool)
        out[m] = i + 1
    return out
