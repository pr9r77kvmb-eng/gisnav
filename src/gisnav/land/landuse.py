"""Who may use a road or trail, by use and by date (decision 0065, docs/land-schema.md "Land use").

Input: the merged road and trail lines, the agency layers (vehicle map, closed roads, forest and park trails, park roads,
districts, wilderness) and the written rules of config/landuse.yaml. Output: the `u_*` attributes on the lines and a small
table (sources with dates and end dates, offices, texts) for the viewer.

Three answers: yes, no, not known. A blank in a source says nothing, so it never becomes yes or no. Where two sources differ
the stricter counts and both are named; a park's written rule beats the park's data. "Today" is not worked out here: every
answer keeps its dates and the phone compares them with the day.

One answer is a calendar and its sources, "y0501-1130,n@mv!cl": yes from 1 May to 30 November, else no, by source mv; source
cl says something else. A day no part covers is not known. Lines are cut where the answer changes and nowhere else.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from functools import lru_cache
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import shapely.ops
import yaml

from .. import paths
from . import agency, landrules, printed
from .common import HIGHWAY, USE_ATTRS

M_CRS = 5070
RULES_PATH = paths.REPO / "src" / "gisnav" / "config" / "landuse.yaml"

# order = strictness: the smaller counts. ASK is a source that says "not known here"; SILENT is no word at all.
NO, ASK, LEASH, YES, SILENT = 0, 1, 2, 3, 9
LETTER = {"n": NO, "?": ASK, "l": LEASH, "y": YES}
WORD = {NO: "n", ASK: "?", SILENT: "?", LEASH: "l", YES: "y"}
DAYS = [(dt.date(2028, 1, 1) + dt.timedelta(d)).strftime("%m%d") for d in range(366)]   # a leap year: 29 Feb exists
DAY_NO = {d: i for i, d in enumerate(DAYS)}
USES = ["car", "ohv", "atv", "mc", "eb", "e2", "foot", "horse", "bike", "dog"]
MOTOR = ["car", "ohv", "atv", "mc"]
STEP_M, NEAR_M, FAR_M, MIN_RUN_M = 12.0, 20.0, 45.0, 60.0
MAX_TURN = 45.0      # degrees between a line and a record that speaks for it: a side road is no record of the road it leaves
INSIDE_M = 25.0      # wilderness: this far inside the line of the area, so a road on the edge is not caught (test points: STEP_M)


PLACE = {"unit", "area", "box", "names", "nums", "admin", "public", "closure", "within"}     # a rule with one of these is about a place


@lru_cache(maxsize=8)
def rules(region: str | None = None) -> dict:
    """The written rules of one region. landuse.yaml holds the first region and the rules that hold on any forest; a region's own
    file landuse-<region>.yaml adds its sources, offices, notes and rules, and replaces the parking texts."""
    base = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))
    f = RULES_PATH.with_name(f"landuse-{region}.yaml")
    if region is None or region in base["states"]["hwy"] or not f.exists():
        return base
    own = yaml.safe_load(f.read_text(encoding="utf-8"))
    out = {k: {**base[k], **(own.get(k) or {})} for k in ("sources", "notes", "parking")}
    return {**out, "units": own.get("units") or {}, "printed": own.get("printed") or [],
            "offroad_only": own.get("offroad_only") or [],       # sources whose "no" to motorcycles is about off-road ones
            "states": {"hwy": [region] if "hwy" in (own.get("parking") or {}) else []},
            "rules": [r for r in base["rules"] if not PLACE & set(r)] + (own.get("rules") or [])}


# ------------------------------------------------------------------------------------------------ calendars
def day_range(a: str, b: str) -> np.ndarray:
    """Day numbers from MMDD to MMDD, both included; over New Year when the end comes first."""
    i, j = DAY_NO[a], DAY_NO[b]
    return np.arange(i, j + 1) if i <= j else np.r_[np.arange(i, 366), np.arange(0, j + 1)]


@lru_cache(maxsize=4096)
def parse(cal: str) -> np.ndarray:
    """Calendar text -> 366 answers. The first part that covers a day counts."""
    out = np.full(366, SILENT, np.int8)
    free = np.ones(366, bool)
    for part in str(cal).split(","):
        m = re.fullmatch(r"([yn?l])(?:(\d{4})-(\d{4}))?", part.strip())
        if not m:
            raise ValueError(f"land-use calendar part {part!r} in {cal!r}")
        d = np.zeros(366, bool)
        d[day_range(m[2], m[3]) if m[2] else slice(None)] = True
        out[d & free] = LETTER[m[1]]
        free &= ~d
    out.setflags(write=False)
    return out


def render(a: np.ndarray) -> str:
    """366 answers -> the shortest calendar text; '' when nothing is known on any day."""
    return _render(np.asarray(a, np.int8).tobytes())


@lru_cache(maxsize=16384)
def _render(b: bytes) -> str:
    v = np.array([WORD[x] for x in b])
    if (v == "?").all():
        return ""
    vals, n = np.unique(v, return_counts=True)
    base = "?" if "?" in vals else vals[np.argmax(n)]      # not known is what is left out
    cut = np.flatnonzero(np.r_[True, v[1:] != v[:-1]])
    runs = [[v[s], s, e - 1] for s, e in zip(cut, np.r_[cut[1:], 366])]
    if len(runs) > 1 and runs[0][0] == runs[-1][0]:       # one season over New Year
        runs[0][1] = runs.pop()[1]
    parts = [f"{x}{DAYS[s]}-{DAYS[e]}" for x, s, e in runs if x != base] if len(vals) > 1 else []
    return ",".join(parts + ([] if base == "?" else [str(base)]))


def seasons(text, letter: str = "y") -> list[str]:
    """Agency season text "05/01-11/30" or "01/01-03/31,07/16-12/31" -> calendar parts. Nothing readable: []."""
    if agency.is_blank(text):
        return []
    out = []
    for a, b, c, d in re.findall(r"(\d{1,2})/(\d{1,2})\s*-\s*(\d{1,2})/(\d{1,2})", str(text)):
        s, e = f"{int(a):02d}{int(b):02d}", f"{int(c):02d}{int(d):02d}"
        if s in DAY_NO and e in DAY_NO:
            out.append(letter if (s, e) == ("0101", "1231") else f"{letter}{s}-{e}")
    return out


def stricter(*arrs: np.ndarray) -> np.ndarray:
    return np.minimum.reduce(arrs)


# ------------------------------------------------------------------------------------------------- evidence
MV_FIELDS = {   # use -> (class field, dates field) of the vehicle map layers
    "car": [("passengervehicle", "passengervehicle_datesopen"), ("highclearancevehicle", "highclearancevehicle_datesopen")],
    "ohv": [("fourwd_gt50inches", "fourwd_gt50_datesopen"), ("other_ohv_gt50inches", "other_ohv_gt50_datesopen")],
    "atv": [("atv", "atv_datesopen"), ("otherwheeled_ohv", "otherwheeled_ohv_datesopen")],
    "mc": [("motorcycle", "motorcycle_datesopen")],
    "eb": [("e_bike_class1", "e_bike_class1_dur")], "e2": [("e_bike_class2", "e_bike_class2_dur")]}


def mvum_answers(row: dict) -> dict[str, str]:
    """One vehicle map record. The map is the law's list of what is open: a motor class it leaves blank is not open, and
    outside the printed dates the road is closed. E-bikes are blank for whole forests, so their blank says nothing."""
    out = {}
    for use, fields in MV_FIELDS.items():
        parts = [p for _, dates in fields for p in seasons(row.get(dates))]
        for flag, dates in fields:
            if not parts and str(row.get(flag) or "").strip().lower() == "open" and agency.is_blank(row.get(dates)):
                parts = ["?"]                        # open, but the dates are missing
        if parts:
            cal = render(np.maximum.reduce([np.where(parse(p) == SILENT, NO, parse(p)) for p in parts]))
            out[use] = cal or "?"
        elif use not in ("eb", "e2"):
            out[use] = "n"
    if all(out.get(u) == "n" for u in MOTOR):         # a record without one open class is a data gap, not a closure
        return {u: "?" for u in MOTOR}
    if out["car"] == "n" and out["ohv"] != "n":       # "Special vehicle designation: all non-highway legal vehicles"
        out["car"] = ",".join("?" + p[1:] for p in out["ohv"].split(",") if p[0] == "y") + ("" if out["ohv"] == "y" else ",n")
    return out


FT_FIELDS = {"foot": ["hiker_pedestrian"], "horse": ["pack_saddle"], "bike": ["bicycle"], "mc": ["motorcycle"],
             "atv": ["atv"], "ohv": ["fourwd"], "eb": ["e_bike_class1"], "e2": ["e_bike_class2"]}


def forest_trail_answers(row: dict) -> dict[str, str]:
    """One forest trail record: managed, accepted and discouraged seasons are allowed, the restricted season is not."""
    out = {}
    for use, names in FT_FIELDS.items():
        no = [p for n in names for p in seasons(row.get(f"{n}_restricted"), "n")]
        yes = [p for n in names for k in ("managed", "accpt", "accpt_disc", "disc") for p in seasons(row.get(f"{n}_{k}"))]
        a = np.full(366, SILENT, np.int8)
        for p in yes:
            a = np.where(parse(p) == YES, YES, a)
        for p in no:
            a = np.where(parse(p) == NO, NO, a)
        if (a != SILENT).any():
            out[use] = render(a)
    if str(row.get("terra_motorized") or "").strip().upper() == "N":
        for u in ("ohv", "atv", "mc", "eb", "e2"):   # not a motor trail, on any day. The Forest Service counts e-bikes as motors
            out[u] = f"{out[u]},n" if u in out and not out[u].endswith("n") else out.get(u, "n")
    if any(out.get(u) for u in ("ohv", "atv", "mc", "foot", "horse", "bike")):
        out["car"] = "n" if out.get("ohv", "n") == "n" else "?"
    return out


def _yn(v) -> str | None:
    t = "" if agency.is_blank(v) else str(v).strip().lower()
    return {"yes": "y", "no": "n"}.get(t)


def yell_trail_answers(row: dict) -> dict[str, str]:
    d = {"foot": _yn(row.get("USEFOOT")), "horse": _yn(row.get("USESTOCK")), "bike": _yn(row.get("USEBIKE"))}
    return {k: v for k, v in d.items() if v}


def nps_trail_answers(row: dict) -> dict[str, str]:
    d = agency.nps_uses(row.get("TRLUSE"))
    return {u: ("y" if d[k] else "n") for u, k in (("foot", "foot"), ("horse", "horse"), ("bike", "bicycle"))
            if d[k] is not None}


def yell_road_answers(row: dict) -> dict[str, str]:
    return {u: "n" for u in MOTOR} if str(row.get("RDSTATUS") or "").lower().startswith("temporarily closed") else {}


MODES = {     # the BLM's planned modes of transport -> what may use the route; the rest may not
    "ALL_MOTO_VEH": "car ohv atv mc bike horse foot", "STRT_LGL_VEH": "car", "MTC_SHARED": "mc bike horse foot", "MTC_ONLY": "mc",
    "MTC_ATV_ONLY": "mc atv", "MTC_ATV_SHARED": "mc atv bike horse foot", "MTC_ATV_UTV_ONLY": "mc atv ohv", "MTC_ATV_UTV_SHARED": "mc atv ohv bike horse foot",
    "TECH_MTC_ONLY": "mc", "TECH_HI_CLEAR_VEH_ONLY": "car", "TECH_VEH_SHARED": "car ohv atv mc bike horse foot", "HIK_ONLY": "foot", "EQU_ONLY": "horse",
    "EQU_HIK_ONLY": "horse foot", "BIKE_ONLY": "bike", "BIKE_HIK_ONLY": "bike foot", "NON_MOTO_SHARED": "foot horse bike"}


def blm_answers(row: dict) -> dict[str, str]:
    """One route of the BLM's list of ways managed for the public. A named mode says who may use it. "Limited" without a limit that can
    be read is "ask". The BLM counts an e-bike as a motor vehicle: open where every motor vehicle is, else by an office's own decision."""
    txt = lambda k: "" if agency.is_blank(row.get(k)) else str(row.get(k)).strip()      # noqa: E731
    mode, ohv, lim, why = (txt(k) for k in ("PLAN_ALLOW_MODE_TRNSPRT", "PLAN_OHV_ROUTE_DSGNTN", "OHV_ROUTE_DSGNTN_LIM", "OHV_DSGNTN_LIM_EXPLAIN"))
    ohv, plan = ohv.lower(), txt("PLAN_MODE_TRNSPRT").lower()
    if mode in MODES:
        yes = set(MODES[mode].split())
        out = {u: "y" if u in yes else "n" for u in ["foot", "horse", "bike", *MOTOR]}
        if not {"foot", "horse", "bike"} & yes:      # "only" vehicles of one kind: the list is about vehicles, not about walkers
            for u in ("foot", "horse", "bike"):
                del out[u]
    elif ohv == "open" and plan == "motorized":
        out = {u: "y" for u in MOTOR}
    elif plan in ("non-motorized", "non-mechanized") or ohv == "closed":
        out = {u: "n" for u in MOTOR}
        if plan == "non-mechanized":
            out["bike"] = "n"
    else:
        out = {}
    if ohv == "closed":
        out.update({u: "n" for u in MOTOR})
    if txt("PLAN_ACCESS_RSTRCT").lower().startswith(("admin", "authorized")) or re.search(r"\bUser|landfill|aircraft|TransHorse", why, re.I):
        out.update({u: "n" for u in MOTOR})      # the office's, the rancher's or the miner's own road
    elif ohv == "limited" and any(out.get(u, "y") != "n" for u in MOTOR):
        only = _blm_only(why)
        season = _blm_season(why) if lim.lower() == "limited by season" else None
        kind = mode in MODES and mode != "ALL_MOTO_VEH" and lim.lower() == "limited by type of vehicle"
        for u in MOTOR:
            if out.get(u) != "n":
                out[u] = only[u] if only else season or ("y" if kind and u in out else "?")
    if plan.startswith("non-") and re.search(r"(?<!non-)motorized", why, re.I) and "closed" not in why.lower():
        out["mc"] = "?"                          # the record says both
    if any(u in out for u in MOTOR):
        none = all(out.get(u) == "n" for u in MOTOR)
        out["eb"] = "y" if re.search(r"class (I|1) e-?bike", why, re.I) else "n" if none else out["mc"] if len({out.get(u) for u in MOTOR}) == 1 else "?"
        if out["eb"] == "n" and out.get("bike") == "y":
            out["eb"] = "?"                      # open to e-bikes only if the office has decided so for this trail
    return out


