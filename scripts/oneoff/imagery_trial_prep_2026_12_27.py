"""Imagery trial (task #1161): cut the test sites. For each site of a JSON list, the sharp real picture ("truth"), today's
Sentinel-2 picture and today's z15 composite built from the mosaic alone, on one EPSG:3857 grid, the truth moved onto
the Sentinel-2 grid by phase correlation. Trial only: nothing goes into a pack.

    python scripts/oneoff/imagery_trial_prep_2026_12_27.py truth  SITES.json OUT [--workers 4]
    python scripts/oneoff/imagery_trial_prep_2026_12_27.py finish SITES.json OUT [--workers 4]
    python scripts/oneoff/imagery_trial_prep_2026_12_27.py inputs AREAS.json OUT [--workers 4]

SITES.json: [{"id", "src": "noaa:<flight>" | "orbview3:<entity>" | "wv2", "x15", "y15"}], x15/y15 = the site's upper-left
corner in z15 pixels (256 px tiles); a site is 384 z15 px = 1536 z17 px (about 1.6 km).
AREAS.json: [{"id", "x13", "y13", "nx", "ny"}] in z13 tiles.
The site list with the sealed sites is not in the repo and this script names none.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from gisnav import paths
from gisnav.imagery import composite as C
from gisnav.imagery import orbview3 as O
from gisnav.imagery import tiles as T

R0 = 2 * math.pi * 6378137 / 256
OX = math.pi * 6378137
R15, R17 = R0 / 2 ** 15, R0 / 2 ** 17
SITE15 = 384
MARGIN15 = 64                 # extra ground around a site while registering
NOAA = "/vsicurl/https://noaa-eri-pds.s3.amazonaws.com/"
WV2 = ("/vsicurl/https://maxar-opendata.s3.amazonaws.com/events/Hurricane-Melissa-Oct-2025/ard/18/{q}/2025-11-04/"
       "103001011D87AB00-visual.tif")
WATER_NDWI = 0.1              # Sentinel-2 (green - NIR) / (green + NIR) under this is land or drying ground
SAME = 0.35                   # correlation of the two dates, 20 to 80 m waves, 120 m windows, under which the scene has changed
QUIET = 0.012                 # unless both are this flat: plain sand has nothing to agree on
GDAL_ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": "3", "GDAL_HTTP_RETRY_DELAY": "3",
            "VSI_CACHE": "TRUE", "GDAL_HTTP_MULTIPLEX": "YES"}


def bounds15(x: float, y: float, w: float, h: float):
    return (x * R15 - OX, OX - (y + h) * R15, (x + w) * R15 - OX, OX - y * R15)


def lonlat(x15: float, y15: float):
    n = 256 * 2 ** 15
    return x15 / n * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y15 / n))))


def _dms(s: str) -> float:
    return int(s[:-4]) + int(s[-4:-2]) / 60 + int(s[-2:]) / 3600


def noaa_files(flight: str, b4326) -> list[str]:
    keys = json.loads((paths.raw("noaa-ngs-storms") / "eri-dorian-bahamas-keys.json").read_text())[flight]
    out = []
    for k, _ in keys:
        nm = k.rsplit("/", 1)[1][len(flight) + 1:-4]                  # 0773600w265400n: the upper-left corner
        w, n = nm.split("w")
        lon, lat = -_dms(w), _dms(n[:-1])
        if lon < b4326[2] and lon + 0.0251 > b4326[0] and lat > b4326[1] and lat - 0.0251 < b4326[3]:
            out.append(NOAA + k)
    return out


def wv2_files(b4326) -> list[str]:
    d = json.loads((paths.raw("maxar-open-data") / "melissa-bahamas-items.geojson").read_text())
    out = []
    for f in d["features"]:
        xs = [p[0] for p in f["geometry"]["coordinates"][0]]
        ys = [p[1] for p in f["geometry"]["coordinates"][0]]
        if min(xs) < b4326[2] and max(xs) > b4326[0] and min(ys) < b4326[3] and max(ys) > b4326[1]:
            out.append(WV2.format(q=f["properties"]["id"].split("/")[1]))
    return out


def read_truth(src: str, b, w: int, h: int, shift=(0.0, 0.0)):
    """(h, w, 3) float32 picture and (h, w) bool valid on a EPSG:3857 grid; shift (m) moves it east and north."""
    from osgeo import gdal
    gdal.UseExceptions()
    kind, _, name = src.partition(":")
    for k, v in GDAL_ENV.items():                                     # web files only: EMPTY_DIR hides a scene's _rpc.txt
        gdal.SetConfigOption(k, None if kind == "orbview3" else v)
    if kind == "orbview3":
        a = O._warp(name, b, w, h, "cubic" if (b[2] - b[0]) / w < 1.5 else "average", shift).astype(np.float32)
        return np.repeat(a[0][..., None], 3, -1), a[0] > 0
    bb = (b[0] - shift[0], b[1] - shift[1], b[2] - shift[0], b[3] - shift[1])
    from rasterio.warp import transform_bounds
    ll = transform_bounds(3857, 4326, *bb)
    files = noaa_files(name, ll) if kind == "noaa" else wv2_files(ll)
    if not files:
        raise RuntimeError(f"no file for {src} at {ll}")
    ds = gdal.Warp("", files, format="MEM", dstSRS="EPSG:3857", outputBounds=bb, width=w, height=h,
                   resampleAlg="average", srcNodata="0 0 0", dstNodata=0, multithread=False)
    a = np.moveaxis(ds.ReadAsArray(), 0, -1)[..., :3].astype(np.float32)
    return a, a.sum(-1) > 0


def register(src: str, x15: int, y15: int):
    """Shift (m) that puts the truth on the Sentinel-2 grid, and what is left after it (m, ground)."""
    n = SITE15 + 2 * MARGIN15
    b = bounds15(x15 - MARGIN15, y15 - MARGIN15, n, n)
    ref = O.reference(b, n, n)
    g = np.cos(np.radians(lonlat(x15, y15)[1]))
    sh, log = [0.0, 0.0], []
    for _ in range(3):
        a, ok = read_truth(src, b, n, n, tuple(sh))
        ok &= ref[..., 3] == 255
        dx, dy, pk = O.phase_shift(O._highpass(C.luma(a), ok), O._highpass(C.luma(ref), ok))
        log.append([round(float(v), 3) for v in (dx * R15 * g, -dy * R15 * g, pk)])
        if pk < 0.04 or max(abs(dx), abs(dy)) > 10:
            if src.startswith("orbview3"):                          # weak match (plain sand): the whole scene's shift (0033)
                r = json.loads((O.workdir() / "scenes.json").read_text())[src.partition(":")[2]]["register"]
                sh = [r["dx_m"], r["dy_m"]]                           # EPSG:3857 metres already
                log.append("scene shift of orbview3/scenes.json")
            break
        sh = [float(sh[0] + dx * R15), float(sh[1] - dy * R15)]
    return tuple(sh), log


def write(path: Path, a: np.ndarray, b, **tags):
    import rasterio
    from rasterio.transform import from_bounds
    path.parent.mkdir(parents=True, exist_ok=True)
    a = a[..., None] if a.ndim == 2 else a
    with rasterio.open(path, "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=a.shape[2], dtype=a.dtype,
                       crs="EPSG:3857", transform=from_bounds(*b, a.shape[1], a.shape[0]), compress="deflate",
                       tiled=True, blockxsize=256, blockysize=256) as d:
        d.write(np.moveaxis(a, -1, 0))
        d.update_tags(**{k: str(v) for k, v in tags.items()})


def site_job(a):
    s, out = a
    x, y = s["x15"], s["y15"]
    b = bounds15(x, y, SITE15, SITE15)
    sh, log = register(s["src"], x, y)
    t, ok = read_truth(s["src"], b, SITE15 * 4, SITE15 * 4, sh)
    if s["src"].startswith("orbview3"):                               # raw 11-bit counts, one band
        t = np.where(ok, np.clip(np.rint(t[..., 0]), 1, 65535), 0).astype(np.uint16)
    else:
        t = np.where(ok[..., None], np.clip(np.rint(t), 1, 255), 0).astype(np.uint8)
    write(Path(out) / s["id"] / "truth-raw.tif", t, b, source=s["src"], shift_m=sh)
    return {**s, "lonlat": [round(v, 5) for v in lonlat(x + SITE15 / 2, y + SITE15 / 2)],
            "shift_m_3857": [round(v, 2) for v in sh], "register_dx_dy_peak": log, "valid": round(float(ok.mean()), 3)}


def block_job(a):
    """One z13 block of today's pictures at z15: Sentinel-2 RGBA, the composite from the mosaic alone, water alpha."""
    x, y = a
    b = T.tile_bounds_3857(13, x, y)
    n = 1024
    ref = O.reference(b, n, n)
    water = O._water(b, (n, n)).astype(np.uint8) * 255
    px_m = T.res(15) * np.cos(np.radians(T.tile_lonlat_bbox(13, x, y)[1]))
    comp, st = C.blend(ref, ref[..., 3], C.read_mosaic(x, y), {}, px_m)
    return x, y, ref, comp, water, st


