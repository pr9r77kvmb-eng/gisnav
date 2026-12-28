"""Whose land, may I enter, may I camp; and what is closed for wildlife today (decision 0066, docs/land-schema.md "Land rules").

Input: `protected` (PAD-US, reservations), ranger districts, wilderness, closure outlines of the parks and of fire closures on forest land, and the written rules of
config/landrules.yaml. Output: two polygon source-layers and the table for the viewer's card.

`land_units` covers the region's box without overlaps: every place has one entry of the rules file (`k`), an office (`unit`), and
where needed an overlay (`over`: a wilderness) and a second record (`also`: two sources name two managers; the entry shown is the
stricter one, the order of `match`). Land nobody records as public is an area of its own (class `private`), so the map can say so.
`closures` holds outlines with a calendar each; the style draws a closure only on the days it is in force.

A region the rules file does not name, and that has no file of its own (config/landrules-<region>.yaml), gets neither layer: its pack
stays as it was.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from functools import lru_cache

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import yaml

from .. import landpolymask, paths, regions
from . import agency
from .common import area_minzoom

M_CRS = 5070
RULES_PATH = paths.REPO / "src" / "gisnav" / "config" / "landrules.yaml"
OUTLINES = RULES_PATH.with_name("landrules_outlines.geojson")
SLIVER_M = 20.0          # two outlines of one line lie apart by less than twice this: no land of its own
SMALL_M2 = 5000.0        # smaller pieces are drawing errors
ALSO_M2 = 40_000.0       # a second record on less than this is a difference of drawing
NEAR_DISTRICT_M = 2000.0
LAKE_M2 = 250_000.0      # a lake from this size on is not "private land" (`dry`)
DETAIL_N = 40_000        # an outline with more corners than this (a river's edge, mangroves) is drawn to 1 m: the overlays take minutes otherwise
DETAIL_M = 1.0
MANY_N = 1_800           # from this many records of public land on (a coast of islands) a group is cut by its neighbours only
NONE_STATED = "none stated"


SHARED = ("preserve", "local", "other")      # entries of the first file that hold anywhere


@lru_cache(maxsize=8)
def rules(region: str | None = None) -> dict:
    """The rules of one region. landrules.yaml holds the first region and what is common: sources, the words of the card, the entries
    of SHARED. A region's own file landrules-<region>.yaml brings the rest and never takes a rule of another region by accident."""
    base = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))
    f = RULES_PATH.with_name(f"landrules-{region}.yaml")
    if region is None or region in base["regions"] or not f.exists():
        return base
    own = yaml.safe_load(f.read_text(encoding="utf-8"))
    return {"regions": [region], "sources": {**base["sources"], **own["sources"]}, "labels": {**base["labels"], **(own.get("labels") or {})}, "also": base["also"],
            "records": own.get("records") or [], "match": own["match"], "districts": own.get("districts") or {}, "units": own["units"],
            "overlays": own.get("overlays") or {}, "closures": own.get("closures") or {},
            "dry": own.get("dry"), "abroad": own.get("abroad"), "no_district": own.get("no_district"),
            "entries": {**{k: base["entries"][k] for k in SHARED}, **own["entries"]}}


def entries(r: dict | None = None) -> dict[str, dict]:
    """The entries with their `like` filled in: rows of the parent count unless the entry has its own."""
    r = r or rules()
    out: dict[str, dict] = {}

    def full(k):
        if k in out:
            return out[k]
        e = r["entries"][k]
        base = full(e["like"]) if "like" in e else {}
        out[k] = {**base, **{x: v for x, v in e.items() if x not in ("rows", "like")},
                  "rows": {**base.get("rows", {}), **e.get("rows", {})}}
        return out[k]
    for k in r["entries"]:
        full(k)
    return out


GRID_M = 0.01            # overlays snap to this: shared borders of different sources meet without cracks


def _and(a, b):
    """The common area, polygons only."""
    return _polys(shapely.intersection(a, b, grid_size=GRID_M), 0)


def _minus(a, b):
    return _polys(shapely.difference(a, b, grid_size=GRID_M), 0)


def _or(a, b):
    return _polys(shapely.union(a, b, grid_size=GRID_M), 0)


def _all(geoms: list):
    return _polys(shapely.union_all(geoms, grid_size=GRID_M), 0)


