"""Land / water masks (docs/pack-format.md section 6, docs/masks.md, decision 0008).

south-florida: built from NOAA ENC, best (largest-scale) band at each location:
  land        LNDARE polygons of the best band, minus inland_water
  inland_water LAKARE / RIVERS / CANALS areas of the best band (they lie on LNDARE), minus DEPARE/DRGARE
  marine      ENC data coverage (M_COVR CATCOV=1) inside the box, minus land and inland_water
  seam        intertidal (DEPARE DRVAL1 < 0), mangrove (VEGATN CATVEG 7), marsh/swamp/fen/bog (LNDRGN CATLND 1,2,3,12),
              Florida Bay mudflats (DEPARE DRVAL2 <= 0.6 m inside the Florida Bay polygon) and 200 m either side of
              the land/marine boundary
  land_clip   (land + inland_water) within Collier, Broward, Miami-Dade, Monroe (TIGERweb counties), + 200 m
  marine_clip marine + 200 m
greater-yellowstone: land = land_clip = box, everything else empty (inland water from NHD by workstream D).
All layers EPSG:4326, exploded polygons with a `kind` attribute; buffering in EPSG:5070 (CONUS Albers, metres).
"""
from __future__ import annotations

import datetime as dt
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pyogrio
import shapely
from shapely.geometry import box as sbox

from . import fetch, paths
from .pipeline import Ctx, Step

LAYERS = ["land", "marine", "inland_water", "seam", "land_clip", "marine_clip"]
METRIC = "EPSG:5070"
SEAM_M = 200.0
SF_COUNTIES = {"011": "Broward", "021": "Collier", "086": "Miami-Dade", "087": "Monroe"}
# Florida Bay (approximate, hand-drawn from the NOAA chart: Cape Sable - Long Key - Key Largo - Taylor Slough mouth).
FLORIDA_BAY = [(-81.17, 25.12), (-81.05, 24.83), (-80.80, 24.73), (-80.48, 24.98), (-80.38, 25.15),
               (-80.45, 25.25), (-80.75, 25.22), (-81.00, 25.17), (-81.17, 25.12)]
FLORIDA_BAY_MUD_M = 0.6         # DEPARE with DRVAL2 <= 0.6 m (2 ft) inside Florida Bay count as mudflat seam
MARSH_CATLND = {"1", "2", "3", "12"}   # fen, marsh, moor/bog, swamp
MANGROVE_CATVEG = {"7"}
TIGERWEB = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/1/query"
UA = "gisnav-offline-pipeline/0.1 (offline chart planning tool)"


# ---------------------------------------------------------------- helpers

def _union(geoms) -> shapely.Geometry:
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return shapely.Polygon()
    return shapely.union_all(shapely.make_valid(np.asarray(geoms, dtype=object)))


def _polys(g) -> shapely.Geometry:
    """Keep polygonal parts only."""
    if g is None or g.is_empty:
        return shapely.Polygon()
    parts = [p for p in shapely.get_parts(g) if p.geom_type in ("Polygon", "MultiPolygon")]
    out = []
    for p in parts:
        if p.geom_type == "GeometryCollection":
            continue
        out.append(p)
    return shapely.union_all(out) if out else shapely.Polygon()


def _to_m(g, crs=METRIC):
    return gpd.GeoSeries([shapely.segmentize(g, 0.01)], crs="EPSG:4326").to_crs(crs).iloc[0]


def _to_ll(g, crs=METRIC):
    return gpd.GeoSeries([g], crs=crs).to_crs("EPSG:4326").iloc[0]


def buffer_m(g, metres: float, simplify_m: float = 2.0, crs=METRIC):
    if g is None or g.is_empty:
        return shapely.Polygon()
    m = _to_m(g, crs)
    if simplify_m:
        m = m.simplify(simplify_m)
    return _to_ll(m.buffer(metres, quad_segs=4), crs)


def shelf_margin_m(rules: dict) -> float:
    """Seaward imagery margin past the depth-cap line, metres (region rule `imagery_shelf_margin_m`; 0 = none)."""
    return float(rules.get("imagery_shelf_margin_m") or 0.0)


