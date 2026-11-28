"""Lake bathymetry (greater-yellowstone): published surveys -> depth areas (`depare`) + depth contours (`depcnt`).

Only Yellowstone Lake has a downloadable digital survey (NPS Yellowstone Spatial Analysis Center ARC/INFO coverage,
10 m depth interval). Depth areas carry the survey's own interval (drval1/drval2, metres, positive down) and the
style shades them by drval1 like S-57 DEPARE (conservative): bands finer than the survey interval are not invented.
"""
from __future__ import annotations

import datetime as dt
import json
import zipfile
from pathlib import Path

import numpy as np
import yaml

from .. import fetch, paths
from .contours import FT

NPS_ZIP = "https://irma.nps.gov/DataStore/DownloadFile/358044"
NPS_META = "https://irma.nps.gov/DataStore/DownloadFile/538078"
NPS_REF = "https://irma.nps.gov/DataStore/Reference/Profile/1021256"

# Coverage record per lake in the region (searched Nov 2026; see docs/decisions/0009 and the final report).
COVERAGE = [
    {"lake": "Yellowstone Lake", "status": "surveyed", "source": "lake-bathymetry",
     "dataset": "Bathymetry (10m) of Yellowstone Lake (NPS DataStore 1021256), ARC/INFO polygon coverage",
     "url": NPS_REF, "year": "1987 (metadata time period; source 1:24,000 paper map)",
     "resolution": "10 m depth interval polygons and contours; contours 10-100 m, deepest zone labelled 110 m",
     "notes": "WSGS YVO_Hydro MapServer layers 5/6 serve the same 108 contours / 71 labels attributed to USGS SIM 2973 "
              "(1999-2002 multibeam), but withhold geometry from queries; the SIM 2973 10 m bathymetry DEM is not in "
              "its download package (2973.zip holds geology e00 only). Provenance of the contours is therefore "
              "unverified between the 1987 NPS map and SIM 2973. Depth bands 0-3/3-6/6-12/12-30 ft are not "
              "resolved: the 0-10 m zone is shaded by its shallow bound (drval1 = 0)."},
    {"lake": "Jackson Lake", "status": "none",
     "notes": "No public digital survey found (USGS, Reclamation, NPS DataStore). University of Wyoming mapped it "
              "(WyACT blog) and USGS ran CHIRP seismic in 2018; neither released as bathymetry data."},
    {"lake": "Shoshone Lake", "status": "none", "notes": "NPS DataStore and web search: no bathymetry dataset."},
    {"lake": "Lewis Lake", "status": "none", "notes": "NPS DataStore and web search: no bathymetry dataset."},
    {"lake": "Heart Lake", "status": "none", "notes": "Not found in NPS DataStore."},
    {"lake": "Fremont Lake", "status": "paper-only",
     "notes": "USGS Professional Paper 800-D (Rickert and Leopold 1972) bathymetric map and Leopold (1980, PNAS); "
              "delta maps in USGS WRIR 86-4016 and 88-4021. No digital grid or contours found."},
    {"lake": "Green River Lakes", "status": "none", "notes": "No survey found."},
    {"lake": "Palisades Reservoir", "status": "surveyed-not-fetched", "source": "usbr-palisades-2022",
     "dataset": "Palisades Reservoir 2022 Sedimentation Survey, point data PalisadesReservoir2022PointData.gdb.zip "
                "(445.5 MB, per the Reclamation listing)",
     "url": "https://www.usbr.gov/tsc/techreferences/reservoir.html", "year": "2022",
     "notes": "usbr.gov closes scripted connections (curl/urllib), so it was not downloaded. Owner action: download "
              "it in a browser into data/raw/usbr-palisades-2022/; a converter is not written yet (schema unseen)."},
    {"lake": "Hebgen Lake", "status": "not-checked",
     "notes": "Montana FWP publishes fishing lake maps as PDF; no digital survey checked."},
]


def _band(depth_m: float, edges_ft: list[float]) -> int:
    ft = depth_m / FT
    return int(np.searchsorted(np.array(edges_ft), ft, side="right") - 1)


