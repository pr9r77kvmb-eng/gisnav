"""Shared helpers for the land group: config, schema, zoom rules."""
from __future__ import annotations

import math
import re
from functools import lru_cache

import yaml

from .. import paths

CFG_PATH = paths.REPO / "src" / "gisnav" / "config" / "land.yaml"
GROUP = "land"
LAYER_ID = "land"
SOURCE_LAYERS = ["transportation", "trails", "poi", "campsites", "protected", "boundaries", "landcover", "places",
                 "protected_label", "land_units", "closures"]
# Derived, not read from sources: one label point per named protected unit (decision 0016), in merge; whose land it is and what is
# closed for wildlife (decision 0066), in landrules.
DERIVED_LAYERS = {"protected_label", "land_units", "closures"}

# Common columns on every feature (docs/land-schema.md). `mz` is the per-feature minimum zoom (thinning rule);
# it is used by the tiler and not shipped as a tile attribute.
COMMON = ["id", "src", "src_date", "class", "subclass", "name"]

# Who may use a road or trail, by use and date (landuse.py, docs/land-schema.md "Land use")
HIGHWAY = r"(?:^|;)\s*(?:I|US|WY|ID|MT|UT|CO|CA|NV|WA|OR|FL)[ -]?\d"      # an OSM ref of a US or state highway
USE_ATTRS = ["u_car", "u_ohv", "u_atv", "u_mc", "u_eb", "u_e2", "u_foot", "u_horse", "u_bike", "u_dog", "u_park",
             "u_unit", "u_mot", "u_note"]

# Attributes kept in the tiles (style + tap-to-inspect). Everything else stays in land-full.gpkg only.
TILE_ATTRS = {
    "transportation": COMMON + ["ref", "surface", "access", "tracktype", "fourwd", "bridge", "tunnel", "layer",
                                "maint_level", "mvum", "seasonal", "motor_vehicle", "agency_id"] + USE_ATTRS,
    "trails": COMMON + ["ref", "surface", "access", "sac_scale", "difficulty", "mtb_scale", "foot", "horse",
                        "bicycle", "motor", "trail_class", "trail_visibility", "agency_id"] + USE_ATTRS,
    "poi": COMMON + ["ele_m", "ele_ft", "access", "fee", "operator", "url", "agency_id"],
    "campsites": COMMON + ["fee", "reservable", "recgov_id", "capacity", "max_people", "max_stock", "travel",
                           "fires", "toilets", "drinking_water", "operator", "season", "url", "site_code",
                           "agency_id"],
    "protected": COMMON + ["owner", "own_type", "manager", "mang_type", "designation", "access", "gap_status",
                           "feat_class", "state"],
    "boundaries": COMMON + ["agency", "unit_code", "admin_level"],
    "landcover": COMMON,
    "places": COMMON + ["population", "rank"],
    "protected_label": COMMON + ["manager", "designation", "feat_class"],
    "land_units": COMMON + ["k", "unit", "over", "also"],
    "closures": COMMON + ["k"],
}


@lru_cache(maxsize=1)
def cfg() -> dict:
    return yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))


def ground_res(z: int, lat: float) -> float:
    """Metres per screen pixel at zoom z for 512 px tiles (MapLibre)."""
    return 40075016.686 * math.cos(math.radians(lat)) / (512 * 2 ** z)


def area_minzoom(area_m2: float, lat: float, lo: int, hi: int, px2: float = 16.0) -> int:
    """Smallest zoom at which a polygon covers at least px2 screen pixels (4x4 px default), clamped to [lo, hi].
    Visual-size thinning: polygons too small to see at a zoom are not written to that zoom's tiles."""
    for z in range(lo, hi + 1):
        if area_m2 / ground_res(z, lat) ** 2 >= px2:
            return z
    return hi


def length_minzoom(length_m: float, lat: float, lo: int, hi: int, px: float = 8.0) -> int:
    for z in range(lo, hi + 1):
        if length_m / ground_res(z, lat) >= px:
            return z
    return hi


_norm_re = re.compile(r"[^a-z0-9 ]+")
_stop = {"campground", "camp", "site", "sites", "area", "the", "cg", "recreation", "rec", "trailhead", "th",
         "campsite", "group", "and", "of"}


def norm_name(s: str | None) -> str:
    if not s or (isinstance(s, float) and math.isnan(s)):
        return ""
    s = _norm_re.sub(" ", str(s).lower())
    return " ".join(w for w in s.split() if w not in _stop)


def to_float(v) -> float | None:
    if v is None:
        return None
    try:
        m = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*(m|ft|')?", str(v))
        if not m:
            return None
        x = float(m.group(1))
        return x * 0.3048 if m.group(2) in ("ft", "'") else x
    except (TypeError, ValueError):
        return None


def to_int(v) -> int | None:
    try:
        return int(float(str(v).replace(",", "").strip()))
    except (TypeError, ValueError):
        return None


def approx_area_m2(geom) -> float:
    """Area of a lon/lat geometry in m2 (equirectangular at the centroid latitude; fine for thinning)."""
    import shapely
    if geom is None or geom.is_empty:
        return 0.0
    lat = geom.centroid.y
    return shapely.area(geom) * 111320.0 ** 2 * math.cos(math.radians(lat))
