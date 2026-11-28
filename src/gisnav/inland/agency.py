"""Agency REST sources (NHD, SFWMD, FWC, NPS, USFS, WGFD, IDFG, eHydro) -> data/work/<region>/inland/agency.gpkg."""
from __future__ import annotations

import json

import geopandas as gpd

from . import config, rest


def layer_url(src_id: str, spec: dict) -> str:
    base = config.source(src_id)["url"].rstrip("/")
    if "service" in spec:
        base = f"{base}/{spec['service']}"
    return f"{base}/{spec['id']}"


def fetch_all(ctx, out_gpkg) -> dict:
    """Fetch every configured REST layer for ctx.region; write one gpkg layer per <src>__<name>.
    Returns a status dict {layer: count | 'FAILED: ...'} that is also written next to the gpkg."""
    status = {}
    for src_id, src in config.sources().items():
        if ctx.region.id not in src.get("regions", []) or "layers" not in src:
            continue
        for name, spec in src["layers"].items():
            lyr = f"{src_id.replace('-', '_')}__{name}"
            try:
                gdf = rest.query_layer(layer_url(src_id, spec), src_id, name, ctx.region.id, ctx.bbox,
                                       spec.get("out", "*"), spec.get("where", "1=1"))
                gdf = _clean(gdf)
                if len(gdf):
                    gdf.to_file(out_gpkg, layer=lyr, driver="GPKG", engine="pyogrio")
                status[lyr] = len(gdf)
                ctx.log(f"  {lyr}: {len(gdf)}")
            except Exception as e:  # a failed source must not sink the whole layer; it is reported
                status[lyr] = f"FAILED: {e}"[:300]
                ctx.log(f"  {lyr}: FAILED {e}")
    out_gpkg.with_suffix(".status.json").write_text(json.dumps(status, indent=1), encoding="utf-8")
    return status


def _clean(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    # Drop columns that are entirely null; stringify dicts; geojson ids are ArcGIS objectids.
    for c in list(gdf.columns):
        if c != "geometry" and gdf[c].isna().all():
            gdf = gdf.drop(columns=c)
    return gdf


def read(gpkg, src_id: str, name: str) -> gpd.GeoDataFrame | None:
    import pyogrio
    lyr = f"{src_id.replace('-', '_')}__{name}"
    if not gpkg.exists() or lyr not in {l[0] for l in pyogrio.list_layers(gpkg)}:
        return None
    return gpd.read_file(gpkg, layer=lyr, engine="pyogrio")
