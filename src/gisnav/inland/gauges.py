"""USGS stream / lake gauges in the bbox (keyless). Primary: NWIS site service (active sites with real-time
data); fallback: the USGS Water Data OGC API monitoring-locations collection."""
from __future__ import annotations

import io
import json
import time
import urllib.error

import geopandas as gpd
import pandas as pd

from .. import fetch, paths
from . import config, rest

SRC = "usgs-nwis"
SITE_TYPES = {"ST": "stream", "LK": "lake", "ES": "estuary", "ST-CA": "canal", "ST-DCH": "ditch",
              "ST-TS": "tidal_stream", "SP": "spring"}


def nwis(bbox: list[float], region: str) -> gpd.GeoDataFrame:
    (paths.raw(SRC) / region).mkdir(parents=True, exist_ok=True)
    cache = paths.raw(SRC) / region / f"sites-{'_'.join(f'{v:.4f}' for v in bbox)}.rdb"
    if not cache.exists():
        url = config.source(SRC)["url"]
        q = (f"{url}?format=rdb&bBox={bbox[0]:.6f},{bbox[1]:.6f},{bbox[2]:.6f},{bbox[3]:.6f}"
             "&siteType=ST,LK,ES,ST-CA,ST-DCH,ST-TS&siteStatus=active&hasDataTypeCd=iv&siteOutput=expanded")
        try:
            raw, wire = rest.http(q)
        except urllib.error.HTTPError as e:
            if e.code != 404:       # NWIS answers 404 when no site matches the query
                raise
            raw, wire = b"# no sites found (HTTP 404)\n", 0
        cache.write_bytes(raw)
        fetch.log_download(SRC, q, wire, "rest-query", region, "NWIS site service")
    txt = cache.read_text(encoding="utf-8", errors="replace")
    lines = [l for l in txt.splitlines() if l and not l.startswith("#")]
    if len(lines) < 3:
        return gpd.GeoDataFrame({"site_no": []}, geometry=[], crs="EPSG:4326")
    df = pd.read_csv(io.StringIO("\n".join([lines[0]] + lines[2:])), sep="\t", dtype=str)
    df = df[df.dec_lat_va.notna() & df.dec_long_va.notna()]
    out = gpd.GeoDataFrame({
        "site_no": df.site_no.str.strip(),
        "agency": df.agency_cd,
        "name": df.station_nm.str.strip(),
        "site_type": df.site_tp_cd,
        "class": df.site_tp_cd.map(SITE_TYPES).fillna("other"),
        "huc": df.get("huc_cd"),
        "drain_sqmi": pd.to_numeric(df.get("drain_area_va"), errors="coerce"),
        "datum_ft": pd.to_numeric(df.get("alt_va"), errors="coerce"),
        "url": "https://waterdata.usgs.gov/monitoring-location/" + df.site_no.str.strip() + "/",
    }, geometry=gpd.points_from_xy(df.dec_long_va.astype(float), df.dec_lat_va.astype(float)), crs="EPSG:4269")
    return out.to_crs("EPSG:4326")


def ogc(bbox: list[float], region: str) -> gpd.GeoDataFrame:
    base = config.source(SRC)["fallback"]
    feats, url = [], (f"{base}?bbox={','.join(str(v) for v in bbox)}&site_type_code=ST,LK,ES&limit=1000&f=json")
    while url:
        raw, wire = rest.http(url)
        fetch.log_download(SRC, url, wire, "rest-query", region, "OGC monitoring-locations")
        d = json.loads(raw)
        feats += d.get("features", [])
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
        time.sleep(0.5)
    if not feats:
        return gpd.GeoDataFrame({"site_no": []}, geometry=[], crs="EPSG:4326")
    g = gpd.GeoDataFrame.from_features(feats, crs="EPSG:4326")
    return gpd.GeoDataFrame({
        "site_no": g.monitoring_location_number, "agency": g.agency_code, "name": g.monitoring_location_name,
        "site_type": g.site_type_code, "class": g.site_type_code.map(SITE_TYPES).fillna("other"),
        "url": "https://waterdata.usgs.gov/monitoring-location/" + g.monitoring_location_number + "/",
    }, geometry=g.geometry, crs="EPSG:4326")


def get(ctx) -> tuple[gpd.GeoDataFrame, str]:
    try:
        g, how = nwis(ctx.bbox, ctx.region.id), "nwis-site-service"
    except Exception as e:
        ctx.log(f"  NWIS site service failed ({e}); using OGC API")
        g, how = ogc(ctx.bbox, ctx.region.id), "ogcapi-monitoring-locations"
    b = ctx.bbox
    g = g[g.geometry.x.between(b[0], b[2]) & g.geometry.y.between(b[1], b[3])]
    return g.drop_duplicates("site_no").reset_index(drop=True), how
