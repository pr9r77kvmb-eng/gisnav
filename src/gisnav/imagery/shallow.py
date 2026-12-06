"""Shallow-water imagery mask (0-20 ft), from ENC depth areas (workstream B's s57_all.gpkg intermediate).

Rule: best (highest-numbered) usage band per location, as the marine mask does. A depth area counts as shallow when
its minimum depth DRVAL1 < 20 ft (6.096 m), drying areas (negative DRVAL1) included. Land is removed with the mask's
`land` layer; the result is clipped to `marine_clip` (water + 200 m seam) so no gap opens at the coast.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import shapely
from shapely.ops import unary_union

from .. import paths
from . import tiles as T

SHALLOW_M = 20 * 0.3048
BANDS = (5, 4, 3)       # bands 1-2 are overview scale; the SF mask uses 3-5


def _read(path, layer, bbox, where=None):
    return gpd.read_file(path, layer=layer, bbox=tuple(bbox), where=where, engine="pyogrio")


def build_mask(region_id: str, bbox: list[float], out_gpkg=None, log=print, depth_m: float = SHALLOW_M) -> gpd.GeoDataFrame:
    """depth_m: the DRVAL1 limit (default 20 ft, the imagery mask; sdb.mask passes the satellite-depth cap)."""
    s57 = paths.DATA / "work" / region_id / "marine" / "s57_all.gpkg"
    maskf = paths.mask_gpkg(region_id)
    box = shapely.box(*bbox)
    cov = {}
    for b in BANDS:
        c = _read(s57, "m_covr", bbox, f"band = {b} AND CATCOV = 1")
        cov[b] = unary_union(c.geometry.values) if len(c) else shapely.Polygon()
    pieces = []
    higher = shapely.Polygon()
    for b in BANDS:
        d = _read(s57, "depare", bbox, f"band = {b} AND DRVAL1 < {depth_m}")
        dr = _read(s57, "drgare", bbox, f"band = {b} AND DRVAL1 < {depth_m}") if "drgare" in gpd.list_layers(s57).name.values else d.iloc[0:0]
        geoms = [g for g in list(d.geometry) + list(dr.geometry) if g is not None]
        sh = unary_union(geoms) if geoms else shapely.Polygon()
        sh = shapely.make_valid(sh)
        pieces.append(sh.difference(higher) if not higher.is_empty else sh)
        higher = higher.union(cov[b])
        log(f"  band {b}: {len(geoms)} shallow depth areas")
    shallow = unary_union(pieces)
    land = _read(maskf, "land", bbox)
    water = _read(maskf, "marine_clip", bbox)
    shallow = shallow.difference(unary_union(land.geometry.values)) if len(land) else shallow
    shallow = shallow.intersection(unary_union(water.geometry.values)).intersection(box)
    shallow = shapely.make_valid(shallow)
    lim = "20 ft" if depth_m == SHALLOW_M else f"{depth_m:g} m"
    gdf = gpd.GeoDataFrame({"rule": [f"DRVAL1 < {lim}, best band, minus land, within marine_clip"]},
                           geometry=[shallow], crs=4326)
    if out_gpkg:
        out_gpkg.parent.mkdir(parents=True, exist_ok=True)
        gdf.to_file(out_gpkg, layer="shallow", driver="GPKG")
    return gdf


def area_km2(gdf: gpd.GeoDataFrame) -> float:
    return float(gdf.to_crs(5070).area.sum() / 1e6)


# ---------------------------------------------------------------- deriving the masked layer from sub-box pixels

def _alpha(geom_3857, bounds: tuple, size: int, ss: int = 2) -> np.ndarray:
    """Anti-aliased coverage (0..255) of a polygon in a square window; ss x supersampling."""
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    win = shapely.box(*bounds)
    g = geom_3857.intersection(win)
    if g.is_empty:
        return np.zeros((size, size), np.uint8)
    n = size * ss
    m = rasterize([(g, 1)], out_shape=(n, n), transform=from_bounds(*bounds, n, n), fill=0, dtype="uint8")
    return np.rint(m.reshape(size, ss, size, ss).mean(axis=(1, 3)) * 255).astype(np.uint8)


def _apply(arr: np.ndarray, geom, x0: int, y0: int, z: int) -> np.ndarray:
    """Multiply the alpha of an RGBA array (top-left = tile x0,y0 at zoom z) by the polygon coverage."""
    out = arr.copy()
    for j in range(arr.shape[0] // T.TS):
        for i in range(arr.shape[1] // T.TS):
            b = T.tile_bounds_3857(z, x0 + i, y0 + j)
            if not geom.intersects(shapely.box(*b)):
                out[j * T.TS:(j + 1) * T.TS, i * T.TS:(i + 1) * T.TS, 3] = 0
                continue
            a = _alpha(geom, b, T.TS).astype(np.uint16)
            blk = out[j * T.TS:(j + 1) * T.TS, i * T.TS:(i + 1) * T.TS, 3].astype(np.uint16)
            out[j * T.TS:(j + 1) * T.TS, i * T.TS:(i + 1) * T.TS, 3] = (blk * a // 255).astype(np.uint8)
    return out


def derive(region_id: str, subbox: str, bbox: list[float], mask: gpd.GeoDataFrame, tag: str = "", log=print) -> dict:
    """Make the masked (-shallow) master and block rasters from the already-downloaded sub-box pixels: zero extra bytes.

    The unmasked sample (equal inclusion probability, stratified by tile size) restricted to blocks that touch the mask
    is an equal-probability sample of the shallow tiles; it is re-stratified by size inside the shallow pool."""
    import rasterio
    from . import sizing as S

    wd = S.workdir(region_id)
    st = S.read_json(wd / f"stageA-{subbox}{tag}.json")
    sb = S.read_json(wd / f"stageB-{subbox}{tag}.json")
    geom = mask.to_crs(3857).geometry.iloc[0]
    x0, y0 = st["tile_range_z15"][:2]
    src = wd / f"master-z{S.BASE_Z}-{subbox}{tag}.tif"
    with rasterio.open(src) as ds:
        prof = ds.profile
    arr = _apply(S.read_rgba(src), geom, x0, y0, S.BASE_Z)
    with rasterio.open(wd / f"master-z{S.BASE_Z}-{subbox}{tag}-shallow.tif", "w", **prof) as o:
        o.write(np.moveaxis(arr, -1, 0))
    base = T.cut_tiles(arr, x0, y0)
    keep = []
    for s in sb["samples"]:
        if not geom.intersects(shapely.box(*T.tile_bounds_3857(S.BASE_Z, s["x"], s["y"]))):
            continue
        bsrc = wd / f"block-{subbox}{tag}-{s['x']}-{s['y']}.tif"
        with rasterio.open(bsrc) as ds:
            bp = ds.profile
        b = _apply(S.read_rgba(bsrc), geom, 4 * s["x"], 4 * s["y"], S.SAMPLE_Z)
        if b[..., 3].max() == 0:
            continue
        with rasterio.open(wd / f"block-{subbox}{tag}-shallow-{s['x']}-{s['y']}.tif", "w", **bp) as o:
            o.write(np.moveaxis(b, -1, 0))
        keep.append(s)
    # re-stratify inside the shallow pool by z15 JPEG85 size
    sizes = {k: len(T.encode(v, "jpeg85")) for k, v in base.items()}
    order = sorted(sizes, key=lambda k: (sizes[k], k))
    n, ns = len(order), 8
    rank = {k: h for h in range(ns) for k in order[h * n // ns:(h + 1) * n // ns]}   # same slicing as sizing.measure
    samples = [{"x": s["x"], "y": s["y"], "stratum": rank[(s["x"], s["y"])], "bytes": 0, "requests": 0, "seconds": 0}
               for s in keep if (s["x"], s["y"]) in rank]
    tg = f"{tag}-shallow"
    S.write_json(wd / f"stageA-{subbox}{tg}.json", {**st, "warp": {"bytes": 0, "requests": 0, "seconds": 0},
                                                    "header_bytes": 0, "derived_from": f"{subbox}{tag}"})
    S.write_json(wd / f"stageB-{subbox}{tg}.json", {"samples": samples, "n_z15": len(base), "derived_from": f"{subbox}{tag}"})
    log(f"shallow derive {subbox}: {len(base)} z15 tiles touch the mask, {len(samples)} sampled blocks")
    return {"n_z15_tiles": len(base), "n_blocks": len(samples)}
