"""Printed vehicle maps (MVUM) read into the land-use answers, where the national vehicle map data holds nothing (#1184).

Input: the tables of a printed map as text (config/landuse.yaml `printed`: file, districts, the source of each sheet) and the
Forest Service road, closed-road and trail lines. A printed line speaks for a route by its number, from milepost to milepost.
Output: records with a shape, like any other evidence of landuse.py: "pr" roads, "pt" trails, "ps" a road the map draws without dates.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import shapely.ops

MILE_M = 1609.344
SNAP_MI = 0.05       # a printed milepost this near the end of a drawn piece is that end
# section of the table -> (family, motor classes it opens). The rest of the motor classes are closed there: the map is the
# law's list of what is open. T50: "ONLY open to OHVs and MOTORCYCLES" under 50 inches (blanket statement of the sheets).
OPEN = {"HL": ("road", ("car",)), "ALL": ("road", ("car", "ohv", "atv", "mc")), "T50": ("trail", ("atv", "mc")), "MC": ("trail", ("mc",))}
MOTOR = ("car", "ohv", "atv", "mc")


def number(v) -> str:
    """Route number for comparing: the print has 291C, the data 291-C, OpenStreetMap FS 291C."""
    t = re.sub(r"^(NFSR|NFR|NFS|NFD|FSR|FS|FR|NF|TR)\s*", "", str(v or "").strip().upper())
    return t.replace("-", "").replace(" ", "")


GENERIC = set("ROAD ROADS RD TRAIL TRAILHEAD CREEK CR LAKE FORK MOUNTAIN SPUR CAMP CAMPGROUND ACCESS THE NORTH SOUTH EAST WEST UPPER LOWER FS NF NFS JEEP".split())


def words(name) -> set[str]:
    """The words of a name that say something. A bare number ("Fs 291B") is no name."""
    t = "" if name is None or name != name else str(name).upper()
    return {w for w in re.findall(r"[A-Z0-9]+", t) if not re.search(r"\d", w)} - GENERIC


def same_name(a, b) -> bool:
    """Ramshorn Lake = RAMSHORN LAKE; Boone Peak Driveway Trail is not LAKE FORK."""
    return bool(words(a) & words(b))


def season(dates: str) -> str:
    """"Year-round" -> "y"; "05/01 - 12/01" -> "y0501-1201,n". With a remark behind it (some weekdays only) the days are "ask"."""
    if re.fullmatch(r"\s*year-?\s?round\s*", dates, re.I):
        return "y"
    parts = re.findall(r"(\d?\d)/(\d\d)\s*-\s*(\d?\d)/(\d\d)", dates)
    if not parts:
        raise ValueError(f"printed dates {dates!r}")
    rest = re.sub(r"\d?\d/\d\d\s*-\s*\d?\d/\d\d", "", dates).strip(" ;,")
    return ",".join([f"{'?' if rest else 'y'}{int(a):02d}{b}-{int(c):02d}{d}" for a, b, c, d in parts] + ["n"])


def family(row: dict) -> str:
    """Roads and trails have their own numbers (road 610 Horse Butte, trail 610 Lower Buck Ridge). "Trails and Gated Roads":
    a gated road stands in the trail table by its road number and name."""
    return "trail" if OPEN[row["section"].removesuffix("S")][0] == "trail" and not re.search(r"\bRoad$", row["name"]) else "road"


def answers(rows: list[dict], ebikes: bool) -> dict[str, str]:
    """What the printed lines of one sheet say together about one stretch. A line opens its classes on its days, so two lines
    add up (Mica Creek Road: under 50 inches from 16 June, all vehicles from 16 July). Two dates for cars: the shorter."""
    from .landuse import NO, YES, parse, render
    cal = [(OPEN[r["section"].removesuffix("S")][1], parse(season(r["dates"]))) for r in rows]
    out = {}
    for u in MOTOR:
        c = [a for opened, a in cal if u in opened]
        out[u] = render((np.minimum if u == "car" else np.maximum).reduce(c)) if c else "n"
    if ebikes:                       # e-bike box of the Gallatin/Madison map: classes 1 to 3 on every motor road and motor trail
        out["eb"] = out["e2"] = render(np.maximum.reduce([a for _, a in cal]))
    assert all(out.values()) and NO < YES
    return out


def read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader((x for x in f if not x.startswith("#")), delimiter="\t"))


def _stretches(rows: list[dict], bmp: float, miles: float) -> list[tuple[float, float, list[dict]]]:
    """A drawn piece from milepost `bmp`, cut where the printed lines begin or end: (from, to, lines that cover it)."""
    end = bmp + miles
    tol = SNAP_MI + 0.03 * miles         # drawn and measured lengths differ by a few per cent
    snap = lambda x: bmp if abs(x - bmp) < SNAP_MI else end if abs(x - end) < tol else x
    span = [(snap(float(r["from"])), snap(float(r["to"])), r) for r in rows]
    at = sorted({bmp, end} | {x for a, b, _ in span for x in (a, b) if bmp < x < end})
    out = []
    for a, b in zip(at, at[1:]):
        hit = [r for x, y, r in span if x <= (a + b) / 2 <= y]
        if hit:
            out.append((a, b, hit))
    return out


def records(table: dict, rows: list[dict], lines: dict[str, gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    """One record per printed sheet and drawn stretch. `lines`: "road" and "trail" -> num, name, bmp, geometry in metres (and key,
    where the print has another number), already cut down to the districts of the map. A stretch the tables leave out gets no record."""
    out = []
    want: dict[tuple, list[dict]] = {}
    for r in rows:
        want.setdefault((r["sheet"], family(r), number(r["number"])), []).append(r)
    by = {fam: dict(tuple(g.groupby(g["key"] if "key" in g else g["num"].map(number)))) for fam, g in lines.items() if len(g)}
    for (code, fam, num), rs in want.items():
        sheet = table["sheets"][code]
        for _, p in by.get(fam, {}).get(num, lines[fam].iloc[:0]).iterrows() if fam in lines else ():
            if fam == "trail" and not same_name(rs[0]["name"], p["name"]):
                continue                 # every ranger district counts its trails from 1: the number alone is not enough
            line = shapely.line_merge(p.geometry) if p.geometry.geom_type != "LineString" else p.geometry
            miles = line.length / MILE_M
            for a, b, hit in _stretches(rs, float(p["bmp"]), miles):
                part = line
                if line.geom_type == "LineString":
                    part = shapely.ops.substring(line, (a - p["bmp"]) / miles, (b - p["bmp"]) / miles, normalized=True)
                elif b - a < 0.8 * miles:
                    continue             # a loop in several parts has no mileposts along it: all or nothing
                out.append({"code": "pr" if fam == "road" else "pt", "src": sheet["src"], "num": p["num"], "drawn": p["name"], "own": bool(p.get("own", False)),
                            "name": hit[0]["name"], "from": a, "to": b, "ans": answers(hit, bool(sheet.get("ebikes"))), "geometry": part})
    return gpd.GeoDataFrame(out, columns=["code", "src", "num", "drawn", "own", "name", "from", "to", "ans", "geometry"], geometry="geometry", crs=5070)


def load(tables: list[dict], base: Path, read_layer, districts: gpd.GeoDataFrame | None) -> tuple[gpd.GeoDataFrame, set[str]]:
    """All printed maps whose districts lie in the region: (records, district codes they cover)."""
    out, codes = [], set()
    if districts is None or districts.empty:
        return records({"sheets": {}}, [], {}), codes
    for t in tables:
        code = districts["districtorgcode"].astype(str)
        if not code.isin(t["districts"]).any():
            continue
        codes |= set(code) & set(t["districts"])
        d = districts[code.isin([*t["districts"], *t.get("around", [])])]
        area = shapely.union_all(d.to_crs(5070).geometry.make_valid().values)
        lines = {}
        for fam, layers in (("road", (("usfs-edw/roads", "id", "name"), ("usfs-edw/roads_closed", "id", "name"))),
                            ("trail", (("usfs-edw/trails", "trail_no", "trail_name"),))):
            gs = []
            for key, num, name in layers:
                g = read_layer(key)
                if g is not None and not g.empty:
                    g = g.to_crs(5070)
                    g = g[g.geometry.interpolate(0.5, normalized=True).within(area.buffer(200))]
                    gs.append(gpd.GeoDataFrame({"num": g[num], "name": g[name], "bmp": pd.to_numeric(g["bmp"], errors="coerce").fillna(0), "own": False},
                                               geometry=g.geometry, crs=5070))
            lines[fam] = pd.concat(gs, ignore_index=True) if gs else gpd.GeoDataFrame({"num": [], "name": [], "bmp": [], "own": []}, geometry=[], crs=5070)
        rename = {number(b): number(a) for a, b in t.get("number_in_data", {}).items()}
        key = lines["road"]["num"].map(number).map(lambda k: rename.get(k, k))
        lines["road"] = lines["road"].assign(key=key)[~key.isin([number(n) for n in t.get("other_road", [])])]
        off = drawn = None
        if t.get("shapes"):              # from the map's drawing: roads the data lacks, roads without dates, stretches the map does not draw
            g = gpd.GeoDataFrame.from_features(json.loads((base / t["shapes"]).read_text(encoding="utf-8"))["features"],
                                               columns=["kind", "num", "name", "bmp", "geometry"], crs=4326).to_crs(5070)
            g = g[g.intersects(area)]
            for fam in lines:
                own = g[g["kind"] == fam]
                lines[fam]["key"] = lines[fam]["key"] if fam == "road" else lines[fam]["num"].map(number)
                if len(own):
                    lines[fam] = pd.concat([lines[fam], own.assign(key=own["num"].map(number), own=True)[["num", "name", "bmp", "own", "key", "geometry"]]], ignore_index=True)
            drawn = g[g["kind"].isin(["shown", "public"])]
            off = shapely.union_all(g.geometry[g["kind"] == "not drawn"].buffer(8).values)
        got = records(t, read(base / t["file"]), lines)
        if off is not None and not off.is_empty and len(got):
            road = (got["code"] == "pr") & got.intersects(off)
            got.loc[road, "geometry"] = got.geometry[road].difference(off)
            got = got[got.length > 15]
        out.append(got)
        # drawn on the map, but its tables give no dates that fit; and a road of ours where the map draws a motor trail
        # (own: a forest road by the map's symbol; not own: a grey public road or a trail, which makes no street a forest road)
        seen = [*(zip(drawn.geometry, drawn["kind"] == "shown") if drawn is not None else []), *((q, False) for q in got.geometry[got["code"] == "pt"])]
        if seen:
            out.append(gpd.GeoDataFrame([{"code": "ps", "src": None, "num": None, "drawn": None, "own": bool(own), "name": None, "from": 0.0, "to": 0.0,
                                          "ans": {}, "geometry": q} for q, own in seen], geometry="geometry", crs=5070))
    return (pd.concat(out, ignore_index=True) if out else records({"sheets": {}}, [], {})), codes
