"""Mask for a region with a mainland coast and a foreign shore (rules.mask = osm-land-polygons; salish-cascades,
decision 0040 D2, PROPOSED).

The 0023 coastline rings (gisnav.coastline) use closed rings only, so a mainland coast that leaves the extract would
come out as sea. OSM land polygons (osmdata.openstreetmap.de, closed world-wide by osmcoastline) are used instead:
  land         OSM land polygons cut to the box (both countries) minus inland_water
  inland_water OSM natural=water / water=* polygons (the region's Geofabrik extracts) whose interior point is on land
  marine       the US side of the box (cut by the NOAA US-Canada boundary, rules.border) minus land
  nochart      the box minus land, inland water and marine: foreign salt water, drawn as water without chart data
  seam         OSM tidal wetlands and 200 m either side of the coastline, on the whole box (both countries)
  land_clip    land + inland water + 200 m (both countries)
  marine_clip  marine and US inland water + 200 m, stopping at the boundary (nothing charted crosses into foreign
               water). Inland water is in it because OSM land polygons count lakes as land while NOAA charts some
               of them (Lake Washington, Lake Union, the Ship Canal), as on Lake Tahoe; elsewhere it holds no chart.
Land is read from a frame slightly larger than the box, so the box edge is never taken for a shore. Buffers and areas
in rules.metric_crs. The border split is always made on the full region box (named points may lie outside a tiny
bbox) and then cut to the bbox.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pyogrio
import shapely
from shapely.geometry import Point
from shapely.geometry import box as sbox

from . import fetch, paths
from .mask import SEAM_M, _polys, _union, area_km2, buffer_m, write_mask
from .pipeline import Ctx

METHOD = "osm-land-polygons"
LAND_POLYGONS_URL = "https://osmdata.openstreetmap.de/download/land-polygons-split-4326.zip"
LAND_POLYGONS_SHP = "land-polygons-split-4326/land_polygons.shp"
BOUNDARY_URL = "https://maritimeboundaries.noaa.gov/downloads/USMaritimeLimitsAndBoundariesSHP.zip"
BOUNDARY_SHP = "USMaritimeLimitsNBoundaries.shp"
FRAME_DEG = 0.02          # land and lines are read this far past the box (>= 1.4 km, well over the 200 m seam)
LINE_FRAME_DEG = 0.05     # boundary lines are carried this far past the box so they cross its edge


# ---------------------------------------------------------------- inputs

def land_polygons_zip() -> Path:
    return fetch.fetch(LAND_POLYGONS_URL, "osm-land-polygons", timeout=7200)


def boundary_zip() -> Path:
    return fetch.fetch(BOUNDARY_URL, "noaa-maritime-boundaries")


def read_land(zip_path: Path, bounds) -> shapely.Geometry:
    """Union of the OSM land polygons (split 4326) that touch bounds, cut to bounds."""
    frame = sbox(*bounds)
    g = pyogrio.read_dataframe(f"/vsizip/{zip_path}/{LAND_POLYGONS_SHP}", bbox=tuple(bounds), columns=[])
    if g.empty:
        return shapely.Polygon()
    return _polys(shapely.make_valid(_union(list(g.geometry))).intersection(frame))


def boundary_lines(zip_path: Path, bounds, feat_types) -> list:
    """The boundary file's lines of the given FEAT_TYPEs that touch bounds (whole lines, not cut)."""
    g = pyogrio.read_dataframe(f"/vsizip/{zip_path}/{BOUNDARY_SHP}", bbox=tuple(bounds),
                               columns=["FEAT_TYPE", "NOTE"])
    g = g[g["FEAT_TYPE"].isin(list(feat_types))]
    return [p for geom in g.geometry for p in shapely.get_parts(geom) if not p.is_empty]


