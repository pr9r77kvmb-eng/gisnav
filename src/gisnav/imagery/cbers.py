"""CBERS-4A 2 m pictures as a small layer of its own over Bahamas banks (decision 0068): one optional layer.

  imagery-cbers   z16 only   Sentinel-2 colour x the fine detail of real black-and-white pictures (INPE, CC BY 4.0)

Drawn above imagery-composite and below OrbView-3 and NOAA. A picture only: it feeds no depth, no coral mark and no
route (tests/test_cbers.py). Built: Acklins bight
(taken 2025-03-07 and 2025-03-12). Tried and left out by the spot check: the shallows by Grand Bahama (2020-11-18) and the
Exuma bank (2025-11-05); rules.cbers_areas in regions.yaml holds the choice. Scene names are INPE's: for 2020 and March 2025
they carry the next day, when INPE received the data.

Input: rows of INPE's scenes in data/raw/inpe-cbers4a/<scene>_BAND0 (2 m, 0.45-0.90 um) and _BAND4 (8 m, near infrared),
read by scripts/oneoff/imagery_cbers_2026_12_27/fetch.py; the tiles lie where INPE filed them.

1. Place (`fit`): filed position = true position + a polynomial, fitted to the shift of water windows against the
   Sentinel-2 medians (imagery-s2), waves of 12 to 60 m. The strip of 2020 is filed about 120 km too far east and
   21 km too far south; its start values were found in #1167. Held-out windows give the error.
2. Mask (`cloud`, `shadow`): cloud is brighter in the near infrared than Sentinel-2's median allows; shadow is darker
   than the bottom explains.
3. Detail (`detail`): waves of about 4 to 16 m of log brightness, times the local contrast ratio Sentinel-2 / picture at 20
   to 60 m, times trust: 0 where the two pictures' 20 to 60 m patterns agree less than RMIN, 1 from RMIN + 0.3 up.
4. Two dates (`both`): where both are clear, the smaller of the two details where they have the same sign, else none.
5. Colour is Sentinel-2's. Alpha: the area with trust over TRUST_MIN, fading over EDGE_M at its rim.

The numbers of step 2 and 3 are the trial's, chosen there (#1167) and not tuned again.

    python -m gisnav.imagery.cbers fit [scene ...]
    python -m gisnav.imagery.cbers build --workers 3     # tiles in data/work, then packs/bahamas/tiles and manifest part
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import os
import pickle
import sys
import time
from pathlib import Path

import numpy as np

from .. import paths
from . import tiles as T
from . import water as W

REGION = "bahamas"
LAYER = "imagery-cbers"
SOURCE_ID = "inpe-cbers4a-wpm"
ATTRIBUTION = ("Imagery: CBERS-4A, INPE (Brazil), CC BY 4.0, changed: coloured from Sentinel-2; "
               "contains modified Copernicus Sentinel data 2024-2026")
CRS = 32618                      # both the filed and the true positions are written in UTM 18 N
# start: filed minus true position (m): constant, per 100 km east of 200 km, per 100 km north of 2,900 km
# The strip of 2020: found from the coast in #1167, then fitted in the infrared band to coasts and banks (#1178: 219 and 135
# windows of 4 km, 1.7 and 1.4 m median). Six rows: 1, x, y, x*x, x*y, y*y.
START_080 = [[119920.2, -18866.1], [-1002.1, 5798.4], [183.0, -1396.9], [3057.5, -514.7], [-1489.0, 235.7], [196.9, 21.2]]
START_079 = [[119922.4, -18841.7], [-1023.8, 5795.6], [184.8, -1406.5], [3095.9, -543.9], [-1433.5, 207.4], [192.6, -6.4]]
SCENES = {
    "20250313_250_085": {"area": "acklins", "date": "2025-03-12", "start": [[45, -60], [0, 0], [0, 0]]},
    "20250308_251_085": {"area": "acklins", "date": "2025-03-07", "start": [[45, -60], [0, 0], [0, 0]]},
    "20250313_250_084": {"area": "acklins", "date": "2025-03-12", "start": [[45, -60], [0, 0], [0, 0]]},
    "20201119_255_080": {"area": "grand-bahama", "date": "2020-11-18", "start": START_080},
    "20201119_255_079": {"area": "grand-bahama", "date": "2020-11-18", "start": START_079},
    "20251105_253_083": {"area": "exuma", "date": "2025-11-05", "start": [[45, -60], [0, 0], [0, 0]]},
}
# lon/lat boxes the layer may draw in, per area
AREAS = {"acklins": (-74.50, 22.05, -73.78, 22.80), "grand-bahama": (-78.95, 26.40, -77.45, 27.36),
         "exuma": (-76.80, 23.20, -75.55, 24.30)}
Z, BLOCK_Z = 16, 12
PRE_M, HP_M, STAT_M = 1.5, 6.0, 45.0          # sigma: grain filter, high pass, window of the local agreement
RMIN, GAIN_CAP, RATIO = 0.3, 4.0, (0.6, 1.8)
TRUST_MIN, REGION_M, EDGE_M, MIN_HA = 0.25, 60.0, 50.0, 10.0
NIR_SLOPE = 0.11                              # counts per 0.0001 of reflectance; over land and water 0.09 to 0.105 in four scenes
WATER_NDWI = 0.1                              # as the trial: Sentinel-2 (green - NIR) / (green + NIR), below it is land
F = 4                                         # masks and local statistics on every 4th pixel, about 9 m
MARGIN = 100 * F                              # px round a block, about 900 m


def workdir() -> Path:
    return paths.work(REGION, "imagery-cbers")


def raw(scene: str, band: str) -> Path:
    return paths.raw("inpe-cbers4a") / f"{scene}_{band}"


# ---------------------------------------------------------------- numerics (pure; tests/test_cbers.py)

def gauss(a, s):
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(np.asarray(a, np.float32), s, truncate=3)


def fill(a, ok, sig=8.0):
    """a, with the pixels outside ok replaced by the blurred ground at the nearest pixel inside: a mask's rim is no edge."""
    from scipy.ndimage import distance_transform_edt
    if ok.all() or not ok.any():
        return a.astype(np.float32)
    low = gauss(np.where(ok, a, 0), sig) / np.maximum(gauss(ok, sig), 1e-3)
    i, j = distance_transform_edt(~ok, return_distances=False, return_indices=True)
    return np.where(ok, a, low[i, j]).astype(np.float32)