def area(a: dict, out: Path, workers: int):
    n = 1024
    jobs = [(a["x13"] + i, a["y13"] + j) for j in range(a["ny"]) for i in range(a["nx"])]
    H, W = a["ny"] * n, a["nx"] * n
    ref, comp, wat = np.zeros((H, W, 4), np.uint8), np.zeros((H, W, 4), np.uint8), np.zeros((H, W), np.uint8)
    with ProcessPoolExecutor(workers) as ex:
        for x, y, r, c, w, _ in ex.map(block_job, jobs):
            s = np.s_[(y - a["y13"]) * n:(y - a["y13"] + 1) * n, (x - a["x13"]) * n:(x - a["x13"] + 1) * n]
            ref[s], comp[s], wat[s] = r, c, w
    b = bounds15(a["x13"] * n, a["y13"] * n, W, H)
    for nm, v in (("s2-z15", ref), ("composite-mosaic-only-z15", comp), ("water-z15", wat)):
        write(out / a["id"] / f"{nm}.tif", v, b)
    return b


def s2_bands(b, w: int, h: int) -> np.ndarray:
    """B02 B03 B04 B08 medians (reflectance x 10000) on a grid: 10 m where the project has them, else 20 m."""
    import rasterio
    import shapely
    from osgeo import gdal
    from rasterio.warp import transform_bounds

    from gisnav.sdb import refl
    for res in (10, 20):
        src = []
        for f in sorted(refl.workdir(res).glob("*.tif"), reverse=True):
            if not f.stem.endswith(".tmp"):
                with rasterio.open(f) as d:
                    if shapely.box(*transform_bounds(d.crs, 3857, *d.bounds)).contains(shapely.box(*b)):
                        src.append(str(f))
        if src:
            return gdal.Warp("", src, format="MEM", dstSRS="EPSG:3857", outputBounds=b, width=w, height=h, resampleAlg="cubic",
                             srcNodata=0, dstNodata=0, srcBands=[1, 2, 3, 4]).ReadAsArray().astype(np.float32)
    raise RuntimeError(f"no Sentinel-2 reflectance at {b}")