def extract_water_wetlands(pbfs: list[Path], bbox, work: Path) -> tuple[list, list]:
    """(water, tidal wetland) polygons from each extract, clipped to bbox first (osmium extract, cached)."""
    import subprocess
    from .coastmask import osm_water_wetlands
    water, wet = [], []
    b = ",".join(f"{x:.6f}" for x in bbox)
    for pbf in pbfs:
        d = work / f"osm-{pbf.name.split('-')[0]}"
        d.mkdir(parents=True, exist_ok=True)
        clip = d / "clip.osm.pbf"
        stamp = d / "clip-bbox.txt"
        if not (clip.exists() and clip.stat().st_mtime >= pbf.stat().st_mtime and stamp.exists()
                and stamp.read_text(encoding="utf-8") == b):
            stamp.unlink(missing_ok=True)              # a failed extract must not leave the old stamp beside it
            subprocess.run(["osmium", "extract", "-b", b, "-s", "smart", "-S", "types=multipolygon",
                            "--overwrite", "-o", str(clip), str(pbf)], check=True)
            stamp.write_text(b, encoding="utf-8")
            (d / "water.geojsonseq").unlink(missing_ok=True)
        w, t = osm_water_wetlands(clip, d)
        water += w
        wet += t
    return water, wet


# ---------------------------------------------------------------- border

def us_side(box: shapely.Geometry, lines: list, us_points: dict, not_us_points: dict) -> tuple[shapely.Geometry, dict]:
    """The part of box on the US side of the boundary lines: the faces of the box cut by the lines that hold any of
    us_points. Raises when a not_us point falls on that side, or when a US point is outside the box: a line that does
    not cross the box leaves one face (the whole box), which then holds the foreign points too."""
    frame = box.buffer(LINE_FRAME_DEG, join_style="mitre")
    cut = [shapely.intersection(ln, frame) for ln in lines]
    edges = shapely.union_all([box.boundary, *[c for c in cut if not c.is_empty]])
    faces = [f for f in shapely.get_parts(shapely.polygonize(shapely.get_parts(edges)))
             if not f.is_empty and box.contains(f.representative_point())]
    pts = {n: Point(p) for n, p in us_points.items()}
    outside = [n for n, p in pts.items() if not box.covers(p)]
    if outside:
        raise RuntimeError(f"border: US points outside the box: {outside}")
    us_faces = [f for f in faces if any(f.covers(p) for p in pts.values())]
    us = _union(us_faces)
    wrong = [n for n, p in not_us_points.items() if us.covers(Point(p))]
    rep = {"faces": len(faces), "us_faces": len(us_faces), "lines": len(lines),
           "us_points": {n: True for n in pts}, "not_us_points": {n: not us.covers(Point(p))
                                                                  for n, p in not_us_points.items()}}
    if wrong:
        raise RuntimeError(f"border: {wrong} fall on the US side; the boundary line does not split the box "
                           f"({len(faces)} faces)")
    return us, rep


# ---------------------------------------------------------------- layers

def layers(box, frame, land_frame, us, water: list, wet: list, crs: str, seam_m: float = SEAM_M) -> dict:
    """Mask layers (name -> geometry) from the land of `frame` (a rectangle larger than box: land_frame), the US side of box, OSM water and
    tidal wetland polygons. Pure geometry (tests call it with synthetic shapes)."""
    coast_land = _polys(land_frame.intersection(box))
    shapely.prepare(coast_land)
    # a lake counts as inland water when the part of it inside the box has its interior point on land (a lake that
    # crosses the box edge, e.g. Lake Chelan, has its own interior point outside the box)
    inland = []
    for g in water:
        part = _polys(shapely.intersection(g, box))
        if not part.is_empty and coast_land.contains(part.representative_point()):
            inland.append(part)
    inland_u = _polys(_union(inland).intersection(coast_land))
    land = _polys(coast_land.difference(inland_u))
    us_box = _polys(us.intersection(box))
    marine = _polys(us_box.difference(coast_land))
    nochart = _polys(box.difference(coast_land).difference(us_box))
    shore = shapely.intersection(land_frame.boundary, box)       # the frame edges lie outside the box
    coast_band = buffer_m(shore, seam_m, crs=crs).intersection(box) if not shore.is_empty else shapely.Polygon()
    wet_u = _polys(_union(wet).intersection(box))
    land_inner = buffer_m(_polys(land_frame.difference(inland_u)), -seam_m, crs=crs)
    sea_frame = _polys(frame.difference(land_frame))
    land_clip = _polys(box.difference(buffer_m(sea_frame, -seam_m, crs=crs)))
    marine_clip = _polys(us_box.difference(land_inner))
    return {"land": land, "inland_water": inland_u, "marine": marine, "nochart": nochart,
            "coast_band": _polys(coast_band), "tidal_wetland": wet_u, "land_clip": land_clip,
            "marine_clip": marine_clip, "coast_land": coast_land}


