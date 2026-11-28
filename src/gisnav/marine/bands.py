"""Band selection per zoom range with no double drawing (decision 0003).

At every zoom range each location is assigned exactly one usage band. Lower bands are clipped to the outside of the
M_COVR coverage of every band ranked before them at that range, so the same sea area is never drawn from two cells.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
import yaml

CONFIG = Path(__file__).resolve().parents[1] / "config" / "marine.yaml"
DEPTH_CONFIG = Path(__file__).resolve().parents[1] / "config" / "depth_bands.yaml"


def config() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def depth_config() -> dict:
    return yaml.safe_load(DEPTH_CONFIG.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class ZRange:
    zmin: int
    zmax: int
    maxband: int        # highest band preferred in this range

    @property
    def tag(self) -> str:
        return f"z{self.zmin:02d}_{self.zmax:02d}"

    def stack(self, bands=range(1, 7)) -> list[int]:
        """Band priority: preferred bands from finest down, then finer bands as fallback (nearest first)."""
        bands = sorted(bands)
        return [b for b in reversed(bands) if b <= self.maxband] + [b for b in bands if b > self.maxband]


def zranges(cfg: dict | None = None) -> list[ZRange]:
    cfg = cfg or config()
    lo, hi = cfg["tile_minzoom"], cfg["tile_maxzoom"]
    out = []
    for b, (z0, z1) in sorted((int(k), v) for k, v in cfg["band_zoom"].items()):
        z0, z1 = max(z0, lo), min(z1, hi)
        if z0 <= z1:
            out.append(ZRange(z0, z1, b))
    # contiguous, non-overlapping cover of [lo, hi]
    zs = [z for r in out for z in range(r.zmin, r.zmax + 1)]
    assert zs == list(range(lo, hi + 1)), f"band_zoom must tile zooms {lo}-{hi} exactly: {out}"
    return out


def coverage(covr_gdf, clip) -> dict[int, shapely.Geometry]:
    """Union of M_COVR CATCOV=1 per band, clipped."""
    g = covr_gdf[covr_gdf["CATCOV"].astype(str) == "1"]
    out = {}
    for b, part in g.groupby("band"):
        u = shapely.union_all(shapely.make_valid(np.asarray(list(part.geometry), dtype=object)))
        out[int(b)] = u.intersection(clip)
    return out


def show_regions(cov: dict[int, shapely.Geometry], stack: list[int]) -> dict[int, shapely.Geometry]:
    """band -> area where that band is drawn, for one priority stack. Disjoint by construction."""
    out, taken = {}, shapely.Polygon()
    for b in stack:
        if b not in cov:
            continue
        reg = cov[b].difference(taken)
        if not reg.is_empty:
            out[b] = reg
        taken = shapely.union_all([taken, cov[b]])
    return out


_DIM = {"Point": 0, "MultiPoint": 0, "LineString": 1, "MultiLineString": 1, "LinearRing": 1,
        "Polygon": 2, "MultiPolygon": 2}


def _same_dim(g, dim: int):
    if g is None or g.is_empty:
        return None
    if _DIM.get(g.geom_type) == dim:
        return g
    parts = [p for p in shapely.get_parts(g) if _DIM.get(p.geom_type) == dim and not p.is_empty]
    if not parts:
        return None
    if dim == 2:
        return shapely.union_all(parts)
    if dim == 1:
        return shapely.line_merge(shapely.MultiLineString(
            [q for p in parts for q in (shapely.get_parts(p) if p.geom_type.startswith("Multi") else [p])]))
    return shapely.MultiPoint([q for p in parts for q in shapely.get_parts(p)])


def clip(gdf, region):
    """Clip features to region: points kept if covered; lines/areas intersected (only where they cross the edge)."""
    if gdf.empty or region is None or region.is_empty:
        return gdf.iloc[0:0]
    geoms = gdf.geometry.values
    arr = np.asarray(geoms, dtype=object)
    shapely.prepare(region)
    hit = shapely.intersects(region, arr)
    inside = shapely.contains_properly(region, arr)
    dims = np.array([_DIM.get(g.geom_type, -1) if g is not None else -1 for g in arr])
    pts = dims == 0
    keep = np.where(pts, shapely.covers(region, arr), hit)
    need = keep & ~inside & ~pts
    new = arr.copy()
    if need.any():
        inter = shapely.intersection(arr[need], region)
        new[need] = [_same_dim(g, d) for g, d in zip(inter, dims[need])]
    out = gdf.copy()
    out["geometry"] = new
    out = out[keep]
    return out[out.geometry.notna() & ~out.geometry.is_empty]


def display_scale(z: float, lat: float) -> float:
    """Scale denominator at MapLibre zoom z (512 px tiles, 0.28 mm pixel)."""
    return 40075016.686 * math.cos(math.radians(lat)) / (512 * 2 ** z * 0.00028)


def overscale_zoom(cscale: float | None, lat: float, factor: float = 1.0) -> int:
    """First integer zoom at which the display scale is larger than cscale * factor (overscaled)."""
    if not cscale:
        return 99
    k = 40075016.686 * math.cos(math.radians(lat)) / (512 * 0.00028)
    return int(math.floor(math.log2(k / (cscale * factor)))) + 1
