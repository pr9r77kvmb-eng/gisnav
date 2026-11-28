"""inland-water PMTiles via GDAL's PMTiles (MVT) writer, with per-zoom thinning.

Thinning: each feature gets a minzoom (config/inland.yaml `thinning`); features are written to one OGR layer per
(source-layer, minzoom) and GDAL's CONF maps them back onto the single MVT source-layer with that minzoom.
Simplification: SIMPLIFICATION=4 tile units (extent 4096 -> 0.5 px at 512 px tiles) up to z13; z14 is exact.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from osgeo import gdal

from . import build as B
from . import config

gdal.UseExceptions()

POINT_LAYERS = ("structures", "access", "gauges", "bridges")
TILE_COLS = {
    "water": ["id", "class", "name", "water_class", "survey", "src", "src_date"],
    "waterway": ["id", "class", "name", "flow", "managed", "src", "src_date"],
    "zones": ["id", "class", "subclass", "name", "rule", "fac", "src", "src_date"],
}
DROP_ALWAYS = ["tags"]


def minzooms(layer: str, g: gpd.GeoDataFrame) -> np.ndarray:
    th = config.load()["thinning"]
    zmin = config.load()["zoom"]["min"]
    n = len(g)
    if layer == "water":
        area = g.to_crs(B.M).area.values / 1e6
        z = np.full(n, 99)
        for a, mz in sorted(th["water_area_km2"], key=lambda t: -t[0]):
            z = np.where((area >= a) & (z == 99), mz, z)
        return np.maximum(z, zmin)
    if layer == "waterway":
        w = th["waterway"]
        cls = g["class"].fillna("").values
        named = g["name"].notna().values
        flow = g["flow"].fillna("").values if "flow" in g else np.full(n, "")
        z = np.full(n, w["other"])
        z = np.where(cls == "stream", np.select([flow == "perennial", flow == "intermittent", flow == "ephemeral"],
                                                [w["stream_perennial"], w["stream_intermittent"],
                                                 w["stream_ephemeral"]], w["stream_perennial"]), z)
        z = np.where((cls == "stream") & named & (flow != "ephemeral"), np.minimum(z, w["stream_perennial"]), z)
        z = np.where(cls == "river", np.where(named, w["river_named"], w["river"]), z)
        z = np.where(cls == "canal", np.where(named, w["canal_named"], w["canal"]), z)
        z = np.where(np.isin(cls, ["drain", "ditch"]), w["drain"], z)
        z = np.where(cls == "tidal_channel", w["canal"], z)
        z = np.where(cls == "paddle_route", w["canal_named"], z)
        z = np.where(cls == "artificial_path", np.where(named, w["artificial_path_named"], 99), z)  # 99 = not tiled
        return z
    if layer == "hazards":
        return np.full(n, th["hazards_minzoom"])
    if layer == "structures":
        hz = g["hazard"].fillna(0).astype(int).values if "hazard" in g else np.zeros(n, int)
        return np.where(hz == 1, th["hazards_minzoom"], th["points_minzoom"])
    if layer == "zones":
        area = g.to_crs(B.M).area.values / 1e6
        return np.where(area >= 1.0, 8, th["points_minzoom"])
    if layer == "bridges":
        has = g["clearance_m"].notna().values if "clearance_m" in g else np.zeros(n, bool)
        return np.where(has, 11, 13)   # unknown clearance: close zooms only
    return np.full(n, th["points_minzoom"])


def tile_frame(layer: str, g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    g = g.drop(columns=[c for c in DROP_ALWAYS if c in g.columns])
    if layer in TILE_COLS:
        g = g[[c for c in TILE_COLS[layer] if c in g.columns] + ["geometry"]]
    if layer in POINT_LAYERS:
        g = g.copy()
        g["geometry"] = B.to_point(g.geometry)
    if layer == "hazards":
        g = g.copy()
        poly = g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])
        g.loc[poly, "geometry"] = B.to_point(g.geometry[poly])
    for c in g.columns:
        if c != "geometry" and g[c].dtype == object:
            g[c] = g[c].where(g[c].isna(), g[c].astype(str))
    return g


def write(layers: dict, out: Path, tmp_dir: Path) -> dict:
    """layers: {source-layer: GeoDataFrame (full attrs)} -> out .pmtiles. Returns per-layer feature counts."""
    zc = config.load()["zoom"]
    src = tmp_dir / "inland-tiles-src.gpkg"
    src.unlink(missing_ok=True)
    conf, counts = {}, {}
    for layer in B.LAYERS:
        g = layers.get(layer)
        if g is None or not len(g):
            continue
        g = tile_frame(layer, g)
        z = minzooms(layer, g)
        counts[layer] = int((z <= zc["max"]).sum())
        for mz in sorted(set(z.tolist())):
            if mz > zc["max"]:
                continue
            part = g[z == mz]
            name = f"{layer}__z{mz}"
            part.to_file(src, layer=name, driver="GPKG", engine="pyogrio")
            conf[name] = {"target_name": layer, "minzoom": int(mz), "maxzoom": zc["max"]}
    out.parent.mkdir(parents=True, exist_ok=True)
    # GDAL writes temp databases next to the output: build in the work dir, then move into the pack.
    part_out = tmp_dir / (out.stem + ".part.pmtiles")
    part_out.unlink(missing_ok=True)
    opts = [f"MINZOOM={zc['min']}", f"MAXZOOM={zc['max']}", f"CONF={json.dumps(conf)}",
            "SIMPLIFICATION=4", f"SIMPLIFICATION_MAX_ZOOM={zc['max'] - 1}", "MAX_SIZE=5000000",
            "MAX_FEATURES=1000000", "NAME=inland-water",
            "DESCRIPTION=Inland water: classification, waterways, structures, bridges, access, zones, gauges, "
            "hazards. Not for navigation."]
    gdal.VectorTranslate(str(part_out), str(src), format="PMTiles", datasetCreationOptions=opts,
                         dstSRS="EPSG:3857", reproject=True)
    out.unlink(missing_ok=True)
    shutil.move(str(part_out), str(out))
    src.unlink(missing_ok=True)   # per-zoom staging copy; inland-full.gpkg is the kept intermediate
    return counts


def info(path: Path) -> dict:
    """Header/metadata of a PMTiles archive (bounds, zooms, vector_layers)."""
    from pmtiles.reader import MmapSource, Reader
    with open(path, "rb") as f:
        r = Reader(MmapSource(f))
        h, m = r.header(), r.metadata()
    return {"minzoom": h["min_zoom"], "maxzoom": h["max_zoom"],
            "bounds": [h["min_lon_e7"] / 1e7, h["min_lat_e7"] / 1e7, h["max_lon_e7"] / 1e7, h["max_lat_e7"] / 1e7],
            "vector_layers": [v["id"] for v in m.get("vector_layers", [])], "tiles": h.get("addressed_tiles_count")}