def frame_of(box, deg: float = FRAME_DEG):
    w, s, e, n = box.bounds
    return sbox(w - deg, s - deg, e + deg, n + deg)


def build_osm_land_polygons(ctx: Ctx) -> dict:
    from .land.osm import state_files
    rules = ctx.region.rules
    crs = rules["metric_crs"]
    border = rules["border"]
    box = sbox(*ctx.bbox)
    frame = frame_of(box)
    lzip, bzip = land_polygons_zip(), boundary_zip()
    land_frame = read_land(lzip, frame.bounds)
    region_box = sbox(*ctx.region.box.bbox)
    lines = boundary_lines(bzip, region_box.buffer(LINE_FRAME_DEG, join_style="mitre").bounds, border["feat_types"])
    us, brep = us_side(region_box, lines, border["us_points"], border.get("not_us_points", {}))
    pbfs = state_files(ctx.region.id)
    water, wet = extract_water_wetlands(pbfs, frame.bounds, ctx.work("mask") / ("tiny" if ctx.tiny_bbox else ""))
    L = layers(box, frame, land_frame, us, water, wet, crs)
    out = paths.mask_gpkg(ctx.region.id) if not ctx.tiny_bbox else ctx.work("mask") / "mask-tiny.gpkg"
    write_mask(out, {"land": [("osm_land_polygons", L["land"])], "inland_water": [("osm_water", L["inland_water"])],
                     "marine": [("us_water", L["marine"])],
                     "seam": [("tidal_wetland", L["tidal_wetland"]), ("coast_band_200m", L["coast_band"])],
                     "land_clip": [("land_clip", L["land_clip"])], "marine_clip": [("marine_clip", L["marine_clip"])],
                     "nochart": [("foreign_water", L["nochart"])]})
    stats = {"region": ctx.region.id, "mask": METHOD,
             "method": "OSM land polygons (osmdata.openstreetmap.de, split 4326) + OSM water/wetlands from the "
                       "Geofabrik extracts; marine = US side of the NOAA US-Canada boundary; nochart = the rest of "
                       "the salt water (decision 0040 D2)",
             "built": dt.datetime.now().isoformat(timespec="seconds"),
             "land_polygons": {"file": lzip.name, "bytes": lzip.stat().st_size,
                               "file_date": dt.date.fromtimestamp(lzip.stat().st_mtime).isoformat()},
             "boundary": {"file": bzip.name, "feat_types": list(border["feat_types"]), **brep},
             "osm_extracts": [p.name for p in pbfs], "metric_crs": crs,
             "area_km2": {k: round(area_km2(L[k], crs), 1) for k in
                          ("coast_land", "land", "inland_water", "marine", "nochart", "tidal_wetland", "land_clip",
                           "marine_clip")}}
    with (out.parent / (out.stem + "-stats.json")).open("w", encoding="utf-8", newline="\n") as f:
        json.dump(stats, f, indent=1)
    return stats
