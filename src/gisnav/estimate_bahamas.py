"""Bahamas imagery size estimate (docs/bahamas-imagery-hierarchy.md, decisions 0021/0024 PROPOSED).

Inputs: the priority classes (gisnav.priority), the bench report (bench_raster.report -> bench-report.json), the
POI set (sub-pack zones) and the researched NOAA Dorian footprint. Output: data/work/bahamas/priority/estimate.json.

    python -m gisnav.estimate_bahamas

Math, per layer, sub-pack and zoom z:
    bytes(z) = sum over classes c of  area(c, layer) [km2] x density(z, c) [bytes per km2 of water drawn]
               x (cos(lat_bench) / cos(lat_zone))^2                     (pixels per km2 grow off the equator)
               x dedup factor (bcd / c bytes in the bench: identical and snapped tiles stored once)
               x NOAA_DATA_SHARE for the high-res layer (footprint boxes are only partly flown)
density(z, c) = bench bytes / bench covered km2 (sum of alpha x tile ground area), at the class's quality; a class
with fewer than MIN_TILES bench tiles or MIN_KM2 covered at z falls back to the zoom-wide figure ("all").
Layers: S2 z8-14 on every class (P1-P4) and on the imagery water outside coverage (owner ruling 2026-11-30;
priced at the P4 figure); high-res z15-17 on P1-P3 and z18-19 on P1-P2, only inside the NOAA
Dorian footprint (the only free high-res source with real coverage, docs/bahamas-research.md / research F).
"""
from __future__ import annotations

import json
import math
import sys

import geopandas as gpd
import shapely
from shapely.geometry import shape

from . import paths
from . import priority as P
from .bench_bahamas import BENCH
from .mask import area_km2
from .regions import get

GROUPS = ["north", "central", "south", "caysal"]
CLASSES = ["P1", "P2", "P3", "P4"]
MIN_TILES = 20
# A class figure also needs at least 10 full tiles' worth of water drawn (tile ground area at 24 N), so a few edge
# slivers cannot set it.
MIN_KM2 = {z: round(10 * (40075.016686 / 2 ** z * math.cos(math.radians(24))) ** 2, 5) for z in range(8, 20)}
# Share of footprint water that really has NOAA pixels: the research footprint is the union of the 1.5' COG tile
# boxes, which the flight strips fill only in part. Measured on the 105 Hope Town blocks (2026-11-30): 0.691.
NOAA_DATA_SHARE = 0.691
NOAA_SOURCE = "NOAA NGS Emergency Response Imagery, Hurricane Dorian"
HR_ZOOMS = {"P1": range(15, 20), "P2": range(15, 20), "P3": range(15, 18)}
S2_ZOOMS = range(8, 15)


def research(name: str):
    return paths.DATA / "work" / "bahamas" / "research" / name


def zones() -> dict[str, shapely.Geometry]:
    """Sub-pack zones: Voronoi cells of the POI set (points and polygon centres, `crossing` left out), dissolved by
    island_group and cut to the region box."""
    g = gpd.read_file(research("poi-verified.geojson"))
    g = g[g["island_group"].isin(GROUPS) & g.geometry.geom_type.isin(["Point", "Polygon", "MultiPolygon"])]
    pts = g.geometry.representative_point()
    box = shapely.box(*get("bahamas").box.bbox)
    cells = shapely.get_parts(shapely.voronoi_polygons(shapely.MultiPoint(list(pts)), extend_to=box))
    out = {k: [] for k in GROUPS}
    for c in cells:
        hit = [i for i, p in enumerate(pts) if c.contains(p)]
        if hit:
            out[g["island_group"].iloc[hit[0]]].append(c.intersection(box))
    return {k: shapely.union_all(v) for k, v in out.items()}


def noaa_footprint() -> shapely.Geometry:
    d = json.loads(research("imagery-footprints.geojson").read_text(encoding="utf-8"))
    return shapely.union_all([shape(f["geometry"]) for f in d["features"]
                              if f["properties"]["source"].startswith(NOAA_SOURCE)])


