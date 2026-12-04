"""Coast base layer (pack layer `coast`) for regions whose mask is not built from ENC (decision 0023, Bahamas).

SF draws land and water from the ENC marine layer (LNDARE, DEPARE). Without ENC nothing would separate land from
sea, so this layer ships the region's mask (data/work/<region>/mask/mask.gpkg) as two vector source-layers:
- `land`: OSM coastline land minus inland water (mask layer `land`);
- `water`: class `shallow` (marine at most rules.imagery_depth_cap_m deep, GEBCO 2026; the imagery cap line),
  `deep` (the rest of marine) and `inland` (OSM inland water).
GEBCO depths are 15 arc-second satellite-derived values: the shallow/deep split is a coarse tint, not a chart depth.

Regions with charts and a foreign shore (rules.mask = osm-land-polygons, salish-cascades, decision 0040 D2): the
`water` classes are `marine` (US water, drawn under the ENC fills) and `inland`; foreign salt water (mask layer
`nochart`) is its own source-layer `nochart`, drawn as hatched water without depth tint or label. It is a separate
source-layer so that the style layers that draw it are left out of packs that have none (style.compose).
Step mask.coast; tiny-bbox runs write under data/work/<region>/mask/tiny/ and never touch packs/.
"""
from __future__ import annotations

import datetime as dt
import json

import geopandas as gpd
import pyogrio
import shapely

from . import paths
from .pipeline import Ctx

LAYER = "coast"
MINZOOM, MAXZOOM = 4, 13            # as the land layer (config/land.yaml tiles): z13 grid 0.67 m at 25 N, overzoom
GEBCO_SOURCE = {"id": "gebco", "name": "GEBCO 2026 Grid (15 arc-second) and TID grid",
                "url": "https://www.gebco.net/data-products/gridded-bathymetry-data",
                "licence": "Public domain; attribution requested: GEBCO Compilation Group (2026) GEBCO 2026 Grid",
                "edition": "GEBCO 2026", "edition_date": "2026"}


def _read(p, layer: str):
    if layer not in {n for n, _ in pyogrio.list_layers(p)}:
        return shapely.Polygon()
    g = pyogrio.read_dataframe(p, layer=layer)
    return shapely.union_all(g.to_crs(4326).geometry.values) if len(g) else shapely.Polygon()


CHART_MASKS = {"osm-land-polygons"}   # rules.mask values whose regions get the chart-mode classes


def chart_mode(region) -> bool:
    return region.rules.get("mask") in CHART_MASKS


def _frame(parts) -> gpd.GeoDataFrame:
    rows = [(c, p) for c, g in parts for p in shapely.get_parts(g) if p.area > 0]
    return gpd.GeoDataFrame({"class": [c for c, _ in rows]}, geometry=[p for _, p in rows], crs=4326)


def build_layers(mask_path, bbox: list[float] | None = None, chart: bool = False) -> dict[str, gpd.GeoDataFrame]:
    """{"land": polygons, "water": polygons with class shallow / deep / inland}, EPSG:4326, clipped to bbox.
    chart (0040): water classes marine / inland, plus "nochart": polygons of class nochart (foreign salt water)."""
    land, marine = _read(mask_path, "land"), _read(mask_path, "marine")
    inland, shallow = _read(mask_path, "inland_water"), _read(mask_path, "shallow")
    nochart = _read(mask_path, "nochart") if chart else shapely.Polygon()
    if bbox is not None:
        b = shapely.box(*bbox)
        land, marine, inland, shallow, nochart = (g.intersection(b) for g in (land, marine, inland, shallow, nochart))
    land_p = [p for p in shapely.get_parts(land) if p.area > 0]
    if chart:
        return {"land": gpd.GeoDataFrame(geometry=land_p, crs=4326),
                "water": _frame([("marine", marine), ("inland", inland)]),
                "nochart": _frame([("nochart", nochart)])}
    sh = marine.intersection(shallow)
    water = _frame([("shallow", sh), ("deep", marine.difference(sh)), ("inland", inland)])
    return {"land": gpd.GeoDataFrame(geometry=land_p, crs=4326), "water": water}


def osm_source(region) -> dict:
    from .land import osm
    if "osm_extract" not in region.rules:        # state / province extracts (salish-cascades: WA + BC)
        names = osm.extract_names(region.id)
        return {"id": "geofabrik-osm", "name": f"OpenStreetMap via Geofabrik ({', '.join(names)})",
                "url": "https://download.geofabrik.de/north-america.html",
                "licence": "ODbL 1.0 (c) OpenStreetMap contributors",
                "edition": osm.edition(region.id), "edition_date": osm.edition_date(region.id),
                "retrieved": dt.date.today().isoformat()}
    ext = region.rules["osm_extract"]
    return {"id": "geofabrik-osm", "name": f"OpenStreetMap via Geofabrik ({ext})",
            "url": f"https://download.geofabrik.de/{ext}", "licence": "ODbL 1.0 (c) OpenStreetMap contributors",
            "edition": osm.edition(region.id), "edition_date": osm.edition_date(region.id),
            "retrieved": dt.date.today().isoformat()}