def band(a, ok, lo, hi, px):
    """The waves of a between lo and hi metres, 0 outside ok."""
    f = fill(a, ok)
    return np.where(ok, gauss(f, 0.187 * lo / px) - gauss(f, 0.187 * hi / px), 0)


def lmean(a, ok, s):
    return gauss(np.where(ok, a, 0), s) / np.maximum(gauss(ok, s), 1e-3)


def tone(rgb):
    """Log brightness of an 8-bit picture."""
    return np.log(rgb[..., :3].astype(np.float32).mean(-1) + 10.0)


def down(a, f=F):
    h, w = a.shape[0] // f, a.shape[1] // f
    return a[:h * f, :w * f].astype(np.float32).reshape(h, f, w, f).mean((1, 3))


def up(a, f=F):
    from scipy.ndimage import zoom
    return zoom(a.astype(np.float32), f, order=1, grid_mode=True, mode="nearest")


def detail(tp, ts, use, px, gate=True):
    """(detail, trust on the F grid). tp: log counts of the 2 m picture; ts: tone of Sentinel-2; use: clear water.
    gate=False: trust everything (the controls of the spot check only)."""
    n = down(use)
    u, p = n > 0.5, F * px
    a = np.where(u, down(np.where(use, tp, 0)) / np.maximum(n, 0.01), 0)
    b = np.where(u, down(np.where(use, ts, 0)) / np.maximum(n, 0.01), 0)
    if not u.any():
        return np.zeros(tp.shape, np.float32), np.zeros(u.shape, np.float32)
    x, y = band(a, u, 20, 60, p), band(b, u, 20, 60, p)
    va, vb, vab = (lmean(z, u, STAT_M / p) for z in (x * x, y * y, x * y))
    r = vab / np.sqrt(np.maximum(va * vb, 1e-12))
    g = np.clip(np.sqrt(np.maximum(vb, 0) / np.maximum(va, 1e-9)), 0, GAIN_CAP)
    trust = np.clip((r - RMIN) / 0.3, 0, 1) * np.clip(gauss(u, 10 / p) * 2 - 1, 0, 1)
    trust = trust if gate else np.ones_like(trust)
    f = np.where(use, tp, up(lmean(a, u, 15 / p))).astype(np.float32)
    return up(g * trust) * (gauss(f, PRE_M / px) - gauss(f, HP_M / px)), trust


def both(d1, d2):
    """Only what two dates show: the smaller detail where both have the same sign, else none."""
    return np.where(d1 * d2 > 0, np.sign(d1) * np.minimum(np.abs(d1), np.abs(d2)), 0).astype(np.float32)


def colour(rgb, d):
    ratio = np.clip(np.exp(d), *RATIO)
    return np.clip(np.rint((rgb[..., :3].astype(np.float32) + 10) * ratio[..., None] - 10), 0, 255).astype(np.uint8)