def areas(log=print) -> dict:
    """km2 of each class per zone, and inside the NOAA footprint; plus imagery water outside coverage."""
    c = P.crs()
    z = zones()
    foot = noaa_footprint()
    cls = {k: P.read(k) for k in CLASSES}
    outside = P.outside()
    res = {}
    for gname, zg in z.items():
        r = {"lat": round(zg.intersection(shapely.union_all(list(cls.values()))).centroid.y, 2), "all": {},
             "noaa": {}}
        for k, g in cls.items():
            gi = g.intersection(zg)
            r["all"][k] = round(area_km2(gi, c), 1)
            r["noaa"][k] = round(area_km2(gi.intersection(foot), c), 1)
        r["outside"] = round(area_km2(outside.intersection(zg), c), 1)
        res[gname] = r
        log(f"  {gname}: {r}")
    gpd.GeoDataFrame({"group": list(z)}, geometry=list(z.values()), crs=4326).to_file(
        P.out_path().with_name("subpack-zones.gpkg"), driver="GPKG")
    return res


def _dens(d: dict, z: int, k: str) -> tuple[float, float]:
    """(bytes per km2, bench latitude) at zoom z for class k, falling back to the zoom-wide figure."""
    dz = d[str(z)]
    e = dz.get(k)
    if not e or e["tiles"] < MIN_TILES or not e["bytes_per_km2"] or e["covered_km2"] < MIN_KM2[z]:
        e = dz["all"]
    return e["bytes_per_km2"], e["lat"]


def _only(d: dict, k: str) -> dict:
    """The density table with every class priced at class k's figure (or the zoom-wide one where k is too thin)."""
    out = {}
    for z, dz in d.items():
        e = dz.get(k)
        ok = e and e["tiles"] >= MIN_TILES and e["bytes_per_km2"] and e["covered_km2"] >= MIN_KM2[int(z)]
        out[z] = {"all": e if ok else dz["all"]}
    return out


def layer_bytes(area_by_class: dict, lat: float, dens: dict, zooms_by_class: dict, dedup: float) -> dict:
    out = {}
    for k, zs in zooms_by_class.items():
        for z in zs:
            b, blat = _dens(dens, z, k)
            f = (math.cos(math.radians(blat)) / math.cos(math.radians(lat))) ** 2
            out[z] = out.get(z, 0) + area_by_class.get(k, 0) * b * f * dedup
    return out


