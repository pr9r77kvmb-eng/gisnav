"""Terrain pipeline steps (STEPS in gisnav.terrain). Re-runnable: intermediates are cached in data/work/<region>/terrain."""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

import numpy as np
import yaml

from .. import paths
from . import dem, masks, raster, tiling
from .grid import TILE, zoom_grid

CONFIG = Path(__file__).resolve().parents[1] / "config" / "terrain.yaml"
ATTR_3DEP = "USGS 3D Elevation Program (3DEP), public domain"
# style attribution added to a terrain layer that cites a fill source (assemble; licence requirement)
FILL_ATTRIBUTION = {"nrcan-mrdem": "Canada: NRCan MRDEM, contains information licensed under the Open Government "
                                  "Licence - Canada"}


def config(region: str) -> dict:
    from ..regions import setting
    c = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    return {**setting(c["regions"], region), "slope_bands_deg": c["slope_bands_deg"]}


def wd(ctx) -> Path:
    p = ctx.work("terrain")
    if ctx.tiny_bbox:
        p = p / ("tiny_" + "_".join(f"{v:.3f}" for v in ctx.tiny_bbox).replace("-", "m"))
        p.mkdir(parents=True, exist_ok=True)
    return p


def tiles_dir(ctx) -> Path:
    if ctx.tiny_bbox:
        p = wd(ctx) / "tiles"
        p.mkdir(parents=True, exist_ok=True)
        return p
    p = paths.pack(ctx.region.id) / "tiles"
    p.mkdir(parents=True, exist_ok=True)
    return p


def land_clip(ctx, crs: int = 4326):
    """Land rule for regions with a coastline (SF; rules.mask regions, decision 0040): the land_clip mask. None for
    all-land regions (GY)."""
    if not ctx.region.coastal_mask:
        return None
    g = masks.load(ctx.region.id, "land_clip", crs)
    if g is None:
        raise RuntimeError(f"{ctx.region.id} needs data/work/{ctx.region.id}/mask/mask.gpkg (land_clip); "
                           "masks not ready")
    return g


def data_bbox(ctx) -> list[float]:
    """Bbox that terrain products cover: the region (or tiny) box, shrunk to the land mask where there is one."""
    bb = list(ctx.bbox)
    m = land_clip(ctx)
    if m is not None:
        mb = m.bounds
        bb = [max(bb[0], mb[0]), max(bb[1], mb[1]), min(bb[2], mb[2]), min(bb[3], mb[3])]
    return [round(v, 6) for v in bb]


def _save_stats(ctx, layer: str, info: dict) -> None:
    (wd(ctx) / f"stats-{layer}.json").write_text(json.dumps(info, indent=1), encoding="utf-8")


def _zoom_set(cfg: dict) -> list[int]:
    zs = set()
    for k in ("hillshade", "slope", "terrain_rgb"):
        if k in cfg:
            zs |= set(range(cfg[k]["minzoom"], cfg[k]["maxzoom"] + 1))
    zs |= set(cfg["contours"]["dem_zoom"].values())
    return sorted(zs)


NO_LAND = "no-land.json"
DEM_LAYERS = {"hillshade", "contours", "slope", "terrain-rgb"}   # 3DEP products; skipped with the DEM


def has_land(ctx) -> bool:
    """False when the region has a land rule (SF) and the bbox holds no land: every 3DEP product is skipped."""
    import shapely
    clip = land_clip(ctx)
    return clip is None or not clip.intersection(shapely.box(*ctx.bbox)).is_empty


def no_land(ctx, step: str) -> bool:
    """True (and logs) when terrain.dem found no land in the bbox, so a DEM-based step has nothing to build."""
    if (wd(ctx) / NO_LAND).exists():
        ctx.log(f"  {step}: no land in the bbox; skipped")
        return True
    return False


# ---------------------------------------------------------------- steps