def alpha(trust, px_f):
    """0..1 on the F grid: whole areas with trust (over MIN_HA), fading over EDGE_M at the rim; no speckle, no pin holes."""
    from scipy.ndimage import distance_transform_edt, label
    m = gauss(trust > TRUST_MIN, REGION_M / 2 / px_f) > 0.5
    lab, n = label(m)
    if not n:
        return np.zeros(m.shape, np.float32)
    ha = np.bincount(lab.ravel()) * px_f ** 2 / 1e4
    rim = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])          # may go on in the next block: keep
    ok = ha >= MIN_HA
    ok[rim] = True
    ok[0] = False
    m = ok[lab]
    return np.clip(distance_transform_edt(m) * px_f / EDGE_M, 0, 1).astype(np.float32)


def cloud(nir, ref, water, px, slope):
    """Brighter in the near infrared than Sentinel-2's median allows, against the clear water within about 1 km.
    nir: counts; ref: Sentinel-2 B08 (reflectance x 10000); slope: counts per ref unit; all on one grid of px metres."""
    from scipy.ndimage import binary_opening, percentile_filter
    ok = water & (nir > 0) & (ref > 0)
    if not ok.any():
        return np.zeros(nir.shape, bool)
    over = np.maximum(ref - 60, 0) * slope
    e = np.where(ok, nir - over, np.nan)
    q = max(1, int(round(140 / px)))
    h, w = e.shape[0] // q, e.shape[1] // q
    b = e[:h * q, :w * q].reshape(h, q, w, q).transpose(0, 2, 1, 3).reshape(h, w, -1)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            c = np.nanpercentile(b, 20, axis=-1)
    fb = float(np.nanpercentile(e, 20))
    base = np.minimum(percentile_filter(np.where(np.isfinite(c), c, fb), 20, size=13, mode="nearest"), fb + 14)
    from scipy.ndimage import map_coordinates
    i, j = np.mgrid[0:e.shape[0], 0:e.shape[1]].astype(np.float32)
    lim = map_coordinates(base.astype(np.float32), [(i + 0.5) / q - 0.5, (j + 0.5) / q - 0.5], order=1, mode="nearest") + 14 + over
    return binary_opening((nir > lim) & (nir > 0), iterations=1)


def shadow(tp, ts, use, px):
    """Darker than the bottom seen by Sentinel-2 explains, against the kilometre round it."""
    k = 500 / px
    mt, mz = lmean(tp, use, k), lmean(ts, use, k)
    s = np.clip((lmean(tp * ts, use, k) - mt * mz) / np.maximum(lmean(ts * ts, use, k) - mz * mz, 1e-4), 0, 1.2)
    d = tp - mt - s * (ts - mz)
    sd = np.sqrt(np.maximum(lmean(d * d, use, k), 0))
    return use & (gauss(np.where(use, d, 0), 15 / px) < -np.maximum(0.12, 1.5 * sd))


# ---------------------------------------------------------------- place



def terms(e, n, deg):
    x, y = (np.asarray(e, float) - 2e5) / 1e5, (np.asarray(n, float) - 29e5) / 1e5
    t = [np.ones_like(x), x, y] + ([x * x, x * y, y * y] if deg == 2 else [])
    return np.stack(t, -1)


def filed(model, e, n):
    c = np.asarray(model, float)
    d = terms(e, n, 2 if len(c) == 6 else 1) @ c
    return e + d[..., 0], n + d[..., 1]


def model(scene: str):
    f = workdir() / "geometry.json"
    d = json.loads(f.read_text()) if f.exists() else {}
    if scene in d:
        return d[scene]["model"]
    return SCENES[scene]["start"]


def nir_model(scene: str):
    """The infrared band's own place. In the strip of 2020 it lies about 50 m west of the 2 m band; there the start values are its fit."""
    st = SCENES[scene]["start"]
    return st if len(st) == 6 else model(scene)


_OPEN: dict = {}


def _source(scene, bnd):
    """One picture of the scene's row parts (GDAL VRT in memory)."""
    from osgeo import gdal
    gdal.UseExceptions()
    k = (scene, bnd, os.getpid())
    if k not in _OPEN:
        parts = sorted(str(p) for p in raw(scene, bnd).glob("r*.tif"))
        if not parts:
            return None
        _OPEN[k] = gdal.BuildVRT("", parts)
    return _OPEN[k]


def read(scene, bnd, to_utm, shape, mdl=None, order=1):
    """Counts of a scene on a grid of ours, float32, 0 = no picture. to_utm: (E, N) arrays on a coarse mesh laid evenly
    over the grid's pixel edges."""
    from scipy.ndimage import map_coordinates
    ds = _source(scene, bnd)
    out = np.zeros(shape, np.float32)
    if ds is None:
        return out
    fe, fn = filed((nir_model if bnd == "BAND4" else model)(scene) if mdl is None else mdl, *to_utm)
    g = ds.GetGeoTransform()
    c, r = (fe - g[0]) / g[1] - 0.5, (fn - g[3]) / g[5] - 0.5
    c0, r0 = max(0, int(c.min()) - 4), max(0, int(r.min()) - 4)
    c1, r1 = min(ds.RasterXSize, int(c.max()) + 5), min(ds.RasterYSize, int(r.max()) + 5)
    if c1 - c0 < 8 or r1 - r0 < 8:
        return out
    a = ds.ReadAsArray(c0, r0, c1 - c0, r1 - r0).astype(np.float32)
    m = c.shape[0] - 1
    i, j = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32)
    p = [(i + 0.5) / shape[0] * m, (j + 0.5) / shape[1] * m]
    q = [map_coordinates(v.astype(np.float64), p, order=1, mode="nearest") for v in (r - r0, c - c0)]
    v = map_coordinates(a, q, order=order, mode="constant", cval=0)
    if (a <= 0).any():                                         # no half values at the picture's rim
        v[map_coordinates((a > 0).astype(np.float32), q, order=1, mode="constant", cval=0) < 0.999] = 0
    return v


