"""Imagery compaction options for the Bahamas pack (docs/bahamas-compaction-bench.md, decision 0024 PROPOSED).

Each function works on RGBA uint8 tiles (H x W x 4) as produced by water.render / s2.render_block, and on the
production encoder water.encode (WebP, alpha dropped when the tile is fully opaque). Nothing here changes the SF or
GY layers; the bench (bench_bahamas.py) measures each option against the production q90 tiles.

Options:
  a  sparse: keep only tiles that touch a class polygon (and skip fully transparent tiles: already done by
     tiles.cut_tiles / reduce_level, so `a` measures only the class restriction)
  b  per-class max zoom: a tile is kept at zoom z if it touches a class whose max zoom is >= z
  c  per-class WebP quality: the tile takes the quality of the best class it touches
  d  snap near-uniform tiles to one flat colour (quantised) so identical tiles dedupe in PMTiles
  e  512 px tiles: four 256 px tiles of zoom z+1 joined into one 512 px tile of zoom z
  f  AVIF: not measured (see the bench doc)
  g  vector: land/bench.py (separate)
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image

from . import tiles as T
from . import water as W

BG = np.array([128, 128, 128], np.float32)   # SSIM is taken after compositing over a neutral grey


def encode(tile: np.ndarray, q: int) -> bytes:
    return W.encode(tile, q)


def decode_rgba(data: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGBA"))


def over_bg(t: np.ndarray) -> np.ndarray:
    """RGBA -> RGB composited over BG (what the map shows over a plain background)."""
    a = t[..., 3:4].astype(np.float32) / 255
    return np.clip(t[..., :3].astype(np.float32) * a + BG * (1 - a), 0, 255).astype(np.uint8)


def ssim_rgba(a: np.ndarray, b: np.ndarray) -> float:
    return T.ssim(over_bg(a), over_bg(b))


def is_near_uniform(t: np.ndarray, tol: float) -> bool:
    """True when every channel's standard deviation over the opaque pixels is under tol (0-255 scale) and the tile
    is fully opaque (snapping a tile with a mask edge would move the edge)."""
    if not bool((t[..., 3] == 255).all()):
        return False
    return bool(t[..., :3].reshape(-1, 3).astype(np.float32).std(axis=0).max() < tol)


def snap(t: np.ndarray, step: int = 4) -> np.ndarray:
    """A flat tile of the mean colour, quantised to `step` levels so neighbouring uniform tiles share bytes."""
    m = t[..., :3].reshape(-1, 3).astype(np.float32).mean(axis=0)
    m = np.clip(np.rint(m / step) * step, 0, 255).astype(np.uint8)
    out = np.empty_like(t)
    out[..., :3] = m
    out[..., 3] = 255
    return out


def join512(tiles: dict[tuple[int, int], np.ndarray], px: int, py: int) -> np.ndarray | None:
    """The 512 px tile at (px, py) of zoom z from the four 256 px tiles of zoom z+1; None when all four are absent."""
    big = np.zeros((2 * T.TS, 2 * T.TS, 4), np.uint8)
    hit = False
    for (cx, cy) in T.children(px, py):
        t = tiles.get((cx, cy))
        if t is not None:
            hit = True
            ox, oy = (cx - 2 * px) * T.TS, (cy - 2 * py) * T.TS
            big[oy:oy + T.TS, ox:ox + T.TS] = t
    return big if hit else None
