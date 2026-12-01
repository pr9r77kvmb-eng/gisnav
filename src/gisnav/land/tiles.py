"""Vector tiling of the land layer with GDAL's PMTiles/MVT writer, plus size statistics.

Per-feature thinning: each source-layer is split into one input layer per minimum zoom (`mz`), all mapped to the
same MVT layer via the CONF `target_name`, so GDAL writes a feature only from its minzoom up. Simplification is a
tolerance in tile units (visual error), finer at the max zoom. Attributes are the trimmed TILE_ATTRS set.
"""
from __future__ import annotations

import gzip
import json
import subprocess
import time
from collections import defaultdict
from pathlib import Path

import geopandas as gpd

from .common import SOURCE_LAYERS, cfg
from .merge import KIND, _write


def write_tile_input(layers: dict[str, gpd.GeoDataFrame], path: Path, minzoom: int, maxzoom: int) -> dict:
    """Split each source-layer by mz into <layer>__zNN layers. Returns the GDAL CONF dict."""
    if path.exists():
        path.unlink()
    conf = {}
    pre = cfg()["tiles"].get("presimplify_m", {})
    for lyr in SOURCE_LAYERS:
        g = layers.get(lyr)
        if g is None or g.empty:
            continue
        if pre.get(lyr):
            g = presimplify(g, pre[lyr])
        mz = g["mz"].clip(minzoom, maxzoom)
        for z in sorted(mz.unique()):
            name = f"{lyr}__z{int(z):02d}"
            part = g[mz == z].drop(columns="mz")
            _write_named(part, path, name, lyr)
            conf[name] = {"target_name": lyr, "minzoom": int(z), "maxzoom": maxzoom}
    return conf


def presimplify(g: gpd.GeoDataFrame, tol_m: float) -> gpd.GeoDataFrame:
    """Topology-preserving simplification in metres (EPSG:5070) for the tiles only (the GeoPackages keep the
    source geometry). Used for fills whose source accuracy is coarser than the max-zoom tile grid."""
    import shapely
    g = g.copy()
    m = g.geometry.to_crs(5070)
    s = shapely.simplify(m.values, tol_m, preserve_topology=True)
    g["geometry"] = gpd.GeoSeries(s, index=g.index, crs=5070).to_crs(4326).values
    return g[~g.geometry.is_empty]


def _write_named(g, path, name, lyr):
    g = g.copy()
    import math
    for c in g.columns:
        if c != "geometry" and g[c].dtype == object:
            g[c] = g[c].map(lambda v: None if v is None or (isinstance(v, float) and math.isnan(v)) else str(v))
    g.to_file(path, layer=name, driver="GPKG", promote_to_multi=KIND[lyr] != "point")


def gdal_pmtiles(src: Path, out: Path, conf: dict, description: str, log=print, name: str = "land",
                 tile_cfg: dict | None = None) -> float:
    """tile_cfg: zoom range, extent, simplification and size cap (default: land.yaml `tiles`)."""
    t = tile_cfg or cfg()["tiles"]
    conf_p = src.with_suffix(".conf.json")
    conf_p.write_text(json.dumps(conf), encoding="utf-8")
    if out.exists():
        out.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ogr2ogr", "-f", "PMTiles", str(out), str(src), "-t_srs", "EPSG:3857",
           "-dsco", f"MINZOOM={t['minzoom']}", "-dsco", f"MAXZOOM={t['maxzoom']}",
           "-dsco", f"CONF={conf_p}", "-dsco", f"EXTENT={t['extent']}",
           "-dsco", f"SIMPLIFICATION={t['simplification']}",
           "-dsco", f"SIMPLIFICATION_MAX_ZOOM={t['simplification_maxzoom']}",
           "-dsco", f"MAX_SIZE={t['max_size']}", "-dsco", "MAX_FEATURES=200000",
           "-dsco", f"NAME={name}", "-dsco", f"DESCRIPTION={description}", "-dsco", "TYPE=overlay"]
    if "buffer" in t:   # tile buffer in tile units (GDAL default 80); see config/vegetation.yaml
        cmd += ["-dsco", f"BUFFER={t['buffer']}"]
    t0 = time.time()
    subprocess.run(cmd, check=True)
    dt = time.time() - t0
    log(f"  GDAL PMTiles {out.name}: {out.stat().st_size / 1e6:.2f} MB in {dt:.1f}s")
    return dt