def step_lake_bathy(ctx) -> None:
    import geopandas as gpd
    import shapely
    from . import build, contours, raster
    w = build.wd(ctx)
    cfg = build.config(ctx.region.id)["lake_bathy"]
    edges = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "depth_bands.yaml")
                           .read_text(encoding="utf-8"))["edges_ft"]
    z = fetch.fetch(NPS_ZIP, "lake-bathymetry", "yell_bathymetry.zip", region=ctx.region.id)
    fetch.fetch(NPS_META, "lake-bathymetry", "OriginalMetadata_NPSDataStoreCode_1021256.xml",
                region=ctx.region.id)
    ex = paths.raw("lake-bathymetry") / "extract"
    if not (ex / "lakebath.e00").exists():
        ex.mkdir(exist_ok=True)
        with zipfile.ZipFile(z) as zf:
            zf.extract("lakebath.e00", ex)
    e00 = ex / "lakebath.e00"
    src_date = "1987-01-01"
    pal = gpd.read_file(e00, layer="PAL", engine="pyogrio")
    arc = gpd.read_file(e00, layer="ARC", engine="pyogrio")
    pal = pal[pal["AREA"] > 0].copy()                       # drop the universe polygon
    lab = pd_numeric(pal["LABEL"])
    pal = pal[lab.notna() & (lab > 0)].copy()                # unlabelled polygons are islands
    d2 = pd_numeric(pal["LABEL"]).to_numpy(float)
    d1 = d2 - 10.0
    bb = shapely.box(*ctx.bbox)
    dep = gpd.GeoDataFrame({
        "drval1": d1, "drval2": d2, "depth_min_ft": np.rint(d1 / FT).astype(int),
        "depth_max_ft": np.rint(d2 / FT).astype(int), "band": [_band(v, edges) for v in d1],
        "resolved": False, "lake": "Yellowstone Lake", "src": "lake-bathymetry", "src_date": src_date},
        geometry=pal.geometry.values, crs=pal.crs).to_crs(4326)
    dep = dep[dep.intersects(bb)]
    a = arc[arc["DEPTH_M"] < 0]
    dm = -a["DEPTH_M"].to_numpy(float)
    cnt = gpd.GeoDataFrame({"depth_m": dm, "depth_ft": np.rint(dm / FT).astype(np.int32),
                            "index": (dm % 50 == 0), "valdco": dm, "lake": "Yellowstone Lake",
                            "src": "lake-bathymetry", "src_date": src_date},
                           geometry=a.geometry.values, crs=a.crs).to_crs(4326)
    cnt = cnt[cnt.intersects(bb)]
    gp = w / "lake-bathy.gpkg"
    if gp.exists():
        gp.unlink()
    out = build.tiles_dir(ctx) / "lake-bathy.pmtiles"
    if dep.empty and cnt.empty:
        ctx.log("  lake-bathy: no surveyed lake in bbox")
    else:
        dep.to_file(gp, layer="depare", engine="pyogrio")
        cnt.to_file(gp, layer="depcnt", engine="pyogrio")
        conf = {"depare": {"target_name": "depare", "minzoom": cfg["minzoom"], "maxzoom": cfg["maxzoom"]},
                "depcnt": {"target_name": "depcnt", "minzoom": cfg["minzoom"], "maxzoom": cfg["maxzoom"]}}
        contours.to_pmtiles(gp, {}, "lake-bathy", out, extra=conf, extent=1024, buffer=20,
                            description="Lake depth areas and contours (metres, positive down). Not for navigation.")
        stats = {}
        for zz, _, _, b in raster.iter_pmtiles(out):
            s = stats.setdefault(str(zz), {"tiles": 0, "bytes": 0})
            s["tiles"] += 1
            s["bytes"] += len(b)
        info = {"layer": "lake-bathy", "file": "tiles/lake-bathy.pmtiles", "kind": "vector", "encoding": "mvt",
                "minzoom": cfg["minzoom"], "maxzoom": cfg["maxzoom"],
                "bounds": [round(v, 6) for v in shapely.intersection(
                    shapely.box(*dep.total_bounds), bb).bounds],
                "size_bytes": out.stat().st_size, "per_zoom": stats, "vector_layers": ["depare", "depcnt"],
                "sources": ["lake-bathymetry"],
                "source_editions": {"lake-bathymetry": {
                    "edition": "NPS DataStore 1021256 (legacy holding, updated 2011-09-07)",
                    "edition_date": src_date, "retrieved": dt.date.today().isoformat()}},
                "notes": "Yellowstone Lake only (10 m depth interval). depare shaded by drval1. See lake-coverage.json."}
        build._save_stats(ctx, "lake-bathy", info)
        ctx.log(f"  lake-bathy: {len(dep)} depth areas, {len(cnt)} contours, {out.stat().st_size / 1e3:.0f} kB")
    cov = {"region": ctx.region.id, "checked": dt.date.today().isoformat(), "depth_bands_ft": edges,
           "lakes": COVERAGE}
    (w / "lake-coverage.json").write_text(json.dumps(cov, indent=1), encoding="utf-8")


def pd_numeric(s):
    import pandas as pd
    return pd.to_numeric(s, errors="coerce")
