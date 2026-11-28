"""Raster tile maths: tile grids, pyramid reduction, encoders, SSIM/PSNR, PMTiles raster writer."""
from __future__ import annotations

import io
import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter

ORIGIN = 20037508.342789244
TS = 256

# encoding name -> (PIL format, kwargs). Final archives may use slower settings (WEBP method 6).
ENCODINGS = {
    "jpeg75": ("JPEG", {"quality": 75, "optimize": True}),
    "jpeg85": ("JPEG", {"quality": 85, "optimize": True}),
    "webp75": ("WEBP", {"quality": 75, "method": 4}),
    "webp85": ("WEBP", {"quality": 85, "method": 4}),
    "png": ("PNG", {"optimize": True}),
}
EXT = {"JPEG": "jpg", "WEBP": "webp", "PNG": "png"}


def res(z: int) -> float:
    """Web Mercator metres per pixel at zoom z."""
    return 2 * ORIGIN / (TS * 2 ** z)


def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return int(math.floor(x)), int(math.floor(y))


def tile_range(bbox: list[float], z: int) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) inclusive tile range covering bbox W,S,E,N at zoom z."""
    x0, y1 = lonlat_to_tile(bbox[0], bbox[1], z)
    x1, y0 = lonlat_to_tile(bbox[2], bbox[3], z)
    return x0, y0, x1, y1


def tile_bounds_3857(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    s = 2 * ORIGIN / 2 ** z
    return (-ORIGIN + x * s, ORIGIN - (y + 1) * s, -ORIGIN + (x + 1) * s, ORIGIN - y * s)


def tile_area_km2(z: int, y: int) -> float:
    """Ground area of one tile (spherical Mercator scale correction at the tile's centre latitude)."""
    s = 2 * ORIGIN / 2 ** z
    ymid = ORIGIN - (y + 0.5) * s
    lat = math.atan(math.sinh(ymid / 6378137.0))
    return (s * math.cos(lat)) ** 2 / 1e6


def tile_lonlat_bbox(z: int, x: int, y: int) -> list[float]:
    n = 2 ** z
    w = x / n * 360 - 180
    e = (x + 1) / n * 360 - 180
    lat = lambda yy: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))
    return [w, lat(y + 1), e, lat(y)]


def children(x: int, y: int):
    return [(2 * x, 2 * y), (2 * x + 1, 2 * y), (2 * x, 2 * y + 1), (2 * x + 1, 2 * y + 1)]


def reduce_level(tiles: dict[tuple[int, int], np.ndarray]) -> dict[tuple[int, int], np.ndarray]:
    """Build the next coarser level from {(x, y): HxWx4 uint8 RGBA}. Alpha-weighted 2x2 mean; empty parents dropped."""
    parents: dict[tuple[int, int], np.ndarray] = {}
    for (x, y) in tiles:
        px, py = x // 2, y // 2
        if (px, py) in parents:
            continue
        big = np.zeros((TS * 2, TS * 2, 4), np.uint8)
        for (cx, cy) in children(px, py):
            t = tiles.get((cx, cy))
            if t is not None:
                ox, oy = (cx - 2 * px) * TS, (cy - 2 * py) * TS
                big[oy:oy + TS, ox:ox + TS] = t
        f = big.astype(np.float32)
        a = f[..., 3:4]
        prem = np.concatenate([f[..., :3] * a, a], axis=2)
        q = prem.reshape(TS, 2, TS, 2, 4).sum(axis=(1, 3))
        asum = q[..., 3:4]
        rgb = np.where(asum > 0, q[..., :3] / np.maximum(asum, 1e-6), 0)
        out = np.concatenate([rgb, asum / 4], axis=2)
        out = np.clip(np.rint(out), 0, 255).astype(np.uint8)
        if out[..., 3].max() > 0:
            parents[(px, py)] = out
    return parents


def cut_tiles(arr: np.ndarray, x0: int, y0: int, drop_empty: bool = True) -> dict[tuple[int, int], np.ndarray]:
    """Cut an RGBA array whose top-left pixel is the top-left of tile (x0, y0) into 256 px tiles."""
    h, w = arr.shape[:2]
    out = {}
    for j in range(0, h // TS):
        for i in range(0, w // TS):
            t = arr[j * TS:(j + 1) * TS, i * TS:(i + 1) * TS]
            if drop_empty and t[..., 3].max() == 0:
                continue
            out[(x0 + i, y0 + j)] = np.ascontiguousarray(t)
    return out


def encode(tile: np.ndarray, enc: str) -> bytes:
    fmt, kw = ENCODINGS[enc]
    opaque = bool((tile[..., 3] == 255).all())
    if fmt == "JPEG":
        # no alpha in JPEG: transparent pixels become black
        img = Image.fromarray((tile[..., :3] * (tile[..., 3:4] > 0)).astype(np.uint8))
    else:
        img = Image.fromarray(tile[..., :3] if opaque else tile)
    b = io.BytesIO()
    img.save(b, fmt, **kw)
    return b.getvalue()


def decode(data: bytes) -> np.ndarray:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    return np.asarray(im)


def ssim(a: np.ndarray, b: np.ndarray, win: int = 7) -> float:
    """Mean SSIM over RGB channels (uniform window, K1=.01, K2=.03, L=255)."""
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    vals = []
    for ch in range(3):
        x, y = a[..., ch].astype(np.float64), b[..., ch].astype(np.float64)
        mx, my = uniform_filter(x, win), uniform_filter(y, win)
        sxx = uniform_filter(x * x, win) - mx * mx
        syy = uniform_filter(y * y, win) - my * my
        sxy = uniform_filter(x * y, win) - mx * my
        s = ((2 * mx * my + c1) * (2 * sxy + c2)) / ((mx * mx + my * my + c1) * (sxx + syy + c2))
        vals.append(s[3:-3, 3:-3].mean())
    return float(np.mean(vals))


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    return 99.0 if mse == 0 else 10 * math.log10(255 ** 2 / mse)


def write_pmtiles(path: Path, blobs: dict[tuple[int, int, int], bytes], enc_fmt: str, bbox: list[float],
                  metadata: dict) -> int:
    """Write {(z, x, y): bytes} as a raster PMTiles v3 archive. Returns file size."""
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer

    tt = {"JPEG": TileType.JPEG, "WEBP": TileType.WEBP, "PNG": TileType.PNG}[enc_fmt]
    zs = [k[0] for k in blobs]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        w = Writer(f)
        for (z, x, y), data in sorted(blobs.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(z, x, y), data)
        cz = min(max(zs), 12)
        w.finalize({
            "tile_type": tt, "tile_compression": Compression.NONE, "min_zoom": min(zs), "max_zoom": max(zs),
            "min_lon_e7": int(bbox[0] * 1e7), "min_lat_e7": int(bbox[1] * 1e7),
            "max_lon_e7": int(bbox[2] * 1e7), "max_lat_e7": int(bbox[3] * 1e7),
            "center_zoom": cz, "center_lon_e7": int((bbox[0] + bbox[2]) / 2 * 1e7),
            "center_lat_e7": int((bbox[1] + bbox[3]) / 2 * 1e7),
        }, metadata)
    return path.stat().st_size
