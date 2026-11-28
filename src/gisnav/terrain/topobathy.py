"""Topobathy (south-florida, biscayne-bay first): NOAA NCEI CUDEM 1/9 arc-second topobathy -> raster-dem.

Chosen over NOAA BlueTopo after a sample on one coastal window (data/work/south-florida/terrain/topobathy-sample.json):
CUDEM had valid cells on 100% of land and water samples (continuous surface, NAVD88), BlueTopo on 22% of land
(bathymetry product; land is mostly empty) at 4 m. CUDEM 1/9" covers Biscayne Bay and the Keys but not the Dry
Tortugas; BlueTopo covers all three (bathymetry only).
The layer is continuous by definition (land and water). It is encoded as Mapbox terrain-RGB at 0.1 m.
"""
from __future__ import annotations

import datetime as dt
import time

from .. import fetch, paths
from .grid import gdal_http_defaults, network_stats

CUDEM9 = "https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/NCEI_ninth_Topobathy_2014_8483/"
INDEX = "tileindex_NCEI_ninth_Topobathy_2014.zip"
ATTR = "NOAA NCEI Continuously Updated DEM (CUDEM) 1/9 arc-second, public domain"


def cudem_index(region: str):
    import geopandas as gpd
    z = fetch.fetch(CUDEM9 + INDEX, "ncei-cudem", INDEX, region=region)
    return gpd.read_file(f"zip://{z}", engine="pyogrio").to_crs(4326)


def _contains(fname: str, win, tol: float = 2e-4) -> bool:
    """Cached crop name <tile>__<w>_<s>_<e>_<n>__r<res>.tif contains window win (4-decimal names)."""
    try:
        b = [float(v.replace("m", "-").replace("p", ".")) for v in fname.split("__")[1].split("_")]
    except (IndexError, ValueError):
        return False
    return b[0] <= win[0] + tol and b[1] <= win[1] + tol and b[2] >= win[2] - tol and b[3] >= win[3] - tol


def fetch_cudem(bbox, region: str, read_res_deg: float, log=print):
    """Window each intersecting CUDEM tile to bbox, read at read_res_deg (GDAL uses the COG overview)."""
    import shapely
    from osgeo import gdal
    gdal_http_defaults()
    idx = cudem_index(region)
    box = shapely.box(*bbox)
    idx = idx[idx.intersects(box)]
    raw = paths.raw("ncei-cudem")
    out = []
    for _, r in idx.iterrows():
        name = r["location"].split("/")[-1].replace(".tif", "")
        win = shapely.intersection(r.geometry, box).bounds
        tag = "_".join(f"{v:.4f}" for v in win).replace("-", "m").replace(".", "p")
        dest = raw / f"{name}__{tag}__r{read_res_deg:.7f}.tif"
        cached = [f for f in raw.glob(f"{name}__*__r{read_res_deg:.7f}.tif") if _contains(f.name, win)]
        if cached:
            out.append(cached[0])
            continue
        tmp = dest.with_suffix(".part.tif")
        log(f"  CUDEM window {name} {tuple(round(v, 4) for v in win)}")
        with network_stats() as st:
            gdal.Warp(str(tmp), "/vsicurl/" + r["URL"], outputBounds=win, xRes=read_res_deg, yRes=read_res_deg,
                      resampleAlg="average", outputType=gdal.GDT_Float32, dstNodata=-99999,
                      creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3"])
        tmp.replace(dest)
        fetch.log_download("ncei-cudem", r["URL"], st["bytes"], "vsicurl-window", region,
                           note=f"window {win} at {read_res_deg} deg; bytes from GDAL CPL network stats")
        out.append(dest)
    return out, idx


def step_topobathy(ctx) -> None:
    from . import build, dem, tiling
    cfg = build.config(ctx.region.id)["topobathy"]
    sb = ctx.region.sub_boxes[cfg["sub_box"]].bbox
    bb = [max(sb[0], ctx.bbox[0]), max(sb[1], ctx.bbox[1]), min(sb[2], ctx.bbox[2]), min(sb[3], ctx.bbox[3])]
    if bb[0] >= bb[2] or bb[1] >= bb[3]:
        ctx.log("  topobathy: bbox misses the sub-box; skipped")
        return
    t0 = time.time()
    w = build.wd(ctx)
    # read at 2x the 1/9" cell (6.9 m): finer than the z14 grid at lat 25.5 (8.6 m ground), uses COG overview 1
    files, idx = fetch_cudem(bb, ctx.region.id, 2 * 1 / 9 / 3600, log=ctx.log)
    vrt = dem.mosaic_vrt(files, w / "topobathy_src.vrt")
    zs = list(range(cfg["minzoom"], cfg["maxzoom"] + 1))
    dem.zoom_dems(vrt, bb, zs, w, prefix="topobathy", log=ctx.log)
    tiles = {}
    for z in zs:
        jobs = build._jobs(ctx, "rgb", z, {"fmt": cfg["encoding"], "quantize_m": cfg["quantize_m"]}, None,
                           bbox=bb, prefix="topobathy")
        tiles.update(tiling.run_jobs(jobs)[0])
    eds = sorted({str(x).split("_")[-1].replace(".tif", "") for x in idx["location"]})
    build._write(ctx, "topobathy", tiles, cfg["encoding"], "raster-dem",
                 f"Continuous land/sea surface (NAVD88 m) from NCEI CUDEM 1/9 arc-second, sub-box {cfg['sub_box']}, "
                 f"Mapbox terrain-RGB rounded to {cfg['quantize_m']} m", encoding="mapbox", bbox=bb, attribution=ATTR,
                 extra_md={"gisnav:image_format": "webp" if cfg["encoding"].startswith("webp") else cfg["encoding"],
                           "gisnav:vertical_datum": "NAVD88"}, t0=t0,
                 extra_info={"sources": ["ncei-cudem"], "source_editions": {"ncei-cudem": {
                     "edition": "CUDEM 1/9 arc-second tiles " + ", ".join(eds), "edition_date": None,
                     "retrieved": dt.date.today().isoformat()}},
                     "notes": f"Sub-box {cfg['sub_box']} only. Vertical datum NAVD88 (not chart datum MLLW)."})
