"""Imagery (workstream E): NAIP sizing study (sub-box builds, encodings, extrapolation) and the water imagery layers."""
from __future__ import annotations

import datetime as dt
import json

from .. import paths
from ..pipeline import Ctx, Step
from . import sizing as S
from . import tiles as T

SIZING_JSON = paths.DATA / "work" / "imagery-sizing.json"
NAIP_URL = "https://planetarycomputer.microsoft.com/dataset/naip"


def _tag(ctx: Ctx) -> str:
    return "-tiny" if ctx.tiny_bbox else ""


def _sub(ctx: Ctx):
    sub = S.SUBBOX_OF[ctx.region.id]
    return sub, S.sub_bbox(ctx.region, sub, ctx.tiny_bbox)


def update_sizing(section: str, key: str, value) -> None:
    """Merge a result into data/work/imagery-sizing.json (read-modify-write; one writer at a time)."""
    cur = S.read_json(SIZING_JSON, {})
    cur.setdefault(section, {})[key] = value
    cur["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    S.write_json(SIZING_JSON, cur)


def download(ctx: Ctx) -> None:
    sub, bbox = _sub(ctx)
    tag = _tag(ctx)
    st = S.stage_a(ctx.region.id, sub, bbox, tag, ctx.log)
    S.stage_b(ctx.region.id, sub, bbox, st, 0.5 if ctx.tiny_bbox else S.SAMPLE_FRACTION[sub], tag, ctx.log)


def measure_and_pack(ctx: Ctx) -> None:
    rid = ctx.region.id
    sub, bbox = _sub(ctx)
    tag = _tag(ctx)
    m = S.measure(rid, sub, bbox, tag, log=ctx.log)
    choice = S.choose_encoding(m)
    m["encoding_choice"] = choice
    caps = (14, 15, 16, 17)
    m["archives"] = S.write_archives(rid, sub, bbox, choice["chosen"], tag, caps, ctx.log)
    st = S.read_json(S.workdir(rid) / f"stageA-{sub}{tag}.json")
    sb = S.read_json(S.workdir(rid) / f"stageB-{sub}{tag}.json")
    m["naip"] = {"items": len(st["items"]), "years": sorted({i["year"] for i in st["items"]}),
                 "states": sorted({i["state"] for i in st["items"]}), "gsd_m": sorted({i["gsd"] for i in st["items"]})}
    m["download"] = {"stage_a_bytes": st["warp"]["bytes"], "stage_a_header_bytes": st["header_bytes"],
                     "stage_b_bytes": sum(s["bytes"] for s in sb["samples"]),
                     "stage_b_header_bytes": sb.get("header_bytes_b", 0),
                     "method": "vsicurl-window; sum of ranged-GET spans from CPL_CURL_VERBOSE traces"}
    m["download"]["total_bytes"] = sum(v for k, v in m["download"].items() if k.endswith("bytes"))
    if not ctx.tiny_bbox:
        update_sizing("subboxes", sub, m)
    S.write_json(S.workdir(rid) / f"measure-{sub}{tag}.json", m)
    write_manifest_part(ctx, sub, bbox, m, st)


def write_manifest_part(ctx: Ctx, sub: str, bbox: list[float], m: dict, st: dict) -> None:
    rid = ctx.region.id
    fmt, _ = T.ENCODINGS[m["encoding_choice"]["chosen"]]
    enc = {"JPEG": "jpg", "WEBP": "webp", "PNG": "png"}[fmt]
    layers = []
    for cap, a in m["archives"].items():
        layers.append({"id": f"imagery-{sub}-z{cap}", "file": f"tiles/imagery-{sub}-z{cap}.pmtiles", "kind": "raster",
                       "encoding": enc, "minzoom": S.MINZOOM, "maxzoom": int(cap), "bounds": bbox, "sources": ["naip"],
                       "optional": True,
                       "description": f"NAIP {sub} sizing build, max zoom {cap}.",
                       "notes": "z16/z17 archives cover sampled blocks only (sizing build)" if int(cap) >= 16 else
                                "whole sub-box (sizing build, not shipped by default)"})
    part = paths.work(rid, "imagery") / "manifest-part.json"
    cur = S.read_json(part, {"layers": [], "sources": []})
    cur["layers"] = [l for l in cur["layers"] if not l["id"].startswith(f"imagery-{sub}-")] + layers
    yr = max(i["datetime"] for i in st["items"])[:10]
    cur["sources"] = [s for s in cur["sources"] if s["id"] != "naip"] + [{
        "id": "naip", "name": "USDA FSA NAIP imagery (via Microsoft Planetary Computer COGs)", "url": NAIP_URL,
        "licence": "Public domain (USDA FSA); no account; anonymous SAS token",
        "edition": f"NAIP {max(i['year'] for i in st['items'])} ({', '.join(sorted({i['state'] for i in st['items']}))})",
        "edition_date": yr, "retrieved": dt.date.today().isoformat()}]
    S.write_json(part, cur)


def shallow_layer(ctx: Ctx) -> None:
    """SF only: imagery-shallow for biscayne-bay, masked to 0-20 ft water, derived from the sub-box pixels."""
    import shutil

    from . import shallow as SH

    rid = ctx.region.id
    sub, bbox = _sub(ctx)
    tag = _tag(ctx)
    wd = S.workdir(rid)
    mask = SH.build_mask(rid, bbox, wd / f"shallow-mask-{sub}{tag}.gpkg", ctx.log)
    SH.derive(rid, sub, bbox, mask, tag, ctx.log)
    tg = f"{tag}-shallow"
    m = S.measure(rid, sub, bbox, tg, log=ctx.log, masked=True)
    m["shallow_area_km2"] = round(SH.area_km2(mask), 1)
    m["encoding_choice"] = S.choose_encoding(m)
    enc = "webp85" if m["encoding_choice"]["chosen"].startswith("jpeg") else m["encoding_choice"]["chosen"]
    m["encoding_choice"]["used"] = enc
    m["archives"] = S.write_archives(rid, sub, bbox, enc, tg, (14, 15, 16, 17), ctx.log, prefix="imagery-shallow")
    m["download"] = {"total_bytes": 0, "note": "derived from the unmasked sub-box rasters; no extra download"}
    if not ctx.tiny_bbox:
        shutil.copyfile(m["archives"][15]["file"], paths.pack(rid) / "tiles" / "imagery-shallow.pmtiles")
        update_sizing("shallow", sub, m)
        # whole-region shallow area, for the extrapolation
        full = SH.build_mask(rid, ctx.region.box.bbox, wd / "shallow-mask-south-florida.gpkg", ctx.log)
        update_sizing("shallow", "south-florida-area", {"shallow_km2": round(SH.area_km2(full), 1)})
    S.write_json(wd / f"measure-{sub}{tg}.json", m)
    part = wd / "manifest-part.json"
    cur = S.read_json(part, {"layers": [], "sources": []})
    layers = []
    for cap, a in m["archives"].items():
        layers.append({"id": f"imagery-shallow-{sub}-z{cap}", "file": f"tiles/imagery-shallow-{sub}-z{cap}.pmtiles",
                       "kind": "raster", "encoding": "webp", "minzoom": S.MINZOOM, "maxzoom": int(cap), "bounds": bbox,
                       "sources": ["naip", "noaa-enc"], "optional": True,
                       "description": f"NAIP over 0-20 ft water, {sub}, max zoom {cap}.",
                       "notes": "masked with alpha (WebP); z16/z17 cover sampled blocks only"
                       if int(cap) >= 16 else "masked with alpha (WebP); whole sub-box"})
    layers.append({"id": "imagery-shallow", "file": "tiles/imagery-shallow.pmtiles", "kind": "raster", "encoding": "webp",
                   "minzoom": S.MINZOOM, "maxzoom": 15, "bounds": bbox, "sources": ["naip", "noaa-enc"], "optional": True,
                   "description": "NAIP imagery over 0-20 ft water (biscayne-bay demo, max zoom 15)."})
    cur["layers"] = [l for l in cur["layers"] if not l["id"].startswith("imagery-shallow")] + layers
    S.write_json(part, cur)


def run_extrapolation(ctx: Ctx) -> None:
    from . import extrapolate as EX

    res = EX.project(ctx.log)
    cur = S.read_json(SIZING_JSON, {})
    cur["extrapolation"] = res
    cur["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    S.write_json(SIZING_JSON, cur)


def water_layer(ctx: Ctx) -> None:
    """Package the finished water-imagery store (decision 0017) into the pack: imagery-lakes (GY), imagery-shallow
    (SF), imagery-s2 and imagery-noaa (Bahamas). The store itself is built by water.build_full as a detached job; this step never reads NAIP."""
    from . import water as W

    if ctx.tiny_bbox:
        ctx.log("imagery.water skipped: tiny-bbox runs never touch packs/")
        return
    if ctx.region.id == "south-florida":       # aerial (NAIP 2025 + fills, merged) and Sentinel-2: decision 0019
        from . import gapfill as G
        G.package_sf(ctx.region.box.bbox, ctx.log)
    elif ctx.region.id == "bahamas":           # imagery-s2 and imagery-noaa: decisions 0021, 0022, 0024
        from . import bahamas as B
        B.package(ctx.log)
    else:
        W.package(ctx.region.id, ctx.region.box.bbox, ctx.log)


STEPS = [
    Step("imagery.download", download, regions={"south-florida", "greater-yellowstone"}, exact=True),
    Step("imagery.measure", measure_and_pack, regions={"south-florida", "greater-yellowstone"},
         requires=["imagery.download"], exact=True),
    Step("imagery.shallow", shallow_layer, regions={"south-florida"}, requires=["imagery.measure"], exact=True),
    # After imagery.shallow, which would otherwise put the Biscayne demo layer back. always: a new store repackages.
    Step("imagery.water", water_layer, regions={"south-florida", "greater-yellowstone", "bahamas"}, always=True),
]
