"""Raster products on zoom grids (hillshade, slope classes, terrain-RGB) and the raster PMTiles writer."""
from __future__ import annotations

import io
import json
import math
from pathlib import Path

import numpy as np

from .grid import TILE, ZoomGrid, res, zoom_grid

# ---------------------------------------------------------------- reading


def read_full(path: Path, band: int = 1) -> tuple[np.ndarray, float | None]:
    import rasterio
    with rasterio.open(path) as ds:
        return ds.read(band), ds.nodata


def read_rows(path: Path, row0: int, nrows: int, halo: int = 0) -> np.ndarray:
    """Rows row0-halo .. row0+nrows+halo as float32 with NaN for nodata; edge-padded outside the raster."""
    import rasterio
    from rasterio.windows import Window
    with rasterio.open(path) as ds:
        r0, r1 = max(0, row0 - halo), min(ds.height, row0 + nrows + halo)
        a = ds.read(1, window=Window(0, r0, ds.width, r1 - r0)).astype(np.float32)
        if ds.nodata is not None:
            a[a == ds.nodata] = np.nan
    top, bot = r0 - (row0 - halo), (row0 + nrows + halo) - r1
    if top or bot or halo:
        a = np.pad(a, ((top, bot), (halo, halo)), mode="edge")
    return a


# ---------------------------------------------------------------- products


def horn_gradient(dem: np.ndarray, lats: np.ndarray, z: int):
    """dz/dx, dz/dy (ground metres) by Horn's method. dem has a 1-px halo; lats are per output row.
    Web Mercator is conformal: ground spacing = res(z) * cos(lat) in both directions."""
    a, b, c = dem[:-2, :-2], dem[:-2, 1:-1], dem[:-2, 2:]
    d, f = dem[1:-1, :-2], dem[1:-1, 2:]
    g, h, i = dem[2:, :-2], dem[2:, 1:-1], dem[2:, 2:]
    sp = (res(z) * np.cos(np.radians(lats)))[:, None].astype(np.float32)
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * sp)
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * sp)     # +y = south (row order)
    return dzdx, dzdy


def slope_deg(dem: np.ndarray, lats: np.ndarray, z: int) -> np.ndarray:
    dzdx, dzdy = horn_gradient(dem, lats, z)
    return np.degrees(np.arctan(np.hypot(dzdx, dzdy)))


def slope_classes(slope: np.ndarray, bands: list[dict]) -> np.ndarray:
    """0 = below the first band or nodata; k = index+1 of the band with lo <= slope < hi."""
    out = np.zeros(slope.shape, np.uint8)
    for k, b in enumerate(bands, start=1):
        out[(slope >= b["lo"]) & (slope < b["hi"])] = k
    return out


def hillshade(dem: np.ndarray, lats: np.ndarray, z: int, z_factor: float = 1.0, azimuth: float = 315.0,
              altitude: float = 45.0) -> np.ndarray:
    """Lambertian hillshade, 1..255 (0 = nodata). Same formula as gdaldem (Horn)."""
    dzdx, dzdy = horn_gradient(dem, lats, z)
    dzdx, dzdy = dzdx * z_factor, dzdy * z_factor
    zen = math.radians(90 - altitude)
    az = math.radians(azimuth)
    # light vector: from azimuth (clockwise from north); surface normal (-dzdx, +dzdy, 1) with +y south
    lx, ly, lz = math.sin(az) * math.sin(zen), math.cos(az) * math.sin(zen), math.cos(zen)
    num = -dzdx * lx + dzdy * ly + lz
    hs = num / np.sqrt(1 + dzdx ** 2 + dzdy ** 2)
    out = np.clip(1 + 254 * hs, 1, 255)
    out[~np.isfinite(out)] = 0
    return out.astype(np.uint8)


def mapbox_rgb(h: np.ndarray, quantize_m: float = 0.1) -> np.ndarray:
    """Mapbox terrain-RGB: h = -10000 + (R*65536 + G*256 + B) * 0.1. NaN -> 0 m."""
    h = np.nan_to_num(h, nan=0.0)
    if quantize_m and quantize_m > 0.1:
        h = np.round(h / quantize_m) * quantize_m
    v = np.clip(np.round((h + 10000.0) * 10.0), 0, 2 ** 24 - 1).astype(np.uint32)
    return np.dstack([(v >> 16) & 255, (v >> 8) & 255, v & 255]).astype(np.uint8)


def decode_mapbox(rgb: np.ndarray) -> np.ndarray:
    r, g, b = (rgb[..., i].astype(np.float64) for i in range(3))
    return -10000.0 + (r * 65536 + g * 256 + b) * 0.1


# ---------------------------------------------------------------- encoding