def step_dem(ctx) -> None:
    cfg = config(ctx.region.id)
    w = wd(ctx)
    clip = land_clip(ctx)
    marker = w / NO_LAND
    if not has_land(ctx):
        marker.write_text(json.dumps({"bbox": ctx.bbox, "reason": "land_clip does not intersect the bbox"}))
        for f in w.glob("stats-*.json"):           # stale products of an earlier run in this work dir
            if f.stem.removeprefix("stats-") in DEM_LAYERS:
                f.unlink()
        ctx.log("  dem: no land in the bbox; terrain products skipped")
        return
    marker.unlink(missing_ok=True)
    t0 = time.time()
    files = dem.fetch_usgs13(ctx.bbox, cfg["dem"]["margin_deg"], ctx.region.id, log=ctx.log, clip=clip)
    if not files:
        raise RuntimeError("no 3DEP tiles intersect the bbox")
    eds = dem.editions(files)
    fill = None
    under = []                                     # fill rasters under 3DEP; none without a dem_fill config
    fc = fill_config(ctx.region.id)
    if fc:
        wins = dem.fill_windows(foreign_land(ctx), ctx.bbox, cfg["dem"]["margin_deg"])
        if wins:
            import shapely
            land = shapely.union_all([g for g in (masks.load(ctx.region.id, "land"),
                                                  masks.load(ctx.region.id, "inland_water")) if g is not None])
            crops = []
            for i, win in enumerate(wins):
                crop = dem.fetch_fill(fc["url"], fc["source"], win, files[0], ctx.region.id, log=ctx.log)
                under.append(dem.mask_to(crop, shapely.intersection(land, shapely.box(*win)),
                                         w / f"dem_fill_land_{i}.tif"))
                crops.append(crop.name)
            fill = {"source": fc["source"], "crops": crops, "windows": wins,
                    "edition_date": dem.last_modified(fc["url"])}
    vrt = dem.mosaic_vrt(files, w / "dem_src.vrt", under=under or None)
    dem.zoom_dems(vrt, data_bbox(ctx), _zoom_set(cfg), w, log=ctx.log)
    rec = {"source": "usgs-3dep", "tiles": eds, "crops": [f.name for f in files],
           "edition_date": max(eds.values()) if eds else None, "seconds": round(time.time() - t0, 1)}
    if fill:
        rec["fill"] = fill
    (w / "dem-sources.json").write_text(json.dumps(rec, indent=1))


def fill_config(region_id: str) -> dict | None:
    """config/terrain.yaml dem_fill[region]: a DEM read where 3DEP has none (salish-cascades: NRCan MRDEM on the
    Canadian land, decision 0040 D5)."""
    c = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    return (c.get("dem_fill") or {}).get(region_id)


def foreign_land(ctx):
    """land_clip on the foreign side of rules.border (EPSG:4326), or None for regions without a border."""
    import shapely
    border = ctx.region.rules.get("border")
    clip = land_clip(ctx)
    if not border or clip is None:
        return None
    from .. import landpolymask as lpm
    rb = shapely.box(*ctx.region.box.bbox)
    lines = lpm.boundary_lines(lpm.boundary_zip(), rb.buffer(lpm.LINE_FRAME_DEG, join_style="mitre").bounds,
                               border["feat_types"])
    us, _ = lpm.us_side(rb, lines, border["us_points"], border.get("not_us_points", {}))
    return shapely.make_valid(clip).difference(us)


def _dem_path(ctx, z: int, prefix: str = "dem") -> Path:
    p = wd(ctx) / f"{prefix}_z{z}.tif"
    if not p.exists():
        raise RuntimeError(f"{p} missing: run terrain.dem first")
    return p


def _jobs(ctx, product: str, z: int, base: dict, mask3857=None, bbox=None, prefix: str = "dem"):
    g = zoom_grid(bbox or data_bbox(ctx), z)
    jobs = []
    for ty in range(g.ny):
        mw = tiling.strip_mask_wkb(mask3857, g, ty)
        if mw is False:
            continue
        jobs.append({**base, "grid": (g.z, g.x0, g.y0, g.nx, g.ny), "ty": ty, "product": product,
                     "dem": str(_dem_path(ctx, z, prefix)), "mask_wkb": mw})
    return jobs


