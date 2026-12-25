"""Lights, beacons and buoys the charts do not carry (decision 0057, plan step 4): NGA List of Lights Pub. 110 and the
aids in the OSM extract the pack already ships from.

    python -m gisnav.marine.lightlist build --region bahamas     # data/work/<region>/marine-lights/, copied into the pack at assemble
                                                                 # (gisnav.staged)

  marine-lights   z3-14 (overzoomed above)   source-layer lights_list: lights, beacons, buoys as points

Pub. 110 is a PDF of tables: number, name, position to 0.1 minute, characteristic, height, range, structure, remarks.
Two parses read it with nothing in common but the PDF: parse_boxes (word boxes, by column position; this one ships) and
parse_text (the text layout, by patterns). build() stops where they differ on a position, characteristic, height or
range.

Extinguished lights are left out ("Temporarily extinguished 1998": not lit since). Chart first: a list light the ENC
also carries is left to the ENC. A list light that OSM also carries is drawn once, at the OSM position (traced from
imagery or surveyed; the list rounds to 185 m), with the list's characteristic.

Matching (same light in two sources) never rests on distance alone, since range pairs and pier heads stand closer
together than the list's rounding: the international number (J 4634) where both give it; else within MATCH_M and the
same characteristic (class, group, colour) with no other candidate as good, or the same name. One light matches one.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import re
import subprocess
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from .. import paths
from . import symbols

LAYER = "marine-lights"
SOURCE_LAYER = "lights_list"
SOURCE_ID = "nga-pub110"
OSM_ID = "osm-aids"
REGIONS = {"bahamas": {"heading": "BAHAMA ISLANDS", "pages": (128, 137)}}
PDF = "Pub110bk-2024.pdf"
PDF_SHA256 = "7a8895e449341f119917f163378d5e9ededea4b243764610d97b90f65948af54"
EDITION = "2024, corrected to Notice to Mariners 47 of 23 November 2024"
YEAR = "2024"
ATTRIBUTION = "Lights: NGA List of Lights, Pub. 110 (2024); beacons, buoys and some positions (c) OpenStreetMap contributors (ODbL)"
MATCH_M = 600.0          # the list's rounding (131 m on the diagonal) and the ENC's older surveys; brackets a real pair
POS_NOTE = "to 0.1 minute (185 m)"
# A light whose number agrees but whose two positions lie over MATCH_M apart keeps the list's position, except these:
OSM_POSITION = {
    "11844": "osm-n1920837194",   # Freeport airport beacon: the list puts it 1.9 km off, outside the airfield
    # Pinder Point Range: the two OSM masts stand 1,158 m apart on 021.7 deg and are 161 and 266 ft high; the list says
    # 1,139 m, 021 deg 47', 161 and 266 ft, but its positions are 185 m apart, 0.8 and 1.8 km off
    "11880": "osm-n7081470761", "11884": "osm-n6564968917"}
# Left out after a look at the imagery (every light over 0.3 km from land, reef or a chart mark was looked at)
UNEXPLAINED = {"12128": "Bitter Guana Cay: its position is deep water 1.6 km off the cay, and the list names no structure"}
# Names the list's indents do not give in full
NAMES = {"11856": "Borco Oil Terminal, No 1 jetty, NW. head", "11868": "Freeport, channel entrance, W. side",
         "11872": "Freeport, channel entrance, E. side", "12002": "Site 1 aviation light", "12162": "Eleuthera, aviation light",
         "12086": "Nassau, W. breakwater, head", "12088": "Nassau, W. of town, Range, front",
         "12092": "Nassau, W. of town, Range, rear, 260 meters 151°36' from front", "12096": "Nassau, Government House",
         "12272": "Great Harbor, Harbor Point"}


# ---------------------------------------------------------------- parse 1: word boxes

COLS = [("no", 0), ("name", 103), ("pos", 200), ("char", 240), ("height", 308), ("range", 352), ("structure", 376),
        ("remarks", 470)]
WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
NO = re.compile(r"\d{5}(?:\.\d+)?")


def _lines(words, tol=2.0):
    """[(y, [(x, text)...])] from (x, y, text), top to bottom."""
    out = []
    for x, y, t in sorted(words, key=lambda w: (w[1], w[0])):
        if out and abs(y - out[-1][0]) <= tol:
            out[-1][1].append((x, t))
        else:
            out.append((y, [(x, t)]))
    return [(y, " ".join(t for _, t in sorted(ws))) for y, ws in out]


def parse_boxes(pdf: Path, pages: tuple[int, int], heading: str) -> list[dict]:
    """One dict per numbered entry of the section, from the words' boxes: each word goes to the column its left edge
    lies in and to the entry whose number stands at or above it."""
    txt = subprocess.run(["pdftotext", "-bbox", "-f", str(pages[0]), "-l", str(pages[1]), str(pdf), "-"],
                         capture_output=True, check=True, encoding="utf-8").stdout
    out = []
    for page in txt.split("<page ")[1:]:
        ws = [(float(a), float(b), html.unescape(t)) for a, b, _, _, t in WORD.findall(page)]
        # the section starts under its heading and ends at the next one (the last page also holds the Turks islands)
        heads = [(y, t) for y, t in _lines([w for w in ws if 200 < w[0] < 420]) if t.isupper() and re.search(r"\bISLANDS$", t)]
        top = next((y for y, t in heads if t == heading), None)
        if top is None:
            continue
        end = min((y for y, t in heads if y > top and t != heading), default=1e9)
        ws = [w for w in ws if top + 5 < w[1] < end - 3 and w[1] < 760]
        col = lambda x: [c for c, x0 in COLS if x >= x0][-1]                                      # noqa: E731
        nos = sorted((y, t) for x, y, t in ws if col(x) == "no" and NO.fullmatch(t))
        for k, (y0, no) in enumerate(nos):
            y1 = nos[k + 1][0] if k + 1 < len(nos) else 1e9
            mine = {c: _lines([w for w in ws if y0 - 3 <= w[1] < y1 - 3 and col(w[0]) == c]) for c, _ in COLS}
            name, last = [], y0 - 6
            for y, t in mine["name"]:
                if y - last > 9 or t.isupper() and t.endswith(":"):       # a gap: the next group's heading
                    break
                name.append(t)
                last = y
            j = " ".join(t for _, t in mine["no"][1:])
            pos = " ".join(t for _, t in mine["pos"])
            la = re.search(r"(\d+)° (\d+\.\d)´ N", pos)
            lo = re.search(r"(\d+)° (\d+\.\d)´ W", pos)
            ch = [t for _, t in mine["char"]]
            h = [t for _, t in mine["height"]]
            rng = [t for _, t in mine["range"]]
            out.append({"no": no, "intl": j, "raw_name": " ".join(name),
                        "lat": round(int(la[1]) + float(la[2]) / 60, 6), "lon": round(-int(lo[1]) - float(lo[2]) / 60, 6),
                        "char": ch[0], "period": _period(ch[1:]), "height_ft": _f(h[:1]), "height_m": _f(h[1:2]),
                        "range_nm": _f(rng[:1]), "char_more": " ".join(ch[1:]),
                        "structure": " ".join(t for _, t in mine["structure"]),
                        "remarks": " ".join(t for _, t in mine["remarks"])})
    return out


def _f(v) -> float | None:
    return float(v[0]) if v and re.fullmatch(r"[\d.]+", v[0]) else None


def _period(lines) -> float | None:
    for t in lines:
        m = re.match(r"period ([\d.]+)s", t)
        if m:
            return float(m[1])
    return None


# ---------------------------------------------------------------- parse 2: text layout (the check)

def parse_text(pdf: Path, heading: str) -> list[dict]:
    """The same entries from `pdftotext -layout` of the whole book, by patterns on each entry's first two lines."""
    txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, check=True, encoding="utf-8").stdout
    rows, on = [], False
    for ln in txt.replace("\f", "\n").split("\n"):
        s = ln.strip()
        if s.isupper() and s.endswith(" ISLANDS") and len(ln) - len(ln.lstrip()) > 40:
            if on and s != heading:
                break
            on = on or (s == heading)
        elif on:
            rows.append(ln)
    out, cur = [], None
    first = re.compile(r"^\s*(\d{5}(?:\.\d+)?)\s+(.*?)\s*(\d\d)° (\d\d\.\d)´ N ?(\S*)(.*)$")
    for ln in rows:
        m = first.match(ln)
        if m:
            tail = re.match(r"\s*(?:(\d+)(?=\s|$))?(?:\s+(\d+)(?=\s\s|\s*$))?", m[6])
            gap = len(m[6]) - len(m[6].lstrip())
            hgt, rng = tail[1], tail[2]
            # one number only: height stands within 27 characters of the characteristic's start, range beyond
            if hgt and not rng and gap + len(m[5]) > 29:
                hgt, rng = None, hgt
            cur = {"no": m[1], "lat": round(int(m[3]) + float(m[4]) / 60, 6), "char": m[5], "lon": None, "period": None,
                   "height_ft": float(hgt) if hgt else None, "range_nm": float(rng) if rng else None}
            out.append(cur)
            continue
        if cur is None:
            continue
        w = re.search(r"(\d\d)° (\d\d\.\d)´ W ?(.*)$", ln)
        if w and cur["lon"] is None:
            cur["lon"] = round(-int(w[1]) - float(w[2]) / 60, 6)
            p = re.match(r"period ([\d.]+)s", w[3])
            cur["period"] = float(p[1]) if p else None
    return out


