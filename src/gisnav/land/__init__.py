"""Land vectors (group "land", pack layer `land`): OSM outdoors features + USFS / NPS / BLM / PAD-US.

Steps: land.osm (clip + parse), land.agency (server-side bbox queries), land.merge (schema, dedupe, clip to
land_clip for south-florida), land.tiles (PMTiles, size stats, manifest part). Schema: docs/land-schema.md.
Tiny-bbox runs write everything under data/work/<region>/land/tiny/ and never touch packs/.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd

from .. import paths
from ..pipeline import Ctx, Step
from . import agency, landrules, landuse, merge, osm, tiles
from .common import LAYER_ID, SOURCE_LAYERS, cfg

MASK_LAYER = "land_clip"


def _features(region) -> dict:
    """Parameters of the land_features step (decision 0056): agency (US agency services, else OSM only) and clip
    (auto: land_clip where the mask has land, Region.coastal_mask; mask; box)."""
    from ..pipelines import plan
    return plan(region)["steps"].get("land_features", {})


def agency_on(region) -> bool:
    return bool(_features(region).get("agency", True))


def clip_to_mask(region) -> bool:
    c = _features(region).get("clip", "auto")
    return region.coastal_mask if c == "auto" else c == "mask"


def wdir(ctx: Ctx) -> Path:
    w = ctx.work("land")
    if ctx.tiny_bbox:
        w = w / "tiny"
        w.mkdir(parents=True, exist_ok=True)
    return w


def out_dir(ctx: Ctx) -> Path:
    return wdir(ctx) / "pack" if ctx.tiny_bbox else paths.pack(ctx.region.id)


def _osm(ctx: Ctx) -> None:
    w = wdir(ctx)
    pbf = osm.extract(ctx.region.id, ctx.bbox, w, tiny=bool(ctx.tiny_bbox))
    out = w / "osm.gpkg"
    if out.exists():
        out.unlink()
    counts = osm.parse(pbf, out, ctx.bbox, ctx.region.id)
    ctx.log(f"  osm rows: {counts}")


def _agency(ctx: Ctx) -> None:
    metas = agency.fetch_all(ctx.region.id, ctx.bbox, ctx.region.box.bbox) if agency_on(ctx.region) else {}
    (wdir(ctx) / "agency-metas.json").write_text(json.dumps(metas, indent=1), encoding="utf-8")
    for k, m in metas.items():
        ctx.log(f"  {k}: {m['count']} features, {m['bytes']:,} bytes")


def load_mask(region_id: str):
    import geopandas as gpd
    p = paths.mask_gpkg(region_id)
    if not p.exists():
        raise FileNotFoundError(f"{p} (layer {MASK_LAYER}) is missing: build the mask group first")
    m = gpd.read_file(p, layer=MASK_LAYER).to_crs(4326)
    return m[["geometry"]].explode(index_parts=False).reset_index(drop=True)


def _merge(ctx: Ctx) -> None:
    w = wdir(ctx)
    metas = json.loads((w / "agency-metas.json").read_text(encoding="utf-8"))
    rows = agency.normalise(metas)
    mask = load_mask(ctx.region.id) if clip_to_mask(ctx.region) else None
    layers, st = merge.merge(w / "osm.gpkg", rows, ctx.bbox, mask, ctx.log)
    use = landuse.Context(metas, layers.get("protected"), ctx.region.id)
    table = landuse.apply(layers, use, ctx.log) if use.any else {}
    (w / "landuse.json").write_text(json.dumps(table, indent=1, ensure_ascii=False), encoding="utf-8")
    ruled = landrules.build(layers, metas, ctx.region.id, ctx.bbox, ctx.log)       # whose land, closed for wildlife (0066)
    layers.update({k: v for k, v in ruled.items() if k in ("land_units", "closures")})
    if "district_lines" in ruled:
        layers["boundaries"] = pd.concat([layers["boundaries"], ruled["district_lines"]], ignore_index=True)
    (w / "landrules.json").write_text(json.dumps(ruled.get("table", {}), indent=1, ensure_ascii=False), encoding="utf-8")
    merge.write_full(layers, w / "land-full.gpkg")
    feat = out_dir(ctx) / "features" / "land.gpkg"
    feat.parent.mkdir(parents=True, exist_ok=True)
    merge.write_trimmed(layers, feat)
    t = cfg()["tiles"]
    conf = tiles.write_tile_input(merge.trimmed(layers, keep_mz=True), w / "land-tiles-input.gpkg",
                                  t["minzoom"], t["maxzoom"])
    (w / "land-tiles-input.conf.json").write_text(json.dumps(conf), encoding="utf-8")
    (w / "merge-stats.json").write_text(json.dumps(st, indent=1, default=int), encoding="utf-8")


def sources(ctx: Ctx) -> list[dict]:
    w = wdir(ctx)
    metas = json.loads((w / "agency-metas.json").read_text(encoding="utf-8"))
    today = dt.date.today().isoformat()
    o = cfg()["osm"]
    ext = ctx.region.rules.get("osm_extract")
    out = [{"id": o["source_id"],
            "name": f"OpenStreetMap via Geofabrik ({ext or ', '.join(o['states'][ctx.region.id])})",
            "url": f"https://download.geofabrik.de/{ext}" if ext else (
                "https://download.geofabrik.de/north-america.html"    # US and Canadian extracts (0040)
                if set(o.get("base_urls") or {}) & set(o["states"][ctx.region.id]) else o["base_url"]),
            "licence": "ODbL 1.0 (c) OpenStreetMap contributors",
            "edition": osm.edition(ctx.region.id), "edition_date": osm.edition_date(ctx.region.id), "retrieved": today}]
    srcs = dict(cfg()["agency"])
    if cfg().get("ridb"):
        r = cfg()["ridb"]
        srcs[r["source_id"]] = {"name": r["name"], "home": r["home"], "licence": r["licence"]}
    for sid, s in srcs.items():
        ms = [m for k, m in metas.items() if k.split("/")[0] == sid]
        if not ms or not sum(m["count"] for m in ms):
            continue   # nothing from this source inside the region
        dates = sorted(d for d in (m.get("data_last_edit") for m in ms) if d)
        out.append({"id": sid, "name": s["name"], "url": s["home"], "licence": s["licence"],
                    "edition": ("bulk export downloaded " if "zip_bytes" in ms[0] else "live service, queried ")
                               + min(m["retrieved"] for m in ms) +
                               (f"; latest layer edit {dates[-1]}" if dates else ""),
                    "edition_date": dates[-1] if dates else None,
                    "retrieved": min(m["retrieved"] for m in ms)})
    return out


def _tiles(ctx: Ctx) -> None:
    w = wdir(ctx)
    conf = json.loads((w / "land-tiles-input.conf.json").read_text(encoding="utf-8"))
    out = out_dir(ctx) / "tiles" / f"{LAYER_ID}.pmtiles"
    part_path = (w if ctx.tiny_bbox else ctx.work("land")) / "manifest-part.json"
    if not conf or not (w / "land-tiles-input.gpkg").exists():
        # R1: a bbox with no land features (all water) ships no land layer instead of failing in ogr2ogr
        out.unlink(missing_ok=True)
        part_path.write_text(json.dumps({"layers": [], "sources": []}, indent=1), encoding="utf-8")
        ctx.log("  land.tiles: no land features in the bbox; skipped")
        return
    secs = tiles.gdal_pmtiles(w / "land-tiles-input.gpkg", out, conf,
                              f"gisnav land vectors {ctx.region.id}.", ctx.log)
    st = tiles.stats(out)
    st["build_seconds"] = round(secs, 1)
    (w / "tile-stats.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
    t = cfg()["tiles"]
    srcs = sources(ctx)
    layer = {"id": LAYER_ID, "file": f"tiles/{LAYER_ID}.pmtiles", "kind": "vector", "encoding": "mvt",
             "minzoom": t["minzoom"], "maxzoom": t["maxzoom"], "bounds": tiles.bounds(out),
             "sources": [s["id"] for s in srcs], "vector_layers": tiles.vector_layer_names(out),
             "description": "Land vectors: roads, trails, POIs, campsites, ownership/designation, boundaries, "
                            "land cover, places (docs/land-schema.md). Full attributes in features/land.gpkg.",
             "notes": f"Overzoom above z{t['maxzoom']}."}
    part = {"layers": [layer], "sources": srcs}
    if not ctx.tiny_bbox:
        (ctx.work("land") / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    else:
        (w / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    ctx.log(f"  land.pmtiles {st['file_bytes'] / 1e6:.2f} MB; per layer (MB): " +
            ", ".join(f"{k} {v['stored_est'] / 1e6:.2f}" for k, v in st["per_layer"].items()))


STEPS = [
    Step("land.osm", _osm),
    Step("land.agency", _agency),
    Step("land.merge", _merge, requires=["land.osm", "land.agency"]),
    Step("land.tiles", _tiles, requires=["land.merge"]),
]
__all__ = ["STEPS", "SOURCE_LAYERS"]