def _write(ctx, layer: str, tiles: dict, fmt: str, kind: str, desc: str, extra_md: dict | None = None,
           encoding: str | None = None, t0: float | None = None, bbox=None, attribution: str = ATTR_3DEP,
           extra_info: dict | None = None) -> dict:
    out = tiles_dir(ctx) / f"{layer}.pmtiles"
    bb = [round(v, 6) for v in (bbox or data_bbox(ctx))]
    md = {"name": layer, "description": f"{desc}.", "attribution": attribution, "type": "overlay",
          "format": raster.MANIFEST_ENCODING.get(fmt, fmt), **(extra_md or {})}
    stats = raster.write_pmtiles(out, tiles, raster.TILE_TYPE[fmt], bb, md)
    zs = sorted(int(z) for z in stats)
    info = {"layer": layer, "file": f"tiles/{layer}.pmtiles", "kind": kind,
            "encoding": encoding or raster.MANIFEST_ENCODING[fmt], "minzoom": zs[0], "maxzoom": zs[-1],
            "bounds": bb, "size_bytes": out.stat().st_size, "per_zoom": stats,
            "seconds": round(time.time() - t0, 1) if t0 else None, **(extra_info or {})}
    _save_stats(ctx, layer, info)
    ctx.log(f"  {layer}: {out.stat().st_size / 1e6:.1f} MB " +
            ", ".join(f"z{z} {s['tiles']}t {s['bytes'] / 1e6:.1f}MB" for z, s in stats.items()))
    return info


def step_hillshade(ctx) -> None:
    if no_land(ctx, "hillshade"):
        return
    cfg = config(ctx.region.id)["hillshade"]
    t0 = time.time()
    m = land_clip(ctx, 3857)
    tiles = {}
    for z in range(cfg["minzoom"], cfg["maxzoom"] + 1):
        zf = cfg.get("z_factor", 1.0) * (cfg.get("z_factor_lowzoom", 1.0) if z <= 10 else 1.0)
        jobs = _jobs(ctx, "hillshade", z, {"fmt": cfg["encoding"], "quality": cfg.get("quality", 80),
                                           "z_factor": zf}, m)
        tiles.update(tiling.run_jobs(jobs)[0])
    _write(ctx, "hillshade", tiles, cfg["encoding"], "raster",
           "Hillshade (grey, lit from NW 45 deg) from USGS 3DEP 1/3 arc-second; land only", t0=t0)


def step_terrain_rgb(ctx) -> None:
    if no_land(ctx, "terrain-rgb"):
        return
    cfg = config(ctx.region.id)["terrain_rgb"]
    t0 = time.time()
    m = land_clip(ctx, 3857)
    tiles = {}
    for z in range(cfg["minzoom"], cfg["maxzoom"] + 1):
        jobs = _jobs(ctx, "rgb", z, {"fmt": cfg["encoding"], "quantize_m": cfg["quantize_m"]}, m)
        tiles.update(tiling.run_jobs(jobs)[0])
    _write(ctx, "terrain-rgb", tiles, cfg["encoding"], "raster-dem",
           f"Mapbox terrain-RGB elevation (h = -10000 + (R*65536+G*256+B)*0.1 m), values rounded to "
           f"{cfg['quantize_m']} m; land only (water = 0 m)", encoding="mapbox",
           extra_md={"gisnav:image_format": raster.MANIFEST_ENCODING[cfg["encoding"]],
                     "gisnav:quantize_m": cfg["quantize_m"]}, t0=t0)