COMPARE = ("lat", "lon", "char", "period", "height_ft", "range_nm")


def differences(a: list[dict], b: list[dict]) -> list[str]:
    A, B = {e["no"]: e for e in a}, {e["no"]: e for e in b}
    out = [f"{n}: in one parse only" for n in sorted(set(A) ^ set(B))]
    if len(A) != len(a) or len(B) != len(b):
        out.append("a number occurs twice")
    for n in sorted(set(A) & set(B)):
        out += [f"{n} {k}: {A[n][k]!r} / {B[n][k]!r}" for k in COMPARE if A[n][k] != B[n][k]]
    return out


# ---------------------------------------------------------------- meaning

COLOURS = {"W": 1, "R": 3, "G": 4, "Y": 6}


def characteristic(ch: str) -> dict:
    """'Fl.(2)W.' -> {"kind": "Fl", "group": "(2)", "colours": "W", "mult": ""}; '2F.R.(vert.)' -> mult '2'."""
    s = ch.replace(" ", "")
    m = re.fullmatch(r"(\d*)((?:Al\.)?(?:L\.)?(?:Fl|Iso|Oc|Mo|Q|F))\.?(\([^)]*\))?((?:[WRGY]\.)*)(\(vert\.\)|\(horiz\.\))?", s)
    if not m:
        raise ValueError(f"characteristic not read: {ch!r}")
    grp = m[3] or ""
    if grp in ("(vert.)", "(horiz.)"):
        grp = ""
    return {"mult": m[1], "kind": m[2].replace("L.Fl", "LFl"), "group": grp, "colours": m[4].replace(".", "")}


