"""Lake bathymetry from a published lake-floor elevation grid (Phase 3; canyon-country: Lake Powell).

rules.lake_grids in regions.yaml lists the grids. For each: the grid gives the lake floor elevation (metres, its own
vertical datum); depth = water surface - floor. The water surface is a fixed level or, for a reservoir, the operator's
latest daily pool elevation (USBR RISE, read when the step runs and cached), moved to the grid's datum by a stated
offset. Output is the same `lake-bathy` layer as Yellowstone Lake (depare + depcnt), so the style needs no change:
depare carries drval1/drval2 (m, positive down) and the depth band; depcnt depth in m and ft. Depths are for that one
pool level; the pool's date is in the layer notes and on every feature (`surface_date`).
"""
from __future__ import annotations

import datetime as dt
import json
import time
import urllib.request
from pathlib import Path

import numpy as np
import yaml

from .. import fetch, paths
from .contours import FT

RISE = ("https://data.usbr.gov/rise/api/result?itemId={item}&order=DESC&itemsPerPage=1"
        "&dateTime%5Bafter%5D={after}")   # the date filter keeps RISE fast (unfiltered queries time out)
EXTRA_EDGES_FT = [60, 100, 150, 200, 300, 400, 500, 600]    # deeper bands for big reservoirs (shaded as 30+)
CELL_M = 6.0                 # contouring grid (the 2 m survey averaged); z14 is about 7.6 m/px at 37 N
DESPIKE_PX = 5                # median filter on the contouring grid before smoothing (independent check, 2026-12-01)
SMOOTH_PX = 1.0              # gaussian sigma on the contouring grid, pixels
SIMPLIFY_M = 2.0
MIN_LINE_M = 60.0             # contour pieces shorter than this are sonar speckle (Powell: 74 % of lines, 3 % of length)


def edges_ft() -> list[float]:
    e = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "depth_bands.yaml")
                       .read_text(encoding="utf-8"))["edges_ft"]
    return list(e) + [x for x in EXTRA_EDGES_FT if x > e[-1]]


def surface_level(spec: dict, cache: Path, log=print) -> dict:
    """{elev_m (grid datum), elev_ft_source, datum_source, date, how}. Cached per run date in `cache`."""
    s = spec["surface"]
    if "elev_m" in s:
        return {"elev_m": float(s["elev_m"]), "date": s.get("date"), "how": "fixed in regions.yaml"}
    if cache.exists():
        c = json.loads(cache.read_text(encoding="utf-8"))
        if c.get("retrieved") == dt.date.today().isoformat():
            return c
    after = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    url = RISE.format(item=s["usbr_rise_item"], after=after)
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.api+json", "User-Agent": fetch.UA})
    body, err = None, None
    for wait in (0, 20, 60, 120):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                body = r.read()
            break
        except Exception as e:       # RISE answers 504 at times; retry, then fall back to the last cached level
            err = e
    if body is None:
        if cache.exists():
            c = json.loads(cache.read_text(encoding="utf-8"))
            log(f"  {spec['lake']}: USBR RISE failed ({err}); using the cached pool of {c['date']}")
            return c
        raise RuntimeError(f"USBR RISE failed for {spec['lake']}: {err}")
    fetch.log_download("usbr-rise", url, len(body), "rest-query")
    a = json.loads(body)["data"][0]["attributes"]
    ft = float(a["result"])
    out = {"elev_ft_source": ft, "datum_source": s["datum"], "to_grid_datum_m": float(s["to_navd88_m"]),
           "elev_m": round(ft * FT + float(s["to_navd88_m"]), 3), "date": a["dateTime"][:10],
           "how": f"USBR RISE item {s['usbr_rise_item']} ({s['datum']}) + {s['to_navd88_m']} m to {spec['bed_datum']}",
           "retrieved": dt.date.today().isoformat()}
    cache.write_text(json.dumps(out, indent=1), encoding="utf-8")
    log(f"  {spec['lake']}: pool {ft} ft {s['datum']} on {out['date']} -> {out['elev_m']} m {spec['bed_datum']}")
    return out


def depth_grid(tif: Path, surface_m: float, work: Path, cell_m: float = CELL_M):
    """(depth metres float32 array with NaN outside water, GDAL geotransform, WKT) on a cell_m grid in the source CRS."""
    from osgeo import gdal
    from scipy import ndimage
    gdal.UseExceptions()
    vrt = work / f"{tif.stem}-{cell_m:g}m.tif"
    if not vrt.exists():
        gdal.Warp(str(vrt), str(tif), xRes=cell_m, yRes=cell_m, resampleAlg="average", dstNodata=-9999,
                  creationOptions=["COMPRESS=DEFLATE", "TILED=YES"], multithread=True)
    ds = gdal.Open(str(vrt))
    bed = ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
    nd = ds.GetRasterBand(1).GetNoDataValue()
    valid = np.isfinite(bed) & (bed != nd) & (bed > -1000)
    depth = np.where(valid, surface_m - bed, np.nan).astype(np.float32)
    if DESPIKE_PX:      # isolated sonar spikes (Powell: 77 px, 308 m2, 20-100 ft below a flat floor near the dam)
        med = ndimage.median_filter(np.where(valid, depth, 0.0).astype(np.float32), size=DESPIKE_PX)
        depth = np.where(valid, med, np.nan).astype(np.float32)
    if SMOOTH_PX:
        w = ndimage.gaussian_filter(np.where(valid, 1.0, 0.0), SMOOTH_PX)
        v = ndimage.gaussian_filter(np.where(valid, depth, 0.0), SMOOTH_PX)
        with np.errstate(invalid="ignore", divide="ignore"):
            depth = np.where(valid, v / w, np.nan).astype(np.float32)
    depth[depth <= 0] = np.nan                      # dry at this pool level
    return depth, ds.GetGeoTransform(), ds.GetProjection()