def _blm_only(why: str) -> dict[str, str] | None:
    """The limit by kind or width in the BLM's own words -> answers for the motor classes; None when it names neither."""
    if re.search(r"single ?track|sgl trk", why, re.I):
        return {"car": "n", "ohv": "n", "atv": "n", "mc": "y"}
    if m := re.search(r"under ?(\d\d)|less than (\d\d)|(\d\d) ?inch", why, re.I):       # a wider side-by-side does not fit: ask
        return {"car": "n", "ohv": "n" if int(m[1] or m[2] or m[3]) <= 50 else "?", "atv": "y", "mc": "y"}
    return {"car": "n", "ohv": "n", "atv": "y", "mc": "?"} if re.search(r"^ATV only", why, re.I) else None


def _blm_season(text: str) -> str | None:
    """"Open from September 1-January 31. Closed from February 1- August 31." -> "y0901-0131,n"."""
    m = re.search(r"open\D*?([A-Z][a-z]+) (\d{1,2})\s*-\s*([A-Z][a-z]+) (\d{1,2})", str(text), re.I)
    if not m or m[1][:3].lower() not in MONTH or m[3][:3].lower() not in MONTH:
        return None
    return f"y{MONTH[m[1][:3].lower()]:02d}{int(m[2]):02d}-{MONTH[m[3][:3].lower()]:02d}{int(m[4]):02d},n"


