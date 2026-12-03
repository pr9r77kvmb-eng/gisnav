"""Imagery priority classes for the Bahamas (docs/bahamas-imagery-hierarchy.md, decisions 0020/0021 PROPOSED).

Inputs: data/work/bahamas/research/poi-verified.geojson (points, flat polygons, route lines), the mask
(mask.gpkg: land, seam, shallow). Output: data/work/bahamas/priority/classes.gpkg, one layer per class (P1..P4) plus
`coverage`, each the area where imagery of that class is drawn (already cut to imagery water). A place belongs to the
best (lowest-numbered) class that covers it; the layers do not overlap.

  P1  harbours, marinas, anchorages, cuts/passes/bars/channels: buffer by coordinate confidence
  P2  dive and fishing spots whose depth_min_m is unknown or at most the cap (buffer by confidence); flats as drawn
  P3  coastal band (COAST_M from land) + route corridors (ROUTE_M either side)
  P4  everything else at most the depth cap inside the coverage area
  coverage = land + COVER_M, route corridors, P1, P2 (owner: open water ~30 mi offshore off any route needs none)
  outside = imagery water outside coverage: Sentinel-2 only (owner ruling 2026-11-30, decision 0020)
The Sentinel-2 layer covers P1-P4 + outside, which is all imagery water (s2_area); high-res stays on P1-P3.
Imagery water = `shallow` (at most the cap) + tidal seam, minus land farther than SEAM_M from the coast.
"""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import pyogrio
import shapely

from . import paths
from .mask import SEAM_M, _union, area_km2, buffer_m, read_layer, shelf_band, shelf_margin_m
from .regions import get

REGION = "bahamas"
P1_KINDS = {"harbour", "marina", "anchorage", "cut"}
P2_KINDS = {"dive_site", "fishing_spot", "flat"}
BUFFER_M = {"P1": {"high": 1000, "med": 1000, "low": 2000}, "P2": {"high": 1000, "med": 1000, "low": 2000}}
COAST_M = 8047.0          # 5 statute miles
ROUTE_M = 3000.0          # either side of a route line
COVER_M = 48280.0         # 30 statute miles
LAYERS = ["P1", "P2", "P3", "P4", "coverage", "outside"]


def out_path() -> Path:
    return paths.work(REGION, "priority") / "classes.gpkg"


def crs() -> str:
    return get(REGION).rules["metric_crs"]


def _buf(gdf: gpd.GeoDataFrame, cls: str) -> shapely.Geometry:
    if gdf.empty:
        return shapely.Polygon()
    c = crs()
    m = gdf.to_crs(c)
    r = m["confidence"].map(BUFFER_M[cls]).fillna(BUFFER_M[cls]["low"])
    return gpd.GeoSeries(m.geometry.buffer(r, quad_segs=8), crs=c).to_crs(4326).union_all()


def margin_m() -> float:
    return shelf_margin_m(get(REGION).rules)


def imagery_water(shallow=None, margin: float | None = None) -> shapely.Geometry:
    """`shallow` (water at most the cap) plus the seaward shelf margin (water within `imagery_shelf_margin_m` of the
    cap line, decision 0045) plus tidal wetlands, kept off land beyond the 200 m seam."""
    shallow = read_layer(REGION, "shallow") if shallow is None else shallow
    margin = margin_m() if margin is None else margin
    if margin:
        shallow = shallow.union(shelf_band(shallow, read_layer(REGION, "marine"), margin, crs=crs()))
    seam = read_layer(REGION, "seam")
    land_inner = buffer_m(read_layer(REGION, "land"), -SEAM_M, crs=crs())
    return shallow.union(seam).difference(land_inner)


def build(poi: gpd.GeoDataFrame, shallow=None, log=print) -> dict:
    """poi: verified features (points, flat polygons, route lines) with kind, confidence, depth_min_m."""
    cap = get(REGION).rules["imagery_depth_cap_m"]
    c = crs()
    if "drives_imagery" in poi:                     # set by the verification pass (deep dive sites, offshore grounds)
        poi = poi[poi["drives_imagery"].fillna(True).astype(bool)]
    pts = poi[poi.geometry.geom_type == "Point"]
    p1 = _buf(pts[pts["kind"].isin(P1_KINDS)], "P1")
    p2pts = pts[pts["kind"].isin(P2_KINDS)]
    p2pts = p2pts[p2pts["depth_min_m"].isna() | (p2pts["depth_min_m"] <= cap)]
    flats = poi[poi.geometry.geom_type.isin(["Polygon", "MultiPolygon"]) & poi["kind"].isin(P2_KINDS)]
    p2 = _union([_buf(p2pts, "P2"), flats.union_all() if len(flats) else shapely.Polygon()])
    routes = poi[poi.geometry.geom_type.isin(["LineString", "MultiLineString"])]
    corridors = buffer_m(routes.union_all(), ROUTE_M, simplify_m=0, crs=c) if len(routes) else shapely.Polygon()
    land = read_layer(REGION, "land").union(read_layer(REGION, "inland_water"))
    coast = buffer_m(land, COAST_M, simplify_m=20, crs=c)
    coverage = _union([buffer_m(land, COVER_M, simplify_m=50, crs=c), corridors, p1, p2])
    all_water = imagery_water(shallow)
    water = all_water.intersection(coverage)
    shapely.prepare(water)
    out, taken = {}, shapely.Polygon()
    for name, g in (("P1", p1), ("P2", p2), ("P3", coast.union(corridors)), ("P4", coverage)):
        g = g.intersection(water).difference(taken)
        out[name] = shapely.make_valid(g)
        taken = taken.union(g)
        log(f"  {name}: {area_km2(out[name], c):,.0f} km2")
    out["coverage"] = coverage
    out["outside"] = shapely.make_valid(all_water.difference(coverage))
    log(f"  outside: {area_km2(out['outside'], c):,.0f} km2")
    p = out_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp.gpkg")
    tmp.unlink(missing_ok=True)
    for name in LAYERS:
        parts = [g for g in shapely.get_parts(out[name]) if g.geom_type in ("Polygon", "MultiPolygon")]
        gdf = gpd.GeoDataFrame({"cls": [name] * len(parts)}, geometry=parts, crs=4326)
        pyogrio.write_dataframe(gdf, tmp, layer=name, geometry_type="MultiPolygon", promote_to_multi=True)
    tmp.replace(p)
    stats = {k: round(area_km2(out[k], c), 1) for k in LAYERS}
    stats["imagery_water_km2_in_coverage"] = round(area_km2(water, c), 1)
    stats["params"] = {"buffer_m": BUFFER_M, "coast_m": COAST_M, "route_m": ROUTE_M, "cover_m": COVER_M,
                       "depth_cap_m": cap, "shelf_margin_m": margin_m()}
    with p.with_name("classes-stats.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(stats, f, indent=1)
    return stats


def read(name: str) -> shapely.Geometry:
    return _union(list(pyogrio.read_dataframe(out_path(), layer=name).geometry))


def outside() -> shapely.Geometry:
    """Imagery water outside coverage; computed from the mask for a classes.gpkg built before the layer existed."""
    if "outside" in pyogrio.list_layers(out_path())[:, 0]:
        return read("outside")
    return imagery_water().difference(read("coverage"))


def s2_area() -> shapely.Geometry:
    """Where the Sentinel-2 layer draws: every class plus the water outside coverage."""
    return _union([read(k) for k in ("P1", "P2", "P3", "P4")] + [outside()])
