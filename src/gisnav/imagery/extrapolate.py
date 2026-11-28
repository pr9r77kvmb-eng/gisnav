"""Extrapolate sub-box imagery sizes to full regions (per-km2 densities by zoom and surface class)."""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import shapely
from pyproj import Geod
from shapely.geometry import shape
from shapely.ops import unary_union

from .. import paths
from . import sizing as S
from . import stac, tiles as T

GEOD = Geod(ellps="WGS84")
ZOOMS = list(range(S.MINZOOM, 18))
CAPS = (14, 15, 16, 17)


def box_area_km2(b: list[float]) -> float:
    return abs(GEOD.polygon_area_perimeter([b[0], b[2], b[2], b[0]], [b[1], b[1], b[3], b[3]])[0]) / 1e6


def geom_area_km2(g) -> float:
    return float(gpd.GeoSeries([g], crs=4326).to_crs(5070).area.iloc[0] / 1e6)


def annotate(table: list[dict], land_union=None) -> None:
    """Add area_km2 (ground area x NAIP cover) and land_frac (0..1; 1 for an all-land sub-box) to each tile row."""
    if land_union is None:
        for r in table:
            r["land_frac"] = 1.0
    else:
        boxes = [shapely.box(*T.tile_lonlat_bbox(r["z"], r["x"], r["y"])) for r in table]
        inter = shapely.area(shapely.intersection(land_union, boxes))
        full = shapely.area(boxes)
        for r, a, f in zip(table, inter, full):
            r["land_frac"] = float(a / f) if f else 0.0
    for r in table:
        r["area_km2"] = T.tile_area_km2(r["z"], r["y"]) * r["cover"]


