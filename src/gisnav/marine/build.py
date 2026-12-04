"""Marine layer preparation: band-per-zoom clipping, attribute shaping (m + ft), light labels and sectors."""
from __future__ import annotations

import json
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely
from shapely.geometry import LineString

from . import bands, dissolve, s57, symbols
from .symbols import codes, ft, num

SRC = "noaa-enc"

# S-57 attributes kept in tiles per class (lower-cased). Depth / height values get *_m and *_ft companions.
KEEP = {
    "LNDARE": ["OBJNAM"], "COALNE": [], "DEPARE": [], "DRGARE": ["OBJNAM"], "DEPCNT": [], "SOUNDG": [],
    "BOYLAT": ["OBJNAM", "COLOUR", "CATLAM", "BOYSHP"], "BOYCAR": ["OBJNAM", "COLOUR", "CATCAM", "BOYSHP"],
    "BOYSAW": ["OBJNAM", "COLOUR"], "BOYSPP": ["OBJNAM", "COLOUR", "CATSPM", "BOYSHP"],
    "BOYISD": ["OBJNAM", "COLOUR"],
    "BCNLAT": ["OBJNAM", "COLOUR", "CATLAM", "BCNSHP"], "BCNCAR": ["OBJNAM", "COLOUR", "CATCAM"],
    "BCNSPP": ["OBJNAM", "COLOUR", "CATSPM"], "BCNISD": ["OBJNAM", "COLOUR"],
    "LIGHTS": ["OBJNAM", "COLOUR", "LITCHR", "SIGGRP", "SIGPER", "VALNMR", "SECTR1", "SECTR2", "CATLIT", "ORIENT"],
    "WRECKS": ["OBJNAM", "CATWRK", "WATLEV", "EXPSOU", "QUASOU"], "OBSTRN": ["OBJNAM", "CATOBS", "WATLEV", "EXPSOU"],
    "UWTROC": ["OBJNAM", "WATLEV", "EXPSOU"],
    "RESARE": ["OBJNAM", "CATREA", "RESTRN", "INFORM"], "FAIRWY": ["OBJNAM", "ORIENT", "TRAFIC"],
    "DWRTCL": ["OBJNAM", "ORIENT"], "NAVLNE": ["OBJNAM", "ORIENT", "CATNAV"], "RECTRC": ["OBJNAM", "ORIENT", "CATTRK"],
    "CBLSUB": ["OBJNAM", "CATCBL", "INFORM"], "CBLOHD": ["OBJNAM", "CATCBL", "INFORM"],
    "PIPSOL": ["OBJNAM", "CATPIP", "PRODCT", "INFORM"],
    "BRIDGE": ["OBJNAM", "CATBRG", "HORCLR"], "ACHARE": ["OBJNAM", "CATACH"],
    "M_QUAL": ["CATZOC", "POSACC", "SOUACC", "SURSTA", "SUREND"], "M_COVR": ["CATCOV"],
    "SLCONS": ["OBJNAM", "CATSLC", "WATLEV"], "PILPNT": ["OBJNAM", "CATPLE"], "MORFAC": ["OBJNAM", "CATMOR"],
    "CTNARE": ["OBJNAM", "INFORM"], "SEAARE": ["OBJNAM", "CATSEA"], "UNSARE": [],
}
TILE_CLASSES = list(KEEP)
BUOYS = {"BOYLAT", "BOYCAR", "BOYSAW", "BOYSPP", "BOYISD", "BCNLAT", "BCNCAR", "BCNSPP", "BCNISD"}
LIST_INT = {"COLOUR", "CATLAM", "CATCAM", "BOYSHP", "BCNSHP", "CATSPM", "CATLIT", "CATWRK", "WATLEV", "CATOBS",
            "CATREA", "RESTRN", "CATCBL", "CATPIP", "CATBRG", "CATACH", "CATSLC", "CATPLE", "CATMOR", "CATSEA",
            "QUASOU", "TRAFIC", "CATNAV", "CATTRK", "PRODCT", "CATZOC", "CATCOV", "EXPSOU", "LITCHR"}