def _contour(depth_ft: np.ndarray, gt, wkt: str, levels: list[float], polygons: bool):
    """GDAL ContourGenerateEx on an in-memory raster -> GeoDataFrame (source CRS) with ELEV / ELEV_MIN, ELEV_MAX."""
    import geopandas as gpd
    from osgeo import gdal, ogr, osr
    gdal.UseExceptions()
    h, w = depth_ft.shape
    mem = gdal.GetDriverByName("MEM").Create("", w, h, 1, gdal.GDT_Float32)
    mem.SetGeoTransform(gt)
    mem.SetProjection(wkt)
    b = mem.GetRasterBand(1)
    b.WriteArray(np.where(np.isfinite(depth_ft), depth_ft, -9999).astype(np.float32))
    b.SetNoDataValue(-9999)
    drv = ogr.GetDriverByName("Memory")
    ods = drv.CreateDataSource("c")
    srs = osr.SpatialReference(wkt=wkt)
    lyr = ods.CreateLayer("c", srs, ogr.wkbMultiPolygon if polygons else ogr.wkbLineString)
    if polygons:
        lyr.CreateField(ogr.FieldDefn("ELEV_MIN", ogr.OFTReal))
        lyr.CreateField(ogr.FieldDefn("ELEV_MAX", ogr.OFTReal))
        opts = ["FIXED_LEVELS=" + ",".join(str(v) for v in levels), "ELEV_FIELD_MIN=0", "ELEV_FIELD_MAX=1",
                "POLYGONIZE=YES"]
    else:
        lyr.CreateField(ogr.FieldDefn("ELEV", ogr.OFTReal))
        opts = ["FIXED_LEVELS=" + ",".join(str(v) for v in levels), "ELEV_FIELD=0"]
    gdal.ContourGenerateEx(b, lyr, options=opts + ["NODATA=-9999"])
    rows, geoms = [], []
    for f in lyr:
        g = f.GetGeometryRef()
        if g is None or g.IsEmpty():
            continue
        geoms.append(g.ExportToWkb())
        rows.append({k: f.GetField(k) for k in (["ELEV_MIN", "ELEV_MAX"] if polygons else ["ELEV"])})
    import shapely
    return gpd.GeoDataFrame(rows, geometry=[shapely.from_wkb(bytes(x)) for x in geoms], crs=srs.ExportToWkt())


def build_lake(spec: dict, work: Path, region_id: str, log=print, tif: Path | None = None, surface: dict | None = None,
               interval_ft: float = 10, index_ft: float = 50):
    """(depare, depcnt, surface) GeoDataFrames in EPSG:4326 for one lake_grids entry."""
    import geopandas as gpd
    import shapely
    tif = tif or fetch.fetch(spec["url"], spec["source"], spec["file"], region=region_id, timeout=3600)
    surface = surface or surface_level(spec, work / f"surface-{spec['source']}.json", log)
    t0 = time.time()
    depth, gt, wkt = depth_grid(tif, surface["elev_m"], work)
    dft = depth / FT
    log(f"  {spec['lake']}: depth grid {depth.shape} in {time.time() - t0:.0f}s")
    e = edges_ft()
    top = float(np.nanmax(dft)) if np.isfinite(dft).any() else 0.0
    levels = [v for v in e if v < top] + [top + 0.01]      # the deepest band ends at the deepest point
    poly = _contour(dft, gt, wkt, levels, polygons=True)
    poly = poly[poly.ELEV_MIN.notna()]
    log(f"  {spec['lake']}: {len(poly)} band polygons at {time.time() - t0:.0f}s")
    poly["geometry"] = poly.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    poly = poly[~poly.geometry.is_empty]
    d1 = (poly.ELEV_MIN.to_numpy(float) * FT).round(2)
    d2 = (poly.ELEV_MAX.to_numpy(float) * FT).round(2)
    band = np.searchsorted(np.array(e[:5]), poly.ELEV_MIN.to_numpy(float), side="right") - 1
    common = {"lake": spec["lake"], "src": spec["source"], "surface_date": surface.get("date"),
              "src_date": spec.get("src_date")}
    dep = gpd.GeoDataFrame({"drval1": d1, "drval2": d2, "depth_min_ft": np.rint(poly.ELEV_MIN).astype(int),
                            "depth_max_ft": np.rint(poly.ELEV_MAX).astype(int), "band": band.astype(int),
                            "resolved": True, **common}, geometry=poly.geometry.values, crs=poly.crs).to_crs(4326)
    lv = list(np.arange(interval_ft, top, interval_ft))
    lines = _contour(dft, gt, wkt, lv, polygons=False) if lv else gpd.GeoDataFrame(
        {"ELEV": []}, geometry=[], crs=wkt)
    lines["geometry"] = lines.geometry.simplify(SIMPLIFY_M)
    lines = lines[~lines.geometry.is_empty & (lines.length >= MIN_LINE_M)]
    ft = lines.ELEV.to_numpy(float)
    cnt = gpd.GeoDataFrame({"depth_m": (ft * FT).round(2), "depth_ft": np.rint(ft).astype(np.int32),
                            "index": (np.rint(ft) % index_ft == 0), "valdco": (ft * FT).round(2), **common},
                           geometry=lines.geometry.values, crs=lines.crs).to_crs(4326)
    dep["geometry"] = shapely.make_valid(dep.geometry.values)
    return dep, cnt, surface