def step_slope(ctx) -> None:
    if no_land(ctx, "slope"):
        return
    cfg_all = config(ctx.region.id)
    cfg, bands = cfg_all["slope"], cfg_all["slope_bands_deg"]
    pal = [tuple(int(b["color"][i:i + 2], 16) for i in (1, 3, 5)) for b in bands]
    t0 = time.time()
    zmax = cfg["maxzoom"]
    base = {"fmt": cfg["encoding"], "palette": pal, "bands": [{"lo": b["lo"], "hi": b["hi"]} for b in bands]}
    jobs = _jobs(ctx, "slope", zmax, base, land_clip(ctx, 3857))   # None (no clip) for land-only regions
    tiles, strips = tiling.run_jobs(jobs, keep_extra=True)
    g = zoom_grid(data_bbox(ctx), zmax)
    arr = np.zeros((g.height, g.width), np.uint8)
    for ty in list(strips):                         # pop as we go: never hold the strips and the array whole
        arr[ty * TILE:(ty + 1) * TILE] = strips.pop(ty)
    for z in range(zmax - 1, cfg["minzoom"] - 1, -1):
        glo = zoom_grid(data_bbox(ctx), z)
        arr = raster.downsample2(arr, g, glo, cfg.get("lowzoom_resampling", "max"))
        g = glo
        jobs = [{**base, "grid": (g.z, g.x0, g.y0, g.nx, g.ny), "ty": ty, "product": "slope",
                 "array": arr[ty * TILE:(ty + 1) * TILE]} for ty in range(g.ny)]
        tiles.update(tiling.run_jobs(jobs)[0])
    legend = [{"class": k, "label": b["label"], "lo_deg": b["lo"], "hi_deg": b["hi"], "color": b["color"]}
              for k, b in enumerate(bands, start=1)]
    _write(ctx, "slope", tiles, cfg["encoding"], "raster",
           "Slope-angle bands (deg) from USGS 3DEP 1/3 arc-second, computed on the z%d grid; lower zooms keep the "
           "steepest band (max)" % zmax, extra_md={"gisnav:legend": json.dumps(legend)}, t0=t0)


def step_contours(ctx) -> None:
    import shapely
    import geopandas as gpd
    from . import contours
    if no_land(ctx, "contours"):
        return
    cfg = config(ctx.region.id)["contours"]
    w = wd(ctx)
    t0 = time.time()
    src_date = json.loads((w / "dem-sources.json").read_text())["edition_date"]
    gp = w / "contours.gpkg"
    traced = {}
    for zd in sorted(set(cfg["dem_zoom"].values())):
        sg = cfg["smooth_sigma_px"]
        name = f"raw_z{zd}_s{sg}"
        ft = contours.smooth_to_feet(_dem_path(ctx, zd), w / f"dem_ft_z{zd}_s{sg}.tif", sg)
        done = w / f".traced_{name}_{cfg['interval_ft']}"
        if not done.exists():
            contours.trace(ft, gp, name, cfg["interval_ft"])
            done.write_text("ok")
        traced[zd] = name
    bb = data_bbox(ctx)
    clip = shapely.box(*gpd.GeoSeries([shapely.box(*bb)], crs=4326).to_crs(3857).total_bounds)
    m = land_clip(ctx, 3857)
    if m is not None:
        clip = shapely.intersection(m, clip)
    clip = contours.Clipper(clip)
    layers, counts = {}, {}
    for z in range(cfg["minzoom"], cfg["maxzoom"] + 1):
        g = contours.generalise(gp, traced[cfg["dem_zoom"][z]], z, cfg, clip=clip, src_id="usgs-3dep",
                                src_date=src_date or "", index_only=z < cfg["full_from_zoom"])
        g.to_file(gp, layer=f"contours_z{z}", engine="pyogrio")
        layers[z] = f"contours_z{z}"
        counts[z] = {"lines": int(len(g)), "vertices": int(shapely.get_num_coordinates(g.geometry.values).sum())}
    out = tiles_dir(ctx) / "contours.pmtiles"
    contours.to_pmtiles(gp, layers, "contours", out, extent=cfg.get("extent", 1024), buffer=cfg.get("buffer", 20),
                        description=f"Contours {cfg['interval_ft']} ft, index {cfg['index_ft']} ft.")
    stats = {}
    for z, _, _, b in raster.iter_pmtiles(out):
        s = stats.setdefault(str(z), {"tiles": 0, "bytes": 0, "max_tile": 0})
        s["tiles"] += 1
        s["bytes"] += len(b)
        s["max_tile"] = max(s["max_tile"], len(b))
    info = {"layer": "contours", "file": "tiles/contours.pmtiles", "kind": "vector", "encoding": "mvt",
            "minzoom": cfg["minzoom"], "maxzoom": cfg["maxzoom"], "bounds": bb, "size_bytes": out.stat().st_size,
            "per_zoom": stats, "features_per_zoom": counts, "vector_layers": ["contours"],
            "interval_ft": cfg["interval_ft"], "index_ft": cfg["index_ft"], "seconds": round(time.time() - t0, 1)}
    _save_stats(ctx, "contours", info)
    ctx.log(f"  contours: {out.stat().st_size / 1e6:.1f} MB")