def _varint(b: bytes, i: int) -> tuple[int, int]:
    x = s = 0
    while True:
        c = b[i]
        i += 1
        x |= (c & 0x7F) << s
        if c < 0x80:
            return x, i
        s += 7


def mvt_layer_sizes(tile: bytes) -> dict[str, int]:
    """Uncompressed bytes per MVT layer (minimal protobuf walk: Tile.layers = field 3, Layer.name = field 1)."""
    out = {}
    i = 0
    while i < len(tile):
        key, i = _varint(tile, i)
        f, wt = key >> 3, key & 7
        if wt == 2:
            n, i = _varint(tile, i)
            body = tile[i:i + n]
            i += n
            if f == 3:
                j, name = 0, "?"
                while j < len(body):
                    k2, j = _varint(body, j)
                    if k2 & 7 == 2:
                        n2, j = _varint(body, j)
                        if k2 >> 3 == 1:
                            name = body[j:j + n2].decode("utf-8", "replace")
                            break
                        j += n2
                    elif k2 & 7 == 0:
                        _, j = _varint(body, j)
                    elif k2 & 7 == 5:
                        j += 4
                    elif k2 & 7 == 1:
                        j += 8
                out[name] = out.get(name, 0) + n
        elif wt == 0:
            _, i = _varint(tile, i)
        elif wt == 5:
            i += 4
        elif wt == 1:
            i += 8
    return out


def stats(pmtiles_path: Path) -> dict:
    """Bytes per zoom (stored, i.e. compressed) and per source-layer (stored bytes apportioned by raw size)."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    per_zoom = defaultdict(lambda: {"tiles": 0, "bytes": 0, "max_tile": 0})
    per_layer = defaultdict(lambda: {"raw": 0, "stored_est": 0.0})
    per_layer_zoom = defaultdict(lambda: defaultdict(float))
    with open(pmtiles_path, "rb") as f:
        get = MmapSource(f)
        header = Reader(get).header()
        for (z, x, y), data in all_tiles(get):
            pz = per_zoom[z]
            pz["tiles"] += 1
            pz["bytes"] += len(data)
            pz["max_tile"] = max(pz["max_tile"], len(data))
            raw = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
            sizes = mvt_layer_sizes(raw)
            tot = sum(sizes.values()) or 1
            for name, n in sizes.items():
                per_layer[name]["raw"] += n
                per_layer[name]["stored_est"] += len(data) * n / tot
                per_layer_zoom[name][z] += len(data) * n / tot
    hdr = {k: header[k] for k in ("min_zoom", "max_zoom", "min_lon_e7", "min_lat_e7", "max_lon_e7", "max_lat_e7")
           if k in header}
    return {"file_bytes": pmtiles_path.stat().st_size, "header": hdr,
            "per_zoom": {int(z): v for z, v in sorted(per_zoom.items())},
            "per_layer": {k: {"raw": v["raw"], "stored_est": int(v["stored_est"])} for k, v in per_layer.items()},
            "per_layer_zoom": {k: {int(z): int(b) for z, b in sorted(v.items())} for k, v in per_layer_zoom.items()}}


def bounds(p: Path) -> list[float]:
    s = stats_header(p)
    return [s["min_lon_e7"] / 1e7, s["min_lat_e7"] / 1e7, s["max_lon_e7"] / 1e7, s["max_lat_e7"] / 1e7]


def stats_header(p: Path) -> dict:
    from pmtiles.reader import MmapSource, Reader
    with open(p, "rb") as f:
        return Reader(MmapSource(f)).header()


def vector_layer_names(p: Path) -> list[str]:
    from pmtiles.reader import MmapSource, Reader
    with open(p, "rb") as f:
        md = Reader(MmapSource(f)).metadata()
    return [v["id"] for v in md.get("vector_layers", [])]


_ = _write
