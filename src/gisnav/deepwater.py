"""Deep water between the banks for the router (decision 0051 item 5; owner, 2026-12-04, chat: "Yes, GEBCO deep water").

The Bahamas routing raster has no value (255) over the deep water between the banks: the pack's ENC cells cover only
Bimini and Cay Sal (0026), and the satellite depths stop at the imagery water mask (GEBCO at most 18 m). Tongue of the
Ocean, the Northwest and Northeast Providence Channels and Exuma Sound were closed to every route.

Rule: a z14 routing cell still at 255 becomes DEEP (251, "more than 25 m") with plane-1 code CONF_GEBCO when
  - the GEBCO 2026 grid (data/raw/gebco/gebco_2026_bahamas_elev.tif, 15 arc-seconds) reads DEEP_M or deeper at the
    cell and every GEBCO pixel within CLEAR_M of it does too (bank edges, reefs and land are shallower than DEEP_M, so
    a cell near them stays closed); the distance is taken between pixel centres plus half a pixel diagonal;
  - no cell of the raster that holds a value (charted, satellite, owner) lies within CLEAR_M (a published or
    inferred depth near by is never overruled; the gap between it and the deep water stays closed).
The viewer marks routes over CONF_GEBCO amber, as unsurveyed water, and says GEBCO on tap. The map does not change.
"""
from __future__ import annotations

import gzip
import math

import numpy as np

from . import paths

DEEP_M = 30.0            # GEBCO depth at and around the cell
CLEAR_M = 500.0          # from GEBCO water shallower than DEEP_M, land, and any routing cell with a value
CONF_GEBCO = 10          # plane-1 code: GEBCO deep water (amber in the viewer)
GEBCO = paths.DATA / "raw" / "gebco" / "gebco_2026_bahamas_elev.tif"
REGIONS = {"bahamas"}


class GebcoDeep:
    """GEBCO pixels that are DEEP_M deep or more with every pixel within CLEAR_M deep too (lon/lat grid)."""

    def __init__(self, path=GEBCO):
        import rasterio
        from scipy.ndimage import distance_transform_edt
        with rasterio.open(path) as ds:
            elev = ds.read(1)
            self.tr = ds.transform
            self.shape = elev.shape
            lat0 = (ds.bounds.bottom + ds.bounds.top) / 2
        deep = elev <= -DEEP_M
        dy = abs(self.tr.e) * 110_700.0
        dx = self.tr.a * 111_320.0 * math.cos(math.radians(lat0 - 1.0))      # the wider (southern) end: conservative
        dist = distance_transform_edt(deep, sampling=(dy, dx))
        self.ok = dist > CLEAR_M + 0.5 * math.hypot(dx, dy)

    def at(self, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
        col = np.floor((lon - self.tr.c) / self.tr.a).astype(np.int64)
        row = np.floor((lat - self.tr.f) / self.tr.e).astype(np.int64)
        inside = (row >= 0) & (row < self.shape[0]) & (col >= 0) & (col < self.shape[1])
        out = np.zeros(lon.shape, bool)
        out[inside] = self.ok[row[inside], col[inside]]
        return out

    def tiles(self, z: int) -> set[tuple[int, int]]:
        """z tiles holding an ok pixel centre or touched by one (a pixel is wider than a z14 tile's tenth)."""
        rows, cols = np.nonzero(self.ok)
        lon = self.tr.c + (cols + 0.5) * self.tr.a
        lat = self.tr.f + (rows + 0.5) * self.tr.e
        n = 2 ** z
        out = set()
        hw, hh = abs(self.tr.a) / 2, abs(self.tr.e) / 2
        for ox in (-hw, hw):
            for oy in (-hh, hh):
                x = np.floor((lon + ox + 180) / 360 * n).astype(np.int64)
                s = np.sin(np.radians(lat + oy))
                y = np.floor((0.5 - np.log((1 + s) / (1 - s)) / (4 * np.pi)) * n).astype(np.int64)
                out |= set(zip(x.tolist(), y.tolist()))
        return out


def cell_mask(g: GebcoDeep, vals_padded: np.ndarray, x: int, y: int, P: int) -> np.ndarray:
    """256 x 256 bool: cells of z14 tile x, y that take DEEP. vals_padded: routing values of the tile with P cells of
    its neighbours around it (255 where none)."""
    from scipy.ndimage import distance_transform_edt
    from . import waterroute as W
    gx = x * W.TILE + np.arange(W.TILE) + 0.5
    gy = y * W.TILE + np.arange(W.TILE) + 0.5
    lon = np.broadcast_to(np.array([W.cell_lonlat(v, 0, W.Z_FINE)[0] for v in gx])[None, :], (W.TILE, W.TILE))
    lat = np.broadcast_to(np.array([W.cell_lonlat(0, v, W.Z_FINE)[1] for v in gy])[:, None], (W.TILE, W.TILE))
    m = g.at(lon, lat)
    if not m.any():
        return m
    m &= vals_padded[P:P + W.TILE, P:P + W.TILE] == W.NODATA
    have = vals_padded != W.NODATA
    if have.any():
        cell_m = W.WORLD / 2 ** W.Z_FINE / W.TILE * math.cos(math.radians(float(lat.min())))
        d = distance_transform_edt(~have) * cell_m
        m &= d[P:P + W.TILE, P:P + W.TILE] > CLEAR_M
    return m


def apply(tiles: dict, changed: set, log=print) -> dict:
    """Fill the deep-water cells of `tiles` ({(z, x, y): gzip blob}) in place, adding z14 tiles where there were none;
    the (x, y) of every changed z14 tile goes into `changed`."""
    from . import waterroute as W
    from .depthconf import _padded, _unpack
    g = GebcoDeep()
    cell_m = W.WORLD / 2 ** W.Z_FINE / W.TILE * math.cos(math.radians(27.6))
    P = int(math.ceil(CLEAR_M / cell_m)) + 1
    base = {(x, y): b for (z, x, y), b in tiles.items() if z == W.Z_FINE}
    cache: dict = {}

    def get(tx, ty):
        if (tx, ty) not in cache:
            bl = base.get((tx, ty))
            cache[(tx, ty)] = None if bl is None else _unpack(bl)[0]
        return cache[(tx, ty)]

    st = {"gebco_tiles_new": 0, "gebco_tiles_changed": 0, "gebco_cells": 0}
    for x, y in sorted(g.tiles(W.Z_FINE)):
        vals = _padded(get, x, y, P)
        m = cell_mask(g, vals, x, y, P)
        if not m.any():
            continue
        bl = base.get((x, y))
        if bl is None:
            dep = np.full((W.TILE, W.TILE), W.NODATA, np.uint8)
            zoc = np.zeros((W.TILE, W.TILE), np.uint8)
            rest = b""
            st["gebco_tiles_new"] += 1
        else:
            dep, zoc, rest = _unpack(bl)
            st["gebco_tiles_changed"] += 1
        dep[m], zoc[m] = W.DEEP, CONF_GEBCO
        tiles[(W.Z_FINE, x, y)] = gzip.compress(dep.tobytes() + zoc.tobytes() + rest, compresslevel=9, mtime=0)
        changed.add((x, y))
        st["gebco_cells"] += int(m.sum())
    st["gebco_km2"] = round(st["gebco_cells"] * (W.WORLD / 2 ** W.Z_FINE / W.TILE * math.cos(math.radians(24.5))) ** 2
                            / 1e6, 0)
    log(f"  gebco deep water: {st}")
    return st
