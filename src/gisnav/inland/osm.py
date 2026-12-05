"""OSM inland features: osmium bbox extract of the cached Geofabrik state files, tags-filter, pyosmium geometry.

Output: data/work/<region>/inland/osm.gpkg with layers water, waterway, structures, hazards, access, bridges, routes.
Every feature keeps `osm_id` (n123 / w123 / r123 / a<area id>) and the full tag set as JSON in `tags`.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import geopandas as gpd
import shapely.wkb

from .. import paths
from . import config

GEOFABRIK = "osm-geofabrik"

WATER_LINES = {"river", "stream", "canal", "drain", "ditch", "tidal_channel", "brook", "fairway", "rapids"}
STRUCT_WATERWAY = {"dam", "weir", "lock_gate", "sluice_gate", "lock", "flood_gate"}
ACCESS_WW = {"fuel", "boat_lift", "landing"}
PUT_IN = {"put_in", "egress", "put_in;egress", "put_in_out"}


def osmium_exe() -> str:
    # osmium derives its sub-command from argv[0] when that does not end in "osmium"/"osmium.exe", so
    # shutil.which()'s "osmium.EXE" fails; use the lower-case conda path.
    import shutil
    import sys
    p = Path(sys.prefix) / "Library" / "bin" / "osmium.exe"
    if p.exists():
        return str(p)
    w = shutil.which("osmium")
    if not w:
        return "osmium"
    return str(Path(w).with_name("osmium.exe")) if os.name == "nt" else w   # Linux (the box): no .exe


def state_files(region_id: str) -> list[Path]:
    """Complete Geofabrik files (no .part) for the region's states; newest edition per state."""
    states = config.source(GEOFABRIK)["states"][region_id]
    d = paths.raw(GEOFABRIK)
    out = []
    for s in states:
        cands = sorted(p for p in d.glob(f"{s}-*.osm.pbf") if not p.name.endswith(".part"))
        if not cands and (d / f"{s}-latest.osm.pbf").exists():
            cands = [d / f"{s}-latest.osm.pbf"]
        if not cands:
            raise FileNotFoundError(f"Geofabrik extract for {s} not in {d} yet (workstream D1 downloads it)")
        out.append(cands[-1])
    return out


def edition(files: list[Path]) -> str:
    """Geofabrik file names carry the edition as YYMMDD (e.g. florida-261127.osm.pbf -> 2026-11-27)."""
    dates = []
    for f in files:
        m = re.search(r"-(\d{6})\.osm\.pbf$", f.name)
        if m:
            s = m.group(1)
            dates.append(f"20{s[:2]}-{s[2:4]}-{s[4:]}")
    return max(dates) if dates else ""


def extract(ctx, work: Path) -> Path:
    """bbox extract per state -> merge -> tags-filter. Re-runs reuse existing files."""
    files = state_files(ctx.region.id)
    from ..pipeline import cache_ok, stamp_bbox
    tag = "tiny-" if ctx.tiny_bbox else ""
    filtered = work / f"{tag}osm-inland.osm.pbf"
    if cache_ok(filtered, ctx.tiny_bbox):
        return filtered
    bb = ",".join(str(v) for v in ctx.bbox)
    exe = osmium_exe()
    parts = []
    for f in files:
        out = work / f"{tag}extract-{f.name}"
        if ctx.tiny_bbox or not out.exists():          # a tiny run's clips belong to another bbox: redo them
            subprocess.run([exe, "extract", "-b", bb, "-s", "smart", "--overwrite", "-o", str(out), str(f)],
                           check=True)
        parts.append(out)
    if len(parts) > 1:
        merged = work / f"{tag}extract-merged.osm.pbf"
        if ctx.tiny_bbox or not merged.exists():
            subprocess.run([exe, "merge", "--overwrite", "-o", str(merged), *map(str, parts)], check=True)
    else:
        merged = parts[0]
    exprs = config.load()["osm_filter"]
    subprocess.run([exe, "tags-filter", "--overwrite", "-o", str(filtered), str(merged), *exprs], check=True)
    if ctx.tiny_bbox:
        stamp_bbox(filtered, ctx.tiny_bbox)
    return filtered