def _open(geom, w: float = SLIVER_M):
    """Without the parts narrower than 2 w; corners stay square."""
    if geom.is_empty:
        return geom
    g = shapely.buffer(shapely.buffer(geom, -w, join_style="mitre", mitre_limit=2), w, join_style="mitre", mitre_limit=2)
    return _polys(_and(g, geom))


def _polys(geom, small: float = SMALL_M2):
    p = [q for q in shapely.get_parts(shapely.make_valid(geom)) if q.geom_type in ("Polygon", "MultiPolygon", "GeometryCollection")]
    p = [q for r in p for q in shapely.get_parts(r) if q.geom_type == "Polygon" and q.area > small]
    return shapely.multipolygons(p) if p else shapely.Polygon()


def _match(m: dict, r: dict) -> bool:
    for f, want in m.items():
        if f in ("k", "name"):
            continue
        v = r.get(f)
        v = "" if v is None or v is pd.NA or v != v else str(v)
        if v not in ([want] if isinstance(want, str) else want):
            return False
    return "name" not in m or bool(re.search(m["name"], str(r.get("name") or "")))


def match(rec: dict, r: dict | None = None) -> tuple[int, str] | None:
    """(place in the list, entry) for one record of `protected`; None: no word on who manages it."""
    for i, m in enumerate((r or rules())["match"]):
        if _match(m, rec):
            return i, m["k"]
    return None


def _read(metas: dict, key: str) -> gpd.GeoDataFrame | None:
    m = metas.get(key)
    if not m or not m["count"]:
        return None
    g = agency._read(m)
    return None if g.empty else g.to_crs(M_CRS)


def build(layers: dict, metas: dict, region_id: str, bbox: list[float], log=print) -> dict:
    """{land_units, closures, district_lines: GeoDataFrames in 4326 with `mz`, table: for the style}; {} for a region without rules."""
    r = rules(region_id)
    p = layers.get("protected")
    if region_id not in r["regions"] or p is None or p.empty:
        return {}
    u = units(p, metas, bbox, r, ground(region_id, r))
    c = closures(metas, bbox, r, p)
    log(f"  land rules: {len(u)} areas, {(u['class'] == 'private').sum()} of them not recorded as public; {len(c)} closure outlines")
    d = district_lines(metas, bbox)
    return {"land_units": u, "closures": c, "table": table(u, c, metas, r), **({"district_lines": d} if d is not None else {})}


def district_lines(metas: dict, bbox: list[float]) -> gpd.GeoDataFrame | None:
    """Outlines of the ranger districts for the layer `boundaries` (class `district`), each shared line once. Lines come before the
    clip, so the edge of the region draws none."""
    m = metas.get("usfs-edw/districts")
    if not m or not m["count"]:
        return None
    g = agency._read(m)
    line = shapely.union_all(shapely.boundary(shapely.make_valid(g.geometry.values)))
    line = shapely.intersection(line, shapely.box(*bbox))
    if line.is_empty:
        return None
    return gpd.GeoDataFrame({"id": ["usfs-edw-districts"], "src": ["usfs-edw"], "src_date": [agency._date(m)], "class": ["district"],
                             "subclass": ["ranger_district"], "name": [None], "mz": [9], "agency": ["USFS"]}, geometry=[line], crs=4326)


def _held(land: gpd.GeoDataFrame, clip: gpd.GeoDataFrame):
    """Land inside the clip of the land layers, or None where the clip cuts no land. South Florida's ends at four counties: beyond them
    the pack holds no record of public land, so it must not say "not recorded as public"."""
    a, b = (shapely.union_all(shapely.make_valid(g.to_crs(4326).geometry.values)) for g in (land, clip))
    if not shapely.difference(a, b).area:
        return None
    return _polys(gpd.GeoSeries([shapely.segmentize(shapely.intersection(a, b), 0.01)], crs=4326).to_crs(M_CRS).iloc[0])


