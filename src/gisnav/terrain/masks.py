"""Region masks (built by the mask workstream): data/work/<region>/mask/mask.gpkg, EPSG:4326."""
from __future__ import annotations

import functools

from .. import paths


@functools.lru_cache(maxsize=16)
def load(region: str, layer: str, crs: int = 4326):
    """Union of a mask layer as one shapely geometry in the requested CRS (4326 or 3857). None if absent."""
    import geopandas as gpd
    import shapely
    p = paths.mask_gpkg(region)
    if not p.exists():
        return None
    g = gpd.read_file(p, layer=layer, engine="pyogrio")
    if g.empty:
        return None
    if crs != 4326:
        g = g.to_crs(crs)
    geom = shapely.union_all(shapely.make_valid(g.geometry.values))
    shapely.prepare(geom)
    return geom


def ready() -> bool:
    return (paths.DATA / "work" / "MASKS_READY.txt").exists()


def rasterize(geom3857, grid, row0: int = 0, nrows: int | None = None):
    """Boolean array (True inside geom) on a zoom grid (rows row0..row0+nrows)."""
    import numpy as np
    from affine import Affine
    from rasterio.features import rasterize as rz
    from .grid import res
    nrows = grid.height - row0 if nrows is None else nrows
    t = grid.transform @ Affine.translation(0, row0)
    if geom3857 is None or geom3857.is_empty:
        return np.zeros((nrows, grid.width), bool)
    return rz([(geom3857, 1)], out_shape=(nrows, grid.width), transform=t, fill=0, dtype="uint8",
              all_touched=False).astype(bool)
