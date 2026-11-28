"""Tile tooling comparison (decision record 0002): GDAL PMTiles writer vs Planetiler on the same input.

    python -m gisnav.land.bench <region>

Input: the merged land layers (land-full.gpkg -> trimmed attributes + mz), one GeoPackage layer per source-layer.
Runs: gdal (the production path, same settings as land.tiles), planetiler-equiv (same tolerances, no feature
dropping beyond mz, no merging), planetiler-tuned (Planetiler defaults + per-tile polygon/line merging, landcover
without per-feature ids). Writes data/work/<region>/land/bench/bench.json. Outputs never go into packs/.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

import geopandas as gpd
import yaml

from .. import paths
from ..regions import get
from . import tiles
from .common import SOURCE_LAYERS, TILE_ATTRS, cfg
from .merge import KIND, trimmed

GEOM = {"point": "point", "line": "line", "polygon": "polygon"}


def _input(region_id: str) -> tuple:
    w = paths.work(region_id, "land")
    b = w / "bench"
    b.mkdir(exist_ok=True)
    src = b / "bench-input.gpkg"
    full = w / "land-full.gpkg"
    if not src.exists() or src.stat().st_mtime < full.stat().st_mtime:
        import pyogrio
        layers = {n: gpd.read_file(full, layer=n) for n, _ in pyogrio.list_layers(full)}
        t = cfg()["tiles"]
        pre = cfg()["tiles"].get("presimplify_m", {})
        for lyr, g in trimmed(layers, keep_mz=True).items():
            g = tiles.presimplify(g, pre[lyr]) if pre.get(lyr) else g.copy()   # same input as the GDAL path
            g["mz"] = g["mz"].clip(t["minzoom"], t["maxzoom"]).astype(int)
            g.to_file(src, layer=lyr, driver="GPKG", promote_to_multi=KIND[lyr] != "point")
    return w, b, src


def planetiler_schema(src, tuned: bool) -> dict:
    t = cfg()["tiles"]
    px = 256 / t["extent"]  # planetiler tolerances are in 256 px tile pixels
    layers = []
    for lyr in SOURCE_LAYERS:
        attrs = [a for a in TILE_ATTRS[lyr] if not (tuned and lyr == "landcover" and a in ("id", "name"))]
        item = {"source": "land", "geometry": GEOM[KIND[lyr]],
                "include_when": f"${{ feature.source_layer == '{lyr}' }}",
                "min_zoom": "${ feature.tags.mz }",
                "attributes": [{"key": a} for a in attrs]}
        if not tuned:
            item.update({"tolerance": t["simplification"] * px,
                         "tolerance_at_max_zoom": t["simplification_maxzoom"] * px,
                         "min_size": 0, "min_size_at_max_zoom": 0})
        layer = {"id": lyr, "features": [item]}
        if tuned and lyr in ("landcover", "protected"):
            layer["tile_post_process"] = {"merge_polygons": {"min_area": 1}}
        layers.append(layer)
    return {"schema_name": "gisnav land bench", "schema_description": "Not for navigation",
            "attribution": "(c) OpenStreetMap contributors; USFS, NPS, BLM, USGS PAD-US, Recreation.gov",
            "sources": {"land": {"type": "geopackage", "local_path": str(src)}}, "layers": layers}


def run_planetiler(src, out, schema: dict, region_bbox, log=print) -> float:
    sp = out.with_suffix(".yml")
    sp.write_text(yaml.safe_dump(schema, sort_keys=False), encoding="utf-8")
    t = cfg()["tiles"]
    if out.exists():
        out.unlink()
    cmd = ["java", "-Xmx8g", "-jar", str(paths.tool("planetiler")), "generate-custom", f"--schema={sp}",
           f"--output={out}", f"--minzoom={t['minzoom']}", f"--maxzoom={t['maxzoom']}",
           "--bounds=" + ",".join(str(x) for x in region_bbox), f"--tmpdir={out.parent / 'pt-tmp'}", "--force"]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    (out.with_suffix(".log")).write_text(r.stdout + r.stderr, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"planetiler failed, see {out.with_suffix('.log')}")
    dt = time.time() - t0
    log(f"  planetiler {out.name}: {out.stat().st_size / 1e6:.2f} MB in {dt:.1f}s")
    return dt


def main(region_id: str) -> dict:
    r = get(region_id)
    w, b, src = _input(region_id)
    res = {}
    gdal_out = paths.pack(region_id) / "tiles" / "land.pmtiles"
    gs = json.loads((w / "tile-stats.json").read_text(encoding="utf-8"))
    res["gdal"] = {"seconds": gs["build_seconds"], "bytes": gs["file_bytes"], "per_zoom": gs["per_zoom"],
                   "per_layer": gs["per_layer"], "file": str(gdal_out)}
    for name, tuned in (("planetiler-equiv", False), ("planetiler-tuned", True)):
        out = b / f"{name}.pmtiles"
        secs = run_planetiler(src, out, planetiler_schema(src, tuned), r.box.bbox)
        st = tiles.stats(out)
        res[name] = {"seconds": round(secs, 1), "bytes": st["file_bytes"], "per_zoom": st["per_zoom"],
                     "per_layer": st["per_layer"], "file": str(out)}
    (b / "bench.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    for k, v in res.items():
        print(f"{k:18s} {v['bytes'] / 1e6:8.2f} MB {v['seconds']:7.1f} s  " +
              " ".join(f"{lk}={lv['stored_est'] / 1e6:.2f}" for lk, lv in v["per_layer"].items()))
    return res


if __name__ == "__main__":
    main(sys.argv[1])