def mesh3857(b, n=17):
    from pyproj import Transformer
    gx, gy = np.meshgrid(np.linspace(b[0], b[2], n), np.linspace(b[3], b[1], n))
    return Transformer.from_crs(3857, CRS, always_xy=True).transform(gx, gy)


def _s2(bounds, w, h, srs):
    """Sentinel-2 picture (imagery-s2's medians), RGBA, on any grid."""
    import shapely
    from osgeo import gdal
    from rasterio.warp import transform_bounds
    from . import orbview3 as O
    gdal.UseExceptions()
    bb = shapely.box(*(bounds if srs == 3857 else transform_bounds(srs, 3857, *bounds)))
    src = [str(f) for f, e in O._medians() if e.intersects(bb)]
    if not src:
        return np.zeros((h, w, 4), np.uint8)
    ds = gdal.Warp("", src, format="MEM", dstSRS=f"EPSG:{srs}", outputBounds=bounds, width=w, height=h,
                   resampleAlg="cubic", srcAlpha=True, dstAlpha=True)
    return np.moveaxis(ds.ReadAsArray(), 0, -1)


_REFL: dict = {}


def s2_bands(bounds, w, h, srs=3857):
    """Green and near-infrared medians (reflectance x 10000) on a grid: 10 m where the project has them, else
    20 m; 0 = none."""
    import rasterio
    import shapely
    from osgeo import gdal
    from rasterio.warp import transform_bounds
    from ..sdb import refl
    gdal.UseExceptions()
    if not _REFL:
        for m in (20, 10):                                                   # gdal draws later files on top: 10 m wins
            _REFL[m] = []
            for f in sorted(refl.workdir(m).glob("*.tif"), reverse=True):
                if not f.stem.endswith(".tmp"):
                    with rasterio.open(f) as d:
                        _REFL[m].append((str(f), shapely.box(*transform_bounds(d.crs, 3857, *d.bounds, densify_pts=21))))
    bb = shapely.box(*(bounds if srs == 3857 else transform_bounds(srs, 3857, *bounds)))
    out = np.zeros((2, h, w), np.float32)
    for m in (20, 10):
        src = [f for f, e in _REFL[m] if e.intersects(bb)]
        if src:
            a = gdal.Warp("", src, format="MEM", dstSRS=f"EPSG:{srs}", outputBounds=bounds, width=w, height=h,
                          resampleAlg="bilinear", srcNodata=0, dstNodata=0, srcBands=[2, 4]).ReadAsArray().astype(np.float32)
            ok = (a > 0).all(0)
            out[:, ok] = a[:, ok]
    return out


def match(a, use, b, m, ex):
    """(dx, dy, r, next r): how far a (inside use) must move right and down to lie best on b, up to m px; masked
    correlation, sub-pixel; next r = the best match more than ex px away."""
    n = (a.shape[0] + m, a.shape[1] + m)
    f = np.where(use, a, 0)
    q = np.conj(np.fft.rfft2(f, n))
    c = np.fft.irfft2(np.fft.rfft2(b, n) * q, n)
    e = np.fft.irfft2(np.fft.rfft2(b * b, n) * np.conj(np.fft.rfft2(use.astype(np.float32), n)), n)
    c = c / np.sqrt(np.maximum(e, 1e-3 * e.max()) * max((f ** 2).sum(), 1e-12))
    c = np.roll(c, (m, m), (0, 1))[:2 * m + 1, :2 * m + 1]
    iy, ix = np.unravel_index(c.argmax(), c.shape)
    p, o = float(c[iy, ix]), c.copy()
    o[max(0, iy - ex):iy + ex + 1, max(0, ix - ex):ix + ex + 1] = -1
    if not (0 < iy < 2 * m and 0 < ix < 2 * m):
        return 0.0, 0.0, 0.0, 1.0

    def v(l, r):
        d = l - 2 * p + r
        return 0.5 * (l - r) / d if d else 0.0
    return ix - m + v(c[iy, ix - 1], c[iy, ix + 1]), iy - m + v(c[iy - 1, ix], c[iy + 1, ix]), p, float(o.max())