BLM_CODES = {"bl", "bt"}
FOREST = {"mv", "mt", "rd", "cl", "ft", "pr", "pt", "ps"}       # records of the Forest Service's own roads and trails
# code -> (agency layer or layers, answers, number field, name fields, family). Families: "road" and "trail" evidence.
EVIDENCE = {
    "mv": ("usfs-edw/mvum_roads", mvum_answers, "id", ["name"], "road"),
    "cl": ("usfs-edw/roads_closed", lambda r: {u: "n" for u in [*MOTOR, "eb", "e2"]}, "id", ["name"], "road"),
    "pr": (None, None, None, [], "road"),        # printed vehicle maps, roads (printed.py)
    "pt": (None, None, None, [], "trail"),       # the same, trails
    "ps": (None, None, None, [], "road"),        # drawn on a printed map without dates that fit: answers nothing, changes the note
    "yr": ("nps-arcgis/yell_roads", yell_road_answers, None, ["RDNAME", "RDALTNAME"], "road"),
    "rd": ("usfs-edw/roads", lambda r: {}, "id", ["name"], "road"),       # says that it is a forest road, and no more
    "mt": ("usfs-edw/mvum_trails", mvum_answers, "id", ["name"], "trail"),
    "ft": ("usfs-edw/trails", forest_trail_answers, "trail_no", ["trail_name"], "trail"),
    "yt": ("nps-arcgis/yell_trails", yell_trail_answers, None, ["TRLNAME", "TRLALTNAME"], "trail"),
    "nt": ("nps-arcgis/trails", nps_trail_answers, None, ["MAPLABEL", "TRLNAME"], "trail"),
    "bl": (("blm-gtlf/roads", "blm-gtlf/roads_limited"), blm_answers, None, ["ROUTE_PRMRY_NM"], "road"),
    "bt": (("blm-gtlf/trails_motor", "blm-gtlf/trails"), blm_answers, None, ["ROUTE_PRMRY_NM"], "trail"),
}


def _clean(v) -> str | None:
    return None if agency.is_blank(v) else re.sub(r"\s+", " ", str(v)).strip()


def osm_answers(r: dict, federal: bool) -> dict[str, str]:
    """OpenStreetMap tags. A no counts always. A yes counts except for motors on forest, BLM and park land, where only the
    agency's own list opens a road."""
    out, named = {}, set()
    word = {"yes": "y", "designated": "y", "permissive": "y", "official": "y", "no": "n", "private": "n", "leashed": "l"}
    acc = word.get(str(r.get("access") or ""))
    for use, tag in (("foot", "osm_foot"), ("horse", "osm_horse"), ("bike", "osm_bicycle"), ("dog", "osm_dog"),
                     ("mc", "osm_mc"), ("atv", "osm_atv"), ("car", "osm_motor")):
        v = r.get(tag)
        v = word.get(str(v)) if not agency.is_blank(v) else None
        if v is None and acc == "n":
            v = "n"
        if v == "y" and federal and use in MOTOR:
            named.add(use)                   # not enough to open it, but the general "no" is not about it either
            v = None
        if v:
            out[use] = v
    if out.get("car") == "n":                 # motor_vehicle=no covers every motor class not named by itself
        for u in {"ohv", "atv", "mc"} - named:
            out.setdefault(u, "n")
    c = conditional(r.get("osm_cond"))
    if c:
        for u in MOTOR:
            if out.get(u) != "n":
                out[u] = c
    return out


MONTH = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def conditional(text) -> str | None:
    """OSM "no @ (Dec 15-May 01)" -> "n1215-0501". Only the plain date form; anything else says nothing."""
    m = re.fullmatch(r"\s*(no|private)\s*@\s*\(?\s*([A-Za-z]{3})\s*(\d{1,2})?\s*-\s*([A-Za-z]{3})\s*(\d{1,2})?\s*\)?\s*", str(text or ""))
    if not m or m[2].lower() not in MONTH or m[4].lower() not in MONTH:
        return None
    a, b = MONTH[m[2].lower()], MONTH[m[4].lower()]
    last = {2: 29, 4: 30, 6: 30, 9: 30, 11: 30}.get(b, 31)
    return f"n{a:02d}{int(m[3] or 1):02d}-{b:02d}{int(m[5] or last):02d}"


