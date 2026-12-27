"""OSM (Geofabrik) extract, clip and feature parsing for the land layers.

Raw state extracts are downloaded once into data/raw/osm-geofabrik/ (shared with the inland workstream), clipped to
the region box with `osmium extract` immediately, then tag-filtered to the outdoors subset. The waste (state bytes
vs kept bytes) is written to data/work/<region>/land/osm-clip.json.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

import geopandas as gpd
import osmium
import shapely
from shapely.geometry import Point

from .. import fetch, paths
from .common import approx_area_m2, area_minzoom, cfg, to_float, to_int

# Tag filter for `osmium tags-filter` (referenced nodes/ways are kept so geometry stays complete).
# Water, waterways, bridges as features, locks, dams, slipways, marinas: inland workstream (D2), not here.
TAG_FILTER = """\
w/highway
w/railway=rail,narrow_gauge,light_rail
nwr/tourism=camp_site,camp_pitch,caravan_site,viewpoint,alpine_hut,wilderness_hut,information,picnic_site
nw/natural=peak,volcano,saddle,spring,hot_spring,geyser,cave_entrance
n/mountain_pass=yes
n/waterway=waterfall
nwr/amenity=shelter,drinking_water,water_point,toilets,ranger_station,parking,fuel
nw/highway=trailhead
nw/man_made=tower
nwr/place
wr/natural=wood,scrub,grassland,heath,bare_rock,scree,shingle,glacier,wetland,sand,beach
wr/landuse=forest,meadow,grass,farmland,orchard,vineyard,residential,commercial,industrial,retail
r/boundary=administrative
"""

ROADS = {  # highway -> (class, minzoom); close to OpenMapTiles so dense cities (Miami) stay far below tile caps
    "motorway": ("motorway", 5), "motorway_link": ("motorway", 10),
    "trunk": ("trunk", 5), "trunk_link": ("trunk", 11),
    "primary": ("primary", 7), "primary_link": ("primary", 12),
    "secondary": ("secondary", 9), "secondary_link": ("secondary", 12),
    "tertiary": ("tertiary", 10), "tertiary_link": ("tertiary", 12),
    "unclassified": ("minor", 12), "residential": ("minor", 13), "living_street": ("minor", 14),
    "road": ("minor", 13), "service": ("service", 14), "track": ("track", 11),
}
TRAILS = {"path": 11, "footway": 13, "bridleway": 11, "cycleway": 12, "steps": 14, "via_ferrata": 12}
SAC = {"hiking": 1, "mountain_hiking": 2, "demanding_mountain_hiking": 3, "alpine_hiking": 4,
       "demanding_alpine_hiking": 5, "difficult_alpine_hiking": 6}
ROUGH = {"very_bad", "horrible", "very_horrible", "impassable"}
PLACES = {"city": 4, "town": 6, "village": 9, "hamlet": 11, "suburb": 11, "locality": 12, "island": 9,
          "islet": 13}
PLACE_RANK = {"city": 1, "town": 2, "village": 3, "suburb": 4, "island": 4, "hamlet": 5, "locality": 6,
              "islet": 7}
LANDCOVER = {
    ("natural", "wood"): "forest", ("landuse", "forest"): "forest", ("natural", "scrub"): "scrub",
    ("natural", "grassland"): "grass", ("natural", "heath"): "grass", ("landuse", "meadow"): "grass",
    ("landuse", "grass"): "grass", ("natural", "bare_rock"): "rock", ("natural", "scree"): "rock",
    ("natural", "shingle"): "rock", ("natural", "glacier"): "ice", ("natural", "wetland"): "wetland",
    ("natural", "sand"): "sand", ("natural", "beach"): "sand", ("landuse", "farmland"): "farmland",
    ("landuse", "orchard"): "farmland", ("landuse", "vineyard"): "farmland",
    ("landuse", "residential"): "developed", ("landuse", "commercial"): "developed",
    ("landuse", "industrial"): "developed", ("landuse", "retail"): "developed",
}
CAMP_MZ = {"campground": 10, "group": 11, "rv": 11, "backcountry": 11, "basic": 11, "pitch": 14}


def _run(cmd: list[str]) -> None:
    subprocess.run([str(c) for c in cmd], check=True)


def region_extract(region_id: str) -> Path | None:
    """Non-US regions name one Geofabrik extract in their rules (osm_extract, e.g. central-america/bahamas); the
    newest downloaded copy is used (the mask was built from it)."""
    from ..coastmask import extract_pbf
    from ..regions import get
    rules = get(region_id).rules
    return extract_pbf(rules) if "osm_extract" in rules else None


def extract_names(region_id: str) -> list[str]:
    """Geofabrik extract names of a region without rules.osm_extract (US states; BC for salish-cascades)."""
    return list(cfg()["osm"]["states"][region_id])


def extract_url(name: str) -> str:
    """Dated Geofabrik URL of one extract: base_url (US states), or the per-extract base in base_urls (Canadian
    provinces, decision 0040: canada/<name>/<name>-<edition>). The file resolves by name in the raw cache."""
    o = cfg()["osm"]
    base = (o.get("base_urls") or {}).get(name, o["base_url"])
    return f"{base}/{name}/{name}-{o['edition']}.osm.pbf"


def state_files(region_id: str) -> list[Path]:
    one = region_extract(region_id)
    if one is not None:
        return [one]
    return [fetch.fetch(extract_url(st), cfg()["osm"]["raw_dir"], timeout=3600) for st in extract_names(region_id)]


def edition(region_id: str | None = None) -> str:
    """Geofabrik extract date YYMMDD: the region's own extract file, else the shared US state edition."""
    one = region_extract(region_id) if region_id else None
    return one.stem.split("-")[-1].split(".")[0] if one is not None else str(cfg()["osm"]["edition"])