def shelf_band(shallow, water, margin_m: float, crs=METRIC, simplify_m: float = 20.0):
    """Water within margin_m of `shallow` but not in it: the band past the depth-cap line, where the bank meets
    deeper water. Empty when margin_m is 0. simplify_m: the line is simplified this much before buffering (the GEBCO
    line is a 55 m grid trace; 20 m changes the band edge by at most that)."""
    if not margin_m or shallow is None or shallow.is_empty:
        return shapely.Polygon()
    grown = buffer_m(shallow, margin_m, simplify_m=simplify_m, crs=crs)
    return _polys(shapely.make_valid(grown.intersection(water).difference(shallow)))


def area_km2(g, crs=METRIC) -> float:
    if g is None or g.is_empty:
        return 0.0
    return _to_m(g, crs).area / 1e6


def write_mask(path: Path, layers: dict[str, list[tuple[str, shapely.Geometry]]]) -> None:
    """layers: name -> [(kind, geometry)]; geometries are exploded to polygons. The six LAYERS are always written
    (empty when absent); further names (e.g. bahamas `shallow`) are written after them."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.gpkg")
    if tmp.exists():
        tmp.unlink()
    for name in LAYERS + [k for k in layers if k not in LAYERS]:
        rows = []
        for kind, g in layers.get(name, []):
            g = _polys(g)
            for p in shapely.get_parts(g):
                if not p.is_empty:
                    rows.append((kind, p))
        gdf = gpd.GeoDataFrame({"kind": [k for k, _ in rows]}, geometry=[g for _, g in rows], crs="EPSG:4326")
        gdf["geometry"] = gdf.geometry.map(lambda g: shapely.MultiPolygon([g]) if g.geom_type == "Polygon" else g)
        pyogrio.write_dataframe(gdf, tmp, layer=name, geometry_type="MultiPolygon", promote_to_multi=True)
    tmp.replace(path)


def read_layer(region: str, layer: str) -> shapely.Geometry:
    """Union of one mask layer (convenience for other workstreams)."""
    gdf = pyogrio.read_dataframe(paths.mask_gpkg(region), layer=layer)
    return _union(list(gdf.geometry))


# ---------------------------------------------------------------- inputs

def fetch_counties(region: str = "south-florida") -> gpd.GeoDataFrame:
    where = "STATE='12' AND COUNTY IN (" + ",".join(f"'{c}'" for c in SF_COUNTIES) + ")"
    q = urllib.parse.urlencode({"where": where, "outFields": "GEOID,NAME,AREALAND,AREAWATER,STATE,COUNTY",
                                "returnGeometry": "true", "outSR": "4326", "f": "geojson"})
    p = fetch.fetch(f"{TIGERWEB}?{q}", "census-tiger", "tigerweb-counties-fl-4.geojson", region=region)
    return gpd.read_file(p)


def best_band_regions(covr: gpd.GeoDataFrame, clip) -> dict[int, shapely.Geometry]:
    """region where band b is the largest-scale band with data coverage (M_COVR CATCOV=1)."""
    covr = covr[covr["CATCOV"].astype(str) == "1"]
    cov = {int(b): _union(list(g.geometry)).intersection(clip) for b, g in covr.groupby("band")}
    out, higher = {}, shapely.Polygon()
    for b in sorted(cov, reverse=True):
        out[b] = cov[b].difference(higher)
        higher = _union([higher, cov[b]])
    return out


def _by_best_band(gdf: gpd.GeoDataFrame, best: dict[int, shapely.Geometry]) -> shapely.Geometry:
    parts = []
    if gdf is None or gdf.empty:
        return shapely.Polygon()
    gdf = gdf[gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    for b, g in gdf.groupby("band"):
        reg = best.get(int(b))
        if reg is None or reg.is_empty:
            continue
        tree = shapely.STRtree(np.asarray(list(g.geometry)))
        idx = tree.query(reg, predicate="intersects")
        if len(idx):
            parts.append(_union([shapely.make_valid(x) for x in np.asarray(list(g.geometry))[idx]]).intersection(reg))
    return _polys(_union(parts))


def _has(v, codes: set[str]) -> bool:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return False
    return bool(set(str(v).split(",")) & codes)


# ---------------------------------------------------------------- south-florida

def build_south_florida(ctx: Ctx) -> dict:
    from .marine import catalog, s57
    from .marine import steps as msteps
    t0 = time.time()
    region = ctx.region
    all_gpkg = msteps.ensure_s57_all(ctx)
    bbox = sbox(*ctx.bbox)
    covr = s57.load(all_gpkg, "M_COVR")
    best = best_band_regions(covr, bbox)
    covered = _union(list(best.values()))
    ctx.log(f"mask: ENC coverage bands {sorted(best)}; covered {area_km2(covered):.0f} km2 of box "
            f"{area_km2(bbox):.0f} km2")

    rd = lambda c: s57.load(all_gpkg, c, bbox=tuple(ctx.bbox))  # noqa: E731
    lnd = _by_best_band(rd("LNDARE"), best)
    water_skin = _by_best_band(gpd.pd.concat([rd("DEPARE"), rd("DRGARE")], ignore_index=True), best)
    inland = _by_best_band(gpd.pd.concat([rd("LAKARE"), rd("RIVERS"), rd("CANALS")], ignore_index=True), best)
    inland = inland.intersection(lnd).difference(water_skin)
    land = lnd.difference(inland)
    marine = covered.difference(land).difference(inland)

    # seam
    dep = rd("DEPARE")
    dep = dep[dep.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    intertidal = _by_best_band(dep[dep["DRVAL1"].astype(float) < 0], best)
    fb = shapely.Polygon(FLORIDA_BAY)
    mud = _by_best_band(dep[dep["DRVAL2"].astype(float) <= FLORIDA_BAY_MUD_M], best).intersection(fb)
    veg = rd("VEGATN")
    mangrove = _by_best_band(veg[veg["CATVEG"].map(lambda v: _has(v, MANGROVE_CATVEG))], best) \
        if not veg.empty else shapely.Polygon()
    lrg = rd("LNDRGN")
    marsh = _by_best_band(lrg[lrg["CATLND"].map(lambda v: _has(v, MARSH_CATLND))], best) \
        if not lrg.empty else shapely.Polygon()
    coast_band = buffer_m(land, SEAM_M).intersection(buffer_m(marine, SEAM_M)).intersection(bbox)

    # clips
    counties = fetch_counties(region.id)
    cty = _union(list(counties.geometry))
    land_clip = buffer_m(_union([land, inland]).intersection(cty), SEAM_M).intersection(bbox)
    marine_clip = buffer_m(marine, SEAM_M).intersection(bbox)

    out = paths.mask_gpkg(region.id) if not ctx.tiny_bbox else ctx.work("mask") / "mask-tiny.gpkg"
    write_mask(out, {
        "land": [("enc_lndare", land)], "marine": [("enc_water", marine)],
        "inland_water": [("enc_lakare_rivers_canals", inland)],
        "seam": [("intertidal", intertidal), ("florida_bay_mud", mud), ("mangrove", mangrove),
                 ("marsh_swamp", marsh), ("coast_band_200m", coast_band)],
        "land_clip": [("counties_land_200m", land_clip)], "marine_clip": [("marine_200m", marine_clip)],
    })
    stats = {"region": region.id, "built": dt.datetime.now().isoformat(timespec="seconds"),
             "seconds": round(time.time() - t0, 1), "method": "NOAA ENC best band per location (M_COVR CATCOV=1)",
             "bands_used": sorted(best), "area_km2": {
                 "box": area_km2(bbox), "enc_covered": area_km2(covered), "land": area_km2(land),
                 "marine": area_km2(marine), "inland_water": area_km2(inland),
                 "seam_intertidal": area_km2(intertidal), "seam_florida_bay_mud": area_km2(mud),
                 "seam_mangrove": area_km2(mangrove), "seam_marsh": area_km2(marsh),
                 "seam_coast_band": area_km2(coast_band), "land_clip": area_km2(land_clip),
                 "marine_clip": area_km2(marine_clip), "uncovered": area_km2(bbox.difference(covered))},
             "best_band_area_km2": {str(b): area_km2(g) for b, g in best.items()}}
    if not ctx.tiny_bbox:
        stats["crosscheck"] = crosscheck(land, inland, counties, bbox)
    (out.parent / (out.stem + "-stats.json")).write_text(json.dumps(stats, indent=1), encoding="utf-8")
    _ = catalog
    return stats


def crosscheck(land, inland, counties: gpd.GeoDataFrame, bbox) -> dict:
    """ENC land within each county vs Census TIGER AREALAND (whole county), and vs the Census 1:500k cartographic
    boundary (shoreline-clipped) county polygons clipped to the box (Collier extends north of the box)."""
    res = {}
    cb = None
    try:
        zp = fetch.fetch("https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip", "census-tiger")
        cb = gpd.read_file(f"zip://{zp}")
        cb = cb[(cb["STATEFP"] == "12") & cb["COUNTYFP"].isin(SF_COUNTIES)]
    except Exception as e:  # pragma: no cover - network
        res["cb_error"] = str(e)
    tot = {"enc_land_km2": 0.0, "enc_land_plus_inland_km2": 0.0, "tiger_arealand_km2": 0.0, "cb500k_km2": 0.0,
           "symdiff_enc_vs_cb500k_km2": 0.0, "cb500k_outside_box_km2": 0.0}
    for _, c in counties.iterrows():
        g = shapely.make_valid(c.geometry)
        el = area_km2(land.intersection(g))
        eli = area_km2(_union([land, inland]).intersection(g))
        r = {"enc_land_km2": el, "enc_land_plus_inland_km2": eli, "tiger_arealand_km2": c["AREALAND"] / 1e6}
        if cb is not None:
            cg_all = _union(list(cb[cb["COUNTYFP"] == c["COUNTY"]].to_crs("EPSG:4326").geometry))
            cg = cg_all.intersection(bbox)
            r["cb500k_km2"] = area_km2(cg)
            r["cb500k_outside_box_km2"] = area_km2(cg_all) - r["cb500k_km2"]
            r["symdiff_enc_vs_cb500k_km2"] = area_km2(shapely.symmetric_difference(land.intersection(g), cg))
        r["diff_pct_vs_tiger"] = 100 * (el - r["tiger_arealand_km2"]) / r["tiger_arealand_km2"]
        res[c["NAME"]] = r
        for k in tot:
            tot[k] += r.get(k, 0.0)
    tot["diff_pct_vs_tiger"] = 100 * (tot["enc_land_km2"] - tot["tiger_arealand_km2"]) / tot["tiger_arealand_km2"]
    if tot["cb500k_km2"]:
        tot["diff_pct_vs_cb500k"] = 100 * (tot["enc_land_km2"] - tot["cb500k_km2"]) / tot["cb500k_km2"]
    res["total"] = tot
    return res


# ---------------------------------------------------------------- greater-yellowstone

def build_box_only(ctx: Ctx) -> dict:
    b = sbox(*ctx.bbox)
    out = paths.mask_gpkg(ctx.region.id) if not ctx.tiny_bbox else ctx.work("mask") / "mask-tiny.gpkg"
    write_mask(out, {"land": [("box", b)], "land_clip": [("box", b)]})
    stats = {"region": ctx.region.id, "method": "land = land_clip = region box; marine, seam, marine_clip empty; "
             "inland_water left empty for workstream D (NHD)", "area_km2": {"land": area_km2(b)}}
    (out.parent / (out.stem + "-stats.json")).write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return stats


def build(ctx: Ctx) -> None:
    if ctx.region.id == "south-florida":
        stats = build_south_florida(ctx)
    elif ctx.region.rules.get("mask") == "osm-coastline":
        from .coastmask import build_osm_coastline
        stats = build_osm_coastline(ctx)
    elif ctx.region.rules.get("mask") == "osm-land-polygons":
        from .landpolymask import build_osm_land_polygons
        stats = build_osm_land_polygons(ctx)
    else:
        stats = build_box_only(ctx)
    ctx.log(json.dumps(stats.get("area_km2", {}), indent=None)[:400])
    if not ctx.tiny_bbox:
        mark_ready()


def mark_ready() -> None:
    done = [r for r in ("south-florida", "greater-yellowstone") if paths.mask_gpkg(r).exists()]
    if len(done) == 2:
        parts = []
        for r in done:
            s = json.loads((paths.mask_gpkg(r).parent / "mask-stats.json").read_text(encoding="utf-8"))
            a = s.get("area_km2", {})
            parts.append(f"{r}: land {a.get('land', 0):.0f} km2, marine {a.get('marine', 0):.0f} km2, "
                         f"inland_water {a.get('inland_water', 0):.0f} km2")
        (paths.DATA / "work" / "MASKS_READY.txt").write_text(
            f"{dt.datetime.now().isoformat(timespec='seconds')} masks ready (EPSG:4326, layers "
            f"{','.join(LAYERS)}): " + "; ".join(parts) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- must_contain check

COUNTRY = {"bahamas": "bs"}       # Nominatim countrycodes per region; default us


def geocode(name: str, region_name: str, viewbox: list[float], bounded: bool = False, country: str = "us") -> list:
    """OSM Nominatim, generic User-Agent, 1 request/s. First unbounded (so a place outside the box shows up as a
    miss), then bounded to the box as a fallback for ambiguous names."""
    q = urllib.parse.urlencode({"q": name, "format": "jsonv2", "limit": 5, "countrycodes": country,
                                "viewbox": ",".join(str(v) for v in viewbox), "bounded": int(bounded)})
    url = f"https://nominatim.openstreetmap.org/search?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
    fetch.log_download("osm-nominatim", url, len(body), "rest-query")
    time.sleep(1.1)
    hits = json.loads(body)
    return hits


def check_must_contain(log=print) -> dict:
    from .regions import load
    out_path = paths.DATA / "work" / "must_contain.json"
    old = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    res = {}
    # disambiguation hints for generic names (state filter); the box test is applied to the chosen hit
    state = {"south-florida": "Florida", "greater-yellowstone": None}
    for r in load().values():
        res[r.id] = []
        for name in r.must_contain:
            prev = next((x for x in old.get(r.id, []) if x["name"] == name and x.get("inside")), None)
            if prev:
                res[r.id].append(prev)
                continue
            q = f"{name}, {state[r.id]}" if state.get(r.id) else name
            cc = COUNTRY.get(r.id, "us")
            hits = geocode(q, r.name, r.box.bbox, country=cc) or []
            inside = [h for h in hits if r.box.contains(float(h["lon"]), float(h["lat"]))]
            how = "unbounded"
            if not inside:
                hits2 = geocode(q, r.name, r.box.bbox, bounded=True, country=cc) or []
                inside = [h for h in hits2 if r.box.contains(float(h["lon"]), float(h["lat"]))
                          and name.lower().split()[0] in h.get("display_name", "").lower()]
                how = "bounded-to-box fallback (unbounded top hit was outside)" if inside else "miss"
            h = inside[0] if inside else (hits[0] if hits else None)
            rec = {"name": name, "query": q, "source": "OSM Nominatim",
                   "lat": float(h["lat"]) if h else None, "lon": float(h["lon"]) if h else None,
                   "display_name": h.get("display_name") if h else None,
                   "inside": bool(inside), "hits": len(hits), "how": how}
            res[r.id].append(rec)
            log(f"{r.id}: {name} -> {rec['lat']}, {rec['lon']} inside={rec['inside']}")
    res["checked"] = dt.date.today().isoformat()
    res["misses"] = [f"{rid}: {x['name']}" for rid, xs in res.items() if isinstance(xs, list)
                     for x in xs if not x["inside"]]
    out_path.write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def _must_contain_step(ctx: Ctx) -> None:
    if ctx.tiny_bbox:
        return
    r = check_must_contain(ctx.log)
    ctx.log(f"must_contain misses: {r['misses'] or 'none'}")


def _coast_step(ctx: Ctx) -> None:
    from .coast import run
    run(ctx)


def coast_regions() -> set[str]:
    """Regions whose mask is built from OSM (rules.mask): their coast base layer separates land from water, since
    no ENC land is drawn (bahamas 0023; salish-cascades 0040)."""
    from .regions import load
    return {rid for rid, r in load().items() if r.rules.get("mask") in ("osm-coastline", "osm-land-polygons")}


STEPS = [
    Step("mask.build", build),
    Step("mask.must_contain", _must_contain_step),
    Step("mask.coast", _coast_step, regions=coast_regions(), requires=["mask.build"], exact=True),
]