def finish(a):
    """truth.tif, s2.tif, composite.tif, masks.tif, marks.csv and site.json of one site: the scorer's folder."""
    import csv
    import shutil

    import rasterio
    from scipy.ndimage import binary_dilation, gaussian_filter
    from scipy.ndimage import zoom

    import imagery_trial_score_2026_12_27 as S
    s, out = a
    d = Path(out) / s["id"]
    x, y, n = s["x15"], s["y15"], SITE15 * 4
    b = bounds15(x, y, SITE15, SITE15)
    px = R17 * math.cos(math.radians(lonlat(x, y + SITE15 / 2)[1]))
    shutil.copyfile(d / "truth-raw.tif", d / "truth.tif")
    with rasterio.open(d / "truth.tif") as f:
        t = np.moveaxis(f.read(), 0, -1).astype(np.float32)
    valid = t.sum(-1) > 0
    # today's pictures, from whole z13 blocks as the pack builds them
    bx, by = x // 1024, y // 1024
    bl = {(i, j): block_job((i, j)) for i in range(bx, (x + SITE15 - 1) // 1024 + 1) for j in range(by, (y + SITE15 - 1) // 1024 + 1)}
    nx, ny = max(i for i, _ in bl) - bx + 1, max(j for _, j in bl) - by + 1
    big = np.zeros((2, ny * 1024, nx * 1024, 4), np.uint8)
    for (i, j), r in bl.items():
        for k in (0, 1):
            big[k, (j - by) * 1024:(j - by + 1) * 1024, (i - bx) * 1024:(i - bx + 1) * 1024] = r[2 + k]
    m = 16                                                              # rim, so that bicubic has neighbours at the site's edge
    ox, oy = x - bx * 1024, y - by * 1024
    x0, y0, x1, y1 = max(ox - m, 0), max(oy - m, 0), min(ox + SITE15 + m, nx * 1024), min(oy + SITE15 + m, ny * 1024)
    bb = bounds15(bx * 1024 + x0, by * 1024 + y0, x1 - x0, y1 - y0)
    for k, nm in ((0, "s2"), (1, "composite")):
        write(d / f"{nm}.tif", big[k, y0:y1, x0:x1, :3], bb)
    today, _ = S.read_on(d / "s2.tif", b, n, n)
    # water: Sentinel-2 green against near infrared
    r = s2_bands(b, SITE15, SITE15)
    g, nir = r[1], r[3]
    land = (g - nir) / np.maximum(g + nir, 1) < WATER_NDWI
    land = binary_dilation(land, iterations=1)
    water = zoom((~land).astype(np.float32), 4, order=1) > 0.5
    water &= valid
    # the same scene? both pictures at the Sentinel-2 blur, waves of 20 to 80 m, in windows of about 120 m
    dark = float(np.percentile(S.luma(t)[water], 0.5)) if s["src"].startswith("orbview3") else 0.0
    tt, ts = S.tone(np.maximum(S.luma(t) - dark, 0)), S.tone(S.luma(today))
    hand = np.zeros((n, n), bool)
    for x_0, y_0, x_1, y_1 in s.get("mask", []):                         # cloud, shadow, glint, surf: boxes read off the picture
        hand[y_0:y_1, x_0:x_1] = True
    use = water & ~hand
    A, B = S.band(tt, water, 20, 80, px), S.band(ts, water, 20, 80, px)
    q = 40 / px
    w = np.maximum(gaussian_filter(use.astype(np.float32), q), 1e-3)

    def mean(v):
        return gaussian_filter(np.where(use, v, 0).astype(np.float32), q) / w
    va, vb, vab = mean(A * A) - mean(A) ** 2, mean(B * B) - mean(B) ** 2, mean(A * B) - mean(A) * mean(B)
    c = vab / np.sqrt(np.maximum(va * vb, 1e-12))
    good = use & (c > 0.6)
    gain = float(np.clip(B[good].std() / max(A[good].std(), 1e-9), 0.2, 5.0))
    quiet = (np.sqrt(np.maximum(va, 0)) * gain < QUIET) & (np.sqrt(np.maximum(vb, 0)) < QUIET)
    clear = use & (quiet | (c > SAME))
    write(d / "masks.tif", np.stack([water, clear, use], -1).astype(np.uint8) * 255, b)
    rows = []
    curv = S.curvature(tt * gain, water, px)
    drop = [tuple(v) for v in s.get("not_marks", [])]
    for kind, sign in (("dark", 1), ("pale", -1)):
        for v in S.real_marks(curv, np.exp(tt), water, clear, px, sign):
            if not any(math.hypot(v[0] - i, v[1] - j) * px < 5 for i, j in drop):
                rows.append([kind, int(v[0]), int(v[1]), v[2], round(v[3], 4)])
    with open(d / "marks.csv", "w", newline="") as f:
        cw = csv.writer(f, lineterminator="\n")
        cw.writerow(["kind", "row", "col", "width_m", "contrast"])
        cw.writerows(rows)
    meta = {**s, "px_m": round(px, 5), "gain": round(gain, 4), "dark": dark, "water_share": round(float(water.mean()), 3),
            "clear_share_of_water": round(float(clear.sum() / max(water.sum(), 1)), 3), "bounds_3857": list(b)}
    (d / "site.json").write_text(json.dumps(meta, indent=1) + "\n")
    return {k: meta[k] for k in ("id", "gain", "water_share", "clear_share_of_water")} | {
        "dark": sum(r[0] == "dark" for r in rows), "pale": sum(r[0] == "pale" for r in rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["truth", "finish", "inputs"])
    ap.add_argument("list")
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    os.nice(10)
    rows, out = json.loads(Path(a.list).read_text()), Path(a.out)
    if a.step == "truth":
        with ProcessPoolExecutor(a.workers) as ex:
            res = list(ex.map(site_job, [(s, a.out) for s in rows]))
        (out / "truth.json").write_text(json.dumps(res, indent=1) + "\n")
        for r in res:
            print(r["id"], r["src"], r["lonlat"], r["shift_m_3857"], r["register_dx_dy_peak"], r["valid"])
    elif a.step == "finish":
        with ProcessPoolExecutor(a.workers) as ex:
            for r in ex.map(finish, [(s, a.out) for s in rows]):
                print(r)
    else:
        for r in rows:
            print(r["id"], area(r, out, a.workers), flush=True)


if __name__ == "__main__":
    main()
