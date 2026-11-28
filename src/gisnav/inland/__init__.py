"""Inland waterways (group "inland", pack layer `inland-water`). Not for navigation.

Steps (python -m gisnav build --region <id> --layers inland):
  inland.fetch   agency REST layers (NHD, SFWMD, FWC, NPS, USFS, WGFD, IDFG, eHydro) -> agency.gpkg (bbox queries)
  inland.osm     osmium bbox extract of the cached Geofabrik state files + tags-filter -> osm.gpkg
  inland.build   classify water (charted / surveyed / uncharted), assemble source-layers -> inland-full.gpkg,
                 inland_water.gpkg (mask feed), packs/<region>/features/inland-water.gpkg
  inland.tiles   packs/<region>/tiles/inland-water.pmtiles + manifest-part.json + coverage.json
Tiny-bbox runs (ctx.tiny_bbox) keep every output in data/work/<region>/inland/ with a "tiny-" prefix.
"""
from __future__ import annotations

import json
import shutil

import geopandas as gpd

from .. import paths
from ..pipeline import Ctx, Step
from . import agency, build, coverage, manifest_part, osm, tiles

GROUP = "inland"
LAYER = "inland-water"


def _t(ctx: Ctx) -> str:
    return "tiny-" if ctx.tiny_bbox else ""


def step_fetch(ctx: Ctx) -> None:
    w = ctx.work(GROUP)
    agency.fetch_all(ctx, w / f"{_t(ctx)}agency.gpkg")


def step_osm(ctx: Ctx) -> None:
    osm.build(ctx, ctx.work(GROUP))


def step_build(ctx: Ctx) -> None:
    w = ctx.work(GROUP)
    r = build.build(ctx)
    t = _t(ctx)
    build.write_full(r["layers"], w / f"{t}inland-full.gpkg")
    # Mask feed: water polygons for the integration (GY mask has no inland water of its own).
    water = r["layers"]["water"]
    feed = w / f"{t}inland_water.gpkg"
    feed.unlink(missing_ok=True)
    if len(water):
        water[["id", "class", "name", "water_class", "src", "src_date", "geometry"]].to_file(
            feed, layer="inland_water", driver="GPKG", engine="pyogrio")
    # Pack copy with attributes for tap-to-inspect / QField: OSM tag JSON dropped, and waterway lines limited to
    # named lines and rivers/canals/routes (unnamed streams are in the tiles; their full copy stays in work/).
    if not ctx.tiny_bbox:
        out = paths.pack(ctx.region.id) / "features" / f"{LAYER}.gpkg"
        out.parent.mkdir(parents=True, exist_ok=True)
        layers = {k: v.drop(columns=[c for c in ("tags",) if c in v.columns]) for k, v in r["layers"].items()}
        ww = layers["waterway"]
        if len(ww):
            layers["waterway"] = ww[ww["name"].notna() & (ww["class"] != "artificial_path") |
                                    ww["class"].isin(["river", "canal", "paddle_route", "tidal_channel"])]
        tmp = w / f"{LAYER}.pack.gpkg"
        build.write_full(layers, tmp)
        out.unlink(missing_ok=True)
        shutil.move(str(tmp), str(out))
    (w / f"{t}build-stats.json").write_text(json.dumps(r["stats"], indent=1, default=str), encoding="utf-8")


def step_tiles(ctx: Ctx) -> None:
    w = ctx.work(GROUP)
    t = _t(ctx)
    full = w / f"{t}inland-full.gpkg"
    layers = {k: gpd.read_file(full, layer=k, engine="pyogrio") for k in build.LAYERS}
    out = (w / f"{t}{LAYER}.pmtiles") if ctx.tiny_bbox else paths.pack(ctx.region.id) / "tiles" / f"{LAYER}.pmtiles"
    counts = tiles.write(layers, out, w)
    info = tiles.info(out)
    part = manifest_part.make(ctx, layers, info, counts)
    (w / f"{t}manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    cov = coverage.summarise(ctx.region.id, layers)
    (w / f"{t}coverage.json").write_text(json.dumps(cov, indent=1, default=str), encoding="utf-8")
    ctx.log(f"  {out.name}: {out.stat().st_size} bytes, {counts}")


STEPS = [
    Step("inland.fetch", step_fetch),
    Step("inland.osm", step_osm),
    Step("inland.build", step_build, requires=["inland.fetch", "inland.osm"]),
    Step("inland.tiles", step_tiles, requires=["inland.build"]),
]
