"""Server-side bbox queries against ArcGIS REST layers, paged by objectIds, cached per page, bytes logged."""
from __future__ import annotations

import gzip
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import pandas as pd

from .. import fetch, paths

UA = fetch.UA


def http(url: str, data: dict | None = None, timeout: int = 180, retries: int = 4) -> tuple[bytes, int]:
    """GET (or POST form data) with gzip; returns (decoded body, bytes on the wire)."""
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                enc = r.headers.get("Content-Encoding", "")
            wire = len(raw)
            if enc == "gzip" or raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return raw, wire
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500 and e.code != 429:   # client error: retrying will not help
                raise
            last = e
            time.sleep(2 * (attempt + 1))
        except Exception as e:  # network hiccups: back off and retry
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"HTTP failed after {retries} tries: {url}: {last}")


def get_json(url: str, data: dict | None = None, **kw) -> tuple[dict, int]:
    raw, wire = http(url, data, **kw)
    d = json.loads(raw)
    if isinstance(d, dict) and "error" in d:
        raise RuntimeError(f"ArcGIS error from {url}: {d['error']}")
    return d, wire


def query_layer(layer_url: str, source: str, name: str, region: str, bbox: list[float], out_fields: str = "*",
                where: str = "1=1", chunk: int | None = None) -> gpd.GeoDataFrame:
    """All features of one layer intersecting bbox (EPSG:4326), as a GeoDataFrame. Pages are cached in
    data/raw/<source>/<region>/<name>-<bboxhash>/ so a re-run downloads nothing."""
    key = hashlib.sha1(json.dumps([layer_url, bbox, out_fields, where]).encode()).hexdigest()[:10]
    cache = paths.raw(source) / region / f"{name}-{key}"
    cache.mkdir(parents=True, exist_ok=True)
    done = cache / "complete.json"
    geom = {"geometry": ",".join(str(v) for v in bbox), "geometryType": "esriGeometryEnvelope", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects", "where": where}
    if not done.exists():
        meta, w0 = get_json(layer_url, {"f": "json"})
        maxrec = int(meta.get("maxRecordCount") or 1000)
        oid = next((f["name"] for f in meta.get("fields", []) if f["type"] == "esriFieldTypeOID"), "OBJECTID")
        ids_d, w1 = get_json(layer_url + "/query", {**geom, "returnIdsOnly": "true", "f": "json"})
        ids = sorted(ids_d.get("objectIds") or [])
        fetch.log_download(source, layer_url + "/query?returnIdsOnly", w0 + w1, "rest-query", region, name)
        step = min(chunk or maxrec, maxrec, 1000)
        for i in range(0, len(ids), step):
            page = cache / f"page-{i // step:05d}.geojson"
            if page.exists():
                continue
            sel = ids[i:i + step]
            params = {"objectIds": ",".join(map(str, sel)), "outFields": out_fields, "outSR": "4326",
                      "returnGeometry": "true", "geometryPrecision": "7", "f": "geojson"}
            raw, wire = http(layer_url + "/query", params)
            gj = json.loads(raw)
            if "error" in gj:
                raise RuntimeError(f"{layer_url}: {gj['error']}")
            if len(gj.get("features", [])) < len(sel):   # some servers cap geojson pages; refetch smaller
                half = max(1, len(sel) // 2)
                feats = []
                for j in range(0, len(sel), half):
                    p2 = {**params, "objectIds": ",".join(map(str, sel[j:j + half]))}
                    r2, w2 = http(layer_url + "/query", p2)
                    wire += w2
                    feats += json.loads(r2).get("features", [])
                gj["features"] = feats
            tmp = page.with_suffix(".part")
            tmp.write_text(json.dumps(gj), encoding="utf-8")
            tmp.replace(page)
            fetch.log_download(source, layer_url + "/query", wire, "rest-query", region, f"{name} page {i // step}")
        done.write_text(json.dumps({"count": len(ids), "oid": oid, "retrieved": time.strftime("%Y-%m-%d"),
                                    "url": layer_url, "where": where, "bbox": bbox}), encoding="utf-8")
    frames = []
    for page in sorted(cache.glob("page-*.geojson")):
        gj = json.loads(page.read_text(encoding="utf-8"))
        if gj.get("features"):
            frames.append(gpd.GeoDataFrame.from_features(gj["features"], crs="EPSG:4326"))
    if not frames:
        return gpd.GeoDataFrame({"geometry": []}, geometry="geometry", crs="EPSG:4326")
    gdf = pd.concat(frames, ignore_index=True)
    gdf = gpd.GeoDataFrame(gdf, geometry="geometry", crs="EPSG:4326")
    return gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].reset_index(drop=True)


def retrieved(source: str, region: str, name: str) -> str | None:
    for d in (paths.raw(source) / region).glob(f"{name}-*/complete.json"):
        return json.loads(d.read_text(encoding="utf-8")).get("retrieved")
    return None


def cache_dir_size(source: str) -> int:
    p = paths.raw(source)
    return sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file())
