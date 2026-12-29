"""Integration step: merge workstream manifest parts, compose styles, add assets, write manifest.json."""
from __future__ import annotations

import json
import os
import re

from . import manifest, paths, style
from .pipeline import Ctx, Step
from .regions import Region

UNITS = {"internal": "m", "display": {"depth": "ft", "contours": "ft", "clearance": "ft"}}


def _parts(region_id: str) -> list[dict]:
    root = paths.DATA / "work" / region_id
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(root.glob("*/manifest-part.json"))]


def _bump(prev: dict | None, files: list[dict], sources: list[dict] | None = None) -> str:
    """Patch bump when any shipped file or the source/edition list changed."""
    if not prev:
        return "0.1.0"
    old = ({f["path"]: f["sha256"] for f in prev.get("files", [])}, json.dumps(prev.get("sources"), sort_keys=True))
    new = ({f["path"]: f["sha256"] for f in files}, json.dumps(sources, sort_keys=True) if sources is not None
           else old[1])
    major, minor, patch = (int(x) for x in prev["pack_version"].split("."))
    return prev["pack_version"] if old == new else f"{major}.{minor}.{patch + 1}"


def shipped_optional(layer_id: str, wanted: set[str]) -> bool:
    """Optional layers (imagery, terrain-rgb) ship only when named in GISNAV_OPTIONAL_LAYERS. Naming a split layer
    (imagery-lakes) ships all its parts (imagery-lakes-1, -2, ...)."""
    return layer_id in wanted or re.sub(r"-\d+$", "", layer_id) in wanted


def _center(r: Region) -> list[float]:
    b = r.box
    return [round((b.west + b.east) / 2, 4), round((b.south + b.north) / 2, 4)]


# Day only: the owner removed night mode on 2026-12-01 (0012). Fragments keep their "night" overrides, unused.
PALETTES = ("day",)


def apply_attribution(st: dict, override: dict | None) -> dict:
    """Region text (rules.attribution {source id: text}) replaces a fragment's fixed attribution (Bahamas: OSM-only
    land, NOAA ENC agreement wording). Sources the style lacks are ignored; no override leaves the style as is."""
    for sid, text in (override or {}).items():
        if sid in st["sources"]:
            st["sources"][sid]["attribution"] = text
    return st


def satellite_look(st: dict, look: dict | None) -> dict:
    """The region's own look of the satellite depths (rules.sdb.style): area_minzoom, the zoom the depth bands start at, and
    spot_padding, the space round a figure (also as metadata: the viewer's declutterInferred would set its own)."""
    for lyr in st["layers"] if look else []:
        if lyr["id"] == "sdb-area" and "area_minzoom" in look:
            lyr["minzoom"] = look["area_minzoom"]
        if lyr["id"] == "sdb-spot" and "spot_padding" in look:
            lyr["layout"]["text-padding"] = lyr["metadata"]["gisnav:spot-padding"] = look["spot_padding"]
    return st


def fill_attribution(st: dict, layer_ids: dict) -> dict:
    """Terrain layers built partly from a fill DEM (NRCan MRDEM in Canada, decision 0040 D5) credit it too."""
    from .terrain.build import FILL_ATTRIBUTION
    for lid, lyr in layer_ids.items():
        src = st["sources"].get(lid)
        for sid in lyr.get("sources", []) if src is not None else []:
            text = FILL_ATTRIBUTION.get(sid)
            if text and text not in src.get("attribution", ""):
                src["attribution"] = "; ".join(filter(None, [src.get("attribution"), text]))
    return st


def input_attribution(st: dict, layer_ids: dict) -> dict:
    """The approved TCarta sentence in the map footer of every layer whose depth model had TCarta as an input (0059)."""
    from .sdb.extra import CREDITS
    c = CREDITS["tcarta"]
    for lid, lyr in layer_ids.items():
        src = st["sources"].get(lid)
        if src is not None and c["id"] in lyr.get("sources", []) and c["licence"] not in src.get("attribution", ""):
            src["attribution"] = " ".join(filter(None, [src.get("attribution"), c["licence"]]))
    return st


