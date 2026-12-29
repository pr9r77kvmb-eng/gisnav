"""Soft outer edge for the Bahamas pictures (task #1292, docs/research/2026-12-29-imagery-edge.md).

    python -m gisnav.imagery.edge build [--pack DIR] [--out FILE] [--workers 4]

The pictures reach 800 m past the 18 m line (decision 0045). Deep water in them is nearly black and the map beside them
nearly white, so the cut shows as a black rim, and every lone shallow GEBCO cell as a black disc. The picture files
stay as they are; this writes one small raster (zoom 8-11, WebP) that the viewer lays right above the pictures: the
deep-water colour of the map, clear over everything the picture shows, solid over deep water that shows nothing.

What the picture shows is read from the zoom 14 Sentinel-2 tiles as green minus red. Water takes red first, so seabed,
reef and sand ridges have green well above red (bank: a quarter of the pixels under 47), deep water and rests of cloud do
not (more than 550 m past the 18 m line: median 6, 90 % under 10). Deeper ridges and walls have lost their
green too, but stand out in blue; an even navy blue without any shape is deep water. Whitewater, rocks and docks are
caught by brightness.
Only dark water joined to the picture's outer edge is covered: dark grass and holes on the banks are left alone. Charted
water under 60 ft, and 200 m round every listed rock, reef, wreck and coral head, keep their picture whatever it shows.
"""
from __future__ import annotations

import argparse
import io
import math
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

from .. import paths

Z, ZMIN, ZSRC, PX = 11, 8, 14, 256            # one pixel at zoom 11 is about 69 m here
CELL = 2 ** (ZSRC - Z)                         # zoom 14 pixels per zoom 11 pixel
COLOR = (201, 219, 235)                        # #c9dbeb: EDGE_COLOR in viewer/edge.js (tests/test_edge.py keeps them equal)
DEEP, SEEN, WHITE = 14, 28, 120                # green minus red: deep water below, seabed from; whitewater, rock, dock
BLUE, STANDS_OUT, GROUP, GREEN = 30, 10, 8, 20 # deeper seabed: blue minus red, its lead over the 800 m round it, cells,
                                               # and some green in it (rests of haze off the Berry Islands: at most 19)
BLANK = 210                                    # cells (1 km2): a larger pale patch in the open sea is kept
KEEP_M = 200.0                                 # picture kept round a listed hazard
LEVELS = 31                                    # opacity steps in the file
OUT = Path(__file__).resolve().parents[1] / "viewer" / "edge" / "bahamas.pmtiles"


def _ramp(lo, hi, x):
    y = np.clip((x - lo) / (hi - lo), 0, 1)
    return y * y * (3 - 2 * y)


def _tile(job):
    """One zoom 14 picture tile -> 32 x 32 cells: opaque share, mean and peak of green minus red, peak of white,
    mean of blue minus red."""
    from PIL import Image
    (x, y), data = job
    im = np.asarray(Image.open(io.BytesIO(data)).convert("RGBA")).astype(np.float32)
    n, ok = PX // CELL, im[..., 3] > 200
    c = np.where(ok, im[..., 1] - im[..., 0], 0)
    w = np.where(ok, np.minimum(im[..., 1], im[..., 2]), 0)
    cells = lambda a: a.reshape(n, CELL, n, CELL)                                    # noqa: E731
    k = cells(ok).sum((1, 3))
    b = np.where(ok, im[..., 2] - im[..., 0], 0)
    out = (k * 255 / CELL ** 2, cells(c).sum((1, 3)) / np.maximum(k, 1),
           cells(ndi.uniform_filter(c, 5)).max((1, 3)), cells(ndi.uniform_filter(w, 3)).max((1, 3)),
           cells(b).sum((1, 3)) / np.maximum(k, 1))
    return x, y, np.stack([np.clip(a, 0, 255).round().astype(np.uint8) for a in out])