LAND_POLYGONS_SOURCE = {"id": "osm-land-polygons", "name": "OSM land polygons (split, WGS84), osmcoastline",
                        "url": "https://osmdata.openstreetmap.de/data/land-polygons.html",
                        "licence": "ODbL 1.0 (c) OpenStreetMap contributors"}
BOUNDARY_SOURCE = {"id": "noaa-maritime-boundaries", "name": "NOAA Office of Coast Survey, U.S. Maritime Limits and "
                   "Boundaries (US-Canada boundary lines)", "url": "https://nauticalcharts.noaa.gov/data/us-maritime-limits-and-boundaries.html",
                   "licence": "US public domain (NOAA)"}


def chart_sources(mask_path) -> list[dict]:
    """The land-polygons and boundary entries, editions from the mask stats (file dates of the downloads)."""
    st_path = mask_path.parent / (mask_path.stem + "-stats.json")
    st = json.loads(st_path.read_text(encoding="utf-8")) if st_path.exists() else {}
    lp = st.get("land_polygons", {})
    today = dt.date.today().isoformat()
    return [{**LAND_POLYGONS_SOURCE, "edition": f"daily build, downloaded {lp.get('file_date')}",
             "edition_date": lp.get("file_date"), "retrieved": lp.get("file_date") or today},
            {**BOUNDARY_SOURCE, "edition": "USMaritimeLimitsNBoundaries (DBF dated 2020-03-27)",
             "edition_date": "2020-03-27", "retrieved": today}]


def run(ctx: Ctx) -> None:
    from .land import tiles
    w = ctx.work("mask") / ("tiny" if ctx.tiny_bbox else "")
    w.mkdir(parents=True, exist_ok=True)
    chart = chart_mode(ctx.region)
    layers = build_layers(paths.mask_gpkg(ctx.region.id), ctx.tiny_bbox, chart=chart)
    src = w / "coast-tiles-input.gpkg"
    src.unlink(missing_ok=True)
    conf = {}
    for name, g in layers.items():
        if g.empty:
            continue
        g.to_file(src, layer=name, driver="GPKG", promote_to_multi=True)
        conf[name] = {"target_name": name, "minzoom": MINZOOM, "maxzoom": MAXZOOM}
    out = (w / "pack" if ctx.tiny_bbox else paths.pack(ctx.region.id)) / "tiles" / f"{LAYER}.pmtiles"
    tiles.gdal_pmtiles(src, out, conf, f"gisnav coast base {ctx.region.id}.", ctx.log, name=LAYER)
    srcs = [osm_source(ctx.region)]
    if not layers["water"].empty and (layers["water"]["class"] == "shallow").any():
        srcs.append({**GEBCO_SOURCE, "retrieved": dt.date.today().isoformat()})
    if chart:
        srcs += chart_sources(paths.mask_gpkg(ctx.region.id))
    water_all = [g for k in ("water", "nochart") if k in layers and not (g := layers[k]).empty]
    km2 = {c: round(float(g.to_crs(ctx.region.rules["metric_crs"]).area.sum() / 1e6), 1)
           for w_ in water_all for c, g in w_.groupby("class")}
    if chart:
        desc = ("Coast base: land (OSM land polygons, both countries), US water (class marine, under the charts), "
                "inland water, and foreign salt water without chart data (source-layer nochart). Decision 0040.")
        notes = f"Water km2 by class: {km2}. Overzoom above z{MAXZOOM}."
    else:
        desc = ("Coast base: land (OSM coastline) and water (shallow to the imagery depth cap per GEBCO "
                "2026, deep, inland). Decision 0023.")
        notes = (f"Water km2 by class: {km2}. GEBCO 15 arc-second: the shallow tint is coarse. "
                 f"Overzoom above z{MAXZOOM}.")
    layer = {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt",
             "minzoom": MINZOOM, "maxzoom": MAXZOOM, "bounds": tiles.bounds(out),
             "sources": [s["id"] for s in srcs], "vector_layers": tiles.vector_layer_names(out),
             "description": desc, "notes": notes}
    (w / "manifest-part.json").write_text(json.dumps({"layers": [layer], "sources": srcs}, indent=1),
                                          encoding="utf-8")
    ctx.log(f"  coast.pmtiles {out.stat().st_size / 1e6:.2f} MB; water km2 {km2}")