# ---------------------------------------------------------------- manifest part

SOURCES = {
    "usgs-3dep": {"name": "USGS 3DEP 1/3 arc-second DEM (COG, AWS)",
                  "url": "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/",
                  "licence": "US public domain (USGS)"},
    "ncei-cudem": {"name": "NOAA NCEI CUDEM 1/9 arc-second topobathy tiles",
                   "url": "https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/NCEI_ninth_Topobathy_2014_8483/",
                   "licence": "US public domain (NOAA)"},
    "nrcan-mrdem": {"name": "NRCan Medium Resolution Digital Elevation Model (MRDEM) 30 m DTM (COG); fills the "
                           "land 3DEP does not cover (Canada)",
                    "url": "https://open.canada.ca/data/en/dataset/18752265-bda3-498c-a4ba-9dfe68cb98da",
                    "licence": "Open Government Licence - Canada 2.0 (contains information licensed under the Open "
                               "Government Licence - Canada)"},
    "lake-bathymetry": {"name": "Bathymetry (10m) of Yellowstone Lake, NPS Yellowstone Spatial Analysis Center",
                        "url": "https://irma.nps.gov/DataStore/Reference/Profile/1021256",
                        "licence": "US public domain (NPS); no access or use constraints stated"},
}


def step_manifest(ctx) -> None:
    w = wd(ctx)
    today = dt.date.today().isoformat()
    layers, used, defs = [], {}, {}
    descr = {"hillshade": "Land hillshade", "contours": "Land contours", "terrain-rgb": "Terrain-RGB elevation",
             "slope": "Slope-angle bands 27-29, 30-34, 35-45, 46+ deg", "topobathy": "Continuous land/sea surface",
             "lake-bathy": "Lake depth areas and contours"}
    skip_dem = (w / NO_LAND).exists()
    ds = w / "dem-sources.json"
    dsrc = json.loads(ds.read_text()) if ds.exists() else {}
    fill = dsrc.get("fill")
    for f in sorted(w.glob("stats-*.json")):
        s = json.loads(f.read_text())
        if skip_dem and s["layer"] in DEM_LAYERS:
            continue
        srcs = s.get("sources", ["usgs-3dep"])
        if fill and s["layer"] in DEM_LAYERS:
            srcs = [*srcs, fill["source"]]
        e = {"id": s["layer"], "file": s["file"], "kind": s["kind"], "encoding": s["encoding"],
             "minzoom": int(s["minzoom"]), "maxzoom": int(s["maxzoom"]), "bounds": s["bounds"], "sources": srcs,
             "description": descr.get(s["layer"], s["layer"]) + "."}
        if s.get("vector_layers"):
            e["vector_layers"] = s["vector_layers"]
        if s["layer"] == "terrain-rgb":
            e["optional"] = True
        if s.get("notes"):
            e["notes"] = s["notes"]
        layers.append(e)
        for sid in srcs:
            used[sid] = s.get("source_editions", {}).get(sid)
            defs.update(s.get("source_defs", {}))
    sources = []
    for sid, ed in used.items():
        base = SOURCES.get(sid) or defs[sid]
        if sid == "usgs-3dep":
            ed = {"edition": "current (tiles " + ", ".join(f"{k} {v}" for k, v in sorted(dsrc.get("tiles", {}).items()))
                  + ")", "edition_date": dsrc.get("edition_date")}
        if fill and sid == fill["source"]:
            ed = {"edition": f"current (Last-Modified {fill.get('edition_date')})", "edition_date": fill.get("edition_date")}
        ed = ed or {"edition": "unknown", "edition_date": None}
        sources.append({"id": sid, **base, "edition": ed["edition"], "edition_date": ed["edition_date"],
                        "retrieved": ed.get("retrieved", today)})
    part = {"layers": layers, "sources": sources}
    (w / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    ctx.log(f"  manifest-part: {len(layers)} layers, {len(sources)} sources")