# -------------------------------------------------------------------------------------------- context (per region)
class Context:
    """Everything the rules look at, in metres, with one search tree per layer."""

    def __init__(self, metas: dict[str, dict], protected: gpd.GeoDataFrame | None, region_id: str, box=None):
        self.region, self.metas, self.rules = region_id, metas, rules(region_id)
        self.recs: dict[str, list[dict]] = {}
        self.mapped: set[str] | None = None
        self.tree: dict[str, shapely.STRtree] = {}      # over short pieces of the lines; `of`: piece -> record
        self.of: dict[str, np.ndarray] = {}
        self.head: dict[str, np.ndarray] = {}          # direction of each piece
        nogeom = {}
        if (m := metas.get("usfs-edw/mvum_trails_nogeom")) and m["count"]:
            for f in json.loads(Path(m["path"]).read_text(encoding="utf-8"))["features"]:
                if (f.get("geometry") or {}).get("coordinates"):
                    continue
                p = {k.lower(): v for k, v in f["properties"].items()}
                nogeom[str(p.get("rte_cn"))] = p
        for code, (key, fn, num, names, _) in EVIDENCE.items():
            ms = [m for k in (key if isinstance(key, tuple) else (key,)) if (m := metas.get(k)) and m["count"]]
            if key is None or not ms:
                continue
            g = agency._read(ms[0]) if len(ms) == 1 else pd.concat([agency._read(m) for m in ms], ignore_index=True)
            if g.empty:
                continue
            if code == "nt" and "nps-arcgis/yell_trails" in metas and "UNITCODE" in g:
                g = g[g["UNITCODE"] != "YELL"]       # the park's own layer has the uses in single fields
            rows = g.drop(columns="geometry").to_dict("records")
            rec = []
            for r in rows:
                rec.append({"code": code, "ans": fn(r), "num": _clean(r.get(num)) if num else None,
                            "names": [n for n in (_clean(r.get(c)) for c in names) if n],
                            "season": _clean(r.get("SEASDESC")), "facuse": _clean(r.get("FACUSE")), "dist": _clean(r.get("districtname")),
                            "ref": str(r.get("rte_cn") or r.get("trail_cn") or ""),
                            "lim": code in BLM_CODES and bool(re.search(r"\d ?inch|less than \d|under ?\d", str(r.get("OHV_DSGNTN_LIM_EXPLAIN") or ""), re.I))})
                if code == "ft" and (v := nogeom.get(rec[-1]["ref"])):   # in the vehicle map list, but without a shape there
                    rec[-1]["also"] = ("mt", mvum_answers(v))
            self._index(code, rec, g.to_crs(M_CRS).geometry.values)
        self.printed: set[str] = set()                # districts whose printed vehicle map is read in
        if self.rules.get("printed") and (m := metas.get("usfs-edw/districts")) and m["count"]:
            layer = lambda key: agency._read(metas[key]) if metas.get(key, {}).get("count") else None
            g, self.printed = printed.load(self.rules["printed"], RULES_PATH.parent, layer, agency._read(m))
            for code, q in g.groupby("code"):
                self._index(code, [{"code": code, "src": r["src"], "ans": r["ans"], "num": r["num"], "names": [n for n in (r["name"], r["drawn"]) if n], "season": None,
                                    "facuse": None, "dist": None, "own": r["own"], "ref": f"{code}-{r['num']}"} for r in q.to_dict("records")], q.geometry.values)
        self.areas: list[tuple[str, str]] = []       # (kind, key) per polygon
        polys = []

        def add(kind, key, geoms):
            for q in geoms:
                if q is not None and not q.is_empty:
                    polys.append(q)
                    self.areas.append((kind, key))
        for key in ("usfs-edw/wilderness", "nps-arcgis/wilderness", "blm-recreation/wilderness"):
            if (m := metas.get(key)) and m["count"]:
                add("wild", key, shapely.buffer(agency._read(m).to_crs(M_CRS).geometry.values, STEP_M / 2 - INSIDE_M))
        self.units: dict[str, dict] = {}
        if (m := metas.get("usfs-edw/districts")) and m["count"]:
            g = agency._read(m).to_crs(M_CRS)
            for r, q in zip(g.drop(columns="geometry").to_dict("records"), g.geometry.values):
                code = str(r["districtorgcode"])
                self.units[code] = {"name": r["districtname"], "forest": r["forestname"]}
                add("unit", code, [q])
        if (m := metas.get("nps-arcgis/boundary")) and m["count"]:
            g = agency._read(m).to_crs(M_CRS)
            for c, n, q in zip(g["UNIT_CODE"], g["UNIT_NAME"], g.geometry.values):
                self.units[str(c)] = {"name": n}
                add("park", str(c), [q])
        if (m := metas.get("bia-lar/reservations")) and m["count"]:
            g = agency._read(m).to_crs(M_CRS)
            for c, n, q in zip(g["LARID"], g["LARNAME"], g.geometry.values):
                self.units[str(c)] = {"name": f"{n} Reservation"}
                add("tribe", str(c), [q])
        if protected is not None and len(protected):
            p = protected.to_crs(M_CRS)
            fc = p["feat_class"].astype(str)
            fee = (fc == "fee") & p["manager"].isin(["USFS", "BLM", "NPS"])
            for man, name, q in zip(p.loc[fee, "manager"], p.loc[fee, "name"], p.loc[fee].geometry.values):
                add("land", man, [q])
                if man == "BLM" and _clean(name) and ("field office" in str(name).lower() or f"blm-{_clean(name)}" in self.rules["units"]):
                    self.units.setdefault("blm-" + _clean(name), {"name": _clean(name), "forest": "Bureau of Land Management"})
                    add("blm", "blm-" + _clean(name), [q])
            pats = {r["area"]: r.get("inset", False) for r in self.rules["rules"] if r.get("area")}
            fees = {r["area"] for r in self.rules["rules"] if r.get("fee")}      # fee: also land the record has only as property, as most refuges
            for pat, inset in sorted(pats.items()):        # inset: a road that is the border of the area is not in it
                hit = (fc.isin(["designation", "fee"]) if pat in fees else fc == "designation") & p["name"].astype(str).str.contains(pat, regex=True)
                add("area", pat, shapely.buffer(p.loc[hit].geometry.values, STEP_M / 2 - INSIDE_M) if inset else p.loc[hit].geometry.values)
        # the outline of a closure order (config/landrules-<region>.yaml `closures`): what lies in it is closed, listed by name or not
        shut = {r["within"]: r.get("inset", False) for r in self.rules["rules"] if r.get("within")}
        for k, inset in sorted(shut.items()):
            q = landrules.outline(k, metas, landrules.rules(self.region))
            add("closed", k, [shapely.buffer(q, STEP_M / 2 - INSIDE_M) if inset else q])
        parts = [(q2, a) for q, a in zip(polys, self.areas) for q2 in _pieces(q)]
        self.area_geoms = np.array([q for q, _ in parts], dtype=object)
        self.area_keys = [a for _, a in parts]
        shapely.prepare(self.area_geoms)
        self.area_tree = shapely.STRtree(self.area_geoms) if len(parts) else None

    def _index(self, code: str, rec: list[dict], lines) -> None:
        self.recs[code] = rec
        pieces, of = _short(lines)
        self.tree[code], self.of[code] = shapely.STRtree(pieces), of
        e = shapely.get_coordinates(pieces).reshape(-1, 4)
        self.head[code] = np.arctan2(e[:, 3] - e[:, 1], e[:, 2] - e[:, 0])

    def has_map(self, unit: str | None) -> bool:
        """Does the vehicle-map data hold any road of this ranger district? For some districts it is empty."""
        if self.mapped is None:
            self.mapped = {str(r["dist"]).lower() for r in self.recs.get("mv", []) if r["dist"]}
        return unit not in self.units or str(self.units[unit]["name"]).lower() in self.mapped

    @property
    def any(self) -> bool:
        return bool(self.recs) or self.area_tree is not None


def _short(lines) -> tuple[np.ndarray, np.ndarray]:
    """Lines cut into their straight segments (each has one direction), and each segment's line."""
    parts, own = shapely.get_parts(lines, return_index=True)
    xy, o = shapely.get_coordinates(parts, return_index=True)
    a = np.flatnonzero((o[1:] == o[:-1]) & (xy[1:] != xy[:-1]).any(axis=1))
    return shapely.linestrings(np.stack([xy[a], xy[a + 1]], axis=1)), own[o[a]]


def _pieces(q, cell: float = 8000.0):
    """Big polygons in grid pieces: point-in-polygon tests stay fast."""
    q = shapely.make_valid(q)
    for p in shapely.get_parts(shapely.get_parts(q)):       # twice: a repaired outline can be a collection with a multipolygon inside
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        if shapely.get_num_coordinates(p) < 500:
            yield p
            continue
        x0, y0, x1, y1 = p.bounds
        for x in np.arange(x0, x1, cell):
            for y in np.arange(y0, y1, cell):
                for r in shapely.get_parts(shapely.clip_by_rect(p, x, y, x + cell, y + cell)):
                    if r.geom_type == "Polygon" and not r.is_empty:
                        yield r


# ------------------------------------------------------------------------------------------------ matching
def _heading(xy: np.ndarray, part: np.ndarray) -> np.ndarray:
    """Direction (radians) of the line at every sample point, from the points before and after it on the same part."""
    n = len(xy)
    i = np.arange(n)
    a, b = np.maximum(i - 1, 0), np.minimum(i + 1, n - 1)
    a, b = np.where(part[a] == part, a, i), np.where(part[b] == part, b, i)
    d = xy[b] - xy[a]
    return np.arctan2(d[:, 1], d[:, 0])


