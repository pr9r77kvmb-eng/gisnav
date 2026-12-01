"""Coast base layer (pack layer `coast`) for regions whose mask is not built from ENC (decision 0023, Bahamas).

SF draws land and water from the ENC marine layer (LNDARE, DEPARE). Without ENC nothing would separate land from
sea, so this layer ships the region's mask (data/work/<region>/mask/mask.gpkg) as two vector source-layers:
- `land`: OSM coastline land minus inland water (mask layer `land`);
- `water`: class `shallow` (marine at most rules.imagery_depth_cap_m deep, GEBCO 2026; the imagery cap line),
  `deep` (the rest of marine) and `inland` (OSM inland water).
GEBCO depths are 15 arc-second satellite-derived values: the shallow/deep split is a coarse tint, not a chart depth.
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


def build_layers(mask_path, bbox: list[float] | None = None) -> dict[str, gpd.GeoDataFrame]:
    """{"land": polygons, "water": polygons with class shallow / deep / inland}, EPSG:4326, clipped to bbox."""
    land, marine = _read(mask_path, "land"), _read(mask_path, "marine")
    inland, shallow = _read(mask_path, "inland_water"), _read(mask_path, "shallow")
    if bbox is not None:
        b = shapely.box(*bbox)
        land, marine, inland, shallow = (g.intersection(b) for g in (land, marine, inland, shallow))
    sh = marine.intersection(shallow)
    parts = [("shallow", sh), ("deep", marine.difference(sh)), ("inland", inland)]
    rows = [(c, p) for c, g in parts for p in shapely.get_parts(g) if p.area > 0]
    water = gpd.GeoDataFrame({"class": [c for c, _ in rows]}, geometry=[p for _, p in rows], crs=4326)
    land_p = [p for p in shapely.get_parts(land) if p.area > 0]
    return {"land": gpd.GeoDataFrame(geometry=land_p, crs=4326), "water": water}


def osm_source(region) -> dict:
    from .land import osm
    ext = region.rules["osm_extract"]
    return {"id": "geofabrik-osm", "name": f"OpenStreetMap via Geofabrik ({ext})",
            "url": f"https://download.geofabrik.de/{ext}", "licence": "ODbL 1.0 (c) OpenStreetMap contributors",
            "edition": osm.edition(region.id), "edition_date": osm.edition_date(region.id),
            "retrieved": dt.date.today().isoformat()}


def run(ctx: Ctx) -> None:
    from .land import tiles
    w = ctx.work("mask") / ("tiny" if ctx.tiny_bbox else "")
    w.mkdir(parents=True, exist_ok=True)
    layers = build_layers(paths.mask_gpkg(ctx.region.id), ctx.tiny_bbox)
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
    km2 = {c: round(float(g.to_crs(ctx.region.rules["metric_crs"]).area.sum() / 1e6), 1)
           for c, g in layers["water"].groupby("class")} if not layers["water"].empty else {}
    layer = {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt",
             "minzoom": MINZOOM, "maxzoom": MAXZOOM, "bounds": tiles.bounds(out),
             "sources": [s["id"] for s in srcs], "vector_layers": tiles.vector_layer_names(out),
             "description": "Coast base: land (OSM coastline) and water (shallow to the imagery depth cap per GEBCO "
                            "2026, deep, inland). Decision 0023.",
             "notes": f"Water km2 by class: {km2}. GEBCO 15 arc-second: the shallow tint is coarse. "
                      f"Overzoom above z{MAXZOOM}."}
    (w / "manifest-part.json").write_text(json.dumps({"layers": [layer], "sources": srcs}, indent=1),
                                          encoding="utf-8")
    ctx.log(f"  coast.pmtiles {out.stat().st_size / 1e6:.2f} MB; water km2 {km2}")