def label(e: dict) -> str:
    c = characteristic(e["char"])
    p = [("Aero " if e["aero"] else "") + c["mult"] + c["kind"] + c["group"], c["colours"]]
    if e["period"]:
        p.append(f"{e['period']:g}s")
    if e["height_ft"]:
        p.append(f"{e['height_ft']:g}ft")
    if e["range_nm"]:
        p.append(f"{e['range_nm']:g}M")
    return " ".join(x for x in p if x)


def structure(s: str) -> str:
    """'White metal tower, on piles; 36.' -> '..., 36 ft tall' (the list gives the structure's own height in feet)."""
    return re.sub(r"; ?(\d+)\.?$", r", \1 ft tall", s.strip()).rstrip(".")


CHILD = re.compile(r"(Rear|No\.? ?\d|[NSEW]{1,2}\. (?:side|breakwater)|AVIATION|aviation)")
PARENT_KM = 5.0          # a child stands this near its parent, else the dashes belong to another group


def finish(rows: list[dict]) -> list[dict]:
    """Full names (a range's rear light and numbered marks carry their parent's name), flags."""
    parent = {}
    out = []
    for e in rows:
        e = dict(e)
        raw = e["raw_name"].replace("AVIATION LIGHT", "aviation light").strip()
        lvl = len(raw) - len(raw.lstrip("-"))
        own = raw.lstrip("-").strip().rstrip(".")
        up = parent.get(lvl - 1) if lvl > 1 else None
        if own.startswith("Rear") and not (up and "Range" in up[0]):
            up = next((p for p in reversed(list(parent.values())) if "Range" in p[0]), None)
        if up and CHILD.match(own) and math.hypot((e["lat"] - up[1]) * 111, (e["lon"] - up[2]) * 101) < PARENT_KM:
            base = re.sub(r",? *(front|wharf|dock|head|no\.? ?\d+|[nsew]{1,2}\. (?:side|breakwater))(?=,|$| head)", "", up[0], flags=re.I)
            base = re.sub(r",? *head$", "", base)
            own = f"{base}, {'rear' + own[4:] if own.startswith('Rear') else own}"
        parent.pop(lvl, None)
        parent[lvl] = (own, e["lat"], e["lon"])
        e["name"] = NAMES.get(e["no"]) or re.sub(r"\s+", " ", own)
        e["extinguished"] = "extinguished" in e["remarks"].lower()
        e["aero"] = "aviation light" in raw.lower()
        out.append(e)
    return out


