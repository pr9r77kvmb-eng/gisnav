"""DEM acquisition (COG windows over /vsicurl/) and zoom-grid DEMs in EPSG:3857."""
from __future__ import annotations

import math
import re
from pathlib import Path

from .. import fetch, paths
from .grid import ZoomGrid, gdal_http_defaults, network_stats, res, zoom_grid

NODATA = -9999.0
TOL = 2e-4   # crop names carry 4 decimals; a cached crop within ~20 m of the window still counts (margin is 0.01 deg)
USGS13 = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/{t}/USGS_13_{t}.tif"
CO_F32 = ["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3", "BIGTIFF=IF_SAFER", "NUM_THREADS=ALL_CPUS"]


def _fmt(v: float) -> str:
    return f"{v:.4f}".replace("-", "m").replace(".", "p")


def _parse(name: str):
    if ".part" in name:
        return None
    m = re.search(r"__(\S+?)_(\S+?)_(\S+?)_(\S+?)\.tif$", name)
    if not m:
        return None
    return [float(g.replace("m", "-").replace("p", ".")) for g in m.groups()]


def usgs13_tiles(bbox) -> list[str]:
    """3DEP 1/3" tile names (named by NW corner, 1x1 degree) intersecting bbox."""
    w, s, e, n = bbox
    out = []
    for lat in range(math.floor(s) + 1, math.ceil(n) + 1):
        for lon in range(math.floor(w), math.ceil(e)):
            out.append(f"n{lat:02d}w{-lon:03d}")
    return out


def fetch_usgs13(bbox, margin: float, region: str, log=print, clip=None) -> list[Path]:
    """Windowed reads of the 3DEP 1/3" COGs; one cropped GeoTIFF per source tile in data/raw/usgs-3dep/.
    clip: optional shapely geometry (EPSG:4326, e.g. land_clip); each window shrinks to the part of the clip in that
    tile, and tiles the clip misses are not read. A crop already on disk that contains the window is reused."""
    from osgeo import gdal
    gdal_http_defaults()
    w, s, e, n = bbox[0] - margin, bbox[1] - margin, bbox[2] + margin, bbox[3] + margin
    raw = paths.raw("usgs-3dep")
    out = []
    for t in usgs13_tiles([w, s, e, n]):
        lat_n, lon_w = int(t[1:3]), -int(t[4:7])
        win = [max(w, lon_w), max(s, lat_n - 1), min(e, lon_w + 1), min(n, lat_n)]
        if win[0] >= win[2] or win[1] >= win[3]:
            continue
        if clip is not None:
            import shapely
            part = shapely.intersection(clip, shapely.box(*win))
            if part.is_empty:
                continue
            pb = part.bounds
            win = [max(win[0], pb[0] - margin), max(win[1], pb[1] - margin),
                   min(win[2], pb[2] + margin), min(win[3], pb[3] + margin)]
        cached = None
        for f in raw.glob(f"USGS_13_{t}__*.tif"):
            b = _parse(f.name)
            if b and b[0] <= win[0] + TOL and b[1] <= win[1] + TOL and b[2] >= win[2] - TOL and b[3] >= win[3] - TOL:
                cached = f
                break
        if cached:
            out.append(cached)
            continue
        if (raw / f"USGS_13_{t}.missing").exists():
            continue
        url = USGS13.format(t=t)
        dest = raw / f"USGS_13_{t}__{'_'.join(_fmt(v) for v in win)}.tif"
        tmp = dest.with_suffix(".part.tif")
        try:
            gdal.Open("/vsicurl/" + url)
        except RuntimeError:
            (raw / f"USGS_13_{t}.missing").write_text(url)
            log(f"  3DEP tile {t} does not exist (ocean or outside coverage)")
            continue
        log(f"  window {t} {win}")
        gdal.UseExceptions()   # a network error must raise, not leave a partial window that is then cached
        with network_stats() as st:
            ds = gdal.Translate(str(tmp), "/vsicurl/" + url, projWin=[win[0], win[3], win[2], win[1]],
                                creationOptions=CO_F32)
            ds = None
        check = gdal.Open(str(tmp))
        check.GetRasterBand(1).Checksum()   # full decode: raises on a truncated or corrupt file
        check = None
        tmp.replace(dest)
        fetch.log_download("usgs-3dep", url, st["bytes"], "vsicurl-window", region,
                           note=f"window {win}; bytes from GDAL CPL network stats")
        out.append(dest)
    return out


def editions(files: list[Path], url_tpl: str = USGS13) -> dict[str, str]:
    """Source tile -> ISO date (HTTP Last-Modified of the COG), cached in editions.json next to the crops."""
    import email.utils
    import json
    import urllib.request
    cache = paths.raw("usgs-3dep") / "editions.json"
    known = json.loads(cache.read_text()) if cache.exists() else {}
    for f in files:
        t = f.name.split("__")[0].replace("USGS_13_", "")
        if t in known:
            continue
        req = urllib.request.Request(url_tpl.format(t=t), method="HEAD", headers={"User-Agent": fetch.UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            known[t] = email.utils.parsedate_to_datetime(r.headers["Last-Modified"]).date().isoformat()
    cache.write_text(json.dumps(known, indent=1, sort_keys=True))
    names = {f.name.split("__")[0].replace("USGS_13_", "") for f in files}
    return {k: v for k, v in known.items() if k in names}


def mosaic_vrt(files: list[Path], dest: Path) -> Path:
    from osgeo import gdal
    gdal.UseExceptions()
    gdal.BuildVRT(str(dest), [str(f) for f in files], srcNodata=None)
    return dest


def warp_to_grid(src, grid: ZoomGrid, dest: Path, resampling: str = "average", src_srs: str | None = None,
                 nodata: float = NODATA) -> Path:
    """Warp any raster to the zoom grid (EPSG:3857, tile-aligned)."""
    from osgeo import gdal
    gdal.UseExceptions()
    tmp = dest.with_suffix(".part.tif")
    gdal.Warp(str(tmp), str(src), dstSRS="EPSG:3857", srcSRS=src_srs, outputBounds=grid.bounds,
              width=grid.width, height=grid.height, resampleAlg=resampling, outputType=gdal.GDT_Float32,
              dstNodata=nodata, multithread=True, warpOptions=["NUM_THREADS=ALL_CPUS"],
              warpMemoryLimit=2048, creationOptions=CO_F32)
    tmp.replace(dest)
    return dest


def zoom_dems(src: Path, bbox, zooms: list[int], workdir: Path, prefix: str = "dem", log=print) -> dict[int, Path]:
    """DEM on each zoom grid. The top zoom is warped from the source (cubic: the 1/3" source is close to the z14
    grid, so this is mostly interpolation); each lower zoom is an area average of the source (no aliasing)."""
    out = {}
    prev = None
    for z in sorted(zooms, reverse=True):
        dest = workdir / f"{prefix}_z{z}.tif"
        if not dest.exists():
            g = zoom_grid(bbox, z)
            rs = "cubic" if z == max(zooms) else "average"
            # cascade: each lower zoom averages the zoom above (2x), much faster than averaging the 10 m source
            s = src if prev is None or prev[0] != z + 1 else prev[1]
            log(f"  warp {prefix} z{z}: {g.width}x{g.height} px, {res(z):.2f} m/px ({rs})")
            warp_to_grid(s, g, dest, rs)
        out[z] = dest
        prev = (z, dest)
    return out
