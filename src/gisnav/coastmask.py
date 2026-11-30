"""Masks for regions without ENC (rules.mask = osm-coastline; bahamas; decision 0023 PROPOSED).

Same layers as mask.py (docs/masks.md), from OSM only:
  land         coastline land rings (gisnav.coastline) minus inland_water
  inland_water OSM natural=water / water=* polygons whose interior point lies on coastline land
  marine       (extract polygon, e.g. Geofabrik bahamas.poly, inside the box) minus coastline land
  seam         OSM tidal wetlands (wetland = mangrove, tidalflat, saltmarsh, marsh, swamp, saltern), and 200 m either
               side of the coastline
  land_clip    (land + inland_water) + 200 m
  marine_clip  marine + 200 m (cut to the extract polygon)
The depth layer `shallow` (water at most rules.imagery_depth_cap_m deep) is added by gisnav.depthmask.
Buffers and areas in rules.metric_crs (an Albers equal-area cone fitted to the region).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import shapely
from shapely.geometry import shape
from shapely.geometry import box as sbox

from . import coastline, paths
from .mask import SEAM_M, _union, area_km2, buffer_m, write_mask
from .pipeline import Ctx

SEAM_WETLANDS = {"mangrove", "tidalflat", "saltmarsh", "marsh", "swamp", "saltern"}


def extract_pbf(region_rules: dict) -> Path:
    name = region_rules["osm_extract"].rsplit("/", 1)[-1]
    d = paths.DATA / "raw" / "osm-geofabrik"
    cands = sorted(p for p in d.glob(f"{name}-*.osm.pbf") if not p.name.endswith(".part"))
    if not cands:
        raise RuntimeError(f"no {name}-YYMMDD.osm.pbf in {d}: download the Geofabrik extract first")
    return cands[-1]


def read_poly(path: Path) -> shapely.Geometry:
    """Osmosis .poly file -> polygon (first ring of each section; '!' sections are holes)."""
    rings, holes, cur, hole = [], [], None, False
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        t = line.strip()
        if not t:
            continue
        if t == "END":
            if cur is not None:
                (holes if hole else rings).append(cur)
                cur = None
            continue
        if cur is None:
            hole, cur = t.startswith("!"), []
            continue
        x, y = map(float, t.split())
        cur.append((x, y))
    g = shapely.union_all([shapely.Polygon(r) for r in rings])
    for h in holes:
        g = g.difference(shapely.Polygon(h))
    return g


def _seq_polys(seq: Path):
    with seq.open(encoding="utf-8") as f:
        for row in f:
            row = row.strip().lstrip("\x1e")
            if row:
                d = json.loads(row)
                yield d.get("properties", {}), shape(d["geometry"])


def osm_water_wetlands(pbf: Path, work: Path) -> tuple[list, list]:
    """(water polygons, tidal wetland polygons) from the extract (osmium, cached)."""
    out = work / "water.geojsonseq"
    if not (out.exists() and out.stat().st_mtime >= pbf.stat().st_mtime):
        flt = work / "water.osm.pbf"
        subprocess.run(["osmium", "tags-filter", "-O", "-o", str(flt), str(pbf), "nwr/natural=water",
                        "nwr/natural=wetland", "nwr/water"], check=True)
        subprocess.run(["osmium", "export", "-O", "-f", "geojsonseq", "-o", str(out), str(flt),
                        "--geometry-types=polygon"], check=True)
    water, wet = [], []
    for props, g in _seq_polys(out):
        if g.geom_type not in ("Polygon", "MultiPolygon"):
            continue
        g = shapely.make_valid(g)
        if props.get("natural") == "wetland":
            if props.get("wetland") in SEAM_WETLANDS:
                wet.append(g)
        elif props.get("natural") == "water" or props.get("water"):
            water.append(g)
    return water, wet


def build_osm_coastline(ctx: Ctx) -> dict:
    rules = ctx.region.rules
    crs = rules.get("metric_crs", "EPSG:6933")
    pbf = extract_pbf(rules)
    work = ctx.work("mask")
    lines = coastline.read_lines(coastline.export_coastline(pbf, work))
    coast_land, cstats = coastline.land_polygons(lines)
    ctx.log(f"coastline: {cstats['rings']} rings from {cstats['ways']} ways, {cstats['open_chains']} open chains")
    box = sbox(*ctx.bbox)
    within = box
    if rules.get("marine_within") == "geofabrik-poly":
        poly = paths.DATA / "raw" / "osm-geofabrik" / (rules["osm_extract"].rsplit("/", 1)[-1] + ".poly")
        within = read_poly(poly).intersection(box)
    coast_land = coast_land.intersection(box)
    water, wet = osm_water_wetlands(pbf, work)
    shapely.prepare(coast_land)
    inland = [g for g in water if coast_land.contains(g.representative_point())]
    inland_u = _union(inland).intersection(coast_land)
    land = coast_land.difference(inland_u)
    marine = within.difference(coast_land)
    coast_band = buffer_m(coast_land.boundary, SEAM_M, crs=crs).intersection(within)
    wet_u = _union(wet).intersection(within)
    land_clip = buffer_m(coast_land, SEAM_M, crs=crs).intersection(box)
    # marine_clip = marine + 200 m: everything in `within` except land farther than 200 m from the coast
    marine_clip = within.difference(buffer_m(coast_land, -SEAM_M, crs=crs))
    out = paths.mask_gpkg(ctx.region.id) if not ctx.tiny_bbox else ctx.work("mask") / "mask-tiny.gpkg"
    write_mask(out, {"land": [("osm_coastline", land)], "inland_water": [("osm_water", inland_u)],
                     "marine": [("marine", marine)],
                     "seam": [("tidal_wetland", wet_u), ("coast_band_200m", coast_band)],
                     "land_clip": [("land_clip", land_clip)], "marine_clip": [("marine_clip", marine_clip)]})
    stats = {"region": ctx.region.id, "method": "OSM coastline rings (gisnav.coastline) + OSM water/wetlands; "
             "marine inside the Geofabrik extract polygon", "osm_extract": pbf.name, "metric_crs": crs,
             "coastline": {k: v for k, v in cstats.items() if k != "open_chain_ends"},
             "open_chain_ends": cstats["open_chain_ends"],
             "area_km2": {"coastline_land": area_km2(coast_land, crs), "land": area_km2(land, crs),
                          "inland_water": area_km2(inland_u, crs), "marine": area_km2(marine, crs),
                          "tidal_wetland": area_km2(wet_u, crs)}}
    stats["area_km2"] = {k: round(v, 1) for k, v in stats["area_km2"].items()}
    with (out.parent / (out.stem + "-stats.json")).open("w", encoding="utf-8", newline="\n") as f:
        json.dump(stats, f, indent=1)
    return stats
