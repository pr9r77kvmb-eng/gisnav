"""Pilot of the optional imagery-planet-nc layer (decision 0034) over one MGRS tile (default 17RPJ, Bimini).

Source: the Allen Coral Atlas "Coral Reefs 2020 Visual V1" Planet mosaic (CC BY-NC-SA 4.0), unpacked to
data/work/allen-coral-atlas/bahamas-mosaic/satellite_imagery_0.tif: RGBA, EPSG:3857, 4.777 m, its pixels on the z15
tile grid (offset under 0.001 px, checked 2026-12-02), so tiles are cut from the file without resampling.

Layer as 0034 asks: its own PMTiles file, never blended with another source; alpha = the mosaic's own alpha x the
imagery-water mask the other Bahamas imagery layers use (decision 0021, bahamas.masks()["s2"]). z15 is the mosaic's
pixel; z14 and z13 are 2 x 2 means (imagery.tiles.reduce_level). WebP q90 with near-uniform tiles snapped (0024 d),
as imagery-s2 and imagery-orbview3. Bytes are also counted at q75 for z15.

Per block (z13, 1024 px at z15) it also measures, against the pack's Sentinel-2 composite (orbview3.reference):
- bright: share of water pixels whose brightness (RGB mean) exceeds the composite's by more than BRIGHT_DV after the
  block's median difference is removed: cloud, glint or scene seams the median does not have, but also cloud shadow in
  the composite; dark: the same below (cloud shadow and dark seams in the mosaic, cloud in the composite). Neither
  catches thin haze or streaks a few pixels wide;
- the colour offset (mosaic minus composite, median per channel), to see whether the layer would read as the same sea.
Both on a 4 x 4 reduced grid (about 19 m).

    python scripts/planet_nc_pilot.py [--tile 17RPJ] [--workers 6]

Writes data/work/bahamas/planet-nc-pilot/: imagery-planet-nc-<tile>.pmtiles, report-<tile>.json, bright-<tile>.png
(blocks coloured by bright share). Result of 2026-12-02: decision 0034, "Pilot layer".
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import time
from pathlib import Path

import numpy as np

from gisnav import paths
from gisnav.imagery import tiles as T
from gisnav.imagery import water as W

REGION = "bahamas"
MOSAIC = paths.DATA / "work" / "allen-coral-atlas" / "bahamas-mosaic" / "satellite_imagery_0.tif"
OUT = paths.work(REGION, "planet-nc-pilot")
OUT_DOCS = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
LAYER = "imagery-planet-nc"
ATTRIBUTION = ("Imagery: Coral Reefs 2020 Visual V1 mosaic, (c) 2021 Planet Labs, via the Allen Coral Atlas; "
               "CC BY-NC-SA 4.0 (non-commercial)")
BLOCK_Z, ZMAX, ZMIN = 13, 15, 13
QUALITY = W.QUALITY
BRIGHT_DV = 40.0                 # RGB-mean units (0-255) above the composite, after the block's median offset


def tile_box(tile: str):
    import rasterio
    import shapely
    from rasterio.warp import transform_bounds
    from gisnav.sdb import refl
    f = refl.workdir(10) / f"{tile}.tif"
    with rasterio.open(f if f.exists() else refl.workdir(20) / f"{tile}.tif") as s:
        return shapely.box(*transform_bounds(s.crs, 4326, *s.bounds, densify_pts=21))


def read_block(x: int, y: int) -> np.ndarray:
    """(n, n, 4) uint8 of z13 block (x, y) at z15, straight from the mosaic's grid; outside the file = transparent."""
    import rasterio
    from rasterio.windows import Window
    b = T.tile_bounds_3857(BLOCK_Z, x, y)
    n = 256 << (ZMAX - BLOCK_Z)
    with rasterio.open(MOSAIC) as s:
        c0 = int(round((b[0] - s.transform.c) / s.transform.a))
        r0 = int(round((s.transform.f - b[3]) / -s.transform.e))
        a = s.read(window=Window(c0, r0, n, n), boundless=True, fill_value=0)
    return np.ascontiguousarray(np.moveaxis(a, 0, -1))


