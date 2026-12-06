"""Composite imagery over Bahamas water (decision 0036; 0034 decision 2 as amended by the owner): one optional layer.

  imagery-composite   z15 only   Sentinel-2 colour x the sharpest clean detail; CC BY-NC-SA 4.0 (non-commercial)

Colour and brightness everywhere from the pack's Sentinel-2 composite (orbview3.reference: the 10 m medians, cubic to
the z15 grid). Detail finer than about 10 m from one source per pixel, the first present that passes its gate:
  1. imagery-noaa (NOAA 2019 aerials, the pack's z15 tiles),
  2. imagery-orbview3 (2005, the pack's z15 tiles; decision 0033),
  3. the Planet 2020 mosaic via the Allen Coral Atlas (its own z15 grid, read without resampling).
Detail = luma / luma blurred by DETAIL_M, clipped to RATIO (the intensity modulation of orbview3.colour). One source
per pixel, so dates never mix in a pixel. The mosaic sits about 8 m off the Sentinel-2 grid: its detail is moved by the
block's own phase-correlation shift, or SHIFT0 where the match is weak. NOAA and OrbView-3 are not moved.

Gates (0036, "Method"):
- NOAA and OrbView-3, per z15 tile: their detail and the mosaic's, both blurred GATE_SIG, must correlate at MIN_AGREE
  or more (moved sand, plumes after Dorian, cloud in the older picture fail it); else the mosaic's detail is used.
- Mosaic cloud, on a F x F reduced grid (about 19 m): brighter than the composite by DV and by CLOUD_RATIO after the
  block's median offset, white and over BRIGHT_MIN; opened 3 x 3, grown GROW_M. No mosaic detail there.
- No Sentinel-2 cloud test (0036).

Alpha = the imagery-water mask (0021) x the reference's alpha. WebP q90, near-uniform tiles snapped (0024 d).
Ported from scripts/composite_pilot.py with the method unchanged; the module builds z15 only (owner ruling, 0036).
Needs the pack's imagery-noaa and imagery-orbview3 files and the extracted mosaic; no network.

    python -m gisnav.imagery.composite build [--workers 6]       # packs/bahamas/tiles/imagery-composite.pmtiles
    python -m gisnav.imagery.composite tile 17RPJ [--no-noaa]    # one MGRS tile into data/work (checks, no pack)
    --gpu (or GISNAV_GPU=1): the filters on the GPU through CuPy (gisnav.gpu; opt-in, CPU fallback), output within 1
    of 255 per channel of the CPU's before WebP
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import io
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from .. import gpu, paths
from . import tiles as T
from . import water as W

REGION = "bahamas"
LAYER = "imagery-composite"
MOSAIC_SOURCE_ID = "aca-planet-mosaic-2020"
MOSAIC = paths.DATA / "work" / "allen-coral-atlas" / "bahamas-mosaic" / "satellite_imagery_0.tif"
MOSAIC_ATTRIBUTION = ("Imagery: Coral Reefs 2020 Visual V1 mosaic, (c) 2021 Planet Labs, via the Allen Coral Atlas; "
                      "CC BY-NC-SA 4.0 (non-commercial)")
LICENCE = "CC BY-NC-SA 4.0 (non-commercial, share-alike): the Planet mosaic's terms cover this layer (0034, 0036)"
MOSAIC_RETRIEVED = "2026-12-02"           # owner download through the atlas site (0034, "State")
DETAIL_LAYERS = ("imagery-noaa", "imagery-orbview3")
BLOCK_Z, ZMAX, ZMIN = 13, 15, 15
N = 256 << (ZMAX - BLOCK_Z)
QUALITY = W.QUALITY
RATIO = (0.6, 1.8)
DETAIL_M = 6.0           # sigma of the blur the detail ratio is taken against (0036: over-sharpened above 6 m)
SHIFT0 = (-1.40, -0.96)  # z15 px, mosaic against the Sentinel-2 reference: median of 53 clear blocks of the pilot tiles
MIN_AGREE = 0.3
GATE_SIG = 2.0           # z15 px: both details blurred to a common scale before the gate's correlation
DV, SAT_MAX, SAT_DROP, BRIGHT_MIN, CLOUD_RATIO = 40.0, 0.25, 0.35, 140.0, 1.4
GROW_M = 150.0
F = 4                    # reduced grid for the cloud tests (about 19 m)
SRC = {0: "none", 1: "planet", 2: "orbview3", 3: "noaa"}


def attribution() -> str:
    """The style's strings for the layers the composite draws from, then the mosaic's (0036). The style fragment's
    imagery-composite source carries the same text (tests/test_composite.py)."""
    from .. import style
    frag = json.loads((Path(style.__file__).parent / "fragments" / "imagery.json").read_text(encoding="utf-8"))
    return "; ".join([frag["sources"][s]["attribution"] for s in ("imagery-s2", *DETAIL_LAYERS)] + [MOSAIC_ATTRIBUTION])


# ---------------------------------------------------------------- numerics (pure; tests/test_composite.py)

def luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., :3].astype(np.float32).mean(axis=-1)


def sat(rgb: np.ndarray) -> np.ndarray:
    f = rgb[..., :3].astype(np.float32)
    mx = f.max(axis=-1)
    return (mx - f.min(axis=-1)) / np.maximum(mx, 1.0)


def detail(rgba: np.ndarray, sig: float) -> tuple[np.ndarray, np.ndarray]:
    """(ratio, valid): luma over its masked blur, clipped to RATIO; valid = opaque pixels; 1.0 elsewhere."""
    gaussian_filter = gpu.ndimage().gaussian_filter
    ok = rgba[..., 3] == 255
    lum = luma(rgba)
    w = gaussian_filter(ok.astype(np.float32), sig)
    low = gaussian_filter(np.where(ok, lum, 0), sig) / np.maximum(w, 1e-3)
    r = np.clip(np.maximum(lum, 1.0) / np.maximum(low, 1.0), *RATIO)
    return np.where(ok, r, 1.0).astype(np.float32), ok


def agree(ra: np.ndarray, oka: np.ndarray, rb: np.ndarray, okb: np.ndarray) -> float | None:
    """Correlation of two detail ratios over their common area; None if that is under a fifth of the tile."""
    ok = oka & okb
    if ok.mean() < 0.2:
        return None
    a, b = ra[ok] - ra[ok].mean(), rb[ok] - rb[ok].mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else 0.0


def grow(m: np.ndarray, r_px: float) -> np.ndarray:
    """Dilate by a disc of radius r_px: a Euclidean distance transform, the same mask as a maximum filter with a disc
    footprint, at a cost that does not grow with the radius."""
    distance_transform_edt = gpu.ndimage().distance_transform_edt
    if r_px < 1 or not m.any():
        return m
    return distance_transform_edt(~m) <= r_px


def _up(m: np.ndarray) -> np.ndarray:
    return np.repeat(np.repeat(m, F, axis=0), F, axis=1)


def align(pr: np.ndarray, pok: np.ndarray, ref: np.ndarray, pl: np.ndarray):
    """Move the mosaic's detail (pr, pok) onto the reference grid. Returns (pr, pok, (dx, dy, clear)): (dx, dy) in px
    is how far the mosaic sits right and down of the reference, from the block's phase correlation where its peak is
    clear, else SHIFT0."""
    from . import orbview3 as O
    ndi = gpu.ndimage()
    shift = ndi.shift
    okc = (pl[..., 3] == 255) & (ref[..., 3] == 255)
    dx, dy, pk = (O.phase_shift(O._highpass(luma(ref), okc, ndi), O._highpass(luma(pl), okc, ndi)) if okc.mean() > 0.2
                  else (0.0, 0.0, 0.0))
    if pk < O.MIN_PEAK:
        dx, dy = SHIFT0
    pr = shift(pr, (-dy, -dx), order=3, mode="nearest").clip(*RATIO)
    pok = shift(pok.astype(np.float32), (-dy, -dx), order=0, mode="nearest") > 0.5
    return pr, pok, (float(dx), float(dy), bool(pk >= O.MIN_PEAK))


def mosaic_cloud(pl: np.ndarray, ref: np.ndarray, water: np.ndarray, px_m: float) -> np.ndarray:
    """Cloud in the (unmoved) mosaic at full resolution, from tests on the F x F reduced grid."""
    from scipy.ndimage import binary_opening
    n = pl.shape[0]
    m = n // F

    def sm(a):
        return a.reshape(m, F, m, F, *a.shape[2:]).astype(np.float32).mean(axis=(1, 3))
    pls, rfs = sm(pl[..., :3]), sm(ref[..., :3])
    okr = (sm(pl[..., 3:4])[..., 0] > 254) & (sm(ref[..., 3:4])[..., 0] > 254) & (sm(water[..., None])[..., 0] > 0.5)
    d = luma(pls) - luma(rfs)
    med = float(np.median(d[okr])) if okr.sum() > 50 else 0.0
    g = int(round(GROW_M / (px_m * F)))
    # "white": saturation under SAT_MAX, or well under the block's own (cyan water reads 0.9; thin cloud over it 0.4)
    sp = sat(pls)
    wp = sp < max(SAT_MAX, float(np.median(sp[okr])) - SAT_DROP) if okr.any() else sp < SAT_MAX
    bright = (luma(pls) - med) > CLOUD_RATIO * np.maximum(luma(rfs), 1.0)
    seed = binary_opening(okr & (d - med > DV) & wp & (luma(pls) > BRIGHT_MIN) & bright, structure=np.ones((3, 3), bool))
    return _up(grow(seed, g))


def blend(ref: np.ndarray, alpha: np.ndarray, pl: np.ndarray, hi: dict, px_m: float):
    """(rgba, stats) of one block. ref: Sentinel-2 RGBA; alpha: the layer's alpha (water x reference); pl: mosaic RGBA
    on the same grid; hi: {layer id: RGBA} of NOAA and OrbView-3 where present; px_m: ground size of a pixel."""
    gaussian_filter = gpu.ndimage().gaussian_filter
    n = ref.shape[0]
    k = n // 256
    sig = max(0.5, DETAIL_M / px_m)
    water = alpha > 0
    pr, pok = detail(pl, sig)
    pr, pok, (dx, dy, clear) = align(pr, pok, ref, pl)
    pcloud = mosaic_cloud(pl, ref, water, px_m)
    ratio = np.ones((n, n), np.float32)
    src = np.zeros((n, n), np.uint8)
    puse = pok & ~pcloud
    ratio[puse], src[puse] = pr[puse], 1
    gates = {}
    prb = gaussian_filter(pr, GATE_SIG)
    for code, name in ((2, "imagery-orbview3"), (3, "imagery-noaa")):        # later wins: NOAA over OrbView-3
        if name not in hi:
            continue
        hr, hok = detail(hi[name], sig)
        hrb = gaussian_filter(hr, GATE_SIG)
        tried = passed = 0
        for j in range(k):
            for i in range(k):
                s = np.s_[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256]
                if not (hok[s] & water[s]).any():
                    continue
                tried += 1
                c = agree(hrb[s], hok[s] & water[s], prb[s], pok[s] & water[s] & ~pcloud[s])
                if c is not None and c >= MIN_AGREE:
                    passed += 1
                    u = hok[s]
                    ratio[s][u], src[s][u] = hr[s][u], code
        gates[name] = [passed, tried]
    out = np.zeros((n, n, 4), np.uint8)
    out[..., :3] = np.clip(np.rint(ref[..., :3].astype(np.float32) * ratio[..., None]), 0, 255).astype(np.uint8)
    out[..., 3] = alpha
    wsum = float(water.sum())
    st = {"shift_px": [round(dx, 2), round(dy, 2), clear], "water_px": int(wsum),
          "share": {nm: round(float((water & (src == c)).sum()) / wsum, 4) if wsum else 0.0 for c, nm in SRC.items()},
          "planet_cloud": round(float((water & pcloud).sum()) / wsum, 4) if wsum else 0.0, "gates": gates}
    return out, st


# ---------------------------------------------------------------- inputs

def read_mosaic(x: int, y: int) -> np.ndarray:
    """(N, N, 4) uint8 of z13 block (x, y) at z15 straight from the mosaic's grid (its pixels lie on the z15 tile grid,
    0034); outside the file = transparent."""
    import rasterio
    from rasterio.windows import Window
    b = T.tile_bounds_3857(BLOCK_Z, x, y)
    with rasterio.open(MOSAIC) as s:
        c0 = int(round((b[0] - s.transform.c) / s.transform.a))
        r0 = int(round((s.transform.f - b[3]) / -s.transform.e))
        a = s.read(window=Window(c0, r0, N, N), boundless=True, fill_value=0)
    return np.ascontiguousarray(np.moveaxis(a, 0, -1))


class _PackIndex:
    """A pmtiles archive opened once per process: header parsed once, directories deserialised once each (root kept,
    leaves in a small LRU). pmtiles.reader.Reader.get re-parses the header and every directory on its way down on
    each call, which was 54 % of the composite's CPU time (task #42). Same lookup as Reader.get, so same bytes."""

    LEAVES = 64                             # leaf directories kept per archive; blocks run in order, leaves are local

    def __init__(self, f: Path):
        import mmap
        from pmtiles.tile import deserialize_header
        with open(f, "rb") as fh:
            self.mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        self.h = deserialize_header(self.mm[0:127])
        self.root = self._dir(self.h["root_offset"], self.h["root_length"])
        self.leaves: dict[tuple[int, int], list] = {}

    def _dir(self, off: int, length: int) -> list:
        from pmtiles.tile import deserialize_directory
        return deserialize_directory(self.mm[off:off + length])

    def _leaf(self, off: int, length: int) -> list:
        k = (off, length)
        d = self.leaves.pop(k, None)
        if d is None:
            d = self._dir(off, length)
            if len(self.leaves) >= self.LEAVES:
                self.leaves.pop(next(iter(self.leaves)))
        self.leaves[k] = d                  # (re)insert last: dict order is the LRU order
        return d

    def get(self, z: int, x: int, y: int) -> bytes | None:
        from pmtiles.tile import find_tile, zxy_to_tileid
        tid = zxy_to_tileid(z, x, y)
        h, d = self.h, self.root
        for _ in range(4):                  # pmtiles max depth, as Reader.get
            e = find_tile(d, tid)
            if not e:
                return None
            if e.run_length:
                return self.mm[h["tile_data_offset"] + e.offset:h["tile_data_offset"] + e.offset + e.length]
            d = self._leaf(h["leaf_directory_offset"] + e.offset, e.length)
        return None