def ground(region_id: str, r: dict) -> dict:
    """What the box holds besides land of the USA. `dry: true` in the region's file: a place without a record counts as private only on dry
    land (layer `land` of the region's mask, inside `land_clip`), not on the sea or a large lake. `abroad: key`: land beyond the border takes that entry."""
    out = {}
    if r.get("dry"):
        land = gpd.read_file(paths.mask_gpkg(region_id), layer="land")
        held = _held(land, gpd.read_file(paths.mask_gpkg(region_id), layer="land_clip"))
        out["dry"] = _polys(shapely.union_all(shapely.make_valid(land.to_crs(M_CRS).geometry.values))) if held is None else held
        lakes = paths.work(region_id, "inland") / "inland-full.gpkg"
        if lakes.exists():
            w = gpd.read_file(lakes, layer="water", columns=["class"]).to_crs(M_CRS)
            w = w[w["class"].isin(["lake", "reservoir"]) & (w.geometry.area >= LAKE_M2)]
            out["dry"] = _minus(out["dry"], shapely.union_all(shapely.make_valid(w.geometry.values)))
    if r.get("abroad"):
        reg = regions.get(region_id)
        b = reg.rules["border"]
        box = shapely.box(*reg.box.bbox)
        lines = landpolymask.boundary_lines(landpolymask.boundary_zip(), box.buffer(landpolymask.LINE_FRAME_DEG, join_style="mitre").bounds, b["feat_types"])
        us, _ = landpolymask.us_side(box, lines, b["us_points"], b.get("not_us_points", {}))
        out["abroad"] = gpd.GeoSeries([shapely.segmentize(shapely.difference(box, us), 0.01)], crs=4326).to_crs(M_CRS).iloc[0]
    return out


def units(protected: gpd.GeoDataFrame, metas: dict, bbox: list[float], r: dict, ground: dict | None = None) -> gpd.GeoDataFrame:
    ent = entries(r)
    box = gpd.GeoSeries([shapely.segmentize(shapely.box(*bbox), 0.01)], crs=4326).to_crs(M_CRS).iloc[0]
    g = protected.to_crs(M_CRS)
    g["geometry"] = shapely.make_valid(g.geometry.values)
    fee = g[g["feat_class"].isin(["fee", "reservation"])]
    own = [_records(x, metas) for x in r.get("records", [])]       # what the manager's own data has and the record of public land lacks
    fee = gpd.GeoDataFrame(pd.concat([fee, *[x for x in own if x is not None]], ignore_index=True), crs=M_CRS)
    fine = shapely.get_num_coordinates(fee.geometry.values) > DETAIL_N
    fee.loc[fine, "geometry"] = shapely.make_valid(shapely.simplify(fee.geometry.values[fine], DETAIL_M))
    recs = fee.drop(columns="geometry").to_dict("records")
    rank: dict[tuple, list[int]] = {}
    for i, rec in enumerate(recs):
        n, k = match(rec, r) or (len(r["match"]), "other")
        rank.setdefault((n, k, str(rec.get("name") or "") if ent[k].get("own_name") else ""), []).append(i)
    geoms = fee.geometry.values
    rows, taken, many = [], shapely.Polygon(), len(recs) > MANY_N
    groups = sorted(rank)
    whole = {q: _and(shapely.union_all(geoms[rank[q]]), box) for q in groups}
    for j, q in enumerate(groups):
        n, k, name = q
        if many:        # one union of all earlier land, grown group by group, would take a quarter of an hour; the two ways differ by the last digit
            taken = _all([whole[p] for p in groups[:j] if shapely.intersects(whole[p], whole[q])])
        new = _minus(whole[q], taken)
        date = max(str(recs[i].get("src_date") or "") for i in rank[q])
        # another manager in another record: the stricter entry (earlier in the list) shows, the other is named
        rest = new
        for q2 in groups[j + 1:]:
            if ent[q2[1]].get("title") == ent[k].get("title") or ent[k].get("sure"):
                continue
            if not shapely.intersects(rest, whole[q2]):          # the exact overlay below is slow on large records
                continue
            both = _open(_and(rest, whole[q2]))
            if both.area >= ALSO_M2:
                rows.append({"k": k, "name": name, "also": q2[1], "src_date": date, "geometry": both})
                rest = _minus(rest, both)
        rows.append({"k": k, "name": name, "also": None, "src_date": date, "geometry": rest})
        if not many:
            taken = _or(taken, whole[q])
    # what nobody records as public
    none = _open(_minus(box, _all(list(whole.values())) if many else taken))
    if ground and "dry" in ground:
        none = _polys(_and(none, ground["dry"]))
    if ground and "abroad" in ground:
        rows.append({"k": r["abroad"], "name": "", "also": None, "src_date": None, "geometry": _and(none, ground["abroad"])})
        none = _minus(none, ground["abroad"])
    ease = shapely.union_all(g.geometry.values[(g["feat_class"] == "easement").values])
    with_e = _open(_and(none, ease))
    ed = max((str(d) for d in protected["src_date"].dropna()), default=None)
    rows += [{"k": "private", "name": "", "also": None, "src_date": ed, "geometry": _minus(none, with_e)},
             {"k": "private", "name": "", "also": "easement", "src_date": ed, "geometry": with_e}]
    df = gpd.GeoDataFrame(rows, geometry="geometry", crs=M_CRS)
    df = _districts(df, metas, r)
    df = _overlays(df, metas, g, r)
    df = _single(df)
    ll = df.to_crs(4326)
    lat = (bbox[1] + bbox[3]) / 2
    ll["mz"] = [area_minzoom(a, lat, 8, 12) for a in df.geometry.area]
    ll["class"] = np.where(ll["k"] == "private", "private", "land")
    ll["subclass"] = None
    ll["src"] = np.where(ll["k"].isin([m["k"] for m in r["match"] if m.get("feat_class") == "reservation"]), "bia-lar", "usgs-padus")
    if r.get("abroad"):
        ll.loc[ll["k"] == r["abroad"], "src"] = "noaa-maritime-boundaries"
    for x, o in zip(r.get("records", []), own):
        ks = {m[1] for rec in o.drop(columns="geometry").to_dict("records") if (m := match(rec, r))} if o is not None else set()
        ll.loc[ll["k"].isin(ks), "src"] = x["layer"].split("/")[0]
    ll["id"] = [f"{s}-rules-{k}-{i}" for i, (s, k) in enumerate(zip(ll["src"], ll["k"]))]
    ll["name"] = ll["name"].where(ll["name"] != "", None)
    return ll[["id", "src", "src_date", "class", "subclass", "name", "k", "unit", "over", "also", "mz", "geometry"]]