# ---------------------------------------------------------------- OSM aids

OSM_FILTER = ["nwr/seamark:type"]
OSM_COL = {"white": 1, "black": 2, "red": 3, "green": 4, "yellow": 6}
AID = {"beacon_lateral": ("beacon", "BCNLAT"), "beacon_cardinal": ("beacon", "BCNCAR"),
       "beacon_special_purpose": ("beacon", "BCNSPP"), "beacon_isolated_danger": ("beacon", "BCNISD"),
       "buoy_lateral": ("buoy", "BOYLAT"), "buoy_cardinal": ("buoy", "BOYCAR"), "buoy_safe_water": ("buoy", "BOYSAW"),
       "buoy_special_purpose": ("buoy", "BOYSPP"), "buoy_isolated_danger": ("buoy", "BOYISD")}
QUADRANT = {"north": 1, "east": 2, "south": 3, "west": 4}
CARDINAL_COLOURS = {"yellow;black": "south", "black;yellow": "north", "black;yellow;black": "east", "yellow;black;yellow": "west"}


def osm_aid(tags: dict) -> dict | None:
    """One OSM object -> light, beacon or buoy, or None. A light is an object with a light character; a lighthouse
    without one is a landmark whose light is not known to be lit, and is not drawn as a light."""
    st = tags.get("seamark:type", "")
    lt = lambda k: tags.get(f"seamark:light:{k}") or tags.get(f"seamark:light:1:{k}")              # noqa: E731
    cols = lambda v: [OSM_COL[c] for c in str(v or "").split(";") if c in OSM_COL]                 # noqa: E731
    name = tags.get("seamark:name") or tags.get("name") or ""
    ref = tags.get("seamark:light:reference") or ""
    m = re.match(r"J ?(\d+(?:\.\d+)?)", ref)
    n = re.search(r"NGA\D{0,14}(\d{5}(?:\.\d+)?)", f"{tags.get('source', '')} {tags.get('seamark:source', '')} {tags.get('seamark:description') or tags.get('description') or ''}")
    rough = re.search(r"approx|estimat", " ".join(tags.get(k, "") for k in ("note", "fixme")), re.I)
    base = {"name": name, "intl": f"J {m[1]}" if m else "", "no": n[1] if n else "", "pos": "OpenStreetMap" + (", approximate" if rough else "")}
    if lt("character") and not st.startswith("buoy"):
        grp = lt("group")
        return {**base, "aid": "light", "kind": lt("character"), "group": f"({grp})" if grp and grp != "1" else "",
                "colours": "".join({1: "W", 3: "R", 4: "G", 6: "Y"}[c] for c in cols(lt("colour")) if c in (1, 3, 4, 6)),
                "period": symbols.num(lt("period")), "height_m": symbols.num(lt("height")), "range_nm": symbols.num(lt("range")),
                "icon": symbols.light_icon(cols(lt("colour"))), "aero": lt("category") == "aero"}
    if st in AID:
        aid, cls = AID[st]
        col = tags.get(f"seamark:{st}:colour")
        q = tags.get(f"seamark:{st}:category") or CARDINAL_COLOURS.get(col or "")
        if cls in ("BCNCAR", "BOYCAR") and q not in QUADRANT:
            return None                                   # a cardinal mark without its quadrant would mislead
        shp = {"conical": 1, "can": 2, "spherical": 3, "pillar": 4, "spar": 5}.get(tags.get(f"seamark:{st}:shape"))
        return {**base, "aid": aid, "icon": symbols.buoy_icon(cls, cols(col), shp, QUADRANT.get(q or "")),
                "colour_words": (col or "").replace(";", ", "),
                "lit": " ".join(x for x in (lt("character"), "".join(c[0].upper() for c in (lt("colour") or "").split(";") if c),
                                            f"{lt('period')}s" if lt("period") else "") if x) if lt("character") else None}
    return None