def densities(table: list[dict], enc: str, cls: str | None) -> dict[int, dict]:
    """Bytes per km2 per zoom for a surface class (land: land_frac >= 0.5, water: < 0.5, None: all tiles).
    low_q25 / high_q75 = density of the lightest / heaviest quartile of tiles (a land-cover variety bound)."""
    out = {}
    for z in ZOOMS:
        rows = [r for r in table if r["z"] == z and enc in r and r["area_km2"] > 0
                and (cls is None or (cls == "land") == (r["land_frac"] >= 0.5))]
        if not rows:
            continue
        d = np.array([r[enc] / r["area_km2"] for r in rows])
        w = np.array([r["area_km2"] for r in rows])
        order = np.argsort(d)
        q = max(1, len(d) // 4)
        out[z] = {"mean": float(sum(r[enc] for r in rows) / w.sum()), "n_tiles": len(rows), "area_km2": round(float(w.sum()), 2),
                  "low_q25": float(np.average(d[order[:q]], weights=w[order[:q]])),
                  "high_q75": float(np.average(d[order[-q:]], weights=w[order[-q:]]))}
    return out


def cumulative(area_km2: float, dens: dict[int, dict], key: str = "mean") -> dict[int, float]:
    """Archive size (bytes) per maxzoom cap = sum over zooms 10..cap of area x density."""
    out, tot = {}, 0.0
    for z in ZOOMS:
        if z in dens:
            tot += area_km2 * dens[z][key]
        if z in CAPS:
            out[z] = tot
    return out


def naip_coverage(bbox: list[float], mask_geom) -> dict:
    """Share of a mask covered by the newest-year NAIP footprints (STAC metadata only, no imagery read)."""
    items = stac.latest_items(bbox)
    foot = unary_union([shape(i["geometry"]) for i in items])
    inside = mask_geom.intersection(foot)
    allit = stac._items(bbox)          # every year: footprints of any NAIP vintage (older imagery could fill gaps)
    foot_any = unary_union([shape(f["geometry"]) for f in allit])
    inside_any = mask_geom.intersection(foot_any)
    total = geom_area_km2(mask_geom)
    return {"items_latest": len(items), "years": sorted({i["year"] for i in items}),
            "states": sorted({i["state"] for i in items}), "mask_km2": round(total, 1),
            "covered_km2": round(geom_area_km2(inside), 1), "covered_fraction": round(geom_area_km2(inside) / total, 4),
            "items_any_year": len(allit), "covered_km2_any_year": round(geom_area_km2(inside_any), 1),
            "covered_fraction_any_year": round(geom_area_km2(inside_any) / total, 4)}


def _land_union(region_id: str, layer: str, bbox: list[float]):
    g = gpd.read_file(paths.mask_gpkg(region_id), layer=layer, bbox=tuple(bbox), engine="pyogrio")
    return shapely.make_valid(unary_union(g.geometry.values)).intersection(shapely.box(*bbox))


def project(log=print) -> dict:
    """Combine sub-box tile tables into full-region projections. Needs the sub-box and shallow measurements."""
    wd_sf, wd_gy = S.workdir("south-florida"), S.workdir("greater-yellowstone")
    reg = __import__("gisnav.regions", fromlist=["get"])
    sf, gy = reg.get("south-florida"), reg.get("greater-yellowstone")
    bis_b, tet_b = sf.sub_boxes["biscayne-bay"].bbox, gy.sub_boxes["teton-jackson"].bbox
    encs = S.ENCS_ALL

    tet = S.read_json(wd_gy / "tiletable-teton-jackson.json")
    bis = S.read_json(wd_sf / "tiletable-biscayne-bay.json")
    shl = S.read_json(wd_sf / "tiletable-biscayne-bay-shallow.json")
    annotate(tet)
    annotate(bis, _land_union("south-florida", "land", bis_b))
    annotate(shl)

    # areas
    sf_land_clip = _land_union("south-florida", "land_clip", sf.box.bbox)
    bis_land = _land_union("south-florida", "land", bis_b)
    areas = {
        "gy_box_km2": round(box_area_km2(gy.box.bbox), 1), "teton_jackson_km2": round(box_area_km2(tet_b), 1),
        "sf_box_km2": round(box_area_km2(sf.box.bbox), 1), "sf_land_clip_km2": round(geom_area_km2(sf_land_clip), 1),
        "biscayne_box_km2": round(box_area_km2(bis_b), 1), "biscayne_land_km2": round(geom_area_km2(bis_land), 1),
    }
    areas["biscayne_water_km2"] = round(areas["biscayne_box_km2"] - areas["biscayne_land_km2"], 1)
    sh_sub = gpd.read_file(wd_sf / "shallow-mask-biscayne-bay.gpkg", layer="shallow").geometry.iloc[0]
    sh_all = gpd.read_file(wd_sf / "shallow-mask-south-florida.gpkg", layer="shallow").geometry.iloc[0]
    areas["biscayne_shallow_km2"] = round(geom_area_km2(sh_sub), 1)
    areas["sf_shallow_km2"] = round(geom_area_km2(sh_all), 1)
    ratios = {"gy_box / teton_jackson": round(areas["gy_box_km2"] / areas["teton_jackson_km2"], 2),
              "sf_land / biscayne_land": round(areas["sf_land_clip_km2"] / areas["biscayne_land_km2"], 2),
              "sf_shallow / biscayne_shallow": round(areas["sf_shallow_km2"] / areas["biscayne_shallow_km2"], 2)}

    try:
        coverage = {"sf_land": naip_coverage(sf.box.bbox, sf_land_clip), "sf_shallow": naip_coverage(sf.box.bbox, sh_all)}
    except Exception as e:  # STAC is metadata only; do not fail the projection if it is unreachable
        coverage = {"error": str(e)}

    # How much of the shallow mask actually has NAIP pixels. NAIP footprints are quarter-quads around land; open water
    # beyond them has no imagery, and inside a footprint part of the water is black no-data fill (measured on Biscayne).
    stA = S.read_json(wd_sf / "stageA-biscayne-bay.json")
    fp_bis = unary_union([shape(g) for g in stA["geometries"]])
    sh_in_fp = geom_area_km2(sh_sub.intersection(fp_bis))
    px_area = sum(r["area_km2"] for r in shl if r["z"] == S.BASE_Z)
    data_frac = min(1.0, px_area / sh_in_fp) if sh_in_fp else 0.0
    sf_cov = coverage.get("sf_shallow", {})
    foot_km2 = sf_cov.get("covered_km2_any_year", areas["sf_shallow_km2"])
    shallow_info = {"biscayne_shallow_km2": areas["biscayne_shallow_km2"],
                    "biscayne_shallow_inside_naip_footprint_km2": round(sh_in_fp, 1),
                    "biscayne_shallow_pixels_km2": round(px_area, 1),
                    "biscayne_data_fraction_inside_footprint": round(data_frac, 4),
                    "sf_shallow_mask_km2": areas["sf_shallow_km2"], "sf_shallow_inside_naip_footprint_km2": foot_km2,
                    "sf_shallow_effective_km2": round(foot_km2 * data_frac, 1)}
    eff_area = shallow_info["sf_shallow_effective_km2"]

    proj: dict = {}
    dens: dict = {"teton_land": {}, "biscayne_land": {}, "biscayne_water": {}, "biscayne_shallow_layer": {}}
    for e in encs:
        d_t, d_l, d_w = densities(tet, e, None), densities(bis, e, "land"), densities(bis, e, "water")
        d_s = densities(shl, e, None) if e.startswith("webp") else {}
        dens["teton_land"][e], dens["biscayne_land"][e], dens["biscayne_water"][e] = d_t, d_l, d_w
        dens["biscayne_shallow_layer"][e] = d_s
        row = {"gy_land": {k: cumulative(areas["gy_box_km2"], d_t, key) for k, key in
                           (("mid", "mean"), ("low", "low_q25"), ("high", "high_q75"))},
               "sf_land": {k: cumulative(areas["sf_land_clip_km2"], d_l, key) for k, key in
                           (("mid", "mean"), ("low", "low_q25"), ("high", "high_q75"))}}
        if d_s:
            row["sf_shallow"] = {k: cumulative(eff_area, d_s, key) for k, key in
                                 (("mid", "mean"), ("low", "low_q25"), ("high", "high_q75"))}
            row["sf_shallow_if_whole_mask_had_imagery"] = {k: cumulative(areas["sf_shallow_km2"] * data_frac, d_s, key)
                                                           for k, key in (("mid", "mean"), ("low", "low_q25"), ("high", "high_q75"))}
            row["sf_total"] = {k: {c: row["sf_land"][k][c] + row["sf_shallow"][k][c] for c in CAPS}
                               for k in ("mid", "low", "high")}
        proj[e] = row
    log("extrapolation done")
    return {"areas_km2": areas, "area_ratios": ratios, "naip_coverage_sf": coverage, "shallow_area_basis": shallow_info, "density_bytes_per_km2": dens, "projection_bytes": proj}