def edition_date(region_id: str | None = None) -> str:
    e = edition(region_id)
    return dt.date(2000 + int(e[:2]), int(e[2:4]), int(e[4:6])).isoformat()


def extract(region_id: str, bbox: list[float], workdir: Path, tag: str = "", tiny: bool = False) -> Path:
    """Clip each state extract to bbox, merge, tag-filter. Returns the filtered .osm.pbf; writes osm-clip.json.
    tiny: a cached file is reused only for the same bbox (pipeline.cache_ok)."""
    from ..pipeline import cache_ok, stamp_bbox
    out = workdir / f"{tag}osm-land.osm.pbf"
    if cache_ok(out, bbox if tiny else None):
        return out
    out.unlink(missing_ok=True)
    raw = state_files(region_id)
    b = ",".join(f"{x:.6f}" for x in bbox)
    clips = []
    for f in raw:
        c = workdir / f"{tag}clip-{f.stem.split('-')[0]}.osm.pbf"
        _run(["osmium", "extract", "-b", b, "-s", "smart", "-S", "types=multipolygon,boundary", "--overwrite",
              "-o", c, f])
        clips.append(c)
    merged = workdir / f"{tag}osm-clip.osm.pbf"
    if len(clips) == 1:
        clips[0].replace(merged)
    else:
        _run(["osmium", "merge", "--overwrite", "-o", merged, *clips])
        for c in clips:
            c.unlink()
    filt = workdir / "osm-tags-filter.txt"
    filt.write_text(TAG_FILTER, encoding="utf-8")
    _run(["osmium", "tags-filter", "--overwrite", "-e", filt, "-o", out, merged])
    rec = {"source": cfg()["osm"]["source_id"], "edition": edition(region_id), "bbox": bbox,
           "downloaded_bytes": sum(f.stat().st_size for f in raw),
           "files": {f.name: f.stat().st_size for f in raw},
           "clipped_bytes": merged.stat().st_size, "kept_bytes": out.stat().st_size}
    rec["waste_bytes"] = rec["downloaded_bytes"] - rec["clipped_bytes"]
    (workdir / f"{tag}osm-clip.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    if tiny:
        stamp_bbox(out, bbox)
    return out


def _yes(v) -> int | None:
    if v is None:
        return None
    return 1 if v in ("yes", "designated", "permissive", "official") else 0 if v in ("no", "private") else None


def _who(t) -> dict:
    """Raw OSM access tags of a way, for the land-use answers (landuse.py). They stay out of the tiles."""
    g = t.get
    return {"osm_foot": g("foot"), "osm_horse": g("horse"), "osm_bicycle": g("bicycle") or g("vehicle"),
            "osm_dog": g("dog"), "osm_motor": g("motor_vehicle") or g("motorcar") or g("vehicle"),
            "osm_atv": g("atv") or g("ohv"), "osm_mc": g("motorcycle"), "osm_ebike": g("electric_bicycle"),
            "osm_cond": g("motor_vehicle:conditional") or g("access:conditional") or g("vehicle:conditional")}


class _Collector:
    def __init__(self, src: str, src_date: str):
        self.src, self.src_date = src, src_date
        self.rows: dict[str, list[dict]] = {k: [] for k in
                                            ["transportation", "trails", "poi", "campsites", "boundaries",
                                             "landcover", "places"]}

    def add(self, _lyr: str, oid: str, geom, cls: str, sub: str | None, name: str | None, mz: int, **kw):
        self.rows[_lyr].append({"id": self.src + oid[3:], "src": self.src, "src_date": self.src_date, "class": cls,
                                 "subclass": sub, "name": name, "mz": mz, **kw, "geometry": geom})


def _point_kind(t) -> tuple[str, str, str | None, int, dict] | None:
    """(layer, class, subclass, minzoom, extra) for point-like OSM objects, or None."""
    g = t.get
    nat, tour, am = g("natural"), g("tourism"), g("amenity")
    if tour in ("camp_site", "camp_pitch", "caravan_site"):
        if tour == "camp_pitch":
            sub = "pitch"
        elif tour == "caravan_site":
            sub = "rv"
        elif g("backcountry") == "yes":
            sub = "backcountry"
        elif g("group_only") == "yes":
            sub = "group"
        elif g("camp_site") == "basic":
            sub = "basic"
        else:
            sub = "campground"
        extra = {"fee": g("fee"), "reservable": g("reservation"), "capacity": to_int(g("capacity")),
                 "toilets": g("toilets"), "drinking_water": g("drinking_water"),
                 "fires": g("openfire") or g("fireplace"), "operator": g("operator"), "url": g("website"),
                 "access": g("access")}
        return "campsites", "campsite", sub, CAMP_MZ[sub], extra
    ele = to_float(g("ele"))
    elev = {"ele_m": round(ele, 1) if ele is not None else None,
            "ele_ft": int(round(ele / 0.3048)) if ele is not None else None}
    if nat in ("peak", "volcano"):
        return "poi", "peak", nat, 10 if g("name") else 12, elev
    if nat == "saddle" or g("mountain_pass") == "yes":
        return "poi", "pass", nat or "mountain_pass", 11, elev
    if nat in ("spring", "hot_spring", "geyser", "cave_entrance"):
        cls = {"spring": "spring", "hot_spring": "hot_spring", "geyser": "geyser", "cave_entrance": "cave"}[nat]
        return "poi", cls, nat, 11 if cls in ("geyser", "hot_spring") else 12, elev
    if g("waterway") == "waterfall":
        return "poi", "waterfall", "waterfall", 11, elev
    if tour == "viewpoint":
        return "poi", "viewpoint", "viewpoint", 12, elev
    if tour in ("alpine_hut", "wilderness_hut"):
        return "poi", "hut", tour, 11, {**elev, "fee": g("fee"), "operator": g("operator")}
    if am == "shelter":
        return "poi", "shelter", g("shelter_type") or "shelter", 12, {}
    if g("highway") == "trailhead":
        return "poi", "trailhead", "trailhead", 11, {}
    if am == "ranger_station":
        return "poi", "ranger_station", "ranger_station", 11, {}
    if tour == "information":
        info = g("information")
        if info == "office" or g("information") == "visitor_centre":
            return "poi", "information", "office", 12, {"operator": g("operator")}
        if info in ("board", "map", "guidepost"):
            return "poi", "information", info, 14, {}
        return None
    if am in ("drinking_water", "water_point"):
        return "poi", "water", am, 13, {}
    if am == "toilets":
        return "poi", "toilets", g("toilets:disposal") or "toilets", 14, {"fee": g("fee")}
    if tour == "picnic_site":
        return "poi", "picnic", "picnic_site", 13, {}
    if am == "parking":
        if g("access") in ("private", "no", "customers") or g("parking") in ("underground", "multi-storey"):
            return None
        return "poi", "parking", g("parking") or "surface", 14, {"fee": g("fee"), "access": g("access")}
    if am == "fuel" and g("boat") != "yes":
        return "poi", "fuel", "fuel", 12, {"operator": g("operator") or g("brand")}
    if g("man_made") == "tower" and g("tower:type") in ("observation", "lookout"):
        return "poi", "lookout", g("tower:type"), 12, elev
    if g("place") in PLACES:
        p = g("place")
        return "places", "place", p, PLACES[p], {"population": to_int(g("population")), "rank": PLACE_RANK[p]}
    return None


def parse(pbf: Path, out_gpkg: Path, bbox: list[float], region_id: str | None = None) -> dict[str, int]:
    """Parse the filtered extract into land-schema rows (one GeoPackage layer per source-layer)."""
    src, src_date = cfg()["osm"]["source_id"], edition_date(region_id)
    col = _Collector(src, src_date)
    wkb = osmium.geom.WKBFactory()
    fp = (osmium.FileProcessor(str(pbf)).with_locations().with_areas()
          .with_filter(osmium.filter.EmptyTagFilter()))
    for o in fp:
        t = o.tags
        try:
            if o.is_node():
                k = _point_kind(t)
                if k:
                    layer, cls, sub, mz, extra = k
                    col.add(layer, f"osm-n{o.id}", Point(o.location.lon, o.location.lat), cls, sub,
                            t.get("name"), mz, **extra)
            elif o.is_way():
                hw = t.get("highway")
                if hw and t.get("area") != "yes":
                    if hw in ROADS:
                        cls, mz = ROADS[hw]
                        if hw == "service" and t.get("service") in ("parking_aisle", "driveway", "drive-through"):
                            mz = 14
                        geom = shapely.from_wkb(wkb.create_linestring(o))
                        fourwd = 1 if (t.get("4wd_only") == "yes" or t.get("smoothness") in ROUGH) else None
                        col.add("transportation", f"osm-w{o.id}", geom, cls, hw, t.get("name"), mz,
                                ref=t.get("ref"), surface=t.get("surface"), access=t.get("access"),
                                tracktype=t.get("tracktype"), fourwd=fourwd,
                                bridge=1 if t.get("bridge") not in (None, "no") else None,
                                tunnel=1 if t.get("tunnel") not in (None, "no") else None,
                                layer=to_int(t.get("layer")), seasonal=t.get("seasonal"),
                                motor_vehicle=t.get("motor_vehicle"), smoothness=t.get("smoothness"), **_who(t))
                    elif hw in TRAILS:
                        if t.get("footway") in ("sidewalk", "crossing", "access_aisle", "traffic_island") \
                                or t.get("indoor") == "yes":
                            continue
                        name = t.get("name")
                        mz = TRAILS[hw]
                        if hw in ("path", "bridleway", "footway") and (name or t.get("sac_scale")):
                            mz = 10
                        geom = shapely.from_wkb(wkb.create_linestring(o))
                        col.add("trails", f"osm-w{o.id}", geom, "trail", hw, name, mz,
                                ref=t.get("ref"), surface=t.get("surface"), access=t.get("access"),
                                sac_scale=t.get("sac_scale"), difficulty=SAC.get(t.get("sac_scale")),
                                mtb_scale=t.get("mtb:scale"), foot=_yes(t.get("foot")),
                                horse=_yes(t.get("horse")), bicycle=_yes(t.get("bicycle")),
                                motor=_yes(t.get("motor_vehicle") or t.get("motorcycle")),
                                trail_visibility=t.get("trail_visibility"), operator=t.get("operator"),
                                **_who(t))
                elif t.get("railway") in ("rail", "narrow_gauge", "light_rail") and \
                        t.get("service") not in ("yard", "siding", "spur", "crossover"):
                    geom = shapely.from_wkb(wkb.create_linestring(o))
                    col.add("transportation", f"osm-w{o.id}", geom, "rail", t.get("railway"), t.get("name"),
                            8 if t.get("railway") == "rail" else 10,
                            bridge=1 if t.get("bridge") not in (None, "no") else None,
                            tunnel=1 if t.get("tunnel") not in (None, "no") else None)
            elif o.is_area():
                oid = f"osm-{'w' if o.from_way() else 'r'}{o.orig_id()}"
                lc = None
                for key in ("natural", "landuse"):
                    lc = lc or LANDCOVER.get((key, t.get(key)))
                k = _point_kind(t) if not o.from_way() or t.get("highway") is None else None
                if lc is None and k is None and t.get("boundary") != "administrative":
                    continue
                geom = shapely.from_wkb(wkb.create_multipolygon(o))
                if not geom.is_valid:
                    geom = shapely.make_valid(geom)
                if lc:
                    sub = t.get("wetland") or t.get("natural") or t.get("landuse")
                    col.add("landcover", oid, geom, lc, sub, t.get("name"), -1)
                elif k:
                    layer, cls, sub, mz, extra = k
                    pt = geom.representative_point()
                    if layer == "places" and sub in ("island", "islet"):
                        mz = area_minzoom(approx_area_m2(geom), pt.y, 6, 13, px2=400)
                    col.add(layer, oid, pt, cls, sub, t.get("name"), mz, **extra)
                elif t.get("boundary") == "administrative" and t.get("admin_level") in ("4", "6"):
                    al = int(t.get("admin_level"))
                    lines = shapely.boundary(geom)
                    col.add("boundaries", oid, lines, "admin", "state" if al == 4 else "county", t.get("name"),
                            4 if al == 4 else 8, admin_level=al, agency=None, unit_code=None)
        except (RuntimeError, shapely.errors.GEOSException):
            continue   # broken geometry in the source (missing node etc.)
    counts = {}
    for layer, rows in col.rows.items():
        if not rows:
            continue
        g = gpd.GeoDataFrame(rows, geometry="geometry", crs=4326)
        counts[layer] = len(g)
        g.to_file(out_gpkg, layer=layer, driver="GPKG")
    return counts