def read_picture(pmtiles_path: Path, workers: int = 4):
    """(cells[5, h, w], x0, y0): the picture reduced to the zoom 11 grid; x0, y0 = its first zoom 11 tile."""
    from pmtiles.reader import MmapSource, all_tiles
    with open(pmtiles_path, "rb") as fh:
        jobs = [((x, y), d) for (z, x, y), d in all_tiles(MmapSource(fh)) if z == ZSRC]
        xs, ys = [j[0][0] // CELL for j in jobs], [j[0][1] // CELL for j in jobs]
        x0, y0 = min(xs) - 1, min(ys) - 1                                            # a tile of room on each side
        a = np.zeros((5, (max(ys) + 2 - y0) * PX, (max(xs) + 2 - x0) * PX), np.uint8)
        n = PX // CELL
        with Pool(workers) as p:
            for x, y, t in p.imap_unordered(_tile, jobs, 128):
                r, c = (y - y0 * CELL) * n, (x - x0 * CELL) * n
                a[:, r:r + n, c:c + n] = t
    return a, x0, y0


def _burn(shapes, x0: int, y0: int, shape) -> np.ndarray:
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    half = math.pi * 6378137.0
    m = 2 * half / 2 ** Z / PX
    return rasterize([(s, 1) for s in shapes if s is not None and not s.is_empty], out_shape=shape, dtype="uint8",
                     transform=from_origin(x0 * PX * m - half, half - y0 * PX * m, m, m)).astype(bool)


def read_marine(mask_path: Path, x0: int, y0: int, shape) -> np.ndarray:
    """Sea (True) on the grid, from the region's mask.gpkg."""
    import geopandas as gpd
    return _burn(gpd.read_file(mask_path, layer="marine").to_crs(3857).geometry, x0, y0, shape)


def read_listed(work: Path, x0: int, y0: int, shape) -> np.ndarray:
    """Where the picture stays (True): chart depth areas and soundings under 60 ft, and KEEP_M round every rock,
    obstruction, wreck, reef and coral head the pack draws. work: data/work/<region>."""
    import geopandas as gpd
    import pyogrio
    chart = work / "marine" / "marine-full.gpkg"
    src = [(chart, "depare"), (chart, "soundg"), (chart, "uwtroc"), (chart, "obstrn"), (chart, "wrecks")]
    for p in (work / "marine" / "osm" / "osm-hazards.gpkg", work / "map-rocks" / "rocks.gpkg",
              work / "coral-heads" / "heads.gpkg"):
        src += [(p, n) for n, geometry in pyogrio.list_layers(p) if geometry]
    out = []
    for p, layer in src:
        g = gpd.read_file(p, layer=layer)
        if layer == "depare":
            g = g[(g.drval1_ft >= 0) & (g.drval2_ft <= 66)]                          # metric cells: 65.6 ft = 20 m
        if layer == "soundg":
            g = g[g.depth_ft < 60]
        g = g[g.geometry.notna()].to_crs(3857).geometry
        out += list(g if layer == "depare" else g.buffer(KEEP_M / math.cos(math.radians(24.5)), quad_segs=4))
    return _burn(out, x0, y0, shape)


def fade(cells: np.ndarray, sea: np.ndarray, listed: np.ndarray | None = None, strip: int = 1400,
         workers: int = 1) -> np.ndarray:
    """Opacity (0-1) of the covering colour per cell. cells: read_picture; sea: read_marine; listed: read_listed."""
    listed = np.zeros_like(sea) if listed is None else listed
    pic = cells[0] > 127
    deep = sea & ~pic                                                                # sea without a picture
    w = np.maximum(ndi.gaussian_filter(pic.astype(np.float32), 1.0), 1e-3)
    c, b = (np.where(pic, ndi.gaussian_filter(np.where(pic, a, 0).astype(np.float32), 1.0) / w, 0)
            for a in (cells[1], cells[4]))
    round_ = ndi.gaussian_filter(b, 12.0) / np.maximum(ndi.gaussian_filter(pic.astype(np.float32), 12.0), 1e-3)
    lab, n = ndi.label((b >= BLUE) & (b - round_ >= STANDS_OUT), np.ones((3, 3)))
    size = np.bincount(lab.ravel(), minlength=n + 1)
    ok = (size >= GROUP) & (ndi.maximum(cells[2], lab, np.arange(n + 1)) >= GREEN)
    ok[0] = False
    blue = ok[lab]
    dark = pic & (c < DEEP) & ~blue
    lab, n = ndi.label(dark, np.ones((3, 3)))
    keep = np.zeros(n + 1, bool)
    keep[np.unique(lab[ndi.binary_dilation(deep, iterations=2) & dark])] = True      # joined to the outer edge
    keep[0] = False
    open_sea = keep[lab]
    # the rest works on near neighbours only: strips with an overlap, in parallel
    h, pad = pic.shape[0], 40
    jobs = []
    for r in range(0, h, strip):
        a, b = max(0, r - pad), min(h, r + strip + pad)
        jobs.append((r - a, min(strip, h - r), pic[a:b], sea[a:b], deep[a:b], open_sea[a:b], c[a:b], cells[2:4, a:b],
                     blue[a:b], listed[a:b]))
    if workers > 1:
        with Pool(workers) as p:
            parts = p.map(_strip, jobs, 1)
    else:
        parts = [_strip(j) for j in jobs]
    return np.concatenate(parts)


def _strip(job) -> np.ndarray:
    off, rows, pic, sea, deep, open_sea, c, (peak, white), blue, listed = job
    cross = ndi.generate_binary_structure(2, 1)
    land = ~sea & ~pic
    near = ndi.binary_dilation(open_sea, cross, iterations=3)
    cover = open_sea | deep | (pic & near & ~blue & (c < (DEEP + SEEN) / 2))
    seen = pic & ((peak >= SEEN) | (white >= WHITE) | blue | listed)                 # something to see, or listed
    # rests of cloud and noise inside the open sea: holes in the cover without anything to see
    lab, n = ndi.label(pic & ~cover)
    if n:
        blank = (ndi.maximum(seen, lab, np.arange(n + 1)) == 0) & (np.bincount(lab.ravel(), minlength=n + 1) < BLANK)
        blank[0] = False
        cover |= blank[lab]
    # along a bank a wide smooth fade; round anything small a clear spot of its own, or the smoothing would swallow it
    wide = _ramp(0.1, 0.45, ndi.gaussian_filter(seen.astype(np.float32), 3.0))
    spot = 1 - _ramp(1.5, 5.5, ndi.distance_transform_edt(~seen) if seen.any() else np.full(pic.shape, 1e3))
    show = np.maximum(wide, ndi.gaussian_filter(spot, 0.8))
    f = _ramp(0.25, 0.8, ndi.gaussian_filter(cover.astype(np.float32), 3.5))
    # the cut itself always fades: over about 450 m, or 100 m where the picture shows something right up to it
    out = ndi.distance_transform_edt(~deep) if deep.any() else np.full(pic.shape, 1e3)
    f = ndi.gaussian_filter(np.maximum(f, 1 - _ramp(1.5, 8, out)), 1.3) * (1 - show)  # smooth when drawn at zoom 14
    f = np.maximum(f, 1 - _ramp(1.5 - wide, 4.5 - 2 * wide, out))
    f *= _ramp(1, 4, ndi.distance_transform_edt(~land) if land.any() else np.full(pic.shape, 1e3))
    # past the cut: solid for 8 cells (one at zoom 8), so the picture's own edge shows at no zoom
    f = np.where(pic, f, deep & ~listed & ndi.binary_dilation(pic, np.ones((3, 3)), iterations=8))
    return f[off:off + rows].astype(np.float32)


def join(a: np.ndarray) -> np.ndarray:
    """The two cells that meet at a tile border get their mean: the map smooths inside a tile only, so a tile border
    across a slope would show as a line."""
    a = a.copy()
    for v in (a, a.T):
        k = np.arange(PX, v.shape[0], PX)
        v[k] = v[k - 1] = (v[k] + v[k - 1]) / 2
    return a


def write(f: np.ndarray, x0: int, y0: int, out: Path, color=COLOR) -> int:
    """The cover as raster tiles, zoom 11 down to 8; the bytes written."""
    from PIL import Image
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    tiles, a, x, y = {}, f, x0, y0
    lon = lambda v: int((v / 2 ** Z * 360 - 180) * 1e7)                               # noqa: E731
    lat = lambda v: int(math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * v / 2 ** Z)))) * 1e7)   # noqa: E731
    box = (lon(x0), lat(y0 + f.shape[0] / PX), lon(x0 + f.shape[1] / PX), lat(y0))
    for z in range(Z, ZMIN - 1, -1):
        e = join(a)
        for j in range(a.shape[0] // PX):
            for i in range(a.shape[1] // PX):
                t = np.round(e[j * PX:(j + 1) * PX, i * PX:(i + 1) * PX] * LEVELS) * 255 / LEVELS
                if not t.any():
                    continue
                im = np.empty((PX, PX, 4), np.uint8)
                im[..., :3], im[..., 3] = color, t.round()
                b = io.BytesIO()
                Image.fromarray(im).save(b, "WEBP", lossless=True, exact=True, method=6)
                tiles[zxy_to_tileid(z, x + i, y + j)] = b.getvalue()
        top, left = (y % 2) * PX, (x % 2) * PX
        h, w = a.shape[0] + top, a.shape[1] + left
        p = np.pad(a, ((top, -h % (2 * PX)), (left, -w % (2 * PX))))
        a, x, y = (p[::2, ::2] + p[1::2, ::2] + p[::2, 1::2] + p[1::2, 1::2]) / 4, x // 2, y // 2
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as fh:
        w = Writer(fh)
        for k in sorted(tiles):
            w.write_tile(k, tiles[k])
        w.finalize({"tile_type": TileType.WEBP, "tile_compression": Compression.NONE, "min_zoom": ZMIN, "max_zoom": Z,
                    "min_lon_e7": box[0], "min_lat_e7": box[1], "max_lon_e7": box[2], "max_lat_e7": box[3],
                    "center_zoom": 9, "center_lon_e7": (box[0] + box[2]) // 2, "center_lat_e7": (box[1] + box[3]) // 2},
                   {"name": "imagery edge", "attribution": "Contains modified Copernicus Sentinel data 2024-2026"})
    return out.stat().st_size


def build(pack: Path, out: Path = OUT, workers: int = 4, region: str = "bahamas", log=print) -> dict:
    t0 = time.time()
    cells, x0, y0 = read_picture(pack / "tiles" / "imagery-s2.pmtiles", workers)
    sea = read_marine(paths.mask_gpkg(region), x0, y0, cells.shape[1:])
    log(f"  picture read, {time.time() - t0:.0f} s")
    listed = read_listed(paths.DATA / "work" / region, x0, y0, sea.shape)
    f = fade(cells, sea, listed, workers=workers)
    size = write(f, x0, y0, out)
    log(f"  {out}: {size / 1e6:.2f} MB, {time.time() - t0:.0f} s")
    return {"cells": cells, "sea": sea, "listed": listed, "fade": f, "x0": x0, "y0": y0, "bytes": size}


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("cmd", choices=["build"])
    a.add_argument("--pack", type=Path, default=paths.DATA.parent / "packs" / "bahamas")
    a.add_argument("--out", type=Path, default=OUT)
    a.add_argument("--workers", type=int, default=4)
    a = a.parse_args()
    build(a.pack, a.out, a.workers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