def _records(x: dict, metas: dict) -> gpd.GeoDataFrame | None:
    """One line of `records`: an agency layer as records of land, with the fields `match` asks for."""
    g = _read(metas, x["layer"])
    if g is None:
        return None
    for f, want in (x.get("where") or {}).items():
        g = g[g[f].astype(str).str.contains(want, regex=True)]
    m = metas[x["layer"]]
    q = gpd.GeoDataFrame({"name": g[x["name"]].astype(str) + x.get("suffix", "")}, geometry=shapely.make_valid(g.geometry.values), crs=g.crs)
    return q.assign(feat_class="fee", src_date=m.get("data_last_edit") or m.get("retrieved"), **x["fields"])


def _cut(df: gpd.GeoDataFrame, areas: list[tuple], setter) -> gpd.GeoDataFrame:
    """Cut every row by the areas [(value, geometry)]; `setter(row, value)` changes the part inside, or returns None to leave it."""
    out = []
    for row in df.to_dict("records"):
        rest = row["geometry"]
        for val, area in areas:
            new = setter(dict(row), val)
            if new is None or rest.is_empty or not shapely.intersects(rest, area):
                continue
            part = _polys(_and(rest, area))
            if part.is_empty:
                continue
            out.append({**new, "geometry": part})
            rest = _minus(rest, area)
        out.append({**row, "geometry": rest})
    return gpd.GeoDataFrame(out, geometry="geometry", crs=df.crs)


