"""SF shallow-water imagery gap-fill (decision 0019): where NAIP 2025 has no pixels, NAIP 2021, then the NOAA NGS 2019
Florida Keys mosaic, then (later) a Sentinel-2 composite. Each source fills only what every higher one leaves, so no
area is stored twice.

Masks (EPSG:4326, cached in data/work/south-florida/imagery/gapfill-masks.gpkg, one layer per source):
  gap0      = shallow mask - NAIP 2025 footprints           (the D4 gap)
  naip2021  = gap0 n NAIP 2021 footprints
  noaa2019  = (gap0 - NAIP 2021 footprints) n Keys pixels   (pixels measured on each tile's smallest overview)
  s2        = gap0 - NAIP 2021 footprints - Keys pixels     (what Sentinel-2 must fill)
"""
from __future__ import annotations

import concurrent.futures as cf

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import shape
from shapely.ops import unary_union

from . import water as W

REGION = "south-florida"
# store tag, block source, NAIP/NOAA overview to read for z17 (about 1.2 m), layer id
FILLS = {
    "naip2021": {"tag": "-naip2021", "ovr": "0", "layer": "imagery-shallow-naip2021"},   # 0.6 m -> ovr 0 = 1.2 m
    "noaa2019": {"tag": "-noaa2019", "ovr": "1", "layer": "imagery-shallow-noaa2019"},   # 0.3 m -> ovr 1 = 1.2 m
}
ZMAX = 17


def masks_path():
    return W.workdir(REGION) / "gapfill-masks.gpkg"


def footprint(source: str, bbox: list[float]):
    return unary_union([shape(i["geometry"]) for i in W.cached_items(REGION, bbox, source=source)])


def pixel_cover(items: list[dict], within, level: int | None = 4, workers: int = 8, log=print):
    """Union of the non-black pixels of the tiles that touch `within`, read from overview `level` (about 10 m for
    the 0.3 m Keys tiles: a few hundred kB per tile). Tiles have no declared nodata; black (0, 0, 0) is no data."""
    import rasterio
    from rasterio.features import shapes

    hit = [i for i in items if shape(i["geometry"]).intersects(within)]

    def one(it):
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
            src = ("/vsicurl/" + it["href"]) if it["href"].startswith("http") else it["href"]
            with rasterio.open(src, **({} if level is None else {"overview_level": level})) as ds:
                a = ds.read([1, 2, 3])
                valid = (a.max(axis=0) > 0).astype(np.uint8)
                polys = [shape(g) for g, v in shapes(valid, mask=valid.astype(bool), transform=ds.transform) if v]
                g = unary_union(polys) if polys else shapely.Polygon()
                return gpd.GeoSeries([g], crs=ds.crs).to_crs(4326).iloc[0]

    with cf.ThreadPoolExecutor(workers) as ex:
        parts = list(ex.map(one, hit))
    log(f"  pixel cover: {len(hit)} tiles read at overview {level}")
    return shapely.make_valid(unary_union(parts))


def build_masks(bbox: list[float] | None = None, log=print, force: bool = False) -> dict:
    """The four masks above (cached). Returns {name: geometry}."""
    from ..regions import get
    bbox = bbox or get(REGION).box.bbox
    out = masks_path()
    names = ("gap0", "naip2021", "noaa2019", "s2")
    if out.exists() and not force:
        return {n: gpd.read_file(out, layer=n, engine="pyogrio").geometry.iloc[0] for n in names}
    sh = gpd.read_file(W.workdir(REGION) / "shallow-mask-south-florida.gpkg", layer="shallow", engine="pyogrio")
    shallow = shapely.make_valid(unary_union(sh.geometry.values)).intersection(shapely.box(*bbox))
    gap0 = shallow.difference(W.naip_footprint(REGION, bbox))
    f21 = footprint("naip2021", bbox)
    m21 = gap0.intersection(f21)
    gap1 = gap0.difference(f21)
    keys = pixel_cover(W.cached_items(REGION, bbox, source="noaa2019"), gap1, log=log)
    mk = gap1.intersection(keys)
    res = {"gap0": gap0, "naip2021": m21, "noaa2019": mk, "s2": gap1.difference(keys)}
    tmp = out.with_suffix(".tmp.gpkg")
    tmp.unlink(missing_ok=True)
    for n in names:
        gpd.GeoDataFrame({"km2": [W._km2(res[n])]}, geometry=[res[n]], crs=4326).to_file(
            tmp, layer=n, engine="pyogrio")
        log(f"  mask {n}: {W._km2(res[n]):,.1f} km2")
    tmp.replace(out)        # only a complete file is ever read back as the cache
    return res


def build(source: str, workers: int = 3, max_blocks: int | None = None, sample_seed: int | None = None,
          log=print) -> dict:
    """Render one gap-fill source into its own store (resumable), z17, WebP q90 with alpha."""
    from ..regions import get
    bbox = get(REGION).box.bbox
    m = build_masks(bbox, log)[source]
    f = FILLS[source]
    return W.build_full(REGION, bbox, zmax=ZMAX, ovr=f["ovr"], inland=False, workers=workers, tag=f["tag"],
                        max_blocks=max_blocks, sample_seed=sample_seed, source=source, geom4326=m, log=log)