def osm_aids(pbf: Path, workdir: Path, bbox) -> gpd.GeoDataFrame:
    import osmium
    f = workdir / "osm-seamarks.osm.pbf"
    if not f.exists() or f.stat().st_mtime < pbf.stat().st_mtime:
        subprocess.run(["osmium", "tags-filter", "--overwrite", "-o", str(f), str(pbf), *OSM_FILTER], check=True)
    rows, geoms, box = [], [], shapely.box(*bbox)
    wkb = osmium.geom.WKBFactory()
    for o in osmium.FileProcessor(str(f)).with_locations().with_areas().with_filter(osmium.filter.EmptyTagFilter()):
        rec = osm_aid({t.k: t.v for t in o.tags})
        if rec is None:
            continue
        if o.is_node():
            oid, g = f"osm-n{o.id}", shapely.Point(o.location.lon, o.location.lat)
        elif o.is_area():
            oid, g = f"osm-{'w' if o.from_way() else 'r'}{o.orig_id()}", shapely.from_wkb(wkb.create_multipolygon(o)).centroid
        else:
            continue
        if g.within(box):
            rows.append({"osm_id": oid, **rec})
            geoms.append(g)
    return gpd.GeoDataFrame(rows, geometry=geoms, crs=4326)


# ---------------------------------------------------------------- matching

STOP = {"light", "lighthouse", "aviation", "the", "of", "great", "bahama", "bank", "cay", "island", "point", "end", "head",
        "north", "south", "east", "west", "range", "front", "rear", "tower", "harbour", "harbor", "rock", "site"}