def assemble(region: Region) -> dict:
    pack = paths.pack(region.id)
    from . import channels
    channels.ship(region.id, pack)                     # Channels layer (decision 0047): tiles/channels.pmtiles
    from . import staged
    staged.ship(region.id, pack)                       # lights, deep contours, map rocks (0057)
    from .imagery import compaction                   # compaction itself is run on purpose (0041); here: verify
    layers, sources = [], {}
    wanted = set(filter(None, os.environ.get("GISNAV_OPTIONAL_LAYERS", "").split(",")))
    for part in _parts(region.id):
        for lyr in part.get("layers", []):
            if lyr.get("optional") and not shipped_optional(lyr["id"], wanted):
                continue
            if (pack / lyr["file"]).exists():
                lyr = compaction.describe(lyr, pack)
                layers.append({k: v for k, v in lyr.items() if k not in ("size_bytes", "sha256")})
        for s in part.get("sources", []):
            # Several groups cite the same source (e.g. inland and marine both cite noaa-enc). Merge entries so the
            # richest one wins: per-cell editions (cells[]) must survive whichever part is read first.
            cur = sources.get(s["id"])
            if cur is None or len(s.get("cells", [])) > len(cur.get("cells", [])):
                sources[s["id"]] = {**(cur or {}), **s}
            else:
                sources[s["id"]] = {**s, **cur}
    compaction.verify(pack, {lyr["id"] for lyr in layers if lyr.get("kind") == "raster"})
    used = {sid for lyr in layers for sid in lyr.get("sources", [])}
    sources = {k: v for k, v in sources.items() if k in used}
    layer_ids = {lyr["id"]: lyr for lyr in layers}
    for old in (pack / "styles").glob("*.json"):       # a palette no longer built (night) must not ship
        if old.stem not in PALETTES:
            old.unlink()
    landuse = paths.work(region.id, "land") / "landuse.json"          # who may use a road or trail (0065)
    landuse = json.loads(landuse.read_text(encoding="utf-8")) if landuse.exists() and "land" in layer_ids else None
    landrules = paths.work(region.id, "land") / "landrules.json"      # whose land, and what is closed for wildlife (0066)
    landrules = json.loads(landrules.read_text(encoding="utf-8")) if landrules.exists() and "land" in layer_ids else None
    for palette in PALETTES:
        st = style.compose(region.name, palette, layer_ids, center=_center(region), zoom=8, landuse=landuse or None,
                           landrules=landrules or None)
        grids = region.rules.get("lake_grids")
        if grids and "lake-bathy" in st["sources"]:   # the fragment credits Yellowstone Lake's survey (GY)
            st["sources"]["lake-bathy"]["attribution"] = "; ".join(g.get("attribution", g["source"]) for g in grids)
        if "inland-water" in st["sources"]:            # the fragment credits every region's sources
            from .inland.style import attribution as inland_attribution
            st["sources"]["inland-water"]["attribution"] = inland_attribution(region.id)
        if "channels" in st["sources"] and region.id in channels.ATTRIBUTION:   # per-region source list (0047)
            st["sources"]["channels"]["attribution"] = channels.ATTRIBUTION[region.id]
        apply_attribution(st, region.rules.get("attribution"))
        satellite_look(st, (region.rules.get("sdb") or {}).get("style"))
        card = (region.rules.get("sdb") or {}).get("card")
        if card and "depth-sdb" in st["sources"]:      # tap card of depths the routing raster does not hold (0052)
            st["metadata"]["gisnav:satellite-card"] = card
        fill_attribution(st, layer_ids)
        input_attribution(st, layer_ids)
        style.write(st, pack / "styles" / f"{palette}.json")
    from .assets import build_assets, source_entry
    build_assets(region.id)
    from . import search
    search.write(region.id, pack, region.box.bbox)    # offline name search (O2): search/names.json
    from . import routing
    routing.write(region.id, pack, region.box.bbox)   # route planning (O5): routing/trails.json
    from . import waterroute
    depth = waterroute.ship(region.id, pack)           # water routing (0027): routing/depth.pmtiles
    from . import connectors
    conn = connectors.ship(region.id, pack) if depth else None   # bank connectors (0054): routing/connectors.pmtiles
    from . import channelnet                           # imagery-traced channels and reef zones (0055 amendment):
    cnet = channelnet.ship(region.id, pack, conn) if depth else None   # connectors planes 1 (pieces) and 2 (zones)
    if cnet and cnet["connectors"]:
        conn = cnet["connectors"]
    from . import maprocks
    rocks = maprocks.ship(region.id, pack) if depth else None    # unverified rocks for the router (0057)
    from . import depthwarn
    warn = depthwarn.ship(region.id, pack) if depth else None    # where our depths are contradicted (0061)
    prefer = channels.prefer_entry(region.id) if depth else None   # which of two owner lines a route takes (0069)
    from . import tides
    tide = tides.ship(region.id, pack)                 # tide table for tracks (0027 item 4): routing/tides.json
    if tide and tide.get("bank"):                      # inner-bank tide (0057): its maps are a source of their own
        from . import banktide
        sources[tide["bank"]] = banktide.source_entry()
    sources.setdefault(source_entry()["id"], source_entry())
    mpath = pack / "manifest.json"
    prev = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else None
    base = {
        "pack_id": region.id,
        "pack_version": "0.0.0",
        "region": {"id": region.id, "name": region.name, "bbox": region.box.bbox,
                   "sub_boxes": {k: v.bbox for k, v in region.sub_boxes.items()},
                   "land_rule": str(region.rules.get("land_layers", "whole box")),
                   "marine_rule": str(region.rules.get("marine_layers", "none"))},
        "units": {**UNITS, "depth_bands_ft": _depth_edges()},
        "layers": layers,
        "sources": list(sources.values()),
        "styles": [{"id": p, "file": f"styles/{p}.json", "palette": p} for p in PALETTES],
    }
    routing_entry = {k: v for k, v in (("depth", depth), ("tides", tide), ("connectors", conn), ("rocks", rocks), ("warnings", warn),
                                       ("prefer", prefer),
                                       ("channelnet", cnet and cnet["overlay"])) if v}
    if routing_entry:
        base["routing"] = routing_entry
    base["pack_version"] = _bump(prev, manifest.list_files(pack, {lyr["file"] for lyr in layers}), base["sources"])
    return manifest.write(pack, base)


def _depth_edges() -> list[float]:
    import yaml
    cfg = paths.REPO / "src" / "gisnav" / "config" / "depth_bands.yaml"
    return yaml.safe_load(cfg.read_text(encoding="utf-8"))["edges_ft"]


def _run(ctx: Ctx) -> None:
    if ctx.tiny_bbox:
        ctx.log("assemble skipped: tiny-bbox runs write only to data/work and never touch packs/")
        return
    m = assemble(ctx.region)
    ctx.log(f"pack {m['pack_id']} {m['pack_version']}: {len(m['layers'])} layers, {m['total_bytes'] / 1e6:.1f} MB")


# always=True: re-run every build, otherwise the done marker would freeze the manifest.
STEPS = [Step("assemble.pack", _run, always=True)]