def _districts(df: gpd.GeoDataFrame, metas: dict, r: dict) -> gpd.GeoDataFrame:
    """Forest land takes the entry and the office of its ranger district."""
    ent = entries(r)
    # "blm-{name}": the office is in the record's own name
    df["unit"] = [u if u in r["units"] else None for u in (str(ent[k].get("unit") or "").replace("{name}", n or "") for k, n in zip(df["k"], df["name"]))]
    g = _read(metas, "usfs-edw/districts")
    if g is None:
        return df
    by = r["districts"]
    areas = [(str(c), q) for c, q in zip(g["districtorgcode"], shapely.make_valid(g.geometry.values))]

    def put(row, code):
        if not ent[row["k"]].get("forest"):
            return None
        return {**row, "k": by.get(code, row["k"]), "unit": code}
    df = _single(_cut(df, areas, put))
    if u := r.get("no_district"):       # a forest unit the data has no outline for: forest land without a district inside the box
        inside = shapely.intersects(shapely.point_on_surface(df.geometry.values), gpd.GeoSeries([shapely.box(*u["box"])], crs=4326).to_crs(M_CRS).iloc[0])
        w = np.array([ent[k].get("forest", False) for k in df["k"]]) & df["unit"].isna().values & inside
        df.loc[w, ["k", "unit"]] = [u["k"], ent[u["k"]].get("unit")]
    # forest land a little outside the district outlines takes the nearest district
    for i in np.flatnonzero([ent[k].get("forest", False) and pd.isna(n) for k, n in zip(df["k"], df["unit"])]):
        near = min(((shapely.distance(df.geometry.iloc[i], q), code) for code, q in areas), default=(np.inf, None))
        if near[0] <= NEAR_DISTRICT_M:
            df.loc[i, ["k", "unit"]] = [by.get(near[1], df["k"].iloc[i]), near[1]]
    return df


def _overlays(df: gpd.GeoDataFrame, metas: dict, protected: gpd.GeoDataFrame, r: dict) -> gpd.GeoDataFrame:
    df["over"], ent = None, entries(r)
    w = _read(metas, "usfs-edw/wilderness")
    areas = []
    for k, o in r["overlays"].items():
        if o["layer"] == "wilderness" and w is not None:
            q = w.geometry.values[w["wildernessname"].astype(str).str.contains(o["name"], regex=True).values]
        else:
            q = protected.geometry.values[((protected["feat_class"] == "designation") &
                                           protected["name"].astype(str).str.contains(o["name"], regex=True)).values]
        if len(q):
            areas.append((k, shapely.union_all(shapely.make_valid(q))))

    def put(row, k):
        man = "BLM" if row["k"].startswith("blm") else "USFS" if ent[row["k"]].get("forest") else None
        o = r["overlays"][k]
        return {**row, "over": k} if man in o["cuts"] and str(row["unit"] or "").startswith(o.get("within", "")) else None
    return _cut(df, areas, put)


