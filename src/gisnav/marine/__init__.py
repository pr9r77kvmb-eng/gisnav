"""Marine spike: NOAA ENC S-57 -> marine.pmtiles (MVT, best band per zoom) + features/marine.gpkg.

Steps (python -m gisnav build --region south-florida --layers marine):
  marine.cells     catalog, per-cell download, DSID editions, all-band per-class GeoPackage
  marine.prepare   band-per-zoom clipping, attributes (m + ft), light labels and sectors
  marine.tiles     PMTiles via GDAL, size per zoom
  marine.manifest  manifest-part.json (layer + noaa-enc source with cells[])
  marine.depth     water-routing depth raster (decision 0027; gisnav.waterroute), regions in waterroute.REGIONS
  marine.tides     NOAA high/low tide table for tracks (decision 0027 item 4; gisnav.tides)
"""
from __future__ import annotations

import datetime as dt
import json
import time

import shapely

from .. import paths
from .. import tides as _tides
from .. import waterroute as _wr
from ..pipeline import Ctx, Step
from . import bands, build, catalog, steps, tiles

REGIONS = {"south-florida", "bahamas"}


def _out(ctx: Ctx) -> dict:
    w = ctx.work("marine")
    if ctx.tiny_bbox:
        t = w / "tiny"
        t.mkdir(exist_ok=True)
        return {"tiling": t / "tiling.gpkg", "features": t / "marine.gpkg", "pmtiles": t / "marine.pmtiles",
                "full": t / "marine-full.gpkg",
                "part": t / "manifest-part.json", "sizes": t / "sizes.json"}
    pk = paths.pack(ctx.region.id)
    (pk / "features").mkdir(exist_ok=True)
    return {"tiling": w / "tiling.gpkg", "features": pk / "features" / "marine.gpkg", "full": w / "marine-full.gpkg",
            "pmtiles": pk / "tiles" / "marine.pmtiles", "part": w / "manifest-part.json", "sizes": w / "sizes.json"}


def run_depth(ctx: Ctx) -> None:
    _wr.run_step(ctx)


def run_tides(ctx: Ctx) -> None:
    _tides.run_step(ctx)


def run_cells(ctx: Ctx) -> None:
    steps.ensure_s57_all(ctx)


def clip_area(ctx: Ctx):
    """None (clip to the bbox), or for a region with rules.marine_clip = mask: mask.gpkg marine_clip in the bbox
    (Bahamas, decision 0026: keeps the Florida side of the band-3 cells out)."""
    if ctx.region.rules.get("marine_clip") != "mask":
        return None
    from ..mask import read_layer
    return shapely.make_valid(read_layer(ctx.region.id, "marine_clip")).intersection(shapely.box(*ctx.bbox))


def run_prepare(ctx: Ctx) -> None:
    o = _out(ctx)
    tag = "-tiny" if ctx.tiny_bbox else ""
    build.prepare(ctx.work("marine") / f"s57_all{tag}.gpkg", ctx.bbox, steps.ensure_cells(ctx), o["tiling"],
                  o["features"], ctx.log, full_gpkg=o["full"], clip=clip_area(ctx),
                  tile_exclude=set(ctx.region.rules.get("marine_tile_exclude", [])))


def run_tiles(ctx: Ctx) -> None:
    o = _out(ctx)
    plan = json.loads((o["tiling"].parent / "tiling-plan.json").read_text(encoding="utf-8"))
    t0 = time.time()
    tiles.write_pmtiles(o["tiling"], plan["conf"], o["pmtiles"])
    s = tiles.size_by_zoom(o["pmtiles"])
    s["seconds"] = round(time.time() - t0, 1)
    o["sizes"].write_text(json.dumps(s, indent=1), encoding="utf-8")
    ctx.log(f"marine.pmtiles {s['file_bytes']:,} bytes; per zoom {s['bytes']}")


def run_manifest(ctx: Ctx) -> None:
    o = _out(ctx)
    recs = steps.ensure_cells(ctx)
    s = json.loads(o["sizes"].read_text(encoding="utf-8"))
    meta = tiles.metadata(o["pmtiles"])
    vl = [v["id"] for v in meta.get("vector_layers", [])]
    cfg = bands.config()
    layer = {"id": "marine", "file": "tiles/marine.pmtiles", "kind": "vector", "encoding": "mvt",
             "minzoom": s["minzoom"], "maxzoom": s["maxzoom"], "bounds": s["bounds"], "sources": [catalog.SOURCE],
             "vector_layers": sorted(vl),
             "description": "NOAA ENC S-57 chart features, one usage band per location per zoom range "
                            "(band_zoom " + json.dumps(cfg["band_zoom"]) + "); hazards from the finest band at "
                            "every zoom.",
             "notes": f"features/marine.gpkg: finest band per location, tile attributes, geometry simplified "
                      f"~0.5 m and quantised 1e-6 deg (full copy on the laptop: "
                      f"data/work/<region>/marine/marine-full.gpkg); "
                      f"built {dt.date.today().isoformat()}"}
    part = {"layers": [layer], "sources": [catalog.source_entry(recs, ctx.region.rules.get("marine_source"))]}
    o["part"].write_text(json.dumps(part, indent=1), encoding="utf-8")


STEPS = [
    Step("marine.cells", run_cells, regions=REGIONS),
    Step("marine.prepare", run_prepare, regions=REGIONS, requires=["marine.cells"]),
    Step("marine.tiles", run_tiles, regions=REGIONS, requires=["marine.prepare"]),
    Step("marine.manifest", run_manifest, regions=REGIONS, requires=["marine.tiles"]),
    Step("marine.depth", run_depth, regions=REGIONS & _wr.REGIONS, requires=["marine.prepare"], exact=True),
    Step("marine.tides", run_tides, regions=REGIONS & _tides.REGIONS, exact=True),
]