def estimate(log=print) -> dict:
    rep = json.loads((BENCH / "bench-report.json").read_text(encoding="utf-8"))
    ar = areas(log)
    res = {"areas": ar, "params": {"min_tiles": MIN_TILES, "min_km2": MIN_KM2, "noaa_data_share": NOAA_DATA_SHARE,
                                   "hr_zooms": {k: list(v) for k, v in HR_ZOOMS.items()},
                                   "s2_zooms": list(S2_ZOOMS)}, "packs": {}}
    # combo: (density key, dedup numerator, dedup denominator). "recommended" = 0024: b (z18-19 in P1-P2) + d (snap
    # and dedup) at q90; "with_c" adds the per-class quality of option c, for comparison.
    combos = {"q90": ("density_q90", "dedup_only", "b"), "recommended": ("density_q90", "d", "b"),
              "with_c": ("density_c", "bcd", "c")}
    for combo, (dkey, num, den) in combos.items():
        dedup = {s: rep[s][num]["bytes"] / rep[s][den]["bytes"] for s in ("s2", "noaa")}
        for gname, a in ar.items():
            s2 = layer_bytes(a["all"], a["lat"], rep["s2"][dkey], {k: S2_ZOOMS for k in CLASSES}, dedup["s2"])
            noaa = {k: v * NOAA_DATA_SHARE for k, v in a["noaa"].items()}
            hr = layer_bytes(noaa, a["lat"], rep["noaa"][dkey], HR_ZOOMS, dedup["noaa"])
            # range: every high-res class priced at the smoothest (P2) or the busiest (P1) Hope Town class figure
            lo = layer_bytes(noaa, a["lat"], _only(rep["noaa"][dkey], "P2"), HR_ZOOMS, dedup["noaa"])
            hi = layer_bytes(noaa, a["lat"], _only(rep["noaa"][dkey], "P1"), HR_ZOOMS, dedup["noaa"])
            out_s2 = layer_bytes({"P4": a["outside"]}, a["lat"], rep["s2"][dkey], {"P4": S2_ZOOMS}, dedup["s2"])
            s2_all = {z: s2[z] + out_s2[z] for z in s2}
            res["packs"].setdefault(combo, {})[gname] = {
                "s2_mb": round(sum(s2_all.values()) / 1e6, 1),
                "s2_by_zoom_mb": {z: round(v / 1e6, 2) for z, v in s2_all.items()},
                "s2_in_coverage_mb": round(sum(s2.values()) / 1e6, 1),
                "highres_mb": round(sum(hr.values()) / 1e6, 1),
                "highres_by_zoom_mb": {z: round(v / 1e6, 1) for z, v in hr.items()},
                "highres_no_z19_mb": round(sum(v for z, v in hr.items() if z <= 18) / 1e6, 1),
                "highres_low_mb": round(sum(lo.values()) / 1e6, 1),
                "highres_high_mb": round(sum(hi.values()) / 1e6, 1),
                "outside_coverage_s2_mb": round(sum(out_s2.values()) / 1e6, 1),
            }
            res["packs"][combo][gname]["imagery_mb"] = round((sum(s2_all.values()) + sum(hr.values())) / 1e6, 1)
        tot = {k: round(sum(p[k] for p in res["packs"][combo].values()), 1)
               for k in ("s2_mb", "s2_in_coverage_mb", "outside_coverage_s2_mb", "highres_mb", "highres_no_z19_mb",
                         "highres_low_mb", "highres_high_mb", "imagery_mb")}
        res["packs"][combo]["total"] = tot
        log(f"{combo}: {tot}")
    with P.out_path().with_name("estimate.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
    return res


def figure(out) -> None:
    """docs/bahamas-imagery-hierarchy.png: P1-P4, the coverage line, NOAA Dorian strips, sub-pack zones, and the
    shallow water outside coverage."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pyogrio
    from matplotlib.patches import Patch
    gp = P.out_path()
    mk = paths.mask_gpkg("bahamas")
    fig, ax = plt.subplots(figsize=(11, 10), dpi=100)
    cols = {"P4": "#c6dbef", "P3": "#4292c6", "P2": "#fd8d3c", "P1": "#d7301f"}
    for k, col in cols.items():
        pyogrio.read_dataframe(gp, layer=k).plot(ax=ax, color=col, lw=0)
    gpd.GeoSeries([P.outside()], crs=4326).plot(ax=ax, facecolor="none", edgecolor="#7a0177", hatch="///", lw=0.6)
    pyogrio.read_dataframe(mk, layer="land").plot(ax=ax, color="#8c8c6c", lw=0)
    pyogrio.read_dataframe(gp, layer="coverage").boundary.plot(ax=ax, color="#555555", lw=0.5)
    gpd.GeoSeries([noaa_footprint()], crs=4326).boundary.plot(ax=ax, color="#00a000", lw=1.2)
    zp = gp.with_name("subpack-zones.gpkg")
    if zp.exists():
        z = gpd.read_file(zp)
        z.boundary.plot(ax=ax, color="black", lw=1.0, linestyle="--")
        for _, r in z.iterrows():
            p = r.geometry.intersection(shapely.union_all([P.read(k) for k in CLASSES])).representative_point()
            ax.annotate(r["group"], (p.x, p.y), fontsize=11, fontweight="bold", ha="center")
    b = get("bahamas").box.bbox
    ax.set_xlim(b[0], b[2])
    ax.set_ylim(b[1], b[3])
    ax.set_aspect(1 / math.cos(math.radians(24)))
    ax.legend(handles=[Patch(color=c, label=k) for k, c in cols.items()][::-1] + [
        Patch(facecolor="none", edgecolor="#7a0177", hatch="///", label="<= 18 m outside coverage"),
        Patch(facecolor="none", edgecolor="#00a000", label="NOAA Dorian 2019 strips (high-res)"),
        Patch(facecolor="none", edgecolor="#555555", label="coverage (land + 30 mi, routes, P1, P2)"),
        Patch(facecolor="none", edgecolor="black", linestyle="--", label="sub-pack zones")], loc="lower left",
        fontsize=8)
    ax.set_title("Bahamas imagery priority classes (water <= 18 m, GEBCO 2026; land: OSM coastline)")
    fig.savefig(out, bbox_inches="tight")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "figure":
        figure(paths.REPO / "docs" / "bahamas-imagery-hierarchy.png")
    elif len(sys.argv) > 1 and sys.argv[1] == "areas":
        areas()
    else:
        estimate()