def measure(arr: np.ndarray, b, n: int) -> dict:
    """Bright share and colour offset against the Sentinel-2 composite, on a 4 x 4 reduced grid."""
    from gisnav.imagery import orbview3 as O
    f = 4
    m = n // f
    small = arr.reshape(m, f, m, f, 4).astype(np.float32).mean(axis=(1, 3))
    ref = O.reference(b, m, m).astype(np.float32)
    ok = (small[..., 3] > 254) & (ref[..., 3] == 255)
    if ok.sum() < 100:
        return {"px": int(ok.sum())}
    d = small[..., :3].mean(axis=-1) - ref[..., :3].mean(axis=-1)
    med = float(np.median(d[ok]))
    bright = ok & (d - med > BRIGHT_DV)
    dark = ok & (d - med < -BRIGHT_DV)
    return {"px": int(ok.sum()), "bright": int(bright.sum()), "dark": int(dark.sum()), "luma_offset": round(med, 1),
            "rgb_offset": [round(float(np.median((small[..., c] - ref[..., c])[ok])), 1) for c in range(3)]}


def block_job(arg):
    x, y, piece3857 = arg
    b = T.tile_bounds_3857(BLOCK_Z, x, y)
    n = 256 << (ZMAX - BLOCK_Z)
    arr = read_block(x, y)
    cover = float((arr[..., 3] > 0).mean())
    wat = W.mask_alpha(piece3857, b, n, ss=1).astype(np.uint16)
    stat = {"x": x, "y": y, "mosaic_cover": round(cover, 4)}
    if not wat.any() or cover == 0:
        return {}, {**stat, "km2": 0.0}
    a = arr.copy()
    a[..., 3] = (arr[..., 3].astype(np.uint16) * wat // 255).astype(np.uint8)
    # measure over water with mosaic data only
    m_arr = arr.copy()
    m_arr[..., 3] = np.where(wat == 255, arr[..., 3], 0)
    stat.update(measure(m_arr, b, n))
    z = ZMAX
    lv = T.cut_tiles(a, x << (z - BLOCK_Z), y << (z - BLOCK_Z))
    stat["km2"] = W.covered_km2(lv, z)
    stat["z15_q75"] = sum(len(W.encode(t, 75, snap=True)) for t in lv.values())
    blobs = {}
    while True:
        blobs.update({(z, tx, ty): W.encode(t, QUALITY, snap=True) for (tx, ty), t in lv.items()})
        if z == ZMIN:
            break
        lv, z = T.reduce_level(lv), z - 1
    return blobs, stat


def bright_map(stats: list[dict], out) -> None:
    """One pixel per block: grey = no data, blue -> red = bright share 0 -> 5 % and over."""
    from PIL import Image
    xs, ys = [s["x"] for s in stats], [s["y"] for s in stats]
    x0, y0 = min(xs), min(ys)
    img = np.full((max(ys) - y0 + 1, max(xs) - x0 + 1, 3), 230, np.uint8)
    for s in stats:
        if s.get("px", 0) >= 100:
            v = min(1.0, s["bright"] / s["px"] / 0.05)
            img[s["y"] - y0, s["x"] - x0] = (int(255 * v), 60, int(255 * (1 - v)))
    Image.fromarray(img).resize((img.shape[1] * 12, img.shape[0] * 12), Image.NEAREST).save(out)


def worst_figure(tile: str, key: str = "bright", k: int = 3) -> None:
    """The k blocks with the largest bright (or dark) share: Sentinel-2 composite (left) and mosaic (right), at z14
    resolution, to docs/screenshots/bs-z14-<tile>-planet-<key>-blocks.jpg."""
    from PIL import Image
    from gisnav.imagery import orbview3 as O
    rep = json.loads((OUT / f"report-{tile}.json").read_text())
    rows = sorted((s for s in rep["blocks_detail"] if s.get("px", 0) >= 100), key=lambda s: -s[key] / s["px"])[:k]
    strips = []
    for s in rows:
        b = T.tile_bounds_3857(BLOCK_Z, s["x"], s["y"])
        m = read_block(s["x"], s["y"]).reshape(512, 2, 512, 2, 4).mean(axis=(1, 3)).astype(np.uint8)
        r = O.reference(b, 512, 512)
        sep = np.full((512, 6, 3), 255, np.uint8)
        strips.append(np.concatenate([r[..., :3], sep, m[..., :3]], axis=1))
        print(s["x"], s["y"], round(s[key] / s["px"], 3), [round(v, 3) for v in T.tile_lonlat_bbox(BLOCK_Z, s["x"], s["y"])])
    img = np.concatenate([np.concatenate([st, np.full((6, st.shape[1], 3), 255, np.uint8)]) for st in strips])
    out = OUT_DOCS / f"bs-z14-{tile}-planet-{key}-blocks.jpg"
    Image.fromarray(img).save(out, quality=88)
    print(out)


def main() -> None:
    import shapely
    from gisnav.imagery import bahamas as B
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", default="17RPJ")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--figure", choices=["bright", "dark"], help="only the figure of the worst blocks of the last run")
    a = ap.parse_args()
    if a.figure:
        worst_figure(a.tile, a.figure)
        return
    t0 = time.time()
    box = tile_box(a.tile)
    water = B.masks(cache_only=True)["s2"].intersection(box)
    w3857 = W.to3857(water)
    bl = W.blocks(water, BLOCK_Z)
    print(f"{a.tile}: {len(bl)} z{BLOCK_Z} blocks over imagery water", flush=True)
    jobs = [(x, y, w3857.intersection(shapely.box(*T.tile_bounds_3857(BLOCK_Z, x, y)))) for x, y in bl]
    blobs, stats = {}, []
    with cf.ProcessPoolExecutor(max(1, a.workers)) as ex:
        for i, (bb, st) in enumerate(ex.map(block_job, jobs)):
            blobs.update(bb)
            stats.append(st)
            if i % 50 == 0:
                print(f"  block {i + 1}/{len(jobs)}, {len(blobs):,} tiles, {time.time() - t0:.0f} s", flush=True)
    out = OUT / f"{LAYER}-{a.tile}.pmtiles"
    size = T.write_pmtiles(out, blobs, "WEBP", [round(v, 7) for v in water.bounds],
                          {"attribution": ATTRIBUTION, "name": LAYER, "description": "Pilot: Planet 2020 mosaic"})
    km2 = sum(s["km2"] for s in stats)
    by_z = {z: sum(len(v) for k, v in blobs.items() if k[0] == z) for z in range(ZMIN, ZMAX + 1)}
    n_z = {z: sum(1 for k in blobs if k[0] == z) for z in range(ZMIN, ZMAX + 1)}
    px = sum(s.get("px", 0) for s in stats)
    bright = sum(s.get("bright", 0) for s in stats)
    meas = [s for s in stats if s.get("px", 0) >= 100]
    w_area = float(gpd_area_km2(water))
    nat = float(gpd_area_km2(B.masks(cache_only=True)["s2"]))
    rep = {"tile": a.tile, "blocks": len(bl), "imagery_water_km2": round(w_area, 1),
           "km2_imaged": round(km2, 1), "mosaic_cover_of_water": round(km2 / w_area, 4) if w_area else None,
           "tiles": n_z, "bytes_by_zoom_q90": by_z, "file_bytes": size,
           "kb_per_km2_q90": {"z15": round(by_z[15] / 1e3 / km2, 1), f"z{ZMIN}-{ZMAX}": round(sum(by_z.values()) / 1e3 / km2, 1)},
           "kb_per_km2_z15_q75": round(sum(s.get("z15_q75", 0) for s in stats) / 1e3 / km2, 1),
           "bright_share": round(bright / px, 5) if px else None, "bright_dv": BRIGHT_DV,
           "dark_share": round(sum(s.get("dark", 0) for s in stats) / px, 5) if px else None,
           "blocks_bright_over_1pct": sum(1 for s in meas if s["bright"] / s["px"] > 0.01),
           "blocks_measured": len(meas),
           "luma_offset_median": round(float(np.median([s["luma_offset"] for s in meas])), 1) if meas else None,
           "rgb_offset_median": [round(float(np.median([s["rgb_offset"][c] for s in meas])), 1) for c in range(3)]
           if meas else None,
           "national_imagery_water_km2": round(nat, 0),
           "national_mb_est_q90": round(sum(by_z.values()) / km2 * nat / 1e6, 0),
           "seconds": round(time.time() - t0, 1), "blocks_detail": stats}
    (OUT / f"report-{a.tile}.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    bright_map(stats, OUT / f"bright-{a.tile}.png")
    print(json.dumps({k: v for k, v in rep.items() if k != "blocks_detail"}, indent=1))


def gpd_area_km2(g) -> float:
    import geopandas as gpd
    return float(gpd.GeoSeries([g], crs=4326).to_crs(6933).area.iloc[0]) / 1e6


if __name__ == "__main__":
    main()