def words(name: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", (name or "").lower().replace("'", ""))} - STOP


def same_name(a: str, b: str) -> bool:
    x, y = words(a), words(b)
    if x or y:
        return bool(x & y)
    full = lambda s: set(re.findall(r"[a-z]{3,}", (s or "").lower())) - {"light", "lighthouse", "the", "great", "bahama", "bank"}   # noqa: E731
    return bool(full(a)) and full(a) == full(b)          # e.g. "North Rock", all of it common words


def same_character(a: dict, b: dict) -> bool:
    """Class and colour equal, and the period where both give one (0.5 s)."""
    ka, kb = (x["kind"].replace("Al.", "Al").replace("AlFl", "Al") for x in (a, b))
    if ka != kb or (a["colours"] and b["colours"] and set(a["colours"]) != set(b["colours"])):
        return False
    return not (a.get("period") and b.get("period") and abs(a["period"] - b["period"]) > .5)


def match(a: gpd.GeoDataFrame, b: gpd.GeoDataFrame, crs) -> tuple[dict[int, tuple[int, str, float]], list[dict]]:
    """{row of a: (row of b, why, metres)}, one to one, and the pairs within MATCH_M that were left apart."""
    A, B = a.to_crs(crs).geometry.values, b.to_crs(crs).geometry.values
    cand, apart = [], []
    for i in range(len(a)):
        d = shapely.distance(A[i], B) if len(b) else []
        for j in range(len(b)):
            ra, rb = a.iloc[i], b.iloc[j]
            ref = bool(ra["intl"]) and ra["intl"] == rb["intl"] or bool(ra["no"]) and ra["no"] == rb["no"]
            if d[j] > (5000 if ref else MATCH_M):
                continue
            nm, ch = same_name(ra["name"], rb["name"]), same_character(ra, rb)
            rough = "approximate" in f"{ra.get('pos')} {rb.get('pos')}"      # an estimated OSM position: any other first
            if ref:
                cand.append((3 if rough else 0, d[j], i, j, "number"))
            elif ra["intl"] and rb["intl"]:
                continue                                   # two different international numbers: two lights
            elif nm and ch:
                cand.append((1, d[j], i, j, "name and characteristic"))
            elif ch:
                cand.append((2, d[j], i, j, "characteristic"))
            else:
                apart.append({"a": ra["name"], "b": rb["name"], "m": round(float(d[j])), "name": nm, "a_char": ra["kind"] + ra["colours"],
                              "b_char": rb["kind"] + rb["colours"]})
    used_a, used_b, out = {}, set(), {}
    for _, dist, i, j, why in sorted(cand):
        if i in used_a or j in used_b:
            continue
        used_a[i] = j
        used_b.add(j)
        out[i] = (j, why, round(float(dist)))
    return out, apart


# ---------------------------------------------------------------- build

def enc_lights(full_gpkg: Path) -> gpd.GeoDataFrame:
    import pyogrio
    g = pyogrio.read_dataframe(full_gpkg, layer="lights")
    names = []
    if "bcnspp" in set(pyogrio.list_layers(full_gpkg)[:, 0]):   # a light's name stands on the beacon it sits on
        bcn = pyogrio.read_dataframe(full_gpkg, layer="bcnspp", columns=["objnam"])
        for p in g.geometry:
            near = np.flatnonzero(shapely.distance(bcn.geometry.values, p) < 2e-5)      # degrees, about 2 m
            names.append(bcn["objnam"].iloc[near[0]] if len(near) else "")
    else:
        names = [""] * len(g)
    out = gpd.GeoDataFrame({
        "no": "", "name": [o or n for o, n in zip(g["objnam"].fillna(""), names)], "intl": "",
        "kind": [symbols.LITCHR.get(int(v), "") if symbols.num(v) is not None else "" for v in g["litchr"]],
        "colours": ["".join(symbols.COLOUR.get(c, "") for c in symbols.codes(v)) for v in g["colour"]],
        "period": [symbols.num(v) for v in g["sigper"]], "label": g["label"]}, geometry=g.geometry.values, crs=4326)
    return out


def read_list(region_id: str, pdf: Path | None = None) -> tuple[list[dict], list[dict]]:
    """(entries, differences between the two parses)."""
    import hashlib
    cfg = REGIONS[region_id]
    pdf = pdf or paths.raw(SOURCE_ID) / PDF
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != PDF_SHA256:
        raise RuntimeError(f"{pdf}: not the {YEAR} edition this parser was checked on (docs/sources/nga-pub110.md)")
    a = parse_boxes(pdf, cfg["pages"], cfg["heading"])
    return finish(a), differences(a, parse_text(pdf, cfg["heading"]))


def crs_xy(crs):
    from pyproj import Transformer
    t = Transformer.from_crs(4326, crs, always_xy=True)
    return lambda p: t.transform(p.x, p.y)


REAR = re.compile(r"[Rr]ear, (\d+) meters (\d+)°(?:(\d+)')? from front")


def rear_position(r, front: dict | None):
    """A range's rear light from its front one, by the list's own distance and bearing: finer than the 0.1 minute both are
    printed to, and the pair then stands in line. None where that does not agree with the printed position."""
    m = REAR.search(r["name"])
    if not m or front is None or not front["name"].endswith("Range, front"):
        return None
    a, d, f = math.radians(int(m[2]) + int(m[3] or 0) / 60), float(m[1]), front["geometry"]
    p = shapely.Point(f.x + d * math.sin(a) / (111320 * math.cos(math.radians(f.y))), f.y + d * math.cos(a) / 110800)
    off = math.hypot((p.x - r.geometry.x) * 111320 * math.cos(math.radians(f.y)), (p.y - r.geometry.y) * 110800)
    return p if off < 262 else None                       # both printed positions at their rounding's diagonal (131 m)


def combine(entries: list[dict], enc: gpd.GeoDataFrame, osm: gpd.GeoDataFrame, crs, osm_date: str | None = None) -> tuple[gpd.GeoDataFrame, dict]:
    """The layer's rows and what became of every entry."""
    lit = [e for e in entries if not e["extinguished"] and e["no"] not in UNEXPLAINED]
    rows = []
    for e in lit:
        c = characteristic(e["char"])
        rows.append({**e, "aid": "light", "kind": c["kind"], "group": c["group"], "colours": c["colours"], "label": label(e)})
    L = gpd.GeoDataFrame(rows, geometry=gpd.points_from_xy([r["lon"] for r in rows], [r["lat"] for r in rows]), crs=4326)
    to_enc, apart_enc = match(L, enc, crs)
    ol = osm[osm["aid"] == "light"].reset_index(drop=True)
    ol = ol.assign(kind=ol["kind"].fillna(""), colours=ol["colours"].fillna(""))
    to_osm, apart_osm = match(L, ol, crs)
    m = crs_xy(crs)
    for i, no in enumerate(L["no"]):                      # pairs settled by hand (OSM_POSITION)
        for j in np.flatnonzero(ol["osm_id"] == OSM_POSITION.get(no)):
            to_osm[i] = (int(j), "looked at", round(math.dist(m(L.geometry.iloc[i]), m(ol.geometry.iloc[j]))))
    out = []
    for i, r in L.iterrows():
        if i in to_enc:
            continue
        o = to_osm.get(i)
        if o and o[2] > MATCH_M and r["no"] not in OSM_POSITION:
            o = None
        g = ol.geometry.iloc[o[0]] if o else rear_position(r, out[-1] if out else None) or r.geometry
        out.append({"aid": "light", "icon": symbols.light_icon([COLOURS[x] for x in r["colours"]]), "label": r["label"], "name": r["name"],
                    "no": r["no"], "intl": r["intl"], "height_ft": r["height_ft"], "height_m": r["height_m"], "range_nm": r["range_nm"],
                    "structure": structure(r["structure"]) or None, "remarks": r["remarks"] or None, "src": SOURCE_ID, "src_date": YEAR,
                    "osm_id": ol["osm_id"].iloc[o[0]] if o else None, "pos": ol["pos"].iloc[o[0]] if o else POS_NOTE, "geometry": g})
    # an OSM light the list or the chart already has (a second OSM object for it too), or that the list says is out or
    # no longer carries, is not drawn
    every = gpd.GeoDataFrame([{**e, **{k: characteristic(e["char"])[k] for k in ("kind", "colours")}} for e in entries],
                             geometry=[shapely.Point(e["lon"], e["lat"]) for e in entries], crs=4326)
    have = {e["intl"] for e in entries}
    taken = {j for j, _, _ in to_osm.values()}

    def why_not(k):
        if k in taken:
            return "list"
        one = ol.iloc[[k]]
        hit, _ = match(one, every, crs)
        if hit:
            return "extinguished in the list" if every["extinguished"].iloc[hit[0][0]] else "second OSM object of a listed light"
        if match(one, enc, crs)[0]:
            return "chart"
        return "number no longer in the list" if ol["intl"].iloc[k] and ol["intl"].iloc[k] not in have else None
    dropped = []
    for j, r in osm.reset_index(drop=True).iterrows():
        if r["aid"] == "light":
            k = int((osm["aid"].reset_index(drop=True)[:j] == "light").sum())
            why = why_not(k)
            if why:
                if why != "list":
                    dropped.append({"osm_id": r["osm_id"], "name": r["name"], "why": why})
                continue
            h = r["height_m"]
            e = {"char": "", "aero": bool(r["aero"]), "period": r["period"]}
            lab = " ".join(x for x in (("Aero " if e["aero"] else "") + str(r["kind"]) + str(r["group"] or ""), str(r["colours"] or ""),
                                       f"{r['period']:g}s" if symbols.num(r["period"]) else "", f"{h / .3048:.0f}ft" if symbols.num(h) else "",
                                       f"{r['range_nm']:g}M" if symbols.num(r["range_nm"]) else "") if x)
            out.append({"aid": "light", "icon": r["icon"], "label": lab, "name": r["name"] or None, "intl": r["intl"] or None,
                        "height_m": symbols.num(h), "height_ft": round(h / .3048) if symbols.num(h) else None, "range_nm": symbols.num(r["range_nm"]),
                        "src": OSM_ID, "src_date": osm_date, "osm_id": r["osm_id"], "pos": r["pos"], "geometry": r.geometry})
        else:
            out.append({"aid": r["aid"], "icon": r["icon"], "label": r.get("lit") if isinstance(r.get("lit"), str) else None, "name": r["name"] or None, "structure": r.get("colour_words") or None,
                        "src": OSM_ID, "src_date": osm_date, "osm_id": r["osm_id"], "pos": r["pos"], "geometry": r.geometry})
    g = gpd.GeoDataFrame(out, crs=4326)
    g["pa"] = (g["pos"] != "OpenStreetMap").astype(int)   # position approximate: the label says so
    rep = {"entries": len(entries), "extinguished": sum(e["extinguished"] for e in entries), "lit": len(lit), "unexplained": UNEXPLAINED, "on_chart": len(to_enc),
           "at_osm_position": int(((g["src"] == SOURCE_ID) & g["osm_id"].notna()).sum()), "from_list": int((g["src"] == SOURCE_ID).sum()), "osm_lights": int(((g["src"] == OSM_ID) & (g["aid"] == "light")).sum()),
           "beacons": int((g["aid"] == "beacon").sum()), "buoys": int((g["aid"] == "buoy").sum()),
           "chart_matches": [{"no": L["no"].iloc[i], "name": L["name"].iloc[i], "list": L["label"].iloc[i], "enc": enc["label"].iloc[j], "enc_name": enc["name"].iloc[j], "why": w, "m": m}
                             for i, (j, w, m) in to_enc.items()],
           "osm_matches": [{"no": L["no"].iloc[i], "name": L["name"].iloc[i], "list": L["label"].iloc[i], "osm": f"{ol['kind'].iloc[j]} {ol['colours'].iloc[j]}", "osm_name": ol["name"].iloc[j], "why": w, "m": m}
                           for i, (j, w, m) in to_osm.items()],
           "near_but_apart": apart_enc + apart_osm, "osm_dropped": dropped}
    return g, rep


def source_entries(osm_edition: str | None) -> list[dict]:
    return [{"id": SOURCE_ID, "name": "NGA List of Lights, Radio Aids and Fog Signals, Pub. 110", "url": "https://msi.nga.mil/Publications/NGALOL",
             "licence": "US Government work, no copyright claimed under Title 17 U.S.C.", "edition": EDITION, "edition_date": "2024-11-23",
             "retrieved": "2026-12-25"},
            {"id": OSM_ID, "name": "OpenStreetMap lights, beacons and buoys (seamark:type) via Geofabrik", "url": "https://download.geofabrik.de/",
             "licence": "ODbL 1.0, (c) OpenStreetMap contributors", "edition": f"Geofabrik extract {osm_edition}", "edition_date": osm_edition,
             "retrieved": osm_edition or dt.date.today().isoformat()}]


def workdir(region_id: str) -> Path:
    return paths.work(region_id, "marine-lights")


def build(region_id: str, log=print) -> dict:
    import pyogrio

    from .. import regions
    from ..land.osm import edition_date, region_extract
    from . import bands, tiles
    t0 = time.time()
    r = regions.get(region_id)
    d = workdir(region_id)
    entries, diff = read_list(region_id)
    if diff:
        raise RuntimeError("the two parses differ:\n  " + "\n  ".join(diff))
    osm = osm_aids(region_extract(region_id), d, r.box.bbox)
    g, rep = combine(entries, enc_lights(paths.work(region_id, "marine") / "marine-full.gpkg"), osm, r.rules["metric_crs"], edition_date(region_id))
    for f in ("lights.gpkg", "tiling.gpkg"):
        (d / f).unlink(missing_ok=True)
    pyogrio.write_dataframe(g, d / "lights.gpkg", layer="lights")
    pyogrio.write_dataframe(g, d / "tiling.gpkg", layer="lights__all")
    cfg = bands.config()
    out = d / f"{LAYER}.pmtiles"
    tiles.write_pmtiles(d / "tiling.gpkg", {"lights__all": {"target_name": SOURCE_LAYER, "minzoom": cfg["tile_minzoom"], "maxzoom": cfg["tile_maxzoom"]}},
                        out, name=LAYER, description=ATTRIBUTION)
    rep.update(bytes=out.stat().st_size, seconds=round(time.time() - t0, 1), parses_differ=diff)
    part = {"layers": [{"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": cfg["tile_minzoom"],
                        "maxzoom": cfg["tile_maxzoom"], "bounds": [round(float(v), 6) for v in g.total_bounds], "sources": [SOURCE_ID, OSM_ID],
                        "vector_layers": [SOURCE_LAYER],
                        "description": "Lights, beacons and buoys the charts do not carry (decision 0057). Display only.",
                        "notes": f"{rep['from_list']} lights from the list ({rep['extinguished']} marked extinguished left out, {rep['on_chart']} left to the "
                                 f"chart, {rep['at_osm_position']} at their OSM position), {rep['osm_lights']} OSM lights, {rep['beacons']} beacons, "
                                 f"{rep['buoys']} buoys; list positions {POS_NOTE}"}], "sources": source_entries(edition_date(region_id))}
    (d / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    (d / "build-report.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    log(f"  {LAYER}: " + json.dumps({k: v for k, v in rep.items() if not isinstance(v, list)}))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.marine.lightlist")
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--region", default="bahamas", choices=sorted(REGIONS))
    build(ap.parse_args(argv).region)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
