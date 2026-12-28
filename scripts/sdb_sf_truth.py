"""Independent depths for the South Florida satellite-depth check (docs/research/2026-12-28-sf-satellite-depths-check.md).

    python scripts/sdb_sf_truth.py datum      # MLLW in NAVD88 on a 0.04 degree lattice (NOAA VDatum web service, no account)
    python scripts/sdb_sf_truth.py laser      # NOAA NGS seabed laser surveys, 4 m overviews averaged to 20 m, holes kept
    python scripts/sdb_sf_truth.py cudem      # NCEI CUDEM at 20 m with its source class (laser, sonar)
    python scripts/sdb_sf_truth.py merge      # truth.npz: depth under MLLW and source per 20 m cell

Outputs in data/work/south-florida/sdb/truth/. All on one 20 m grid in UTM 17N that the 17R picture tiles share.
None of this is ever used in a fit.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import re
import sys
import threading
import time
import urllib.parse
import urllib.request

import numpy as np

from gisnav import fetch, paths

REGION, RES = "south-florida", 20
X0, Y1, NC, NR = 285000, 2925000, 16250, 11750      # west and north edge, cells
S3 = "https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/"
# newest first: a cell takes the first survey that measured it
SURVEYS = [("keys-2019", "dem/NGS_FL_Topobathy_PostIrma_MiamiToMarquesas_2019_9060/"),
           ("everglades-2024", "dem/NGS_Everglades_Topobathy_2024_14654/"),
           ("miami-2017", "dem/NGS_FL_Miami_DEM_Void_2017_8728/"),
           ("dry-tortugas-2015", "dem/FL_DryTortugas_NGS_DEM_2015_6212/")]
CUDEM = "dem/NCEI_ninth_Topobathy_2014_8483/FL/"
MIN_SHARE = 0.5                                      # of the 20 m cell measured
# CUDEM source map: titles that are seabed laser, and those that are sonar; everything else is left out
LASER = re.compile(r"topobathy lidar", re.I)
SONAR = re.compile(r"BAG surveys|Multibeam|Hydrographic surveys|hydrographic channel|Bathymetry collected in South Florida", re.I)
ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="5",
           CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif")


def out_dir():
    p = paths.work(REGION, "sdb") / "truth"
    p.mkdir(exist_ok=True)
    return p


def transform():
    from rasterio.transform import Affine
    return Affine(RES, 0, X0, 0, -RES, Y1)


def ls(prefix):
    tok, o = None, []
    while True:
        u = S3 + "?list-type=2&prefix=" + urllib.parse.quote(prefix) + ("&continuation-token=" + urllib.parse.quote(tok) if tok else "")
        x = urllib.request.urlopen(u, timeout=60).read().decode()
        o += [(k, t.strip("&quot;"), int(s)) for k, t, s in re.findall(r"<Key>([^<]*)</Key>.*?<ETag>([^<]*)</ETag>.*?<Size>(\d+)</Size>", x)]
        m = re.search(r"<NextContinuationToken>([^<]*)", x)
        if not m:
            return o
        tok = m.group(1)


def datum(log=print):
    """VDatum, NAVD88 0 m -> MLLW height: how high NAVD88 zero lies over MLLW, per lattice point near water."""
    import shapely
    from gisnav import sdb
    from gisnav.sdb import mask
    sdb.use(REGION)
    m = mask.load().buffer(0.03)
    shapely.prepare(m)
    pts = [(round(x, 3), round(y, 3)) for x in np.arange(-83.14, -79.99, 0.04) for y in np.arange(24.40, 26.37, 0.04)
           if shapely.contains_xy(m, x, y)]
    f = out_dir() / "vdatum.json"
    got = json.loads(f.read_text()) if f.exists() else {}
    lock = threading.Lock()

    def ask(p, frame):
        k = f"{p[0]},{p[1]},{frame}"
        if k in got:
            return
        u = ("https://vdatum.noaa.gov/vdatumweb/api/convert?" + urllib.parse.urlencode(dict(
            s_x=p[0], s_y=p[1], s_z=0, region="contiguous", s_h_frame="NAD83_2011", s_v_frame="NAVD88", s_v_unit="m",
            t_h_frame="NAD83_2011", t_v_frame=frame, t_v_unit="m")))
        for i in range(3):
            try:
                r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "offline-pipeline/0.1"}), timeout=60))
                break
            except urllib.error.HTTPError as e:     # outside the tide model: an answer, not a fault
                if e.code in (400, 412):
                    r = {}
                    break
                r = None
            except Exception:
                r = None
            time.sleep(5 * (i + 1))
        if r is None:
            return
        v = r.get("t_z")
        with lock:
            got[k] = float(v) if v is not None and float(v) > -900 else None
    with cf.ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda a: ask(*a), [(p, fr) for p in pts for fr in ("MLLW", "LMSL")]))
    f.write_text(json.dumps(got, indent=0))
    v = [x for k, x in got.items() if k.endswith("MLLW") and x is not None]
    log(f"datum: {len(pts)} points, {len(got)} answers, {len(v)} with MLLW, {min(v):.2f} to {max(v):.2f} m")


def bin_file(url, ovr, sums, cnt, lock, transformer=None):
    """Average one DEM's valid pixels into the 20 m cells they fall in. A file without that overview (small edge files) is
    averaged down to the same pixel size here."""
    import rasterio
    from rasterio.enums import Resampling
    f, parts = 2 ** (ovr + 1), []
    with rasterio.open("/vsicurl/" + url) as d:
        have, H, W, T, nd = len(d.overviews(1)) > ovr, d.height, d.width, d.transform, d.nodata
        if not have:
            full = d.read(1, out_shape=(max(1, H // f), max(1, W // f)), resampling=Resampling.average)
    ds = rasterio.open("/vsicurl/" + url, OVERVIEW_LEVEL=ovr) if have else None
    h_, w_ = (ds.height, ds.width) if have else full.shape
    ax, ey, n = T.a * W / w_, T.e * H / h_, 2500
    for r0 in range(0, h_, n):
        for c0 in range(0, w_, n):
            h, w = min(n, h_ - r0), min(n, w_ - c0)
            a = ds.read(1, window=((r0, r0 + h), (c0, c0 + w))) if have else full[r0:r0 + h, c0:c0 + w]
            ok = np.isfinite(a) & (a > -100) & (a < 100)
            if nd is not None:
                ok &= a != nd
            if not ok.any():
                continue
            r, c = np.nonzero(ok)
            x, y = T.c + (c + c0 + 0.5) * ax, T.f + (r + r0 + 0.5) * ey
            if transformer is not None:
                x, y = transformer.transform(x, y)
            i, j = np.floor((Y1 - y) / RES).astype(np.int64), np.floor((x - X0) / RES).astype(np.int64)
            k = (i >= 0) & (i < NR) & (j >= 0) & (j < NC)
            if not k.any():
                continue
            i0, i1, j0, j1 = i[k].min(), i[k].max() + 1, j[k].min(), j[k].max() + 1
            q = (i[k] - i0) * (j1 - j0) + j[k] - j0
            s = np.bincount(q, weights=a[r[k], c[k]], minlength=(i1 - i0) * (j1 - j0)).reshape(i1 - i0, j1 - j0)
            m = np.bincount(q, minlength=(i1 - i0) * (j1 - j0)).reshape(i1 - i0, j1 - j0)
            parts.append((i0, i1, j0, j1, s.astype(np.float32), m.astype(np.uint16)))
    if ds is not None:
        ds.close()
    with lock:                                       # added once the whole file is read, so a retry never counts twice
        for i0, i1, j0, j1, s, m in parts:
            sums[i0:i1, j0:j1] += s
            cnt[i0:i1, j0:j1] += m


def run_set(name, files, ovr, per_cell, log, transformer=None):
    f = out_dir() / f"{name}.npz"
    if f.exists():
        log(f"{name}: on disk")
        return
    sums, cnt, lock = np.zeros((NR, NC), np.float32), np.zeros((NR, NC), np.uint16), threading.Lock()
    bad = []

    def one(e):
        for i in range(3):
            try:
                import rasterio as rio
                with rio.Env(**ENV):
                    bin_file(S3 + e[0], ovr, sums, cnt, lock, transformer)
                return
            except Exception as x:
                log(f"  {e[0].split('/')[-1]}: attempt {i + 1}: {x}")
                time.sleep(10 * (i + 1))
        bad.append(e[0])
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(one, files))
    if bad:
        raise SystemExit(f"{name}: failed three times: {bad}")
    z = np.where(cnt >= MIN_SHARE * per_cell, sums / np.maximum(cnt, 1), np.nan).astype(np.float32)
    np.savez_compressed(f, z=z)
    (out_dir() / f"{name}-SOURCES.json").write_text(json.dumps({"base": S3, "overview": ovr, "files": files}, indent=0))
    fetch.log_download("noaa-ngs-topobathy" if "cudem" not in name else "ncei-cudem", S3 + files[0][0].rsplit("/", 1)[0], 0,
                       "vsicurl-window", REGION, f"sdb check {name}: {len(files)} files, overview reads")
    log(f"{name}: {len(files)} files, {np.isfinite(z).sum() * RES * RES / 1e6:,.0f} km2 measured")


def laser(log=print):
    for name, prefix in SURVEYS:
        run_set(name, [e for e in ls(prefix) if e[0].endswith(".tif")], 1, 25, log)


def cudem(log=print):
    """CUDEM heights at 20 m and the class of the source polygon each cell lies in (1, 3 seabed laser, 2 sonar, 0 other)."""
    import geopandas as gpd
    import pandas as pd
    import pyogrio
    from pyproj import Transformer
    from rasterio.features import rasterize
    meta = sorted((paths.raw("ncei-cudem") / "spatial-meta").glob("*.gpkg"))
    names = {m.name.replace("_sm.gpkg", ".tif") for m in meta}
    files = [e for e in ls(CUDEM) if e[0].split("/")[-1] in names]
    run_set("cudem", files, 0, (20 / 6.86) * (20 / 6.2), log, Transformer.from_crs(4269, 26917, always_xy=True))
    g = pd.concat([pyogrio.read_dataframe(m, columns=["Title"]) for m in meta]).to_crs(32617)
    # 3: the 2019 Keys survey itself. Where its own grid has a hole, CUDEM's value there is filled in, not measured
    g["cls"] = [3 if "Miami to Marquesas" in t else 1 if LASER.search(t) else 2 if SONAR.search(t) else 0 for t in g.Title]
    cls = np.zeros((NR, NC), np.uint8)
    for k in (0, 2, 1, 3):                            # polygons of one place do not overlap much; laser last
        s = g[g.cls == k]
        if len(s):
            m = rasterize(((q, 1) for q in s.geometry.values), out_shape=(NR, NC), transform=transform(), fill=0, dtype="uint8")
            cls[m > 0] = k
    np.savez_compressed(out_dir() / "cudem-class.npz", cls=cls)
    log({k: round(float((cls == k).sum()) * 4e-4, 1) for k in (1, 2, 3)}, sorted(set(g[g.cls > 0].Title)))


def mllw_grid():
    """How high NAVD88 zero lies over MLLW, on the 20 m grid (nearest VDatum points, inverse distance, 4 of them)."""
    from pyproj import Transformer
    from scipy.ndimage import zoom
    from scipy.spatial import cKDTree
    d = json.loads((out_dir() / "vdatum.json").read_text())
    p = np.array([[*map(float, k.split(",")[:2]), v] for k, v in d.items() if k.endswith("MLLW") and v is not None])
    x, y = Transformer.from_crs(4326, 32617, always_xy=True).transform(p[:, 0], p[:, 1])
    st = 50                                          # 1 km lattice
    gx, gy = X0 + (np.arange(NC // st) + 0.5) * st * RES, Y1 - (np.arange(NR // st) + 0.5) * st * RES
    dd, ii = cKDTree(np.c_[x, y]).query(np.c_[np.tile(gx, len(gy)), np.repeat(gy, len(gx))], k=4)
    w = 1 / (dd + 200) ** 2
    g = ((p[ii, 2] * w).sum(1) / w.sum(1)).reshape(len(gy), len(gx)).astype(np.float32)
    far = dd[:, 0].reshape(g.shape)
    return zoom(g, st, order=1, grid_mode=True, mode="nearest"), np.repeat(np.repeat(far, st, 0), st, 1)


def merge(log=print):
    off, far = mllw_grid()
    dep, src = np.full((NR, NC), np.nan, np.float32), np.zeros((NR, NC), np.uint8)
    for i, (name, _) in enumerate(SURVEYS):
        z = np.load(out_dir() / f"{name}.npz")["z"]
        k = np.isnan(dep) & np.isfinite(z)
        dep[k], src[k] = -(z[k] + off[k]), i + 1
    z, cls = np.load(out_dir() / "cudem.npz")["z"], np.load(out_dir() / "cudem-class.npz")["cls"]
    cu = np.where(np.isfinite(z) & (cls > 0), -(z + off), np.nan).astype(np.float32)
    k = np.isfinite(dep) & np.isfinite(cu) & np.isin(cls, (1, 3)) & (dep > 0)
    log(f"laser surveys against CUDEM's laser cells: {k.sum():,} cells, median difference {np.median(cu[k] - dep[k]):+.3f} m, "
        f"90 % within {np.percentile(np.abs(cu[k] - dep[k]), 90):.2f} m")
    k = np.isnan(dep) & (cls == 1) & np.isfinite(cu)
    dep[k], src[k] = cu[k], len(SURVEYS) + 1
    son = np.where(cls == 2, cu, np.nan).astype(np.float32)
    np.savez_compressed(out_dir() / "truth.npz", laser=dep, src=src, sonar=son, navd88_over_mllw=off[::50, ::50])
    wet = dep > 0
    log("laser under MLLW, km2 by source: " + ", ".join(f"{n} {float((wet & (src == i + 1)).sum()) * 4e-4:,.0f}" for i, n in
                                                       enumerate([*(s[0] for s in SURVEYS), "cudem-laser"]))
        + f"; sonar {float((son > 0).sum()) * 4e-4:,.0f}; cells over 10 km from a VDatum point {float((wet & (far > 1e4)).sum()) * 4e-4:,.0f} km2")


if __name__ == "__main__":
    for step in sys.argv[1:]:
        {"datum": datum, "laser": laser, "cudem": cudem, "merge": merge}[step]()