def encode(img: np.ndarray, fmt: str, quality: int = 85, alpha: np.ndarray | None = None,
           palette: list[tuple[int, int, int]] | None = None) -> bytes:
    """img: HxW (L) or HxWx3 (RGB) uint8. fmt: png | webp (lossless) | webpq (lossy) | jpg.
    palette: img holds class indexes, 0 transparent (PNG/WEBP only)."""
    from PIL import Image
    if palette is not None:
        im = Image.fromarray(img, "P")
        flat = [0, 0, 0] + [c for rgb in palette for c in rgb]
        im.putpalette(flat + [0] * (768 - len(flat)))
        if fmt == "png":
            im.info["transparency"] = 0
            b = io.BytesIO()
            im.save(b, "PNG", optimize=True, transparency=0, bits=max(1, math.ceil(math.log2(len(palette) + 1))))
            return b.getvalue()
        lut = np.array([(0, 0, 0, 0)] + [(*c, 255) for c in palette] + [(0, 0, 0, 0)] * (256 - len(palette) - 1),
                       np.uint8)
        im = Image.fromarray(lut[img], "RGBA")      # class 0 -> fully transparent
    else:
        mode = "L" if img.ndim == 2 else "RGB"
        im = Image.fromarray(img, mode)
        if alpha is not None:
            im = im.convert("LA" if mode == "L" else "RGBA")
            im.putalpha(Image.fromarray(alpha, "L"))
    b = io.BytesIO()
    if fmt == "png":
        im.save(b, "PNG", optimize=True)
    elif fmt == "webp":
        im.save(b, "WEBP", lossless=True, method=6, exact=False)
    elif fmt == "webpq":
        im.save(b, "WEBP", quality=quality, method=6)
    elif fmt == "jpg":
        if im.mode in ("LA", "RGBA"):
            im = im.convert(im.mode[:-1] if im.mode != "LA" else "L")
        im.save(b, "JPEG", quality=quality, optimize=True, progressive=False)
    else:
        raise ValueError(fmt)
    return b.getvalue()


def decode(data: bytes) -> np.ndarray:
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(data)))


TILE_TYPE = {"png": "PNG", "webp": "WEBP", "webpq": "WEBP", "jpg": "JPEG"}
MANIFEST_ENCODING = {"png": "png", "webp": "webp", "webpq": "webp", "jpg": "jpg"}


def tiles_from_array(arr: np.ndarray, grid: ZoomGrid, row_offset_tiles: int = 0, alpha: np.ndarray | None = None,
                     skip_value: int | None = 0):
    """Yield (x, y, tile array, tile alpha) for every tile in a strip/array aligned to the grid.
    Tiles whose every pixel equals skip_value (or whose alpha is all 0) are skipped."""
    ny = arr.shape[0] // TILE
    for ty in range(ny):
        for tx in range(grid.nx):
            sl = (slice(ty * TILE, (ty + 1) * TILE), slice(tx * TILE, (tx + 1) * TILE))
            t = arr[sl]
            a = alpha[sl] if alpha is not None else None
            if a is not None and not a.any():
                continue
            if skip_value is not None and a is None and (t == skip_value).all():
                continue
            yield grid.x0 + tx, grid.y0 + row_offset_tiles + ty, t, a


# ---------------------------------------------------------------- PMTiles writer (raster)


def write_pmtiles(path: Path, tiles: dict, tile_type: str, bounds, metadata: dict) -> dict:
    """tiles: {(z, x, y): bytes}. Writes a clustered PMTiles v3 archive; returns per-zoom stats."""
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    if not tiles:
        raise ValueError(f"no tiles for {path}")
    stats: dict = {}
    for (z, _, _), b in tiles.items():
        s = stats.setdefault(z, {"tiles": 0, "bytes": 0})
        s["tiles"] += 1
        s["bytes"] += len(b)
    zs = sorted(stats)
    w, s_, e, n = bounds
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with tmp.open("wb") as f:
        wr = Writer(f)
        for tid, data in sorted(((zxy_to_tileid(*k), v) for k, v in tiles.items()), key=lambda t: t[0]):
            wr.write_tile(tid, data)
        header = {"tile_type": TileType[tile_type], "tile_compression": Compression.NONE,
                  "min_lon_e7": int(w * 1e7), "min_lat_e7": int(s_ * 1e7),
                  "max_lon_e7": int(e * 1e7), "max_lat_e7": int(n * 1e7),
                  "center_zoom": zs[0], "center_lon_e7": int((w + e) / 2 * 1e7),
                  "center_lat_e7": int((s_ + n) / 2 * 1e7)}
        md = {"minzoom": zs[0], "maxzoom": zs[-1], "bounds": list(bounds), **metadata}
        wr.finalize(header, md)
    tmp.replace(path)
    return {str(z): stats[z] for z in zs}


def read_pmtiles_header(path: Path) -> dict:
    from pmtiles.tile import deserialize_header
    with path.open("rb") as f:
        return deserialize_header(f.read(127))


def iter_pmtiles(path: Path):
    """Yield (z, x, y, bytes) of every tile (local file)."""
    from pmtiles.reader import MmapSource, all_tiles
    with path.open("rb") as f:
        src = MmapSource(f)
        for (z, x, y), data in all_tiles(src):
            yield z, x, y, data


def downsample2(hi: np.ndarray, grid_hi: ZoomGrid, grid_lo: ZoomGrid, how: str = "max") -> np.ndarray:
    """2x reduce a full zoom-grid array (z) onto the z-1 grid (which may be larger: parent tiles)."""
    assert grid_lo.z == grid_hi.z - 1
    ox = (grid_hi.x0 - 2 * grid_lo.x0) * TILE
    oy = (grid_hi.y0 - 2 * grid_lo.y0) * TILE
    big = np.zeros((grid_lo.height * 2, grid_lo.width * 2), hi.dtype)
    big[oy:oy + hi.shape[0], ox:ox + hi.shape[1]] = hi
    v = big.reshape(grid_lo.height, 2, grid_lo.width, 2)
    if how == "max":
        return v.max(axis=(1, 3))
    raise ValueError(how)


def metadata_json(**kw) -> dict:
    return {k: (json.dumps(v) if isinstance(v, (dict, list)) and k not in ("bounds",) else v) for k, v in kw.items()}


__all__ = ["zoom_grid", "res"]
