"""Pilot of a composite imagery layer for the Bahamas (decision 0036; 0034 decision 2 as amended by the owner).

Colour and brightness everywhere from the pack's Sentinel-2 composite (orbview3.reference: the 10 m medians, cubic to
the z15 grid). Detail finer than about 10 m from one source per pixel, the first that is present and passes its gate:
  1. imagery-noaa (NOAA 2019 aerials, from the pack's z15 tiles),
  2. imagery-orbview3 (2005, from the pack's z15 tiles),
  3. the Planet 2020 mosaic (its own z15 grid, scripts/planet_nc_pilot.read_block).
Detail = luma / luma blurred by DETAIL_M (6 m), clipped to RATIO: the smoothing-filter intensity modulation of
orbview3.colour. DETAIL_M from a synthetic test with known truth (NOAA at the 11 NOAA sites; "S2" = NOAA blurred
1.75 px, "mosaic" = NOAA blurred 1.0 px): the fine band's strength against the 1.0 px picture is 0.92 at 5 m, 0.99 at
6 m, 1.13 at 8 m, 1.34 at 12 m. blur_match scores 8 m and 12 m as sharp as 6 m, so it cannot see the overshoot.
The mosaic is moved onto the Sentinel-2 grid first (about 8 m off: phase correlation per block, SHIFT0 where the
match is weak). One source per pixel, so dates are never mixed in a pixel.

Gates:
- NOAA and OrbView-3, per z15 tile: the correlation of their fine detail with the mosaic's (2020), both blurred by
  GATE_SIG, must reach MIN_AGREE; where the older or turbid picture shows a different scene (moved sand, plumes after
  Dorian, cloud) the mosaic's detail is used instead. The share passing is reported. Unblurred, the correlation
  measured the gap in resolution and pixel noise (OrbView-3 on 17RRH: 1.6 % of tiles passed, 78 % blurred; the same
  tiles against the mosaic shifted half a tile: none, q90 0.03).
- Planet cloud: on a 4 x 4 reduced grid (about 19 m), mosaic brightness more than DV above the composite's and more
  than CLOUD_RATIO times it (after the block's median offset), white (saturation under SAT_MAX or SAT_DROP under the
  block's median) and over BRIGHT_MIN; opened 3 x 3 (drops lines under about 57 m wide: waterline differences, not
  cloud), grown by GROW_M. No mosaic detail there.
- No Sentinel-2 cloud test: the median has none seen; the cloud found south of Bimini was a reader fault
  (orbview3.reference stacked overlap strips the wrong way round; fixed). A first version replaced the colour there
  from the mosaic and made square seams on Bimini's sand flats.

Alpha = imagery-water mask (0021) x composite alpha. WebP q90, near-uniform tiles snapped (0024 d), z15 cut, z14 and
z13 by 2 x 2 means.

    python scripts/composite_pilot.py --tile 17RPJ [--no-noaa] [--workers 6]
    python scripts/composite_pilot.py --figures          (side-by-sides at the places in PLACES)
    python scripts/composite_pilot.py --sharpness        (blur_match against NOAA, of the -no-noaa files)

Writes data/work/bahamas/composite-pilot/: imagery-composite-<tile>[-no-noaa].pmtiles, report-<tile>[-no-noaa].json.
Result of 2026-12-02: decision 0036.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import io
import json
import time

import numpy as np

import planet_mosaic_look as LOOK
import planet_nc_pilot as PNC
from gisnav import paths
from gisnav.imagery import tiles as T
from gisnav.imagery import water as W

REGION = "bahamas"
OUT = paths.work(REGION, "composite-pilot")
LAYER = "imagery-composite"
BLOCK_Z, ZMAX, ZMIN = 13, 15, 13
N = 256 << (ZMAX - BLOCK_Z)
QUALITY = W.QUALITY
RATIO = (0.6, 1.8)
DETAIL_M = 6.0          # sigma of the blur the detail ratio is taken against
SHIFT0 = (-1.40, -0.96)  # z15 px, mosaic against the Sentinel-2 reference: median of 53 clear blocks of the pilot tiles
MIN_AGREE = 0.3
GATE_SIG = 2.0          # z15 px: both details blurred to a common scale before the gate's correlation
DV, SAT_MAX, SAT_DROP, BRIGHT_MIN, CLOUD_RATIO = 40.0, 0.25, 0.35, 140.0, 1.4
GROW_M = 150.0
F = 4                                   # reduced grid for the cloud tests (about 19 m)
PLACES = {                              # place: (lat, lon); z15, a 4 x 3 block of tiles
    "bimini": (25.73, -79.28),
    "bimini-s2-cloud": (25.222, -78.99),
    "marsh-harbour": (26.55, -77.08),
    "abaco-noaa-site": (26.608, -77.893),
    "fresh-creek": (24.707, -77.893),
    "staniard-creek": (24.986, -77.937),
}


def luma(rgb):
    return rgb[..., :3].astype(np.float32).mean(axis=-1)


def sat(rgb):
    f = rgb[..., :3].astype(np.float32)
    mx = f.max(axis=-1)
    return (mx - f.min(axis=-1)) / np.maximum(mx, 1.0)


def detail(rgba, sig):
    """(ratio, valid): luma over its masked blur, clipped; valid = opaque pixels."""
    from scipy.ndimage import gaussian_filter
    ok = rgba[..., 3] == 255
    lum = luma(rgba)
    w = gaussian_filter(ok.astype(np.float32), sig)
    low = gaussian_filter(np.where(ok, lum, 0), sig) / np.maximum(w, 1e-3)
    r = np.clip(np.maximum(lum, 1.0) / np.maximum(low, 1.0), *RATIO)
    return np.where(ok, r, 1.0).astype(np.float32), ok


def agree(ra, oka, rb, okb):
    """Correlation of two detail ratios over a common area (None if under a fifth of the tile)."""
    ok = oka & okb
    if ok.mean() < 0.2:
        return None
    a, b = ra[ok] - ra[ok].mean(), rb[ok] - rb[ok].mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else 0.0


def grow(m, r_px):
    """Dilate by a disc of radius r_px. A Euclidean distance transform: the same mask as a maximum filter with a disc
    footprint (checked at radii 2, 9 and 116), but its cost does not grow with the radius (2 ms against 12 s at 116)."""
    from scipy.ndimage import distance_transform_edt
    if r_px < 1 or not m.any():
        return m
    return distance_transform_edt(~m) <= r_px


def up(m):
    return np.repeat(np.repeat(m, F, axis=0), F, axis=1)


def compose(x, y, piece3857, use_noaa=True):
    """(rgba z15 block, stats) of z13 block (x, y)."""
    from scipy.ndimage import binary_opening, gaussian_filter, shift
    from gisnav.imagery import orbview3 as O
    b = T.tile_bounds_3857(BLOCK_Z, x, y)
    wat = W.mask_alpha(piece3857, b, N, ss=1)
    st = {"x": x, "y": y}
    if not wat.any():
        return None, st
    ref = O.reference(b, N, N)
    alpha = (wat.astype(np.uint16) * (ref[..., 3] == 255)).astype(np.uint8)
    if not alpha.any():
        return None, st
    lat = T.tile_lonlat_bbox(BLOCK_Z, x, y)[1]
    px_m = T.res(ZMAX) * np.cos(np.radians(lat))
    sig = max(0.5, DETAIL_M / px_m)
    water = alpha > 0
    # sources
    pl = PNC.read_block(x, y)
    pr, pok = detail(pl, sig)
    # the mosaic sits about 8 m off the Sentinel-2 grid: move its detail onto it (the block's own shift where the
    # match is clear, else the median of the pilot tiles); NOAA and OrbView-3 sit within about 1 px and are not moved
    okc = (pl[..., 3] == 255) & (ref[..., 3] == 255)
    dx, dy, pk = (O.phase_shift(O._highpass(luma(ref), okc), O._highpass(luma(pl), okc)) if okc.mean() > 0.2
                  else (0.0, 0.0, 0.0))
    if pk < O.MIN_PEAK:
        dx, dy = SHIFT0
    pr = shift(pr, (-dy, -dx), order=3, mode="nearest").clip(*RATIO)
    pok = shift(pok.astype(np.float32), (-dy, -dx), order=0, mode="nearest") > 0.5
    st["shift_px"] = [round(float(dx), 2), round(float(dy), 2), bool(pk >= O.MIN_PEAK)]
    x0, y0 = x << (ZMAX - BLOCK_Z), y << (ZMAX - BLOCK_Z)
    k = N // 256
    hi = {}
    for name in (["imagery-noaa"] if use_noaa else []) + ["imagery-orbview3"]:
        t = LOOK.pack_layer(REGION, name, ZMAX, x0, y0, nx=k, ny=k)
        if t is not None:
            hi[name] = detail(t, sig)
    # mosaic cloud, on the reduced grid (unmoved mosaic: the shift is under half a cell)
    m = N // F
    sm = lambda a: a.reshape(m, F, m, F, *a.shape[2:]).astype(np.float32).mean(axis=(1, 3))     # noqa: E731
    pls, rfs = sm(pl[..., :3]), sm(ref[..., :3])
    okr = (sm(pl[..., 3:4])[..., 0] > 254) & (sm(ref[..., 3:4])[..., 0] > 254) & (sm(water[..., None])[..., 0] > 0.5)
    d = luma(pls) - luma(rfs)
    med = float(np.median(d[okr])) if okr.sum() > 50 else 0.0
    dd = d - med
    g = int(round(GROW_M / (px_m * F)))
    # "white": saturation under SAT_MAX, or well under the block's own (cyan water reads 0.9; thin cloud over it 0.4)
    sp = sat(pls)
    wp = sp < max(SAT_MAX, float(np.median(sp[okr])) - SAT_DROP) if okr.any() else sp < SAT_MAX
    bright = (luma(pls) - med) > CLOUD_RATIO * np.maximum(luma(rfs), 1.0)
    seed = binary_opening(okr & (dd > DV) & wp & (luma(pls) > BRIGHT_MIN) & bright, structure=np.ones((3, 3), bool))
    pcloud = up(grow(seed, g))
    # detail source per pixel
    ratio = np.ones((N, N), np.float32)
    src = np.zeros((N, N), np.uint8)              # 0 none, 1 planet, 2 orbview3, 3 noaa
    puse = pok & ~pcloud
    ratio[puse], src[puse] = pr[puse], 1
    gates = {}
    prb = gaussian_filter(pr, GATE_SIG)
    for code, name in ((2, "imagery-orbview3"), (3, "imagery-noaa")):        # later wins: NOAA over OrbView-3
        if name not in hi:
            continue
        hr, hok = hi[name]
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
    rgb = ref[..., :3].astype(np.float32)                           # colour: Sentinel-2 everywhere
    out = np.zeros((N, N, 4), np.uint8)
    out[..., :3] = np.clip(np.rint(rgb * ratio[..., None]), 0, 255).astype(np.uint8)
    out[..., 3] = alpha
    wsum = float(water.sum())
    st.update({"water_px": int(wsum), "share": {n: round(float((water & (src == c)).sum()) / wsum, 4)
                                                for c, n in ((0, "none"), (1, "planet"), (2, "orbview3"), (3, "noaa"))},
               "planet_cloud": round(float((water & pcloud).sum()) / wsum, 4), "gates": gates})
    return out, st


def block_job(arg):
    x, y, piece, use_noaa = arg
    arr, st = compose(x, y, piece, use_noaa)
    if arr is None:
        return {}, {**st, "km2": 0.0}
    z = ZMAX
    lv = T.cut_tiles(arr, x << (z - BLOCK_Z), y << (z - BLOCK_Z))
    st["km2"] = W.covered_km2(lv, z)
    blobs = {}
    while True:
        blobs.update({(z, tx, ty): W.encode(t, QUALITY, snap=True) for (tx, ty), t in lv.items()})
        if z == ZMIN:
            break
        lv, z = T.reduce_level(lv), z - 1
    return blobs, st


def build(tile, use_noaa, workers):
    import shapely
    from gisnav.imagery import bahamas as B
    t0 = time.time()
    box = PNC.tile_box(tile)
    water = B.masks(cache_only=True)["s2"].intersection(box)
    w3857 = W.to3857(water)
    bl = W.blocks(water, BLOCK_Z)
    tag = tile + ("" if use_noaa else "-no-noaa")
    print(f"{tag}: {len(bl)} blocks", flush=True)
    jobs = [(x, y, w3857.intersection(shapely.box(*T.tile_bounds_3857(BLOCK_Z, x, y))), use_noaa) for x, y in bl]
    blobs, stats = {}, []
    with cf.ProcessPoolExecutor(max(1, workers)) as ex:
        for i, (bb, st) in enumerate(ex.map(block_job, jobs)):
            blobs.update(bb)
            stats.append(st)
            if i % 50 == 0:
                print(f"  block {i + 1}/{len(jobs)}, {time.time() - t0:.0f} s", flush=True)
    out = OUT / f"{LAYER}-{tag}.pmtiles"
    size = T.write_pmtiles(out, blobs, "WEBP", [round(v, 7) for v in water.bounds],
                          {"attribution": "pilot", "name": LAYER})
    km2 = sum(s["km2"] for s in stats)
    wpx = sum(s.get("water_px", 0) for s in stats)
    wavg = lambda key: round(sum(s[key] * s["water_px"] for s in stats if "water_px" in s) / wpx, 4)  # noqa: E731
    gates = {}
    for s in stats:
        for n, (p, t) in s.get("gates", {}).items():
            g = gates.setdefault(n, [0, 0])
            g[0] += p
            g[1] += t
    by_z = {z: sum(len(v) for k, v in blobs.items() if k[0] == z) for z in range(ZMIN, ZMAX + 1)}
    rep = {"tile": tile, "use_noaa": use_noaa, "km2": round(km2, 1), "file_bytes": size, "bytes_by_zoom": by_z,
           "kb_per_km2_z15": round(by_z[ZMAX] / 1e3 / km2, 2),
           "detail_share": {n: round(sum(s["share"][n] * s["water_px"] for s in stats if "share" in s) / wpx, 4)
                            for n in ("none", "planet", "orbview3", "noaa")},
           "planet_cloud": wavg("planet_cloud"),
           "gates_passed_tried_z15_tiles": gates, "seconds": round(time.time() - t0, 1), "blocks_detail": stats}
    (OUT / f"report-{tag}.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in rep.items() if k != "blocks_detail"}, indent=1))


def read_pm(path, z, x0, y0, nx=4, ny=3):
    from PIL import Image
    from pmtiles.reader import MmapSource, Reader
    out = np.zeros((ny * 256, nx * 256, 4), np.uint8)
    if not path.exists():
        return None
    with open(path, "rb") as fh:
        rd = Reader(MmapSource(fh))
        for j in range(ny):
            for i in range(nx):
                blob = rd.get(z, x0 + i, y0 + j)
                if blob:
                    out[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = np.asarray(
                        Image.open(io.BytesIO(blob)).convert("RGBA"))
    return out if out[..., 3].any() else None


def figures():
    """Per place: imagery-s2 | mosaic | NOAA or OrbView-3 if present | composite, z15, to docs/screenshots."""
    from PIL import Image
    files = sorted(OUT.glob(f"{LAYER}-*.pmtiles"))
    files = [f for f in files if "no-noaa" not in f.name]
    for place, (lat, lon) in PLACES.items():
        x0, y0, bounds = LOOK.block(15, lat, lon)
        comp = None
        for f in files:
            comp = read_pm(f, 15, x0, y0)
            if comp is not None:
                break
        if comp is None:
            print(place, "no composite here")
            continue
        panels = []

        def put(a, text):
            bg = np.full_like(a[..., :3], 200)
            al = a[..., 3:4] / 255
            panels.append(LOOK.label((a[..., :3] * al + bg * (1 - al)).astype(np.uint8), text))
        s2 = LOOK.pack_layer(REGION, "imagery-s2", 15, x0, y0)
        if s2 is not None:
            put(s2, "pack: imagery-s2")
        m = LOOK.mosaic(REGION, bounds, 1024, 768)
        m[..., 3] = comp[..., 3]
        put(m, "Planet 2020 mosaic")
        for name in ("imagery-noaa", "imagery-orbview3"):
            t = LOOK.pack_layer(REGION, name, 15, x0, y0)
            if t is not None:
                put(t, f"pack: {name}")
        put(comp, "composite (pilot)")
        sep = np.full((768, 6, 3), 255, np.uint8)
        img = panels[0]
        for p in panels[1:]:
            img = np.concatenate([img, sep, p], axis=1)
        out = PNC.OUT_DOCS / f"bs-z15-{place}-composite.jpg"
        Image.fromarray(img).save(out, quality=88)
        print(out)


def sharpness():
    """blur_match against imagery-noaa (planet_mosaic_look.sharpness) of imagery-s2, the mosaic and the composite built
    without NOAA (so the reference is not in it), at the NOAA sites the no-NOAA pilot files cover."""
    files = sorted(OUT.glob(f"{LAYER}-*-no-noaa.pmtiles"))
    rows = []
    for lat, lon in LOOK.noaa_sites(REGION):
        x0, y0, bounds = LOOK.block(15, lat, lon)
        comp = next((c for c in (read_pm(f, 15, x0, y0) for f in files) if c is not None), None)
        sharp = LOOK.pack_layer(REGION, "imagery-noaa", 15, x0, y0)
        s2 = LOOK.pack_layer(REGION, "imagery-s2", 15, x0, y0)
        if comp is None or sharp is None or s2 is None:
            continue
        m = LOOK.mosaic(REGION, bounds, 1024, 768)
        m[..., 3] = np.where(sharp[..., 3] == 255, m[..., 3], 0)
        r = {"lat": round(lat, 3), "lon": round(lon, 3), "imagery-s2": LOOK.blur_match(sharp, s2),
             "mosaic": LOOK.blur_match(sharp, m), "composite": LOOK.blur_match(sharp, comp)}
        if all(r[k] for k in ("imagery-s2", "mosaic", "composite")):
            rows.append(r)
            print(r, flush=True)
    box = 1 / 12
    out = {"sites": len(rows)}
    for k in ("imagery-s2", "mosaic", "composite"):
        s = [r[k]["sigma_px"] for r in rows]
        out[k] = {"median_sigma_px": float(np.median(s)), "min": min(s), "max": max(s),
                  "total_blur_px": round(float(np.sqrt(np.median(s) ** 2 + box)), 2)}
    out["rows"] = rows
    (OUT / "sharpness.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    print({k: v for k, v in out.items() if k != "rows"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", default="17RPJ")
    ap.add_argument("--no-noaa", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--figures", action="store_true")
    ap.add_argument("--sharpness", action="store_true")
    a = ap.parse_args()
    if a.sharpness:
        sharpness()
    elif a.figures:
        figures()
    else:
        build(a.tile, not a.no_noaa, a.workers)


if __name__ == "__main__":
    main()