def _hits(ctx: Context, code: str, pts, owner, head) -> tuple[np.ndarray, np.ndarray]:
    """Nearest record of one source per sample point, among those that run in the line's own direction: within NEAR_M, or up
    to FAR_M when the same route already covers part of the line nearer by (the two drawings of one road drift apart)."""
    n = len(pts)
    idx, dist = np.full(n, -1), np.full(n, np.inf)
    if code not in ctx.tree or not n:
        return idx, dist
    tree, recs, of = ctx.tree[code], ctx.recs[code], ctx.of[code]
    refs = np.array([r["ref"] or "|".join(r["names"]) for r in recs], dtype=object)

    def nearest(which, reach, wanted=None):
        for part in np.array_split(which, max(1, len(which) // 200_000)):
            a, b = tree.query(pts[part], predicate="dwithin", distance=reach)
            turn = np.abs((head[part[a]] - ctx.head[code][b] + np.pi / 2) % np.pi - np.pi / 2)
            ok = turn <= np.radians(MAX_TURN)
            if wanted is not None:
                ok &= np.array([(owner[part[i]], refs[of[j]]) in wanted and bool(refs[of[j]]) for i, j in zip(a, b)], bool)
            a, b = a[ok], b[ok]
            d = shapely.distance(pts[part[a]], tree.geometries[b])
            o = np.lexsort((d, a))
            a, b, d = a[o], b[o], d[o]
            first = np.r_[True, a[1:] != a[:-1]] if len(a) else np.array([], bool)
            idx[part[a[first]]], dist[part[a[first]]] = of[b[first]], d[first]
    nearest(np.arange(n), NEAR_M)
    got = np.flatnonzero(idx >= 0)
    known = set(zip(owner[got], refs[idx[got]]))
    nearest(np.flatnonzero((idx < 0) & np.isin(owner, np.unique(owner[got]))), FAR_M, known)
    return idx, dist


def _smooth(keys: np.ndarray, step: float, keep: frozenset = frozenset()) -> np.ndarray:
    """Runs shorter than MIN_RUN_M take the longer neighbour's value (crossings, junctions); a value of `keep` stays (the end
    of a road inside a wilderness)."""
    k = keys.copy()
    while True:
        cut = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
        size = np.diff(np.r_[cut, len(k)])
        free = np.array([k[c] not in keep for c in cut])
        if len(cut) < 2 or not free.any() or size[free].min() * step >= MIN_RUN_M:
            return k
        i = int(np.argmin(np.where(free, size, len(k) + 1)))
        near = [(size[j], -j, j) for j in (i - 1, i + 1) if 0 <= j < len(cut)]
        k[cut[i]:cut[i] + size[i]] = k[cut[max(near)[2]]]


ROAD_KIND = {"motorway", "trunk", "primary", "secondary", "tertiary"}


def apply(layers: dict[str, gpd.GeoDataFrame], ctx: Context, log=print) -> dict:
    """Put the u_* answers on the roads and trails of `layers` (in place), cutting lines where the answer changes.
    Returns {cals, sources, units, notes}: what the viewer's table needs."""
    used = {"cals": set(), "src": set(), "units": set(), "notes": set(), "park": set()}
    for lyr in ("trails", "transportation"):
        g = layers.get(lyr)
        if g is None or g.empty:
            continue
        layers[lyr] = _apply_layer(g, lyr == "transportation", ctx, used)
        n = layers[lyr].get("u_unit", pd.Series(dtype=object)).notna().sum()
        log(f"  land use, {lyr}: {len(g)} lines -> {len(layers[lyr])}, {n} with an office")
    return table(ctx, used)


def _apply_layer(g: gpd.GeoDataFrame, road: bool, ctx: Context, used: dict) -> gpd.GeoDataFrame:
    g = g.reset_index(drop=True)
    rail = (g["class"] == "rail").values
    gm = g.to_crs(M_CRS).geometry.values
    # single lines only: a multi-part line is taken part by part and put together again at the end
    parts, owner = shapely.get_parts(gm, return_index=True)
    ok = ~rail[owner]
    parts, owner = parts[ok], owner[ok]
    length = shapely.length(parts)
    n_s = np.maximum(2, np.ceil(length / STEP_M).astype(int) + 1)
    pid = np.repeat(np.arange(len(parts)), n_s)
    first = np.r_[0, np.cumsum(n_s)[:-1]]
    frac = (np.arange(len(pid)) - first[pid]) / (n_s[pid] - 1)
    pts = shapely.line_interpolate_point(parts[pid], frac, normalized=True)
    line = owner[pid]
    head = _heading(shapely.get_coordinates(pts), pid)
    hit = {c: _hits(ctx, c, pts, line, head) for c in EVIDENCE if c in ctx.tree}
    rows = g.drop(columns="geometry").to_dict("records")
    _choose(hit, ctx, line, rows, road)
    # areas and rule boxes per point
    area_sets: list[frozenset] = [frozenset()] * len(pts)
    if ctx.area_tree is not None:
        a, b = ctx.area_tree.query(pts, predicate="within")
        if len(a):
            o = np.argsort(a, kind="stable")
            a, b = a[o], b[o]
            for s, e in zip(*_runs(a)):
                area_sets[a[s]] = frozenset(ctx.area_keys[j] for j in b[s:e])
    boxes = sorted({tuple(r["box"]) for r in ctx.rules["rules"] if r.get("box")})
    ll = gpd.GeoSeries(pts, crs=M_CRS).to_crs(4326)
    x, y = ll.x.values, ll.y.values
    in_box = [(x >= w) & (x <= e) & (y >= s) & (y <= n) for w, s, e, n in boxes]
    seen: dict[tuple, int] = {}
    keys = np.empty(len(pts), int)
    codes = [c for c in hit]
    cols = [hit[c][0] for c in codes]
    for i in range(len(pts)):
        k = (line[i], tuple(int(c[i]) for c in cols), area_sets[i], tuple(j for j, m in enumerate(in_box) if m[i]))
        keys[i] = seen.setdefault(k, len(seen))
    states = list(seen)
    ans_id: dict[tuple, int] = {}
    answers: list[dict] = []
    of_state = np.empty(len(states), int)
    for i, (ln, recs, areas, bx) in enumerate(states):
        ev = [ctx.recs[c][j] for c, j in zip(codes, recs) if j >= 0]
        a = answer(rows[ln], road, ev, areas, {boxes[j] for j in bx}, ctx)
        of_state[i] = ans_id.setdefault(tuple(sorted(a.items())), len(ans_id))
        if of_state[i] == len(answers):
            answers.append(a)
    val = of_state[keys]
    keep = frozenset(i for i, a in enumerate(answers) if any(re.search("[@!]wa", v) for v in a.values()))
    pieces, meta = [], []
    for p in range(len(parts)):
        s, e = first[p], first[p] + n_s[p]
        v = _smooth(val[s:e], length[p] / (n_s[p] - 1), keep)
        cut = np.flatnonzero(v[1:] != v[:-1])
        if not len(cut):
            pieces.append(parts[p])
            meta.append((owner[p], int(v[0])))
            continue
        at = np.r_[0.0, (frac[s + cut] + frac[s + cut + 1]) / 2, 1.0]
        for i in range(len(at) - 1):
            pieces.append(shapely.ops.substring(parts[p], at[i], at[i + 1], normalized=True))
            meta.append((owner[p], int(v[0] if i == 0 else v[cut[i - 1] + 1])))
    df = pd.DataFrame(meta, columns=["line", "ans"])
    df["geometry"] = pieces
    out = []
    for (ln, a), grp in df.groupby(["line", "ans"], sort=True):
        q = list(grp["geometry"])
        geom = q[0] if len(q) == 1 else shapely.line_merge(shapely.multilinestrings(q))
        out.append((ln, a, geom))
    res = g.iloc[[o[0] for o in out]].copy().reset_index(drop=True)
    new = gpd.GeoSeries([o[2] for o in out], crs=M_CRS).to_crs(4326).values
    whole = pd.Series([o[0] for o in out]).duplicated(keep=False).values
    res["geometry"] = np.where(whole, new, g.geometry.values[[o[0] for o in out]])   # an uncut line keeps its vertices
    nth = pd.Series([o[0] for o in out]).groupby([o[0] for o in out]).cumcount().values
    res["id"] = [f"{i}~{n + 1}" if n else i for i, n in zip(res["id"], nth)]
    for c in USE_ATTRS:
        res[c] = [answers[o[1]].get(c) for o in out]
    for c, u in (("foot", "u_foot"), ("horse", "u_horse"), ("bicycle", "u_bike"), ("motor", None)):
        if road:
            break
        res[c] = [_flag([answers[o[1]].get(k) for k in ([u] if u else [f"u_{m}" for m in MOTOR])]) for o in out]
        res[c] = res[c].astype("Int64")
    for o in out:
        a = answers[o[1]]
        used["cals"].add(a.get("u_mot"))
        used["units"].add(a.get("u_unit"))
        used["park"].add(a.get("u_park"))
        used["notes"].update((a.get("u_note") or "").split(","))
        for v in a.values():
            used["src"].update(re.split(r"[@!]", v)[1:])
    if rail.any():
        res = pd.concat([res, g[rail]], ignore_index=True)
    return gpd.GeoDataFrame(res, geometry="geometry", crs=4326)


def _runs(a: np.ndarray):
    s = np.flatnonzero(np.r_[True, a[1:] != a[:-1]])
    return s, np.r_[s[1:], len(a)]


def _choose(hit: dict, ctx: Context, line: np.ndarray, rows: list[dict], road: bool) -> None:
    """Which hits belong to this kind of line. A road takes road records; a trail takes trail records. Only when the own
    kind says nothing along the line may the other kind answer, and then only when it runs along 70 % of it (a forest road
    drawn as a track, a trail drawn as a road). Of two road records side by side the nearer one counts."""
    fam = {c: EVIDENCE[c][4] for c in hit}
    own = "road" if road else "trail"
    total = np.bincount(line, minlength=len(rows)).astype(float)
    some = np.zeros(len(rows), bool)
    for c in hit:
        if fam[c] == own and c not in ("rd", "ps"):
            some |= np.bincount(line[hit[c][0] >= 0], minlength=len(rows)) > 0.3 * np.maximum(total, 1)
    for c in hit:
        idx, dist = hit[c]
        if fam[c] == own:
            continue
        share = np.bincount(line[idx >= 0], minlength=len(rows)) / np.maximum(total, 1)
        bad = some | (share < 0.7)
        kind = np.array([_foreign_ok(r, road) for r in rows])
        idx[(bad | ~kind)[line]] = -1
    # closed-road list against the vehicle map or the plain road list: the record with the line's own number, else the one
    # clearly nearer. A closed spur at a junction must not close the road it leaves.
    refs = np.array([_num(r.get("ref")) for r in rows], dtype=object)[line]
    if "pr" in hit:
        _choose_printed(hit, ctx, line, rows)
    for c in ("mv", "rd"):
        if c in hit and "cl" in hit:
            (i1, d1), (i2, d2) = hit[c], hit["cl"]
            both = (i1 >= 0) & (i2 >= 0)
            n1, n2 = (np.array([str(x["num"] or "").upper() for x in ctx.recs[k]] + ["-"], dtype=object)[i] for k, i in ((c, i1), ("cl", i2)))
            own1, own2 = both & (n1 == refs) & (n2 != refs), both & (n2 == refs) & (n1 != refs)
            with np.errstate(invalid="ignore"):     # no record: distance inf
                own1 &= ~(d1 - d2 > 10)              # the number can be a neighbour's: a closed road right under the line closes it
                even = both & ~own1 & ~own2
                far = np.where(even, d2 - d1, 0.0)
            i2[own1 | (far > 5)] = -1
            i1[own2 | (far < -5)] = -1
    for c in {"rd", "ps"} & set(hit):    # these answer nothing: they count only where no record that answers was found
        better = np.zeros(len(line), bool)
        for k in ("mv", "cl", "mt", "pr"):
            if k in hit:
                better |= hit[k][0] >= 0
        hit[c][0][better | (not road)] = -1
    if road:     # highways, streets and drives: only records of the park and forest roads they are, never a neighbour's
        main = np.array([r["class"] in ROAD_KIND for r in rows])[line]
        for c in ("mt", "ft", "yt", "nt", "pt", "bt"):
            if c in hit:
                hit[c][0][main] = -1
        high = np.array([r["class"] in ROAD_KIND and bool(re.search(HIGHWAY, str(r.get("ref") or ""))) for r in rows])[line]
        for c in ("mv", "cl", "rd", "pr", "ps", "bl"):  # a US or state highway is in no forest's vehicle map, but a frontage road beside it is
            if c in hit:
                hit[c][0][high] = -1


PRIVATE_M, BESIDE_M, TAIL_M = 12.0, 20.0, 100.0


def _choose_printed(hit: dict, ctx: Context, line: np.ndarray, rows: list[dict]) -> None:
    """A printed line counts only on the drawn road it was put on. Its shape is a part of the plain or the closed road list, so
    the nearest record of those lists says which road this is: another number clearly nearer, or the same road past the last
    printed milepost, and the printed line is dropped. A line with its own number takes the record of that number. Where the shape itself was read off the
    printed map ("own"), the map's number counts, not the data's."""
    ip, dp = hit["pr"]
    own = np.array([bool(x.get("own")) for x in ctx.recs["pr"]] + [False])[ip]
    refs = np.array([printed.number(r.get("ref")) for r in rows], dtype=object)[line]
    np_ = np.array([printed.number(x["num"]) for x in ctx.recs["pr"]] + ["-"], dtype=object)[ip]
    for c in ("rd", "cl"):
        if c not in hit:
            continue
        i2, d2 = hit[c]
        n2 = np.array([printed.number(x["num"]) for x in ctx.recs[c]] + ["-"], dtype=object)[i2]
        both = (ip >= 0) & (i2 >= 0)
        with np.errstate(invalid="ignore"):
            nearer = np.where(both, dp - d2, 0.0)
        mine, its = both & (np_ == refs) & (n2 != refs), both & (n2 == refs) & (np_ != refs)
        lost = np.where(own, both & (nearer > 10), its | (both & ~mine & (nearer > 5)))
        i2[both & ~lost & (n2 != np_) & (mine | (nearer < -5) | (own & (c == "rd")))] = -1      # the other road's record does not belong here
        ip[lost] = -1
    before = ip.copy()
    same = np_ == refs                   # our line carries the printed number, or a name that shares a word with the printed or the data's name
    for ln, j in {(int(a), int(b)) for a, b in zip(line, ip) if b >= 0}:
        if any(printed.same_name(rows[ln].get("name"), n) for n in ctx.recs["pr"][j].get("names", [])):
            same[(line == ln) & (ip == j)] = True
    if "ps" in hit:                      # a road the map draws without dates is nearer: a public road that the printed one leaves
        with np.errstate(invalid="ignore"):
            ip[(ip >= 0) & (hit["ps"][0] >= 0) & ~same & (dp - hit["ps"][1] > 5)] = -1
    ip[dp > np.where(same, 1.5 * BESIDE_M, BESIDE_M)] = -1               # a track beside a printed road, or past its end
    private = np.array([r.get("access") == "private" for r in rows])[line]
    ip[private & ~same & (dp > PRIVATE_M)] = -1  # a private drive beside a printed road stays private
    # the first metres of a side road run along the road it leaves: a short piece at which the rest of the line has no printed answer
    total = np.bincount(line, minlength=len(rows))
    for a, b in zip(*_runs(np.where(ip >= 0, line, -1 - line))):
        if ip[a] < 0:
            continue
        other = bool(printed.words(rows[line[a]].get("name")))
        if b - a < min((3 if other else 1) * TAIL_M / STEP_M, 0.5 * total[line[a]]) and not same[a:b].any():
            ip[a:b] = -1
    if "cl" in hit:                      # not this road: then the closed-road list's record of the same number is not either
        ic = hit["cl"][0]
        n2 = np.array([printed.number(x["num"]) for x in ctx.recs["cl"]] + ["+"], dtype=object)[ic]
        ic[(before >= 0) & (ip < 0) & (n2 == np_) & ~same] = -1
    if "mv" in hit:                      # a district with vehicle map data next door
        hit["mv"][0][ip >= 0] = -1


def _foreign_ok(r: dict, road: bool) -> bool:
    if road:
        return r["class"] in ("track", "minor", "service")
    return r.get("subclass") not in ("footway", "cycleway", "steps")


# ------------------------------------------------------------------------------------------------ the answer
def _match(rule: dict, row: dict, road: bool, ev: list[dict], areas: frozenset, boxes: set, ctx: Context) -> bool:
    on = rule.get("line", "any")
    if on != "any" and (on == "road") != road:
        return False
    if "unit" in rule:                   # district outlines overlap in places: the rules of both count (never "the last one", a set has no order)
        want = rule["unit"] if isinstance(rule["unit"], list) else [rule["unit"]]
        own = ("unit", "park", "blm") if any(k == "park" for k, _ in areas) else ("unit", "park", "blm", "tribe")      # a park on tribal land has rules of its own
        if not any((k, v) in areas for k in own for v in want):
            return False
    if "land" in rule and ("land", rule["land"]) not in areas:
        return False
    if "area" in rule and ("area", rule["area"]) not in areas:
        return False
    if "box" in rule and tuple(rule["box"]) not in boxes:
        return False
    if "within" in rule and not (("closed", rule["within"]) in areas and (("land", "USFS") in areas or any(e["code"] in FOREST for e in ev))):
        return False                     # the order holds on the forest's land and on its own roads and trails, not on private land between
    if "cls" in rule and row["class"] not in rule["cls"]:
        return False
    yr = next((e for e in ev if e["code"] == "yr"), None)
    if "evidence" in rule and not any(e["code"] in np.atleast_1d(rule["evidence"]) for e in ev):
        return False
    if rule.get("admin") and not (yr and str(yr["facuse"]).startswith("Admin")):
        return False
    if rule.get("public") and not (yr and str(yr["facuse"]).startswith("Public")):
        return False
    if "closure" in rule and bool(yr and yr["season"]) != rule["closure"]:
        return False
    if "seasdesc" in rule and not any((e["season"] or "").startswith(rule["seasdesc"]) for e in ev):
        return False
    if "names" in rule or "nums" in rule or "or_sub" in rule:
        nums = {str(n).upper() for e in ev for n in [e["num"]] if n} | {_num(row.get("ref"))}
        names = [n for e in ev for n in e["names"]] + ([row["name"]] if isinstance(row.get("name"), str) else [])
        ok = bool(nums & {str(n).upper() for n in rule.get("nums", [])})
        ok = ok or any(re.search(p, n, re.I) for p in rule.get("names", []) for n in names)
        ok = ok or (rule.get("or_sub") and row.get("subclass") == rule["or_sub"])
        if not ok:
            return False
    if "not_nums" in rule and {str(e["num"]).upper() for e in ev if e["num"]} & {str(n).upper() for n in rule["not_nums"]}:
        return False
    return True


def _num(ref) -> str:
    return re.sub(r"^(FS|FR|NF|TR)\s*", "", str(ref).upper()) if isinstance(ref, str) else ""


class _Cell:
    """The answer of one use while rules are added: the calendar and which source said what."""

    def __init__(self):
        self.a = np.full(366, SILENT, np.int8)
        self.said: list[tuple[str, np.ndarray]] = []

    def add(self, src: str, cal: str, wins: bool = False):
        c = parse(cal)
        self.said.append((src, c))
        self.a = np.where((c != SILENT) & wins, c, stricter(self.a, c))

    def text(self) -> str:
        body = render(self.a)
        if not body and not (self.a == ASK).any():
            return ""
        score = [(-int(((c == self.a) & (c != SILENT)).sum()), i, s) for i, (s, c) in enumerate(self.said)]
        order = [s for n, _, s in sorted(score) if n < 0]
        main = order[0] if order else self.said[0][0]
        lead = [c for s, c in self.said if s == main]
        led = np.any([c == self.a for c in lead], axis=0) | (self.a == SILENT)      # days the main source answers as shown
        always_no = (self.a == NO).all()
        decides, differs = [], []
        for s, c in self.said:
            if s == main:
                continue
            if (~led & (c == self.a)).any() and (body or (self.a == ASK).any()):    # the answer of these days is this one's
                decides.append(s)
            elif ((c == YES) & (self.a == NO)).any() if always_no else \
                    len(set(c[c != SILENT])) > 1 and ((c != self.a) & (c != SILENT) & (c != ASK)).any():
                differs.append(s)
        other = list(dict.fromkeys(decides + differs))
        return body + "@" + main + "".join("!" + s for s in other[:2])


def answer(row: dict, road: bool, ev: list[dict], areas: frozenset, boxes: set, ctx: Context) -> dict[str, str]:
    """All answers for one stretch of one line: {u_car: "y0501-1130,n@mv", ..., u_unit, u_park, u_mot, u_note}."""
    cls = row["class"]
    kinds: dict[str, str] = {}
    for k, v in sorted(areas, reverse=True):
        kinds[k] = v
    land = {v for k, v in areas if k == "land"}
    federal = bool(land)
    if kinds.get("park") or kinds.get("tribe") or "USFS" in land and "BLM" not in land:      # the BLM's list ends where its land does
        ev = [e for e in ev if e["code"] not in BLM_CODES]
    of_blm = any(e["code"] in BLM_CODES for e in ev) and not any(e["code"] not in BLM_CODES for e in ev)
    cell = {u: _Cell() for u in USES}
    # the printed vehicle map is the law's own list: where it names the same road or trail it beats the closed-road list and, for
    # motors, the trail data, which gives a season and "restricted all year" for one trail (0065, 12)
    beats = {"pr": "cl", "pt": "ft"}
    for e in sorted(ev, key=lambda e: e["code"] in beats):
        same = [printed.number(x["num"]) == printed.number(e["num"]) for x in ev if x["code"] == beats.get(e["code"])]
        wins = any(same) and all(same)
        for u, cal in e["ans"].items():
            cell[u].add(e.get("src") or e["code"], cal, wins)
        if "also" in e:
            code, extra = e["also"]
            for u, cal in extra.items():
                cell[u].add(code, cal)
    osm = str(row.get("src", "")).startswith("geofabrik")
    big = road and cls in ROAD_KIND
    town = road and cls in ("service", "minor") and not [e for e in ev if e["code"] != "ps"]
    if osm and not big:
        # OpenStreetMap calls many numbered forest and campground roads "private", a guess of its first road import. Where the
        # printed map names the road as open to the public, that word does not count; a motor tag of its own still does.
        tags = {**row, "access": None} if row.get("access") == "private" and any(e["code"] == "pr" for e in ev) else row
        for u, cal in osm_answers(tags, federal).items():
            if not (town and u in MOTOR and cal != "n"):
                cell[u].add("os", cal)
    note = []
    for r in ctx.rules["rules"]:
        if (big or town) and r.get("land"):
            continue
        if _match(r, row, road, ev, areas, boxes, ctx):
            for u, cal in r["use"].items():
                cell[u].add(r["src"], str(cal), r.get("mode") == "wins")
            if r.get("note"):
                note.append(r["note"])
    for x in {e.get("src") for e in ev if e["code"] == "pt"}:
        if n := ctx.rules["sources"].get(x, {}).get("trail_note"):
            note.append(n)
    if "wild" in kinds and not big:
        for u in [*MOTOR, "eb", "e2", "bike"]:
            cell[u].add("wa", "n")
    if road and _plates(cell, ctx.rules):
        note.append("platespark" if kinds.get("park") else "platesblm" if of_blm else "plates")
    if any(e.get("lim") for e in ev):
        note.append("blmwide")
    out = {}
    for u, c in cell.items():
        if c.said and (t := c.text()):
            out[f"u_{u}"] = t
    if out.get("u_e2") == out.get("u_eb"):
        out.pop("u_e2", None)                     # one row on the card when the classes agree
    listed = any(e["code"] in EVIDENCE and e["code"] not in ("rd", "ps") for e in ev)
    official = listed or (any(e["code"] == "rd" or e["code"] == "ps" and e.get("own") for e in ev) and not big)
    unit = kinds.get("park") or (kinds.get("unit") if "USFS" in land or official and not of_blm else None) or kinds.get("tribe") \
        or (kinds.get("blm") if "BLM" in land else None)
    use_line = not road or cls == "track" or official or (not big and any(k in out for k in ("u_car", "u_bike"))) or \
        (big and "u_car" in out)
    if not use_line:
        if town and out.get("u_car", "").startswith("n"):
            out = {"u_car": out["u_car"]}         # a private drive: the access tag says the rest
        else:
            out = {k: v for k, v in out.items() if big and unit and k in ("u_dog", "u_bike", "u_eb", "u_e2")}
    if unit and (out or road and cls == "track" or not road):
        out["u_unit"] = unit
        note += (ctx.rules["units"].get(unit) or {}).get("note", [])
    motor = _motor(cell, ctx.rules)
    if road and (cls == "track" or official or (big and "u_car" in out) or (cls == "minor" and "u_car" in out)):
        out["u_mot"] = motor or "?"
        park = "park" if kinds.get("park") else "fs" if official and not of_blm or "USFS" in land else "blm" if "BLM" in land and "blm" in ctx.rules["parking"] else None
        if park:
            out["u_park"] = park
        if not motor and not listed and ("USFS" in land or official):
            u = kinds.get("unit")
            note.insert(0, "shown" if any(e["code"] == "ps" for e in ev) else "noprint" if u in getattr(ctx, "printed", ()) else
                        (ctx.rules["units"].get(u) or {}).get("nomap") or ("nomap" if ctx.has_map(u) else "nodata"))      # a forest without a vehicle map has its own words
        elif not motor and "BLM" in land:
            note.insert(0, (ctx.rules["units"].get(unit) or {}).get("nolist", "blm"))      # an office with large open areas has its own words
        elif not motor and kinds.get("park"):
            note.insert(0, "park")
        if any(e["code"] in ("mv", "mt") for e in ev):
            if "u_eb" not in out:
                note.append("ebike")
            if out.get("u_ohv", "").startswith("y") and "u_car" not in out:
                note.append("ohvonly")
    elif not road and re.search("[yl]", motor.split("@")[0]):
        out["u_mot"] = motor
    if note and out:
        out["u_note"] = ",".join(dict.fromkeys(note))
    return out


def _plates(cell: dict, r: dict) -> bool:
    """A road open to cars only is a road for street-legal vehicles, and a motorcycle with plates is one: it follows the cars,
    unless a source other than the lists of off-road classes says no."""
    car, mc = cell["car"], cell["mc"]
    no = [s for s, c in mc.said if (c == NO).any()]
    if no and not set(no) - set(r.get("offroad_only") or []) and (open_ := (mc.a == NO) & np.isin(car.a, (ASK, SILENT))).any():
        mc.a = np.where(open_, ASK, mc.a)        # the rule bars off-road ones; whether one with plates may go is as open as it is for a car
        mc.said.append((no[0], mc.a.copy()))
    days = (car.a == YES) & (mc.a == NO)
    if not days.any() or set(no) - {"mv", "cf", "gc", "cl", "bl"} - set(r.get("offroad_only") or []) - {s["src"] for t in r.get("printed", []) for s in t["sheets"].values()}:
        return False
    src = max(car.said, key=lambda x: int(((x[1] == car.a) & days).sum()))[0]
    mc.a = np.where(mc.a == NO, car.a, mc.a)
    mc.said.append((src, mc.a.copy()))
    return True


def _motor(cell: dict, r: dict) -> str:
    """Line colour, a calendar: y a car may drive, l only smaller vehicles may (or the car is not known), n closed to every
    class, ? not known. '' = never known. "@xx" names a source with an end date: after it the line is not known."""
    a = np.array([cell[u].a for u in MOTOR])
    car = a[MOTOR.index("car")]
    any_yes = (a == YES).any(axis=0)
    ask = (a == ASK).any(axis=0) | (car == SILENT)          # cars not known: the road is not "closed"
    v = np.where(car == YES, YES, np.where(any_yes, LEASH, np.where(ask, ASK, NO)))
    cal = render(v.astype(np.int8))
    ends = {c for c, s in r["sources"].items() if s.get("end")}
    dated = sorted({s for u in MOTOR for s, c in cell[u].said if s in ends and ((c == cell[u].a) & (c != SILENT)).any()})
    return cal + ("@" + "!".join(dated) if cal and dated else "")


def _flag(texts: list[str | None]):
    """1 allowed on some day, 0 never allowed, None not known: the short foot/horse/bicycle/motor columns."""
    cal = [t.split("@")[0] for t in texts if t]
    if any(re.search(r"[yl]", c) for c in cal):
        return 1
    if cal and all(c == "n" for c in cal) and len(cal) == len(texts):
        return 0
    return None


# ------------------------------------------------------------------------------------------- table for the viewer
def table(ctx: Context, used: dict) -> dict:
    r = ctx.rules
    src = {}
    for u in used["units"]:                                    # the office lines and the notes name their source too
        used["src"].update(c for c in ("ph", (r["units"].get(u) or {}).get("src")) if c and u in r["units"])
    notes = {k: v if isinstance(v, dict) else {"text": v} for k, v in r["notes"].items() if k in used["notes"]}
    used["src"].update(v["src"] for v in notes.values() if v.get("src") and v["src"] != "unit")
    park = {k: v for k, v in r["parking"].items() if k in used["park"] or k == "hwy" and ctx.region in r["states"]["hwy"]}
    want = set(used["src"]) | {p["src"] for p in park.values()}
    for c, s in r["sources"].items():
        if c not in want:
            continue
        m = ctx.metas.get(s.get("data", ""), {})
        date = s.get("date") or m.get("data_last_edit") or m.get("retrieved")
        if s.get("data") == "osm":
            from . import osm
            date = osm.edition_date(ctx.region)
        src[c] = {k: str(v) for k, v in (("name", s["name"]), ("date", date), ("end", s.get("end")), ("url", s.get("url"))) if v}
    units = {}
    for u in sorted(x for x in used["units"] if x):
        units[u] = {**ctx.units.get(u, {}), **{k: v for k, v in (r["units"].get(u) or {}).items() if k not in ("note", "nolist")}}
    return {"sources": src, "units": units, "notes": notes,
            "parking": park, "cals": sorted(c for c in used["cals"] if c)}