_PACKS: dict[tuple, _PackIndex] = {}


def pack_index(f: Path) -> _PackIndex:
    """The process's _PackIndex of `f`; reopened if the file changed (size or mtime) or after a fork (pid)."""
    st = f.stat()
    k = (str(f), os.getpid(), st.st_size, st.st_mtime_ns)
    ix = _PACKS.get(k)
    if ix is None:
        for old in [o for o in _PACKS if o[0] == k[0]]:
            del _PACKS[old]
        ix = _PACKS[k] = _PackIndex(f)
    return ix


def read_pack_z15(layer: str, x: int, y: int) -> np.ndarray | None:
    """(N, N, 4) uint8 of z13 block (x, y) from the pack's z15 tiles of `layer`; None if the file or the tiles are
    missing."""
    from PIL import Image
    f = paths.pack(REGION) / "tiles" / f"{layer}.pmtiles"
    if not f.exists():
        return None
    k = N // 256
    x0, y0 = x << (ZMAX - BLOCK_Z), y << (ZMAX - BLOCK_Z)
    out = np.zeros((N, N, 4), np.uint8)
    hit = 0
    rd = pack_index(f)
    for j in range(k):
        for i in range(k):
            blob = rd.get(ZMAX, x0 + i, y0 + j)
            if blob:
                out[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = np.asarray(
                    Image.open(io.BytesIO(blob)).convert("RGBA"))
                hit += 1
    return out if hit and out[..., 3].any() else None


def compose(x: int, y: int, piece3857, use_noaa: bool = True):
    """(rgba, stats) of z13 block (x, y) at z15; rgba None where the block has no imaged water."""
    from . import orbview3 as O
    b = T.tile_bounds_3857(BLOCK_Z, x, y)
    st = {"x": x, "y": y}
    wat = W.mask_alpha(piece3857, b, N, ss=1)
    if not wat.any():
        return None, st
    ref = O.reference(b, N, N)
    alpha = (wat.astype(np.uint16) * (ref[..., 3] == 255)).astype(np.uint8)
    if not alpha.any():
        return None, st
    lat = T.tile_lonlat_bbox(BLOCK_Z, x, y)[1]
    px_m = T.res(ZMAX) * np.cos(np.radians(lat))
    hi = {}
    for name in DETAIL_LAYERS:
        if name == "imagery-noaa" and not use_noaa:
            continue
        t = read_pack_z15(name, x, y)
        if t is not None:
            hi[name] = t
    out, s = blend(ref, alpha, read_mosaic(x, y), hi, px_m)
    return out, {**st, **s}


def _block_job(arg):
    x, y, piece, use_noaa = arg
    arr, st = compose(x, y, piece, use_noaa)
    if arr is None:
        return {}, {**st, "km2": 0.0}
    lv = T.cut_tiles(arr, x << (ZMAX - BLOCK_Z), y << (ZMAX - BLOCK_Z))
    st["km2"] = W.covered_km2(lv, ZMAX)
    return {(ZMAX, tx, ty): W.encode(t, QUALITY, snap=True) for (tx, ty), t in lv.items()}, st


def tile_box(tile: str):
    """EPSG:4326 box of an MGRS tile, from the 10 m (else 20 m) reflectance tile of gisnav.sdb."""
    import rasterio
    import shapely
    from rasterio.warp import transform_bounds
    from ..sdb import refl
    f = refl.workdir(10) / f"{tile}.tif"
    with rasterio.open(f if f.exists() else refl.workdir(20) / f"{tile}.tif") as s:
        return shapely.box(*transform_bounds(s.crs, 4326, *s.bounds, densify_pts=21))


def workdir() -> Path:
    p = paths.work(REGION, "composite")
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- build

def _report(stats: list[dict], blobs: dict, size: int, t0: float) -> dict:
    km2 = sum(s["km2"] for s in stats)
    wpx = sum(s.get("water_px", 0) for s in stats) or 1
    gates: dict[str, list[int]] = {}
    for s in stats:
        for nm, (p, t) in s.get("gates", {}).items():
            g = gates.setdefault(nm, [0, 0])
            g[0] += p
            g[1] += t
    return {"km2": round(km2, 1), "tiles": len(blobs), "file_bytes": size,
            "kb_per_km2_z15": round(sum(len(v) for v in blobs.values()) / 1e3 / km2, 2) if km2 else None,
            "detail_share": {nm: round(sum(s["share"][nm] * s["water_px"] for s in stats if "share" in s) / wpx, 4)
                             for nm in SRC.values()},
            "planet_cloud": round(sum(s["planet_cloud"] * s["water_px"] for s in stats if "water_px" in s) / wpx, 4),
            "gates_passed_tried_z15_tiles": gates, "seconds": round(time.time() - t0, 1)}


def run(water4326, out: Path, bounds: list[float], use_noaa: bool = True, workers: int = 6,
        log=print) -> tuple[dict, list[dict]]:
    """Every z13 block of the water mask into `out`. Returns (report, block stats)."""
    if not MOSAIC.exists():
        raise RuntimeError(f"{MOSAIC} missing: extract the atlas's Bahamas mosaic first (0034)")
    t0 = time.time()
    pieces = W.Pieces(W.to3857(water4326))          # z12 pieces: a block clips a small piece, not the whole mask
    bl = W.blocks(water4326, BLOCK_Z)
    log(f"  {LAYER}: {len(bl)} blocks, {workers} workers{', GPU filters requested' if gpu.enabled() else ''}")
    jobs = [(x, y, pieces.at(x, y, BLOCK_Z), use_noaa) for x, y in bl]
    blobs, stats = {}, []
    with cf.ProcessPoolExecutor(max(1, workers)) as ex:
        for i, (bb, st) in enumerate(ex.map(_block_job, jobs, chunksize=4)):
            blobs.update(bb)
            stats.append(st)
            if i % 100 == 0:
                log(f"  {LAYER}: block {i + 1}/{len(jobs)}, {len(blobs):,} tiles, {time.time() - t0:.0f} s")
    if not blobs:
        raise RuntimeError(f"{LAYER}: no tiles")
    size = T.write_pmtiles(out, blobs, "WEBP", bounds,
                           {"attribution": attribution(), "name": LAYER,
                            "description": "Sentinel-2 colour with the sharpest clean detail (NOAA, OrbView-3, "
                                           "Planet mosaic); CC BY-NC-SA 4.0"})
    return _report(stats, blobs, size, t0), stats


def source_entry() -> dict:
    return {"id": MOSAIC_SOURCE_ID,
            "name": "Allen Coral Atlas: Coral Reefs 2020 Visual V1 mosaic (Planet Labs), Bahamas area request",
            "url": "https://allencoralatlas.org/",
            "licence": "CC BY-NC-SA 4.0 (non-commercial, share-alike); (c) 2021 Planet Labs. Credit: "
                       + MOSAIC_ATTRIBUTION,
            "edition": "2020 Visual V1, 4.77 m (z15 grid), RGBA", "edition_date": "2021",
            "retrieved": MOSAIC_RETRIEVED}


def layer_entry(rep: dict, bounds: list[float]) -> dict:
    from . import bahamas as B
    from . import orbview3 as O
    sh = rep["detail_share"]
    return {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "raster", "encoding": "webp", "minzoom": ZMIN,
            "maxzoom": ZMAX, "bounds": bounds, "optional": True, "licence": LICENCE,
            "sources": ["sentinel-2", B.NOAA_SOURCE_ID, O.SOURCE_ID, MOSAIC_SOURCE_ID],
            "description": "Composite imagery over water to 18 m and 800 m past that line (0045): Sentinel-2 colour and brightness with the sharpest "
                           "clean detail finer than 10 m (NOAA 2019 aerials, else OrbView-3 2005, else the Planet 2020 "
                           f"mosaic). WebP q{QUALITY}, alpha outside the water, z{ZMAX} only. Non-commercial: "
                           "CC BY-NC-SA 4.0.",
            "notes": f"{rep['km2']:,.1f} km2 imaged. Detail share of the water: Planet {sh['planet']:.1%}, OrbView-3 "
                     f"{sh['orbview3']:.1%}, NOAA {sh['noaa']:.1%}, none {sh['none']:.1%} (decision 0036). Gates "
                     "per z15 tile against the mosaic's detail; mosaic cloud masked. Dates never mix in a pixel."}


def build(workers: int = 6, log=print) -> dict:
    """The national layer into packs/bahamas/tiles and data/work/bahamas/composite/manifest-part.json."""
    from ..regions import get
    from . import bahamas as B
    water = B.masks(cache_only=True)["s2"]
    out = paths.pack(REGION) / "tiles" / f"{LAYER}.pmtiles"
    bounds = W.layer_bounds(get(REGION).box.bbox, water)
    rep, stats = run(water, out, bounds, True, workers, log)
    part = {"layers": [layer_entry(rep, bounds)], "sources": [source_entry()]}
    wd = workdir()
    (wd / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    (wd / "build-report.json").write_text(json.dumps({**rep, "blocks_detail": stats}, indent=1), encoding="utf-8",
                                          newline="\n")
    log(f"  {LAYER}: {json.dumps(rep)}")
    return rep


def build_tile(tile: str, use_noaa: bool = True, workers: int = 6, log=print) -> dict:
    """One MGRS tile (as the pilot: the mask cut to the tile's box) into data/work/bahamas/composite/; no pack."""
    from . import bahamas as B
    water = B.masks(cache_only=True)["s2"].intersection(tile_box(tile))
    tag = tile + ("" if use_noaa else "-no-noaa")
    out = workdir() / f"{LAYER}-{tag}.pmtiles"
    rep, stats = run(water, out, [round(v, 7) for v in water.bounds], use_noaa, workers, log)
    (workdir() / f"report-{tag}.json").write_text(json.dumps({**rep, "blocks_detail": stats}, indent=1),
                                                  encoding="utf-8", newline="\n")
    log(json.dumps(rep, indent=1))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.imagery.composite")
    ap.add_argument("step", choices=["build", "tile"])
    ap.add_argument("tile", nargs="?")
    ap.add_argument("--no-noaa", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--gpu", action="store_true", help="filters on the GPU through CuPy (gisnav.gpu); CPU if unavailable")
    a = ap.parse_args(argv)
    if a.gpu:
        os.environ[gpu.ENV] = "1"           # before the pool starts: the workers inherit it and each opens the device

    def log(*m):
        print(*m, flush=True)
    if a.step == "build":
        build(a.workers, log)
    else:
        if not a.tile:
            ap.error("tile needs an MGRS tile, e.g. 17RPJ")
        build_tile(a.tile, not a.no_noaa, a.workers, log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