def _window(job):
    """One window of the fit: (E, N, east, north, r, next r) in metres, or None."""
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    import shapely
    scene, bnd, mdl, e, n, size, px, m, waves, water = job
    b = (e, n, e + size * px, n + size * px)
    ge, gn = np.meshgrid(np.linspace(b[0], b[2], 5), np.linspace(b[3], b[1], 5))
    if bnd == "BAND4":                                        # infrared: coasts, land and clouds; the infrared of Sentinel-2
        k = max(1, int(px // 8))
        p, s = down(read(scene, bnd, (ge, gn), (size * k, size * k), mdl), k), s2_bands(b, size, size, CRS)[1]
        use, ok = p > 0, s > 0
        if use.mean() < 0.3 or ok.mean() < 0.3:
            return None
        lo = np.percentile(p[use], 5)
        use &= p < lo * 5                                     # not the bright cloud
        s = np.log(np.maximum(s, 100))
        if use.mean() < 0.3 or s[ok].std() < 0.25:
            return None
    else:
        g = shapely.from_wkb(water)
        wat = rasterize([(g, 1)], out_shape=(size, size), transform=from_bounds(*b, size, size), dtype="uint8").astype(bool)
        k = int(px // 2)                                      # the 2 m picture averaged to the window's pixel
        p = down(read(scene, bnd, (ge, gn), (size * k, size * k), mdl), k)
        nir = read(scene, "BAND4", (ge, gn), (size, size), nir_model(scene) if len(SCENES[scene]["start"]) == 6 else mdl)
        use = wat & (p > 0) & (nir > 0)
        if use.mean() < 0.2:
            return None
        from scipy.ndimage import maximum_filter
        use &= ~maximum_filter(gauss(nir, 8 / px) > np.percentile(nir[use], 20) + 14, int(2 * round(24 / px)) + 1)
        s = _s2(b, size, size, CRS)
        ok = wat & (s[..., 3] == 255)
        if ok.mean() < 0.2 or use.mean() < 0.2:
            return None
        s = tone(s)
    x, y = band(np.log(np.maximum(p, 1)), use, *waves, px), band(s, ok, *waves, px)
    dx, dy, r, o = match(np.clip(x, -4 * x[use].std(), 4 * x[use].std()), use, y, m, max(3, m // 4))
    return e + size * px / 2, n + size * px / 2, dx * px, -dy * px, r, o


def water32618(area):
    """The imagery water (decision 0021) of an area, in UTM 18."""
    import geopandas as gpd
    import shapely
    from . import bahamas as B
    g = B.masks(cache_only=True)["s2"].intersection(shapely.box(*AREAS[area]))
    return gpd.GeoSeries([g], crs=4326).to_crs(CRS).iloc[0]


def fit(scene, log=print, workers=3, stages=None) -> dict:
    """Fit the polynomial and store it in geometry.json with its error on windows it did not see."""
    import shapely
    t0 = time.time()
    area = SCENES[scene]["area"]
    wat = water32618(area)
    f = raw(scene, "BAND0") / "source.json"
    src = json.loads((f if f.exists() else raw(scene, "BAND4") / "source.json").read_text())
    mdl = SCENES[scene]["start"]
    dE, dN = mdl[0]
    box = shapely.box(src["x0"] - dE, src["y0"] - src["rows"][1] * src["px"] - dN,
                      src["x0"] + src["W"] * src["px"] - dE, src["y0"] - src["rows"][0] * src["px"] - dN)
    g = shapely.intersection(wat, box)
    # (band, pixel m, window px, search px, waves m, degree)
    coarse = [("BAND0", 8.0, 384, 24, (30, 200), 1)] if len(mdl) == 3 else [("BAND0", 8.0, 384, 30, (30, 200), 1)]
    stages = stages or coarse + [("BAND0", 4.0, 512, 12, (12, 60), 2), ("BAND0", 4.0, 512, 8, (12, 60), 2)]
    out = {"windows": []}
    with cf.ProcessPoolExecutor(workers) as ex:
        for i, (bnd, px, size, m, waves, deg) in enumerate(stages):
            st = size * px / (2 if i == len(stages) - 1 or bnd == "BAND4" else 1)      # windows overlap by half at the end
            x0, y0, x1, y1 = g.bounds
            jobs = []
            for e in np.arange(x0 - st / 2, x1, st):
                for n in np.arange(y0 - st / 2, y1, st):
                    c = shapely.intersection(g, shapely.box(e, n, e + size * px, n + size * px))
                    if c.area > (0.02 if bnd == "BAND4" else 0.3) * (size * px) ** 2:
                        jobs.append((scene, bnd, mdl, float(e), float(n), size, px, m, waves, shapely.to_wkb(c)))
            pts = np.array([r for r in ex.map(_window, jobs, chunksize=4) if r and r[4] > 0.25 and r[4] > 1.5 * r[5]])
            row = {"band": bnd, "px": px, "tried": len(jobs), "matched": len(pts)}
            if len(pts) < 8:
                log(scene, row, "too few windows: stage left out")
                out["windows"].append(row)
                continue
            d = 2 if deg == 2 and len(pts) >= 40 else 1 if len(pts) >= 15 else 0

            # the picture must move by (dx, dy): what lies at true + shift now was read at filed(true): refit filed(true + shift)
            fe, fn = filed(mdl, pts[:, 0], pts[:, 1])
            tr = pts[:, :2] + pts[:, 2:4]
            base = np.vstack([mdl, np.zeros((6 - len(mdl), 2))])
            want = np.stack([fe, fn], -1) - tr - terms(tr[:, 0], tr[:, 1], 2) @ base     # what the model so far leaves

            def solve(k):
                X = terms(tr[:, 0], tr[:, 1], max(d, 1))[:, :1 if d == 0 else None]
                k = k.copy()
                for _ in range(8):
                    c = np.linalg.lstsq(X[k], want[k], rcond=None)[0]
                    err = np.hypot(*(X @ c - want).T)
                    lim = max(3.0, 2.5 * np.median(err[k]))
                    k = k & (err < lim)
                return c, err, k
            every = np.ones(len(pts), bool)
            c, err, k = solve(every)
            half = np.arange(len(pts)) % 2 == 0
            _, eh, _ = solve(half)
            row |= {"degree": d, "used": int(k.sum()), "moved_mean_m": np.round(pts[k, 2:4].mean(0), 1).tolist(),
                    "left_median_m": round(float(np.median(err[k])), 2), "left_p90_m": round(float(np.percentile(err[k], 90)), 2),
                    "unseen_median_m": round(float(np.median(eh[~half])), 2), "match": round(float(np.median(pts[k, 4])), 2)}
            mdl = (base + np.vstack([c, np.zeros((6 - len(c), 2))])).tolist()
            out["windows"].append(row)
            log(scene, row)
            np.save(workdir() / f"fit-{scene}.npy", np.c_[pts, err, k])
    out |= {"model": mdl, "seconds": round(time.time() - t0)}
    f = workdir() / "geometry.json"
    d = json.loads(f.read_text()) if f.exists() else {}
    d[scene] = out
    f.write_text(json.dumps(d, indent=1))
    return out


# ---------------------------------------------------------------- one block

def scenes_of(area):
    return [s for s, v in SCENES.items() if v["area"] == area and raw(s, "BAND0").exists() and s in _geometry()]


def _geometry():
    f = workdir() / "geometry.json"
    return json.loads(f.read_text()) if f.exists() else {}


def date(scene, b, shape, rgb, ts, wat, nirref, px):
    """One picture on the block: its log counts, clear water and what was masked."""
    from scipy.ndimage import maximum_filter
    m = mesh3857(b)
    pan = read(scene, "BAND0", m, shape)
    if not (pan > 0).any():
        return None
    p = F * px
    nir = read(scene, "BAND4", m, (shape[0] // F, shape[1] // F))
    w4 = down(wat) > 0.5
    c = cloud(nir, nirref, w4, p, NIR_SLOPE)
    c = gauss(maximum_filter(c, 2 * int(round(25 / p)) + 1), 1) > 0.3
    use = wat & (pan > 0) & (nir > 0).repeat(F, 0).repeat(F, 1) & ~c.repeat(F, 0).repeat(F, 1)
    tp = np.log(np.maximum(pan, 1))
    n = down(use)
    u = n > 0.5
    a, z = (np.where(u, down(np.where(use, t, 0)) / np.maximum(n, 0.01), 0) for t in (tp, ts))
    s = maximum_filter(shadow(a, z, u, p), 3)
    return {"tp": tp, "use": use & ~s.repeat(F, 0).repeat(F, 1), "cloud": c, "shadow": s, "pan": pan}


def render(area, x, y, one_date=True, full=False):
    """(rgba, stats) of z12 block (x, y); None where nothing is drawn. one_date: water with only one clear date too."""
    b0 = T.tile_bounds_3857(BLOCK_Z, x, y)
    n0 = 256 << (Z - BLOCK_Z)
    r = (b0[2] - b0[0]) / n0
    n = n0 + 2 * MARGIN
    b = (b0[0] - MARGIN * r, b0[1] - MARGIN * r, b0[2] + MARGIN * r, b0[3] + MARGIN * r)
    px = r * math.cos(math.radians(T.tile_lonlat_bbox(BLOCK_Z, x, y)[1]))
    from . import orbview3 as O
    wat = O._water(b, (n, n))
    if not wat.any():
        return None, {}
    s2 = _s2(b, n, n, 3857)
    green, nr = s2_bands(b, n // F, n // F)
    land = (green - nr) / np.maximum(green + nr, 1) < WATER_NDWI
    from scipy.ndimage import binary_dilation
    wat &= (s2[..., 3] == 255) & ~binary_dilation(land).repeat(F, 0).repeat(F, 1)
    ts = tone(s2)
    dates = {}
    for s in scenes_of(area):
        d = date(s, b, (n, n), s2, ts, wat, nr, px)
        if d is None or not d["use"].any():
            continue
        d["d"], d["trust"] = detail(d["tp"], ts, d["use"], px)
        k = SCENES[s]["date"]
        if k in dates:                                          # two scenes of one pass: the second fills the first's gaps
            o = dates[k]
            f = ~o["use"] & d["use"]
            o["d"], o["use"], o["pan"] = np.where(f, d["d"], o["d"]), o["use"] | d["use"], np.where(f, d["pan"], o["pan"])
            o["trust"] = np.maximum(o["trust"], d["trust"])
            o["cloud"] = o["cloud"] & d["cloud"]
        else:
            dates[k] = d
    if not dates:
        return None, {}
    v = list(dates.values())
    u4 = [down(d["use"]) > 0.5 for d in v]
    if len(v) == 1:
        two = np.zeros_like(u4[0])
        dd, tr = v[0]["d"], v[0]["trust"]
    else:
        two = u4[0] & u4[1]
        t2 = up(gauss(two, 10 / (F * px)))
        dd = t2 * both(v[0]["d"], v[1]["d"]) + (1 - t2) * np.where(v[0]["use"], v[0]["d"], np.where(v[1]["use"], v[1]["d"], 0))
        tr = np.where(two, np.minimum(v[0]["trust"], v[1]["trust"]), np.maximum(v[0]["trust"] * u4[0], v[1]["trust"] * u4[1]))
    if not one_date:
        tr = np.where(two, tr, 0)
    al = alpha(tr, F * px)
    c = np.s_[MARGIN:MARGIN + n0, MARGIN:MARGIN + n0]
    c4 = np.s_[MARGIN // F:(MARGIN + n0) // F, MARGIN // F:(MARGIN + n0) // F]
    out = np.dstack([colour(s2, dd)[c], np.rint(np.clip(up(al), 0, 1)[c] * wat[c] * 255).astype(np.uint8)])
    km = (F * px) ** 2 / 1e6
    clear = np.logical_or.reduce(u4)
    st = {"area": area, "x": x, "y": y, "water_km2": round(float((down(wat)[c4] > 0.5).sum()) * km, 3),
          "picture_km2": round(float(((down(np.logical_or.reduce([d["pan"] > 0 for d in v]) & wat)[c4] > 0.5)).sum()) * km, 3),
          "clear_km2": round(float(clear[c4].sum()) * km, 3), "two_dates_clear_km2": round(float(two[c4].sum()) * km, 3),
          "drawn_km2": round(float(al[c4].sum()) * km, 3), "drawn_two_dates_km2": round(float((al * two)[c4].sum()) * km, 3)}
    if full:
        return out, st | {"two": two[c4], "wat": wat[c], "dates": {k: {q: d[q][c4 if d[q].shape[0] == n // F else c] for q in
                          ("pan", "use", "cloud", "shadow", "trust", "d")} for k, d in dates.items()}, "s2": s2[c]}
    return (out if out[..., 3].any() else None), st


# ---------------------------------------------------------------- build

def blocks(area):
    """z12 blocks with imagery water under one of the area's pictures."""
    import shapely
    from . import bahamas as B
    return W.blocks(B.masks(cache_only=True)["s2"].intersection(shapely.box(*AREAS[area])), BLOCK_Z)


def _job(a):
    """Tiles, numbers and the alpha of one block; kept in data/work under a key of the code and the geometry."""
    area, x, y, one_date, key = a
    f = workdir() / "blocks" / key / f"{area}-{'one' if one_date else 'two'}-{x}-{y}.pkl"
    if f.exists():
        return pickle.loads(f.read_bytes())
    arr, st = render(area, x, y, one_date, full=True)
    two = st.pop("two", None)
    st.pop("dates", None), st.pop("s2", None), st.pop("wat", None)
    blobs, al = {}, None
    if arr is not None:
        lv = T.cut_tiles(arr, x << (Z - BLOCK_Z), y << (Z - BLOCK_Z))
        blobs = {(Z, tx, ty): W.encode(t, W.QUALITY) for (tx, ty), t in lv.items()}
        al = (down(arr[..., 3]).astype(np.uint8), two)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f".{os.getpid()}")
    tmp.write_bytes(pickle.dumps((blobs, st, al)))
    tmp.rename(f)
    return blobs, st, al


def key(area) -> str:
    g = json.dumps({s: v["model"] for s, v in sorted(_geometry().items()) if SCENES[s]["area"] == area})
    t = Path(__file__).read_text(encoding="utf-8").split("# " + "-" * 64 + " build")[0]
    return hashlib.sha256((g + t).encode()).hexdigest()[:12]


def source_entry(scenes):
    days = sorted({SCENES[s]["date"] for s in scenes})
    return {"id": SOURCE_ID, "name": "CBERS-4A WPM, 2 m panchromatic, level 2 digital numbers, INPE (Brazil)",
            "url": "https://data.inpe.br/bdc/stac/v1/collections/CB4A-WPM-L2-DN-1",
            "licence": f"CC BY 4.0. Credit: {ATTRIBUTION}", "edition": f"{len(scenes)} scenes, {days[0]} to {days[-1]}",
            "edition_date": days[-1], "retrieved": "2026-12-27"}


def layer_entry(rep, bounds, scenes):
    names = {"acklins": "Acklins bight", "grand-bahama": "the shallows by Grand Bahama", "exuma": "the Exuma bank"}
    what = "; ".join(f"{names[a]} ({', '.join(sorted({SCENES[s]['date'] for s in scenes_of(a)}))}, {v['drawn_km2']:,.0f} km2)"
                     for a, v in rep["areas"].items())
    return {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "raster", "encoding": "webp", "minzoom": Z, "maxzoom": Z,
            "bounds": bounds, "sources": [SOURCE_ID, "sentinel-2"], "optional": True,
            "description": f"Real 2 m pictures of CBERS-4A over shallow water, coloured from Sentinel-2: {what}. WebP q{W.QUALITY}, z{Z} only. "
                           "Drawn only where the picture's 20 to 60 m pattern agrees with Sentinel-2; edges fade over 50 m.",
            "notes": "A picture only: feeds no depth, coral mark or route (decision 0068). Where two dates are clear (part of Acklins) "
                     f"only what both show is drawn: {rep['areas'].get('acklins', {}).get('drawn_two_dates_km2', 0):,.0f} km2."}


def build(plan, log=print, workers=3, out=None) -> dict:
    """plan: {area: one_date (bool)}. Writes the PMTiles (default: the pack's tiles folder) and the manifest part."""
    import shapely
    t0 = time.time()
    out = out or paths.pack(REGION) / "tiles" / f"{LAYER}.pmtiles"
    jobs = [(a, x, y, o, key(a)) for a, o in plan.items() for x, y in blocks(a)]
    blobs, rows = {}, []
    with cf.ProcessPoolExecutor(workers) as ex:
        for i, (b, st, _) in enumerate(ex.map(_job, jobs)):
            twice = blobs.keys() & b.keys()
            if twice:
                raise RuntimeError(f"two areas draw tile {sorted(twice)[0]}")
            blobs.update(b)
            if st:
                rows.append(st | {"bytes": sum(map(len, b.values())), "tiles": len(b)})
            if i % 10 == 0:
                log(f"  {LAYER}: block {i + 1}/{len(jobs)}, {len(blobs):,} tiles, {time.time() - t0:.0f} s")
    if not blobs:
        raise RuntimeError(f"{LAYER}: no tiles")
    ll = [T.tile_lonlat_bbox(*k) for k in blobs]
    bounds = [round(v, 6) for v in shapely.union_all([shapely.box(*b) for b in ll]).bounds]
    size = T.write_pmtiles(out, blobs, "WEBP", bounds, {"attribution": ATTRIBUTION, "name": LAYER,
                                                        "description": "CBERS-4A 2 m pictures, coloured from Sentinel-2"})
    keys = ("water_km2", "picture_km2", "clear_km2", "two_dates_clear_km2", "drawn_km2", "drawn_two_dates_km2", "bytes", "tiles")
    rep = {"areas": {a: {k: round(sum(r[k] for r in rows if r["area"] == a), 1) for k in keys} for a in plan},
           "bytes": size, "tiles": len(blobs), "seconds": round(time.time() - t0)}
    scenes = [s for a in plan for s in scenes_of(a)]
    from . import bahamas as B
    from . import s2
    part = {"layers": [layer_entry(rep, bounds, scenes)],
            "sources": [source_entry(scenes), s2.source_entry(s2.plan(cache_only=True, job=B.S2_JOB))]}
    (workdir() / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    (workdir() / "build-report.json").write_text(json.dumps(rep | {"blocks": rows}, indent=1), encoding="utf-8", newline="\n")
    log(json.dumps(rep, indent=1))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.imagery.cbers")
    ap.add_argument("step", choices=["fit", "build"])
    ap.add_argument("scenes", nargs="*")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args(argv)

    def log(*m):
        print(*m, flush=True)
    if a.step == "fit":
        for s in a.scenes or SCENES:
            fit(s, log, a.workers)
    else:
        from ..regions import get
        build(get(REGION).rules["cbers_areas"], log, a.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