def step_lake_grids(ctx) -> None:
    import geopandas as gpd
    import pandas as pd
    import shapely
    from . import build, contours, raster
    w = build.wd(ctx)
    cfg = build.config(ctx.region.id)["lake_bathy"]
    bb = shapely.box(*ctx.bbox)
    deps, cnts, cover, srcs, notes = [], [], [], {}, []
    for spec in ctx.region.rules["lake_grids"]:
        dep, cnt, surf = build_lake(spec, w, ctx.region.id, ctx.log, interval_ft=cfg["contour_interval_ft"],
                                    index_ft=cfg["index_ft"])
        deps.append(dep[dep.intersects(bb)])
        cnts.append(cnt[cnt.intersects(bb)])
        srcs[spec["source"]] = {"edition": spec.get("edition", spec["file"]), "edition_date": spec.get("src_date"),
                                "retrieved": dt.date.today().isoformat()}
        notes.append(f"{spec['lake']}: depth below the pool of {surf.get('date')} "
                     f"({surf.get('elev_ft_source', '')} ft {surf.get('datum_source', '')}; {surf['how']})")
        cover.append({"lake": spec["lake"], "status": "surveyed", "source": spec["source"],
                      "dataset": spec.get("title", spec["file"]), "url": spec["url"], "surface": surf})
        ctx.log(f"  {spec['lake']}: {len(dep)} depth areas, {len(cnt)} contours")
    dep = gpd.GeoDataFrame(pd.concat(deps, ignore_index=True), crs=4326)
    cnt = gpd.GeoDataFrame(pd.concat(cnts, ignore_index=True), crs=4326)
    gp = w / "lake-bathy.gpkg"
    if gp.exists():
        gp.unlink()
    out = build.tiles_dir(ctx) / "lake-bathy.pmtiles"
    dep.to_file(gp, layer="depare", engine="pyogrio")
    cnt.to_file(gp, layer="depcnt", engine="pyogrio")
    conf = {"depare": {"target_name": "depare", "minzoom": cfg["minzoom"], "maxzoom": cfg["maxzoom"]},
            "depcnt": {"target_name": "depcnt", "minzoom": cfg["minzoom"], "maxzoom": cfg["maxzoom"]}}
    contours.to_pmtiles(gp, {}, "lake-bathy", out, extra=conf, extent=1024, buffer=20,
                        description="Lake depth areas and contours (metres, positive down).")
    stats = {}
    for zz, _, _, b in raster.iter_pmtiles(out):
        s = stats.setdefault(str(zz), {"tiles": 0, "bytes": 0})
        s["tiles"] += 1
        s["bytes"] += len(b)
    info = {"layer": "lake-bathy", "file": "tiles/lake-bathy.pmtiles", "kind": "vector", "encoding": "mvt",
            "minzoom": cfg["minzoom"], "maxzoom": cfg["maxzoom"],
            "bounds": [round(v, 6) for v in shapely.intersection(shapely.box(*dep.total_bounds), bb).bounds],
            "size_bytes": out.stat().st_size, "per_zoom": stats, "vector_layers": ["depare", "depcnt"],
            "sources": sorted(srcs), "source_editions": srcs,
            "source_defs": {sp["source"]: {"name": sp.get("title", sp["lake"] + " bathymetry"), "url": sp["url"],
                                           "licence": sp.get("licence", "")}
                            for sp in ctx.region.rules["lake_grids"]},
            "notes": "; ".join(notes) + f". Contours every {cfg['contour_interval_ft']} ft. depare shaded by drval1."}
    build._save_stats(ctx, "lake-bathy", info)
    ctx.log(f"  lake-bathy: {len(dep)} depth areas, {len(cnt)} contours, {out.stat().st_size / 1e6:.1f} MB")
    (w / "lake-coverage.json").write_text(json.dumps(
        {"region": ctx.region.id, "checked": dt.date.today().isoformat(), "depth_bands_ft": edges_ft(),
         "lakes": cover}, indent=1), encoding="utf-8")
