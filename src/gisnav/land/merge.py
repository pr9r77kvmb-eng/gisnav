"""Merge OSM + agency rows into the land schema: dedupe/conflate, clip, per-feature minzoom, write GeoPackages.

Dedupe rules (recorded in docs/land-schema.md):
- Points (campsites, poi): a lower-priority feature is dropped when a kept higher-priority feature of a compatible
  kind lies within radius_m and the names match (difflib ratio >= name_ratio on normalised names, or equal site
  codes), or one/both names are empty and the distance is <= radius_m / 2. Two NPS records (national POI vs park
  layer) within 25 m are the same object. Campground pitches only merge on equal names. The kept (agency) feature
  keeps its authority attributes and fills empty ones from the dropped feature; `dup_ids` lists what was merged.
- Lines (trails, transportation): an agency segment is dropped when >= line_cover of its length (sampled every
  10 m) lies within line_buffer_m of OSM lines of the same source-layer; the OSM lines it overlaps get the agency
  id and authority attributes (trail class, ref, maintenance level, MVUM) where theirs are empty.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from .common import DERIVED_LAYERS, HIGHWAY, SOURCE_LAYERS, TILE_ATTRS, approx_area_m2, area_minzoom, cfg, norm_name

M_CRS = 5070  # CONUS Albers, metres (both regions)
_DIGITS = re.compile(r"\d+")

OSM_SRC = "geofabrik-osm"
PRIORITY = {"campsites": [("nps-arcgis-yellbc", 0), ("usfs-edw", 1), ("nps-arcgis", 2), ("blm-recreation", 3),
                          ("recreation-gov-ridb", 4), (OSM_SRC, 9)],
            "poi": [("usfs-edw", 1), ("nps-arcgis", 2), ("blm-recreation", 3), ("recreation-gov-ridb", 4),
                    (OSM_SRC, 9)]}
NATURAL_POI = {"peak", "pass", "spring", "hot_spring", "geyser", "waterfall", "cave"}
CAMP_GROUP = {"pitch": "P", "backcountry": "B"}   # everything else: site-level "A"
TRANSFER = {"trails": ["name", "ref", "trail_class", "national_trail", "foot", "horse", "bicycle", "motor"],
            "transportation": ["name", "ref", "maint_level", "mvum", "seasonal", "surface"]}


def _prio(layer: str, ids: pd.Series) -> pd.Series:
    def p(i):
        for pre, v in PRIORITY[layer]:
            if i.startswith(pre):
                return v
        return 5
    return ids.map(p)


def _names_match(a: str, b: str, code_a, code_b) -> bool:
    if code_a and code_b and str(code_a).strip().lower() == str(code_b).strip().lower():
        return True
    na, nb = norm_name(a), norm_name(b)
    if not na or not nb:
        return False
    if na == nb or na in nb or nb in na:
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= cfg()["dedupe"]["name_ratio"]


def _compatible(layer: str, ra, rb) -> bool:
    if layer == "poi":
        return ra["class"] == rb["class"]
    ga, gb = CAMP_GROUP.get(ra["subclass"], "A"), CAMP_GROUP.get(rb["subclass"], "A")
    if "P" in (ga, gb):
        return ga == gb
    return True   # A/B mix allowed: an OSM camp_site without backcountry=yes may be a backcountry site


def id_kind(r) -> str:
    """Dataset key after the src prefix: 'n123' / 'w45' for OSM, 'poi' / 'yellbc' / 'rec' for agencies."""
    rest = str(r["id"])[len(str(r["src"])) + 1:]
    return rest.split("-")[0] if rest else ""


PEAK_ELE = re.compile(r"^(?P<name>.*?\D)\s*(?P<ft>\d{3,5})\s*['’]?\s*(ft|feet)?$", re.I)


def clean_peak_name(name, ele_ft):
    """NPS peak names carry the elevation ("Mount Moran 12605'"), so labels showed two elevations. Returns the name
    without it, and the elevation in feet when the record has none. Names that are only a number ("Peak 10696")
    keep it: there the number is the name."""
    if not isinstance(name, str):
        return name, ele_ft
    m = PEAK_ELE.match(name.strip())
    if not m or not norm_name(m.group("name")) or norm_name(m.group("name")) in ("peak", "point", "hill", "mount"):
        return name, ele_ft
    if _empty(ele_ft):
        ele_ft = float(m.group("ft"))
    return m.group("name").strip(), ele_ft


def radius_for(layer: str, r) -> float:
    d = cfg()["dedupe"]
    if layer == "poi" and r.get("class") in ("peak", "pass") and norm_name(r.get("name")):
        return d.get("peak_radius_m", d["radius_m"])
    return d["radius_m"]


def is_dup(layer: str, ra, rb, dist: float) -> bool:
    """Same-object test used by dedupe and by the test suite."""
    r = min(radius_for(layer, ra), radius_for(layer, rb))
    if dist > r or not _compatible(layer, ra, rb):
        return False
    ka, kb = id_kind(ra), id_kind(rb)
    ids_a = {str(ra.get(c)) for c in ("recgov_id", "recgov_legacy_id") if not _empty(ra.get(c))}
    ids_b = {str(rb.get(c)) for c in ("recgov_id", "recgov_legacy_id") if not _empty(rb.get(c))}
    if ids_a & ids_b:
        return True        # same Recreation.gov facility id (USFS nrrs_id / RIDB FacilityID or LegacyFacilityID)
    if ra["src"] == rb["src"]:
        if ra["src"] == OSM_SRC:
            # the same OSM object mapped twice (node + way/area); two nodes or two areas are distinct objects
            if (ka[0] == "n") == (kb[0] == "n"):
                return False
        elif ka == kb:
            return False   # one agency dataset does not duplicate itself
    da, db = _DIGITS.findall(norm_name(ra["name"])), _DIGITS.findall(norm_name(rb["name"]))
    if da and db and da != db:
        return False       # "Site 12" vs "Site 14", "4E3" vs "4E4"
    if CAMP_GROUP.get(ra.get("subclass"), "A") == "P" and layer == "campsites":
        return norm_name(ra["name"]) == norm_name(rb["name"]) and dist <= r / 2
    if ra["src"] == rb["src"] == "nps-arcgis" and ka != kb and dist <= 25:
        return True    # national NPS POI vs the park's own layer: same object
    code_a = ra.get("site_code") if isinstance(ra.get("site_code"), str) else None
    code_b = rb.get("site_code") if isinstance(rb.get("site_code"), str) else None
    if _names_match(ra["name"], rb["name"], code_a or ra["name"], code_b or rb["name"]):
        return True
    if layer == "poi" and ra["class"] in NATURAL_POI:
        return False       # thermal pools, springs, peaks: an unnamed neighbour is a different feature
    if (not norm_name(ra["name"]) or not norm_name(rb["name"])) and dist <= r / 2:
        return True
    return False


def _empty(v) -> bool:
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def dedupe_points(layer: str, g: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, dict]:
    if g.empty:
        return g, {"dropped": 0}
    g = g.copy()
    g["_p"] = _prio(layer, g["id"])
    g = g.sort_values(["_p", "id"]).reset_index(drop=True)
    gm = g.to_crs(M_CRS)
    r = max(cfg()["dedupe"]["radius_m"], cfg()["dedupe"].get("peak_radius_m", 0))
    tree = shapely.STRtree(gm.geometry.values)
    pairs = tree.query(gm.geometry.values, predicate="dwithin", distance=r)
    cand: dict[int, list[int]] = {}
    for i, j in zip(*pairs):
        if i > j:   # i has lower priority (sorted later) than j
            cand.setdefault(int(i), []).append(int(j))
    dropped = np.zeros(len(g), bool)
    dup_ids: dict[int, list[str]] = {}
    pair_counts: dict[str, int] = {}
    recs = g.to_dict("records")
    xy = np.c_[gm.geometry.x.values, gm.geometry.y.values]
    for i in sorted(cand):
        ri = recs[i]
        for j in sorted(cand[i]):
            if dropped[j]:
                continue
            rj = recs[j]
            d = float(np.hypot(*(xy[i] - xy[j])))
            if is_dup(layer, rj, ri, d):
                dropped[i] = True
                dup_ids.setdefault(j, []).append(ri["id"])
                pk = f"{rj['src']} kept, {ri['src']} dropped"
                pair_counts[pk] = pair_counts.get(pk, 0) + 1
                for c in g.columns:   # fill empty authority attributes from the dropped feature
                    if c in ("geometry", "id", "src", "src_date", "class", "subclass", "mz", "_p"):
                        continue
                    if _empty(rj.get(c)) and not _empty(ri.get(c)):
                        if g[c].dtype != object:
                            g[c] = g[c].astype(object)
                        g.at[j, c] = ri[c]
                        rj[c] = ri[c]
                break
    g["dup_ids"] = [",".join(dup_ids[k]) if k in dup_ids else None for k in range(len(g))]
    out = g[~dropped].drop(columns="_p")
    return out, {"dropped": int(dropped.sum()), **pair_counts}


def _sample(geoms, step: float = 10.0):
    """Points every `step` m along each (metric) line. Returns (points, owner index)."""
    pts, own = [], []
    for k, ln in enumerate(geoms):
        if ln is None or ln.is_empty:
            continue
        L = ln.length
        n = max(2, int(L // step) + 1)
        d = np.linspace(0, L, n)
        p = shapely.line_interpolate_point(ln, d)
        pts.append(p)
        own.append(np.full(len(p), k))
    if not pts:
        return np.array([]), np.array([], int)
    return np.concatenate(pts), np.concatenate(own)


def conflate_lines(layer: str, osm: gpd.GeoDataFrame, ag: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame,
                                                                                         gpd.GeoDataFrame, int]:
    """Drop agency lines covered by OSM; transfer authority attributes to the OSM lines. Returns (osm, ag, n)."""
    if osm.empty or ag.empty:
        return osm, ag, 0
    c = cfg()["dedupe"]
    om, am = osm.to_crs(M_CRS).reset_index(drop=True), ag.to_crs(M_CRS).reset_index(drop=True)
    osm, ag = osm.reset_index(drop=True), ag.reset_index(drop=True)
    pts, own = _sample(am.geometry.values)
    tree = shapely.STRtree(om.geometry.values)
    idx_pt, idx_osm = tree.query_nearest(pts, max_distance=c["line_buffer_m"], all_matches=False)
    near = np.full(len(pts), -1)
    near[idx_pt] = idx_osm
    df = pd.DataFrame({"ag": own, "osm": near})
    cover = df.assign(hit=df["osm"] >= 0).groupby("ag")["hit"].mean()
    drop = cover[cover >= c["line_cover"]].index.values
    hits = df[df["ag"].isin(drop) & (df["osm"] >= 0)]
    # each OSM line takes the agency line that contributed most sample points to it
    best = hits.groupby(["osm", "ag"]).size().reset_index(name="n").sort_values("n").drop_duplicates("osm", keep="last")
    if layer == "transportation" and "ref" in osm:       # a highway is no forest road: a side road would give it its name
        best = best[~osm["ref"].astype(str).str.contains(HIGHWAY)[best["osm"].values].values]
    for col in ["agency_id", *TRANSFER[layer]]:
        if col not in osm:
            osm[col] = None
        if col not in ag:
            continue
        vals = ag[col].astype(object).values[best["ag"].values]
        osm[col] = osm[col].astype(object)
        cur = osm.loc[best["osm"].values, col]
        empty = cur.isna().values
        osm.loc[best["osm"].values[empty], col] = vals[empty]
    keep = ~ag.index.isin(drop)
    return osm, ag[keep], int(len(drop))


class MaskClipper:
    """Fast clip to a large mask: the mask is cut into grid pieces (cell degrees); features inside one piece are
    kept as is, features crossing pieces are intersected with only the pieces they touch."""

    def __init__(self, mask_geoms, cell: float = 0.05):
        pieces = []
        for part in shapely.get_parts(shapely.make_valid(np.asarray(mask_geoms))):
            if part.geom_type not in ("Polygon", "MultiPolygon") or part.is_empty:
                continue
            if shapely.get_num_coordinates(part) <= 400:
                pieces.append(part)
                continue
            x0, y0, x1, y1 = part.bounds
            xs, ys = np.arange(x0, x1 + cell, cell), np.arange(y0, y1 + cell, cell)
            cells = [shapely.box(x, y, x + cell, y + cell) for x in xs[:-1] for y in ys[:-1]]
            for c in shapely.intersection(part, cells):
                pieces.extend(p for p in shapely.get_parts(c) if p.geom_type == "Polygon" and not p.is_empty)
        self.pieces = np.array(pieces, dtype=object)
        shapely.prepare(self.pieces)
        self.tree = shapely.STRtree(self.pieces)
        self.parts = np.array([p for p in shapely.get_parts(shapely.make_valid(np.asarray(mask_geoms)))
                               if p.geom_type == "Polygon"], dtype=object)
        shapely.prepare(self.parts)
        self.ptree = shapely.STRtree(self.parts)

    def clip(self, geoms) -> np.ndarray:
        geoms = np.asarray(geoms, dtype=object)
        out = np.full(len(geoms), None, dtype=object)
        # 1) inside one small grid piece; 2) else inside one whole mask polygon (tested with the prepared polygon
        # as the first argument, which is fast); both unchanged. 3) only features crossing the mask edge are cut.
        inside = np.zeros(len(geoms), bool)
        inside[np.unique(self.tree.query(geoms, predicate="within")[0])] = True
        rest = np.flatnonzero(~inside)
        gi, pi = self.ptree.query(geoms[rest])
        for p in np.unique(pi):
            idx = rest[gi[pi == p]]
            inside[idx[shapely.contains(self.parts[p], geoms[idx])]] = True
        out[inside] = geoms[inside]
        rest = np.flatnonzero(~inside)
        hit_i, hit_p = self.tree.query(geoms[rest], predicate="intersects")
        hit_i = rest[hit_i]
        # features spanning many pieces (large polygons): cut once against the whole mask polygons instead,
        # since re-unioning hundreds of pieces is far slower than one overlay
        ids, counts = np.unique(hit_i, return_counts=True)
        for k in ids[counts > 16]:
            g = geoms[k]
            dim = shapely.get_dimensions(g)
            parts = shapely.clip_by_rect(self.parts[self.ptree.query(g, predicate="intersects")], *g.bounds)
            ps = [q for p in shapely.intersection(g, parts)
                  for q in shapely.get_parts(p) if not q.is_empty and shapely.get_dimensions(q) == dim]
            out[k] = (ps[0] if len(ps) == 1 else shapely.union_all(ps)) if ps else None
        small = ~np.isin(hit_i, ids[counts > 16])
        hit_i, hit_p = hit_i[small], hit_p[small]
        if len(hit_i):
            a = geoms[hit_i]
            try:
                parts = shapely.intersection(a, self.pieces[hit_p])
            except shapely.errors.GEOSException:   # invalid source polygon somewhere: repair, retry one by one
                parts = np.array([shapely.intersection(shapely.make_valid(x), p)
                                  for x, p in zip(a, self.pieces[hit_p])], dtype=object)
            order = np.argsort(hit_i, kind="stable")
            hit_i, parts = hit_i[order], parts[order]
            starts = np.r_[0, np.flatnonzero(np.diff(hit_i)) + 1]
            for s, e in zip(starts, np.r_[starts[1:], len(hit_i)]):
                dim = shapely.get_dimensions(geoms[hit_i[s]])
                ps = [q for p in parts[s:e] if p is not None and not p.is_empty
                      for q in shapely.get_parts(p) if shapely.get_dimensions(q) == dim]
                if not ps:
                    continue
                if len(ps) == 1:
                    out[hit_i[s]] = ps[0]
                elif dim == 1:
                    out[hit_i[s]] = shapely.line_merge(shapely.union_all(ps))
                elif dim == 2:
                    out[hit_i[s]] = shapely.union_all(ps)
                else:
                    out[hit_i[s]] = shapely.multipoints(ps)
        return out


def _clip(g: gpd.GeoDataFrame, bbox: list[float], mask) -> gpd.GeoDataFrame:
    if g.empty:
        return g
    g = g[g.geometry.notna()].copy()
    whole = g.geometry.values
    g["geometry"] = shapely.clip_by_rect(whole, *bbox)
    # an invalid outline across the edge can come back as the whole box: a cut never grows, so repair first and cut again
    grew = shapely.area(g.geometry.values) > shapely.area(whole) * 1.001 + 1e-12
    if grew.any():
        g.loc[grew, "geometry"] = shapely.clip_by_rect(shapely.make_valid(whole[grew], method="structure", keep_collapsed=False), *bbox)
    g = g[~g.geometry.is_empty]
    bad = (~g.geometry.is_valid) & g.geom_type.isin(["Polygon", "MultiPolygon"])
    if bad.any():   # invalid source polygons make GEOS overlays very slow: repair, keep polygonal parts only
        g.loc[bad, "geometry"] = shapely.make_valid(g.loc[bad, "geometry"].values, method="structure",
                                                    keep_collapsed=False)
    if mask is not None and len(g):
        g["geometry"] = mask.clip(g.geometry.values)
        g = g[g.geometry.notna()]
    g = g[~g.geometry.is_empty & g.geometry.notna()]
    return g


def _explode_mixed(g: gpd.GeoDataFrame, kind: str) -> gpd.GeoDataFrame:
    """Keep only the geometry family of the layer (clipping can create points from lines etc.)."""
    if g.empty:
        return g
    fam = {"point": ("Point", "MultiPoint"), "line": ("LineString", "MultiLineString"),
           "polygon": ("Polygon", "MultiPolygon")}[kind]
    gc = g.geom_type == "GeometryCollection"
    if gc.any():
        g = g.copy()
        g.loc[gc, "geometry"] = [shapely.union_all([p for p in shapely.get_parts(x) if p.geom_type in fam] or
                                                   [shapely.Point()]) for x in g.loc[gc, "geometry"]]
    return g[g.geom_type.isin(fam) & ~g.geometry.is_empty]


KIND = {"transportation": "line", "trails": "line", "poi": "point", "campsites": "point", "protected": "polygon",
        "boundaries": "line", "landcover": "polygon", "places": "point", "protected_label": "point",
        "land_units": "polygon", "closures": "polygon"}


def merge(osm_gpkg, agency_rows: dict[str, list], bbox: list[float], mask=None,
          log=print) -> tuple[dict[str, gpd.GeoDataFrame], dict]:
    import pyogrio
    stats: dict = {"dedupe": {}, "counts": {}}
    # a bbox with no OSM rows (open water) writes no osm.gpkg: merge the agency rows alone
    have = {name for name, _ in pyogrio.list_layers(osm_gpkg)} if osm_gpkg and Path(osm_gpkg).exists() else set()
    if mask is not None and not isinstance(mask, MaskClipper):
        mask = MaskClipper(mask.geometry.values if hasattr(mask, "geometry") else mask)
    layers = {}
    for lyr in SOURCE_LAYERS:
        if lyr in DERIVED_LAYERS:
            continue
        o = gpd.read_file(osm_gpkg, layer=lyr) if lyr in have else gpd.GeoDataFrame(geometry=[], crs=4326)
        ags = [a for a in agency_rows.get(lyr, []) if len(a)]
        ag = pd.concat(ags, ignore_index=True) if ags else gpd.GeoDataFrame(geometry=[], crs=4326)
        ag = gpd.GeoDataFrame(ag, geometry="geometry", crs=4326)
        # clip first (dedupe only what ships)
        if lyr == "boundaries" and not ag.empty:
            # outline first, then clip: the clip edge (coast, region box) must not become a boundary line
            ag = ag.copy()
            ag["geometry"] = shapely.boundary(shapely.make_valid(ag.geometry.values, method="structure",
                                                                 keep_collapsed=False))
        o, ag = _clip(o, bbox, mask), _clip(ag, bbox, mask)
        if lyr in ("trails", "transportation"):
            o, ag, n = conflate_lines(lyr, o, ag)
            stats["dedupe"][lyr] = {"agency_lines_dropped": n, "agency_lines_kept": len(ag)}
        g = pd.concat([x for x in (o, ag) if len(x)], ignore_index=True) if len(o) or len(ag) else o
        g = gpd.GeoDataFrame(g, geometry="geometry", crs=4326)
        if lyr == "poi" and not g.empty and "ele_ft" in g:
            fixed = [clean_peak_name(n, e) if c == "peak" else (n, e)
                     for n, e, c in zip(g["name"], g["ele_ft"], g["class"])]
            g["name"] = [f[0] for f in fixed]
            g["ele_ft"] = [f[1] for f in fixed]
        if lyr in ("campsites", "poi"):
            g["geometry"] = g.geometry.representative_point() if not g.empty else g.geometry
            g, n = dedupe_points(lyr, g)
            stats["dedupe"][lyr] = n
        g = _explode_mixed(g, KIND[lyr])
        if lyr in ("protected", "landcover") and not g.empty:
            lat = g.geometry.centroid.y.values
            areas = [approx_area_m2(x) for x in g.geometry.values]
            lo, hi, px2 = (4, 12, 16) if lyr == "protected" else (7, 13, 64)
            g["mz"] = [area_minzoom(a, la, lo, hi, px2) for a, la in zip(areas, lat)]
            g["area_m2"] = np.round(areas, 0)
        if "mz" in g:
            g["mz"] = g["mz"].fillna(14).astype(int)
        # stable unique ids
        if not g.empty and g["id"].duplicated().any():
            n = g.groupby("id").cumcount()
            g["id"] = np.where(n > 0, g["id"] + "-" + n.astype(str), g["id"])
        layers[lyr] = g
        stats["counts"][lyr] = {"total": len(g), **g["src"].value_counts().to_dict()} if len(g) else {"total": 0}
        log(f"  {lyr}: {stats['counts'][lyr]}")
    layers["protected_label"] = label_points(layers.get("protected"))
    stats["counts"]["protected_label"] = {"total": len(layers["protected_label"])}
    log(f"  protected_label: {stats['counts']['protected_label']}")
    return layers, stats


def label_points(g: gpd.GeoDataFrame | None) -> gpd.GeoDataFrame:
    """One label point per named protected unit (same name + manager), at the pole of inaccessibility of its largest
    part. Another point only for a part at least label_min_part of the largest and label_spacing_m from every point
    already placed. Polygon labels repeated per part and per tile ("Cutler Wetlands" x3) are replaced by these."""
    cols = ["id", "src", "src_date", "class", "subclass", "name", "manager", "designation", "feat_class", "mz"]
    if g is None or g.empty or "name" not in g:
        return gpd.GeoDataFrame({c: [] for c in cols}, geometry=[], crs=4326)
    from shapely.ops import polylabel
    d = cfg()["dedupe"]
    spacing, share = d.get("label_spacing_m", 8000), d.get("label_min_part", 0.05)
    named = g[g["name"].map(lambda n: bool(norm_name(n)))]
    if named.empty:
        return gpd.GeoDataFrame({c: [] for c in cols}, geometry=[], crs=4326)
    gm = named.to_crs(M_CRS).explode(index_parts=False)
    gm = gm[gm.geometry.geom_type == "Polygon"]
    gm["_a"] = gm.geometry.area
    key = gm["name"].map(norm_name) + "|" + gm.get("manager", pd.Series("", index=gm.index)).fillna("").astype(str)
    rows = []
    for _, grp in gm.groupby(key, sort=True):
        grp = grp.sort_values("_a", ascending=False)
        largest = float(grp["_a"].iloc[0])
        placed = []
        for _, r in grp.iterrows():
            if placed and r["_a"] < share * largest:
                break
            try:
                p = polylabel(r.geometry, tolerance=max(10.0, (r["_a"] ** 0.5) / 50))
            except Exception:  # noqa: BLE001 - invalid ring: fall back to a point surely inside
                p = r.geometry.representative_point()
            if any(p.distance(q) < spacing for q in placed):
                continue
            placed.append(p)
            rows.append({**{c: r.get(c) for c in cols if c not in ("id", "mz")},
                         "id": f"{r['id']}-label{len(placed)}", "mz": int(r.get("mz", 12) or 12), "geometry": p})
    out = gpd.GeoDataFrame(rows, geometry="geometry", crs=M_CRS).to_crs(4326)
    return out[cols + ["geometry"]]


def write_full(layers: dict[str, gpd.GeoDataFrame], path) -> None:
    if path.exists():
        path.unlink()
    for lyr, g in layers.items():
        if len(g):
            _write(g, path, lyr)


def text(v) -> str | None:
    """Attribute value as text; every kind of empty (None, NaN, pandas NA) stays empty, never the words "<NA>"."""
    return None if _empty(v) else str(v)


def _write(g, path, lyr):
    g = g.copy()
    for c in g.columns:
        if c != "geometry" and g[c].dtype == object:
            g[c] = g[c].map(text)
    g.to_file(path, layer=lyr, driver="GPKG", promote_to_multi=KIND[lyr] != "point")


def trimmed(layers: dict[str, gpd.GeoDataFrame], keep_mz: bool = False) -> dict[str, gpd.GeoDataFrame]:
    out = {}
    for lyr, g in layers.items():
        cols = [c for c in TILE_ATTRS[lyr] if c in g.columns] + (["mz"] if keep_mz and "mz" in g else [])
        out[lyr] = g[cols + ["geometry"]]
    return out


def write_trimmed(layers, path) -> None:
    if path.exists():
        path.unlink()
    for lyr, g in trimmed(layers).items():
        if len(g):
            _write(g, path, lyr)