# ---------------------------------------------------------------- tag helpers
_NUM = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(m|ft|')?\s*(?:([0-9]+(?:\.[0-9]+)?)\s*(?:\"|in)?)?\s*$")


def parse_height_m(v: str | None) -> float | None:
    """OSM height/maxheight values -> metres. '4.5', '4.5 m', '15 ft', "14'6\"" . Non-numeric ('default',
    'none', 'below_default') -> None."""
    if not v:
        return None
    v = v.strip().replace(",", ".").split(";")[0]
    m = _NUM.match(v)
    if not m:
        return None
    a, unit, inches = m.group(1), m.group(2), m.group(3)
    if unit in ("ft", "'"):
        return round(float(a) * 0.3048 + (float(inches) * 0.0254 if inches else 0.0), 2)
    if inches:
        return None
    return float(a)


def water_kind(t: dict) -> str | None:
    if t.get("natural") == "water" or t.get("water"):
        w = t.get("water", "")
        if w in ("river", "stream", "rapids", "oxbow"):
            return "river"
        if w in ("canal", "ditch", "drain", "lock"):
            return "canal"
        if w in ("reservoir", "basin", "wastewater", "pond", "lagoon", "lake", "stream_pool"):
            return w if w in ("reservoir", "pond", "lagoon", "lake") else "basin"
        return "lake" if not w else "other"
    if t.get("waterway") == "riverbank":
        return "river"
    if t.get("waterway") in ("canal", "dock", "boatyard") and "area" in t:
        return "canal"
    if t.get("landuse") == "reservoir":
        return "reservoir"
    if t.get("landuse") == "basin":
        return "basin"
    return None


def classify_point(t: dict) -> tuple[str, str] | None:
    """Return (target layer, class) for a node/way/area tag set, or None."""
    ww = t.get("waterway")
    ws = t.get("whitewater", "")
    sm = t.get("seamark:type", "")
    if ww in ("waterfall",) or t.get("natural") == "waterfall":
        return "hazards", "waterfall"
    if ww == "rapids" or ws in ("rapid", "hazard") or t.get("water") == "rapids" or "whitewater:rapid_grade" in t:
        return "hazards", "rapids" if ws != "hazard" else "hazard"
    if ww in ("dam", "weir"):
        return "structures", "lowhead_dam" if ww == "weir" else "dam"
    if ww in ("lock_gate", "lock") or t.get("lock") == "yes":
        return "structures", "lock"
    if ww in ("sluice_gate", "flood_gate"):
        return "structures", "gate"
    if t.get("leisure") == "slipway" or sm == "small_craft_facility" and "slipway" in t.get(
            "seamark:small_craft_facility:category", ""):
        return "access", "boat_ramp"
    if t.get("leisure") == "marina" or sm == "harbour" and t.get("seamark:harbour:category") == "marina":
        return "access", "marina"
    if ww == "fuel" or (t.get("amenity") == "fuel" and (t.get("boat") == "yes" or t.get("fuel:marine") == "yes"
                                                         or t.get("waterway") == "fuel")):
        return "access", "fuel"
    if ws in PUT_IN or t.get("canoe") in PUT_IN:
        return "access", "put_in" if "put_in" in (ws + t.get("canoe", "")) else "take_out"
    if t.get("canoe") == "portage" or t.get("portage") in ("yes", "designated") or ws == "portage_way":
        return "access", "portage"
    if sm == "small_craft_facility":
        return "access", "small_craft_facility"
    return None


def is_bridge(t: dict) -> bool:
    return (t.get("bridge") not in (None, "no") and ("highway" in t or "railway" in t)) or t.get(
        "man_made") == "bridge" or t.get("seamark:type") == "bridge"


def bridge_clearance(t: dict) -> tuple[float | None, str | None]:
    """Vertical clearance over water from tags that mean it. Order: seamark closed/fixed clearance, then
    seamark open clearance. Road maxheight/height on a bridge way describe the deck, not the water: not used."""
    for k in ("seamark:bridge:clearance_height", "seamark:bridge:clearance_height_closed",
              "seamark:bridge:clearance_height_open"):
        h = parse_height_m(t.get(k))
        if h is not None:
            return h, k
    return None, None


# ---------------------------------------------------------------- pyosmium pass
def parse(pbf: Path) -> dict[str, gpd.GeoDataFrame]:
    import osmium

    fab = osmium.geom.WKBFactory()
    rows = {k: [] for k in ("water", "waterway", "structures", "hazards", "access", "bridges")}
    route_rel = {}
    member_ways = set()
    # pass 1: relations (route members)
    for r in osmium.FileProcessor(str(pbf), osmium.osm.RELATION):
        t = dict(r.tags)
        if t.get("type") == "route" and t.get("route") in ("canoe", "boat"):
            ways = [m.ref for m in r.members if m.type == "w"]
            route_rel[r.id] = (t, ways)
            member_ways.update(ways)
    route_geom = {}

    def add(layer, osm_id, wkb, t, cls=None):
        rows[layer].append({"osm_id": osm_id, "class": cls, "name": t.get("name"), "tags": json.dumps(t),
                            "geometry": shapely.wkb.loads(wkb, hex=True) if isinstance(wkb, str)
                            else shapely.wkb.loads(wkb)})

    fp = osmium.FileProcessor(str(pbf)).with_locations().with_areas()
    for o in fp:
        try:
            if o.is_node():
                t = dict(o.tags)
                if not t:
                    continue
                c = classify_point(t)
                if c:
                    add(c[0], f"n{o.id}", fab.create_point(o), t, c[1])
            elif o.is_way():
                t = dict(o.tags)
                if o.id in member_ways and len(o.nodes) > 1:
                    route_geom[o.id] = fab.create_linestring(o)
                if not t or len(o.nodes) < 2:
                    continue
                ww = t.get("waterway")
                if ww in WATER_LINES and t.get("area") != "yes":
                    add("waterway", f"w{o.id}", fab.create_linestring(o), t, ww)
                if is_bridge(t) and not o.is_closed():
                    add("bridges", f"w{o.id}", fab.create_linestring(o), t, "bridge")
                c = classify_point(t)
                if c and not o.is_closed():
                    add(c[0], f"w{o.id}", fab.create_linestring(o), t, c[1])
            elif o.is_area():
                t = dict(o.tags)
                wk = water_kind(t)
                aid = f"w{o.orig_id()}" if o.from_way() else f"r{o.orig_id()}"
                if wk:
                    add("water", aid, fab.create_multipolygon(o), t, wk)
                c = classify_point(t)
                if c and c[0] in ("access", "structures", "hazards"):
                    add(c[0], aid, fab.create_multipolygon(o), t, c[1])
                if t.get("man_made") == "bridge":
                    add("bridges", aid, fab.create_multipolygon(o), t, "bridge")
        except RuntimeError:
            continue  # invalid geometry (e.g. broken multipolygon at the extract edge)
    out = {}
    for k, v in rows.items():
        out[k] = gpd.GeoDataFrame(v, geometry="geometry", crs="EPSG:4326") if v else \
            gpd.GeoDataFrame({"osm_id": [], "class": [], "name": [], "tags": []}, geometry=[], crs="EPSG:4326")
    rr = []
    for rid, (t, ways) in route_rel.items():
        geoms = [shapely.wkb.loads(route_geom[w], hex=True) for w in ways if w in route_geom]
        if geoms:
            rr.append({"osm_id": f"r{rid}", "class": t.get("route"), "name": t.get("name"), "tags": json.dumps(t),
                       "geometry": shapely.MultiLineString(geoms)})
    out["routes"] = gpd.GeoDataFrame(rr, geometry="geometry", crs="EPSG:4326") if rr else \
        gpd.GeoDataFrame({"osm_id": [], "class": [], "name": [], "tags": []}, geometry=[], crs="EPSG:4326")
    return out


def build(ctx, work: Path) -> Path:
    from ..pipeline import cache_ok, stamp_bbox
    tag = "tiny-" if ctx.tiny_bbox else ""
    out = work / f"{tag}osm.gpkg"
    if cache_ok(out, ctx.tiny_bbox) and not ctx.force:
        return out
    pbf = extract(ctx, work)
    layers = parse(pbf)
    tmp = out.with_suffix(".part.gpkg")
    tmp.unlink(missing_ok=True)
    for k, g in layers.items():
        if len(g):
            g.to_file(tmp, layer=k, driver="GPKG", engine="pyogrio")
    (work / f"{tag}osm-edition.json").write_text(json.dumps(
        {"edition": edition(state_files(ctx.region.id)), "files": [f.name for f in state_files(ctx.region.id)],
         "counts": {k: len(g) for k, g in layers.items()}}), encoding="utf-8")
    out.unlink(missing_ok=True)
    tmp.replace(out)
    if ctx.tiny_bbox:
        stamp_bbox(out, ctx.tiny_bbox)
    return out