def _s(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return str(v)


def shape(cls: str, gdf: gpd.GeoDataFrame, cell_dates: dict[str, str | None], overscale_factor: float = 1.0
          ) -> gpd.GeoDataFrame:
    """Output attributes for one class (tile + inspect). Input has raw S-57 columns + cell/band/cscale."""
    n = len(gdf)
    out = pd.DataFrame(index=gdf.index)
    out["src"] = SRC
    out["src_date"] = gdf["cell"].map(cell_dates)
    out["cell"] = gdf["cell"]
    out["band"] = gdf["band"].astype(int)
    out["cscale"] = gdf["cscale"]
    out["lnam"] = gdf["LNAM"] if "LNAM" in gdf else None
    for a in KEEP.get(cls, []):
        if a in gdf:
            col = gdf[a]
            if a in LIST_INT:
                col = col.map(lambda v: ",".join(str(c) for c in codes(v)) or None)
            else:
                col = col.map(lambda v: v if isinstance(v, (int, float)) and not (isinstance(v, float) and
                                                                               math.isnan(v)) else _s(v))
            out[a.lower()] = col
    col = lambda a: gdf[a] if a in gdf else pd.Series([None] * n, index=gdf.index)  # noqa: E731

    if cls in ("DEPARE", "DRGARE"):
        d1 = col("DRVAL1").map(num)
        d2 = col("DRVAL2").map(num)
        out["drval1_m"], out["drval2_m"] = d1, d2
        out["drval1_ft"] = d1.map(lambda m: ft(m, 1))
        out["drval2_ft"] = d2.map(lambda m: ft(m, 1))
    elif cls == "DEPCNT":
        v = col("VALDCO").map(num)
        out["depth_m"] = v
        out["depth_ft"] = v.map(ft)
    elif cls == "SOUNDG":
        v = col("DEPTH").map(num)
        out["depth_m"] = v
        out["depth_ft"] = v.map(ft)
    elif cls in ("WRECKS", "OBSTRN", "UWTROC"):
        v = col("VALSOU").map(num)
        out["valsou_m"] = v
        out["valsou_ft"] = v.map(ft)
        out["icon"] = [symbols.hazard_icon(cls, r) for r in gdf.to_dict("records")]
        out["label"] = out["valsou_ft"].map(lambda f: None if f is None or (isinstance(f, float) and math.isnan(f))
                                            else str(int(f)))
    elif cls in BUOYS:
        out["icon"] = [symbols.buoy_icon(cls, r.get("COLOUR"), r.get("BOYSHP"), r.get("CATCAM"))
                       for r in gdf.to_dict("records")]
        out["label"] = col("OBJNAM").map(symbols.short_label)
    elif cls == "LIGHTS":
        h = col("HEIGHT").map(num)
        out["height_m"], out["height_ft"] = h, h.map(ft)
        out["label"] = [symbols.light_label(r.get("LITCHR"), r.get("SIGGRP"), r.get("COLOUR"), r.get("SIGPER"),
                                            r.get("HEIGHT"), r.get("VALNMR")) for r in gdf.to_dict("records")]
        out["icon"] = col("COLOUR").map(symbols.light_icon)
        out["sectored"] = col("SECTR1").map(num).notna() & col("SECTR2").map(num).notna()
    elif cls in ("BRIDGE", "CBLOHD"):
        for a in ("VERCLR", "VERCCL", "VERCOP"):
            if a in gdf:
                v = gdf[a].map(num)
                out[f"{a.lower()}_m"], out[f"{a.lower()}_ft"] = v, v.map(ft)
        v = col("VERCLR").map(num)
        if "VERCCL" in gdf:
            v = v.fillna(gdf["VERCCL"].map(num))
        out["clearance_m"] = v
        out["clearance_ft"] = v.map(ft)
        out["label"] = out["clearance_ft"].map(lambda f: None if f is None or (isinstance(f, float) and math.isnan(f))
                                               else f"VERT CL {int(f)} ft")
    elif cls == "M_COVR":
        lat = gdf.geometry.centroid.y if n else pd.Series(dtype=float)
        out["ovz"] = [bands.overscale_zoom(c, la, overscale_factor) for c, la in zip(gdf["cscale"], lat)]
    elif cls == "M_QUAL":
        out["catzoc"] = col("CATZOC").map(lambda v: (codes(v) or [None])[0])
    res = gpd.GeoDataFrame(out, geometry=gdf.geometry.values, crs="EPSG:4326")
    return res


def light_sectors(lights: gpd.GeoDataFrame, arc_radius_m: float, leg_max_m: float) -> gpd.GeoDataFrame:
    """Sector legs and arcs. SECTR1/2 are bearings from seaward towards the light; drawn clockwise SECTR1->SECTR2."""
    rows, geoms = [], []
    if lights.empty or "sectr1" not in lights:
        return gpd.GeoDataFrame({"kind": [], "colour": []}, geometry=[], crs="EPSG:4326")
    for r in lights[lights["sectored"]].itertuples():
        p = r.geometry
        if p is None or p.is_empty:
            continue
        if p.geom_type != "Point":
            p = shapely.get_parts(p)[0]
        lon, lat = p.x, p.y
        k = 111320.0
        kx = k * math.cos(math.radians(lat))

        def at(az, d):
            a = math.radians(az)
            return (lon + d * math.sin(a) / kx, lat + d * math.cos(a) / k)
        s1, s2 = (float(r.sectr1) + 180) % 360, (float(r.sectr2) + 180) % 360
        span = (s2 - s1) % 360 or 360
        vr = num(getattr(r, "valnmr", None))
        leg = min(leg_max_m, vr * 1852) if vr else arc_radius_m * 1.6
        base = {"cell": r.cell, "band": r.band, "lnam": r.lnam, "colour": r.colour, "src": r.src,
                "src_date": r.src_date}
        if span < 360:
            for az in (s1, s2):
                rows.append({**base, "kind": "leg"})
                geoms.append(LineString([(lon, lat), at(az, leg)]))
        steps = max(4, int(span / 3))
        arc = [at(s1 + span * i / steps, arc_radius_m) for i in range(steps + 1)]
        rows.append({**base, "kind": "arc"})
        geoms.append(LineString(arc))
    return gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:4326") if rows else \
        gpd.GeoDataFrame({"kind": [], "colour": []}, geometry=[], crs="EPSG:4326")


LEAN_SIMPLIFY_DEG = 5e-6     # ~0.5 m: pack copy of the inspect GeoPackage
LEAN_GRID_DEG = 1e-6         # coordinates quantised to ~0.1 m


def lean(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Pack copy: tile attributes only, lines/areas simplified at ~0.5 m and snapped to a 1e-6 deg grid.
    Points are untouched; a geometry that would collapse keeps its original shape (nothing is dropped)."""
    g = gdf.geometry.values
    arr = np.asarray(g, dtype=object)
    pts = np.array([x is not None and x.geom_type in ("Point", "MultiPoint") for x in arr])
    out = arr.copy()
    if (~pts).any():
        simp = shapely.set_precision(shapely.simplify(arr[~pts], LEAN_SIMPLIFY_DEG, preserve_topology=True),
                                     LEAN_GRID_DEG)
        orig = arr[~pts]
        out[~pts] = np.where(shapely.is_empty(simp) | shapely.is_missing(simp), orig, simp)
    res = gdf.copy()
    res["geometry"] = out
    return res


def overscale_land(lnd: gpd.GeoDataFrame, finest: dict) -> shapely.Geometry | None:
    """Union of chart land areas, each location from its finest band (a coarse band's land must not cut a finer
    band's channel). None when the charts have no land areas."""
    if lnd is None or lnd.empty:
        return None
    lnd = lnd[lnd.geometry.notna() & lnd.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    parts = [bands.clip(lnd[lnd["band"] == b], reg) for b, reg in finest.items()]
    geoms = [g for p in parts if not p.empty for g in p.geometry.values if g is not None and not g.is_empty]
    if not geoms:
        return None
    return shapely.union_all(shapely.make_valid(np.asarray(geoms, dtype=object)))


def water_only(gdf: gpd.GeoDataFrame, land: shapely.Geometry | None) -> gpd.GeoDataFrame:
    """Coverage polygons with the chart land cut out; empty results dropped."""
    if land is None or gdf.empty:
        return gdf
    out = gdf.copy()
    out["geometry"] = shapely.difference(shapely.make_valid(out.geometry.values), land)
    return out[~out.geometry.is_empty & out.geometry.notna()]


def prepare(all_gpkg: Path, bbox: list[float], cell_recs: list[dict], tiling_gpkg: Path, features_gpkg: Path,
            log=print, full_gpkg: Path | None = None, clip: shapely.Geometry | None = None,
            tile_exclude: set[str] | frozenset = frozenset(), dissolve_classes: tuple[str, ...] = ()) -> dict:
    """Write the per-zoom-range tiling GeoPackage and the inspect GeoPackages (lean pack copy at features_gpkg,
    full-attribute full-precision copy at full_gpkg). Returns the layer plan (CONF).
    clip: area everything is cut to (default the bbox; Bahamas: marine_clip, decision 0026). tile_exclude: S-57
    classes kept in the GeoPackages but left out of the tiles (Bahamas: LNDARE, COALNE).
    dissolve_classes: area classes whose same-attribute polygons are merged across cell edges in the tiles only
    (gisnav.marine.dissolve; Lake Tahoe RESARE). Default none."""
    cfg = bands.config()
    clipbox = shapely.box(*bbox) if clip is None else clip
    covr = s57.load(all_gpkg, "M_COVR")
    cov = bands.coverage(covr, clipbox)
    cell_cov = bands.cell_coverage(covr, clipbox)
    ranges = bands.zranges(cfg)
    present = sorted(cov)
    show = {r: bands.show_regions(cov, r.stack(present)) for r in ranges}
    finest = bands.show_regions(cov, sorted(present, reverse=True))
    hazards = set(cfg["hazard_classes"])
    dates = {c["name"]: c.get("issue_date") for c in cell_recs}
    of = float(cfg.get("overscale_factor", 1.0))
    ls = cfg["light_sector"]

    for p in (tiling_gpkg, features_gpkg, full_gpkg):
        if p is None:
            continue
        if p.exists():
            p.unlink()
    conf, counts = {}, {}

    def emit(layer: str, target: str, gdf, zmin: int, zmax: int):
        if gdf is None or gdf.empty:
            return
        gdf = gdf.copy()
        gdf["geometry"] = gdf.geometry.map(lambda g: shapely.get_parts(g)[0]
                                           if g is not None and g.geom_type == "MultiPoint" and
                                           len(shapely.get_parts(g)) == 1 else g)
        pyogrio.write_dataframe(gdf, tiling_gpkg, layer=layer, geometry_type="Unknown", promote_to_multi=False)
        conf[layer] = {"target_name": target, "minzoom": zmin, "maxzoom": zmax}
        counts[layer] = len(gdf)

    # Overscale hatch on water only (owner, 2026-12-01; 0030 rulings): M_COVR minus the finest band's chart land.
    land = overscale_land(s57.load(all_gpkg, "LNDARE", bbox=tuple(bbox)), finest)

    for cls in TILE_CLASSES:
        raw = s57.load(all_gpkg, cls, bbox=tuple(bbox))
        if raw.empty:
            continue
        raw = raw[raw.geometry.notna()]
        target = cls.lower()
        if cls == "M_COVR":
            raw = raw[raw["CATCOV"].astype(str) == "1"]
        # inspect GeoPackage: finest band per location, full attributes, plus m/ft companions
        fine = pd.concat([bands.clip(raw[raw["band"] == b], reg) for b, reg in finest.items()])
        if cls in hazards:
            seam = bands.seam_hazards(raw, fine, cell_cov, clipbox)
            if not seam.empty:
                log(f"  {cls.lower()}: {len(seam)} hazard(s) on a finer cell's coverage edge kept from the "
                    f"coarser band: {', '.join(seam['cell'].astype(str))}")
                fine = pd.concat([fine, seam])
        if not fine.empty:
            full = shape(cls, fine, dates, of)
            extra = fine.drop(columns=[c for c in fine.columns if c.lower() in full.columns or c == "geometry"
                                       or c in s57.BOOKKEEPING], errors="ignore")
            extra.columns = [c.lower() for c in extra.columns]
            insp = gpd.GeoDataFrame(pd.concat([full.drop(columns="geometry"), extra], axis=1),
                                    geometry=full.geometry.values, crs="EPSG:4326")
            if full_gpkg is not None:
                pyogrio.write_dataframe(insp, full_gpkg, layer=target, geometry_type="Unknown",
                                        promote_to_multi=False)
            pyogrio.write_dataframe(lean(full), features_gpkg, layer=target, geometry_type="Unknown",
                                    promote_to_multi=False)
        if cls in tile_exclude:
            continue
        if cls in hazards:
            hz = shape(cls, fine, dates, of)
            emit(f"{target}__all", target, hz, cfg["tile_minzoom"], cfg["tile_maxzoom"])
            # line / area hazards also get a symbol point so they survive at overview zooms, where the MVT
            # writer drops geometries smaller than a tile unit (a 50 m wreck area is one unit at z5)
            ext = hz[~hz.geometry.geom_type.isin(["Point", "MultiPoint"])].copy()
            if not ext.empty:
                ext["geometry"] = ext.geometry.representative_point()
                ext["rep"] = 1
                emit(f"{target}__rep", target, ext, cfg["tile_minzoom"], cfg["tile_maxzoom"])
            continue
        for r in ranges:
            parts = [bands.clip(raw[raw["band"] == b], reg) for b, reg in show[r].items()]
            parts = [p for p in parts if not p.empty]
            if not parts:
                continue
            sel = shape(cls, pd.concat(parts), dates, of)
            if cls == "M_COVR":
                sel = water_only(sel, land)
            elif cls in dissolve_classes:
                sel = dissolve.dissolve_seams(sel, [a.lower() for a in KEEP[cls]])
            emit(f"{target}__{r.tag}", target, sel, r.zmin, r.zmax)
            if cls == "LIGHTS" and r.zmax >= ls["minzoom"]:
                sec = light_sectors(sel, ls["arc_radius_m"], ls["leg_max_m"])
                emit(f"lights_sectors__{r.tag}", "lights_sectors", sec, max(r.zmin, ls["minzoom"]), r.zmax)
    plan = {"conf": conf, "counts": counts, "ranges": [r.__dict__ for r in ranges],
            "bands_present": present,
            "show_area_deg2": {r.tag: {str(b): g.area for b, g in show[r].items()} for r in ranges}}
    (tiling_gpkg.parent / "tiling-plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    log(f"marine: {len(conf)} tiling layers, {sum(counts.values())} features")
    return plan