def _single(df: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """One row per polygon, without slivers: a tap finds one small shape, and tiles thin by size."""
    df = df[~df.geometry.is_empty & df.geometry.notna()].explode(index_parts=False).reset_index(drop=True)
    df = df[df.geometry.geom_type == "Polygon"]
    return df[df.geometry.area >= SMALL_M2].reset_index(drop=True)


# ------------------------------------------------------------------------------------------------ closures
def _outline(o: dict, metas: dict, protected: gpd.GeoDataFrame | None, r: dict) -> tuple[str, str | None, list]:
    """(source, date, polygons in M_CRS) of one `outline`: records of an agency layer, areas of the record of public land by name, or
    the corners a written rule gives, or a shape of landrules_outlines.geojson (`drawn`) read off an office's
    own map or text where it publishes no data."""
    if "ring" in o:
        ring = gpd.GeoSeries([shapely.Polygon(o["ring"])], crs=o["crs"]).to_crs(M_CRS)
        return o["src"], str(r["sources"][o["date"]]["date"]), list(ring)
    if "drawn" in o:
        f = json.loads(OUTLINES.read_text(encoding="utf-8"))["features"]
        f = next(x for x in f if x["properties"]["id"] == o["drawn"])
        return f["properties"]["src"], f["properties"]["src_date"], list(gpd.GeoSeries([shapely.geometry.shape(f["geometry"])], crs=4326).to_crs(M_CRS))
    if "protected" in o:
        if protected is None:
            return "usgs-padus", None, []
        q = protected[(protected["feat_class"] == "fee") & protected["name"].astype(str).str.contains(o["protected"], regex=True)]
        return "usgs-padus", max((str(d) for d in q["src_date"].dropna()), default=None), list(q.to_crs(M_CRS).geometry)
    g = _read(metas, o["layer"])
    if g is None:
        return "", None, []
    hit = np.ones(len(g), bool)
    for f, want in (o.get("where") or {}).items():
        hit &= g[f].astype(str).str.contains(want, regex=True).values
    m = metas[o["layer"]]
    return o["layer"].split("/")[0], m.get("data_last_edit") or m.get("retrieved"), list(g.geometry.values[hit])


def outline(k: str, metas: dict, r: dict):
    """One closure of the rules file as one shape in M_CRS. The data of the whole region must hold it: an order the service no longer
    lists is an error of the build, not an open road."""
    out = r["closures"][k]["outline"]
    q = [shapely.make_valid(g) for o in out for g in _outline(o, metas, None, r)[2]]
    if not q and any(metas.get(o.get("layer"), {}).get("bbox") == regions.get(r["regions"][0]).box.bbox for o in out):
        raise ValueError(f"closure {k}: its outline is not in the data")
    return _polys(shapely.union_all(q, grid_size=GRID_M), 0)


def closures(metas: dict, bbox: list[float], r: dict, protected: gpd.GeoDataFrame | None = None) -> gpd.GeoDataFrame:
    """Outlines of `closures` entries that name one. k = the entry; its dates and words are in the table."""
    rows = []
    for k, c in r["closures"].items():
        for o in c.get("outline") or []:
            src, date, geoms = _outline(o, metas, protected, r)
            for q in geoms:
                q = shapely.make_valid(q)
                if q.geom_type == "GeometryCollection":
                    q = _polys(q, 0)
                rows.append({"k": k, "name": c["title"], "src": src, "src_date": date, "geometry": q})
    cols = ["id", "src", "src_date", "class", "subclass", "name", "k", "mz", "geometry"]
    if not rows:
        return gpd.GeoDataFrame({c: [] for c in cols[:-1]}, geometry=[], crs=4326)
    df = gpd.GeoDataFrame(rows, geometry="geometry", crs=M_CRS).dissolve(by="k", as_index=False)
    ll = df.to_crs(4326)
    ll["geometry"] = shapely.intersection(ll.geometry.values, shapely.box(*bbox))
    lat = (bbox[1] + bbox[3]) / 2
    ll["mz"] = [area_minzoom(max(a, 1.0), lat, 6, 11) for a in df.geometry.area]
    ll["class"], ll["subclass"] = "closure", [r["closures"][k]["who"] for k in ll["k"]]
    ll["id"] = [f"{s}-closure-{k}" + (f"-{i}" if d else "") for i, (s, k, d) in enumerate(zip(ll["src"], ll["k"], ll["k"].duplicated(keep=False)))]
    return ll[~ll.geometry.is_empty][cols].reset_index(drop=True)


# ------------------------------------------------------------------------------------------- table for the viewer
def used_sources(obj) -> list[str]:
    """Source codes named anywhere in rows, overlays and closures (key `s`)."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += ([v] if isinstance(v, str) else list(v)) if k == "s" else used_sources(v)
    elif isinstance(obj, list):
        for v in obj:
            out += used_sources(v)
    return list(dict.fromkeys(out))


def _clean(v):
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    return [_clean(x) for x in v] if isinstance(v, list) else v


def table(u: gpd.GeoDataFrame, c: gpd.GeoDataFrame, metas: dict, r: dict) -> dict:
    """What the card needs, only for what the tiles hold: {sources, units, entries, overlays, closures, labels}."""
    ent = entries(r)
    keys = sorted(set(u["k"]) | {a for a in u["also"].dropna() if a in ent})
    es = {k: {x: ent[k][x] for x in ("title", "kind", "rows", "ask") if x in ent[k]} for k in keys}
    ov = {k: {x: v for x, v in r["overlays"][k].items() if x in ("title", "rows")} for k in sorted(set(u["over"].dropna()))}
    cl = {k: {x: v for x, v in r["closures"][k].items() if x != "outline"} for k in sorted(set(c["k"]))}
    names = {}
    d = _read(metas, "usfs-edw/districts")
    if d is not None:
        names = {str(a): {"name": n, "forest": f} for a, n, f in zip(d["districtorgcode"], d["districtname"], d["forestname"])}
    want = [x for x in dict.fromkeys([*u["unit"].dropna(), *(v.get("unit") for v in cl.values())]) if x]
    un = {k: {**names.get(k, {}), **(r["units"].get(k) or {})} for k in sorted(want)}
    src = {k: r["sources"][k] for k in dict.fromkeys(["pad", *used_sources([es, ov, cl]), *used_sources(list(un.values()))])}
    return _clean({"sources": src, "units": un, "entries": es, "overlays": ov, "closures": cl, "labels": r["labels"], "also": r["also"]})
