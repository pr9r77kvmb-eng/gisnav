"""Route-planning graph (owner item O5, option A): trails and minor roads noded into one walkable network.

Written by the assemble step to packs/<id>/routing/trails.json (format: docs/pack-format.md section 1). The viewers
snap taps to it and fill the route between taps with the shortest path.

Noding, in a metric CRS (UTM zone of the region centre):
1. a vertex shared by two lines (OSM junctions share nodes) or a line end is a graph node;
2. a line from a source other than OSM (USFS, NPS) is cut where it crosses any other line: agency lines do not share
   vertices with OSM;
3. a dangling end (touched by no other line) within SNAP_M of another line is joined to the nearest point on it by a
   short connector edge (measured for O5: 90 % of GY and 95 % of SF trail ends meet another line within 20 m);
4. (regions with rules.routing.far_snap_m, F1) a dangling end still loose after step 3 is joined to the nearest line
   of a *different* piece of the network within far_snap_m, unless the connector crosses water (more than WATER_VETO_M
   on the mask's marine, nochart or inland water) or steep ground (slope at or above STEEP_VETO_DEG on the slope
   layer's own grid and formula). One connector per pair of pieces, nearest first.
Minor and service roads further than NEAR_TRAIL_M from an anchor trail are left out, except (regions with
rules.routing.bridge_roads, F1) those on the shortest chain of such roads joining two pieces of the kept network.
Edges are then simplified (SIMPLIFY_M) and carry length, class, name, difficulty and elevation at each vertex
(3DEP zoom-grid DEM), from which ascent and descent follow.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import shapely
from shapely import STRtree

from . import paths

PATH = "routing/trails.json"
VERSION = 1
SNAP_M = 20.0
SIMPLIFY_M = 2.0
KEY_CM = 100                     # vertex identity: coordinates rounded to 1 cm
MINOR_SUBCLASSES = {"residential", "unclassified", "service", "living_street", "nfs_road", "road"}
MAJOR_CLASSES = {"tertiary", "secondary", "primary", "trunk"}
NEAR_TRAIL_M = 500.0             # minor and service roads are kept only this close to an anchor trail (trailheads)
JOIN_M = 1.0                     # F1 bridging: lines this close count as touching when picking bridge roads
WATER_VETO_M = 5.0               # F1 far snap: refused if more than this much of the connector lies on water
STEEP_VETO_DEG = 30.0            # F1 far snap: refused where the slope layer reads this or more (its 30-34 deg band)
SLOPE_ZOOM = 14                  # the slope layer's grid (config/terrain.yaml slope.maxzoom): dem_z14.tif, Horn
SIDEWALK = {"footway", "steps"}  # unnamed ones outside protected areas are town sidewalks: left out
# index used in the file; road = minor or service road, major = tertiary to trunk (a walk along it is a last resort)
CLASSES = ["trail", "track", "road", "connector", "major"]
DEM_ZOOM = 13
SCALE = 1e5                      # lon/lat stored as integers of 1e-5 degree (about 1 m)


def _utm(bbox) -> int:
    lon = (bbox[0] + bbox[2]) / 2
    return 32600 + int((lon + 180) // 6) + 1


def _ids(f, layer) -> list[str]:
    import pyogrio
    return ["id"] if "id" in set(pyogrio.read_info(f, layer=layer)["fields"]) else []


def rejoin(g):
    """The land use step cuts a road where its dates change (id~1, id~2, decision 0065). For the network it is one road
    again: else each piece is judged on its own by the near-a-trail rule and gaps open in the middle of a road."""
    import geopandas as gpd
    import pandas as pd
    cut = g["id"].astype(str).str.contains("~") if "id" in g else np.zeros(len(g), bool)
    if not np.any(cut):
        return g.drop(columns="id", errors="ignore")
    g = g.assign(id=g["id"].astype(str).str.split("~").str[0])
    cut = g["id"].isin(g.loc[cut, "id"])                # the first piece keeps the plain id
    keys = [c for c in g.columns if c != "geometry"]
    one = g[cut].dissolve(by=keys, dropna=False, as_index=False, sort=False)
    one["geometry"] = shapely.line_merge(one.geometry.values)
    out = g.drop(index=g.index[cut])
    return gpd.GeoDataFrame(pd.concat([out, one[out.columns]], ignore_index=True), crs=g.crs).drop(columns="id")


def read_lines(region_id: str, bbox=None, bridge: bool = False, log=print):
    """Walkable lines -> GeoDataFrame (LineStrings, metric CRS) with cls, name, difficulty, src.
    bridge (F1): keep the far minor roads that join two pieces of the network (bridge_roads)."""
    import geopandas as gpd
    import pandas as pd
    import pyogrio

    f = paths.DATA / "work" / region_id / "land" / "land-full.gpkg"
    if not f.exists():
        return None
    layers = {n for n, _ in pyogrio.list_layers(f)}
    parts = []
    if "trails" in layers:
        t = pyogrio.read_dataframe(f, layer="trails",
                                   columns=[*_ids(f, "trails"), "src", "name", "subclass", "difficulty", "access", "foot"],
                                   bbox=tuple(bbox) if bbox else None)
        t["cls"] = 0
        named = t["name"].notna() & (t["name"].astype(str).str.strip() != "")
        side = t["subclass"].isin(SIDEWALK) & ~named
        if side.any() and "protected" in layers:
            pa = pyogrio.read_dataframe(f, layer="protected", columns=[], bbox=tuple(bbox) if bbox else None)
            pa = pa.to_crs(t.crs) if pa.crs != t.crs else pa
            if len(pa):
                inside = np.zeros(len(t), bool)
                hit = STRtree(shapely.make_valid(pa.geometry.values)).query(
                    t.geometry.values[side.to_numpy()], predicate="intersects")[0]
                inside[np.flatnonzero(side.to_numpy())[np.unique(hit)]] = True
                side &= ~inside
        t["anchor"] = ~t["subclass"].isin(SIDEWALK | {"cycleway"}) | named
        parts.append(t[~side].drop(columns=["subclass"]))
    if "transportation" in layers:
        r = pyogrio.read_dataframe(f, layer="transportation", columns=[*_ids(f, "transportation"), "src", "name", "class", "subclass", "access"],
                                   bbox=tuple(bbox) if bbox else None)
        track = r["subclass"] == "track"
        minor = r["subclass"].isin(MINOR_SUBCLASSES)
        major = r["class"].isin(MAJOR_CLASSES)
        r = r[track | minor | major].copy()
        r["cls"] = np.select([r["subclass"] == "track", r["class"].isin(MAJOR_CLASSES)], [1, 4], 2)
        r["difficulty"] = np.nan
        r["foot"] = np.nan
        r["anchor"] = False
        parts.append(r.drop(columns=["class", "subclass"]))
    if not parts:
        return None
    g = rejoin(gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=parts[0].crs))
    g = g[g.geometry.notna() & ~g["access"].isin(["private", "no"]) & (g["foot"].astype(str) != "0")]
    g = g.explode(index_parts=False, ignore_index=True)
    g = g[g.geom_type == "LineString"]
    epsg = _utm(bbox or g.to_crs(4326).total_bounds)
    g = g.to_crs(epsg)
    g = g[g.length > 0.5].reset_index(drop=True)
    road = np.flatnonzero(g["cls"].to_numpy() == 2)
    trails = g.geometry.values[(g["cls"].to_numpy() == 0) & g["anchor"].to_numpy(bool)]
    if len(road) and len(trails):
        near = np.unique(STRtree(trails).query(g.geometry.values[road], predicate="dwithin", distance=NEAR_TRAIL_M)[0])
        drop = np.setdiff1d(np.arange(len(road)), near)
        if bridge and len(drop):
            far = road[drop]
            kept = np.setdiff1d(np.arange(len(g)), far)
            back = bridge_roads(g.geometry.values[kept], g.geometry.values[far])
            log(f"  routing: {len(far)} far minor roads, {len(back)} kept as bridges "
                f"({g.geometry.values[far[back]].length.sum() / 1000:.0f} km)" if len(back) else
                f"  routing: {len(far)} far minor roads, none kept as bridges")
            drop = np.setdiff1d(drop, drop[back])
        g = g.drop(index=road[drop]).reset_index(drop=True)
    elif len(road):
        g = g.drop(index=road).reset_index(drop=True)
    g.attrs["epsg"] = epsg
    return g


def _union(n: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Component label per item 0..n-1 from undirected pairs (a, b)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    m = coo_matrix((np.ones(len(a), np.int8), (np.asarray(a, int), np.asarray(b, int))), shape=(n, n))
    return connected_components(m, directed=False)[1]


def bridge_roads(kept, cand, join_m: float = JOIN_M) -> np.ndarray:
    """F1 bridging rule: indices into `cand` (dropped public minor roads) to keep because they join two pieces of the
    network formed by `kept`. Lines within join_m touch. Candidate roads that touch each other form clusters; in a
    cluster touching two or more pieces, the piece with the most km is the root, and for every other piece the
    shortest chain of cluster roads (by length) from a road touching the root to a road touching that piece is kept.
    Roads that touch no piece, or one piece only, stay out."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    nk, nc = len(kept), len(cand)
    if not nk or not nc:
        return np.array([], int)
    tk = STRtree(kept)
    a, b = tk.query(kept, predicate="dwithin", distance=join_m)
    comp = _union(nk, a, b)
    ckm = np.bincount(comp, weights=shapely.length(kept))
    ci, kj = tk.query(cand, predicate="dwithin", distance=join_m)          # cand ci touches kept kj
    tc = STRtree(cand)
    a, b = tc.query(cand, predicate="dwithin", distance=join_m)
    clus = _union(nc, a, b)
    # pieces touched per cluster
    touch = np.unique(np.c_[ci, comp[kj]], axis=0)                         # (cand, piece)
    cp = np.unique(np.c_[clus[touch[:, 0]], touch[:, 1]], axis=0)          # (cluster, piece)
    if not len(cp):
        return np.array([], int)
    nper = np.bincount(cp[:, 0], minlength=clus.max() + 1)
    cp = cp[nper[cp[:, 0]] >= 2]
    if not len(cp):
        return np.array([], int)
    # root piece per cluster: most km
    order = np.lexsort((-ckm[cp[:, 1]], cp[:, 0]))
    cp = cp[order]
    first = np.r_[True, cp[1:, 0] != cp[:-1, 0]]
    root = dict(zip(cp[first, 0].tolist(), cp[first, 1].tolist()))
    live = np.isin(clus, list(root))
    src = np.unique([c for c, p in touch.tolist() if live[c] and root[clus[c]] == p])
    L = shapely.length(cand)
    sel = live[a] & (a != b)
    # node nc is a virtual source joined to every road touching its root piece: path cost = sum of road lengths
    m = coo_matrix((np.r_[L[b[sel]], L[src]] + 1e-3, (np.r_[a[sel], np.full(len(src), nc)], np.r_[b[sel], src])),
                   shape=(nc + 1, nc + 1)).tocsr()
    dist, pred = dijkstra(m, indices=nc, return_predecessors=True)
    keep = set()
    best: dict[tuple[int, int], int] = {}                                  # (cluster, piece) -> cand end of chain
    for c, p in touch.tolist():
        k = clus[c]
        if not live[c] or root[k] == p or not np.isfinite(dist[c]):
            continue
        if (k, p) not in best or dist[c] < dist[best[(k, p)]]:
            best[(k, p)] = c
    for c in best.values():
        while 0 <= c < nc and c not in keep:
            keep.add(c)
            c = pred[c]
    return np.array(sorted(keep), int)


def _keys(xy: np.ndarray) -> np.ndarray:
    k = np.rint(xy * KEY_CM).astype(np.int64)
    return k[:, 0] * 4_000_000_000 + k[:, 1]


def _insert(coords: np.ndarray, dists: list[float]) -> tuple[np.ndarray, np.ndarray]:
    """Insert points at distances along a polyline. Returns (new coords, indices of the inserted points)."""
    seg = np.hypot(*np.diff(coords, axis=0).T)
    cum = np.r_[0.0, np.cumsum(seg)]
    out = [coords[0]]
    marks = []
    ds = sorted(set(min(max(d, 0.0), cum[-1]) for d in dists))
    j = 0
    for i in range(1, len(coords)):
        while j < len(ds) and ds[j] <= cum[i]:
            d = ds[j]
            j += 1
            if d - cum[i - 1] < 1e-3:              # on the previous vertex
                marks.append(len(out) - 1)
                continue
            if cum[i] - d < 1e-3:                  # on this vertex
                marks.append(len(out))
                continue
            t = (d - cum[i - 1]) / seg[i - 1]
            out.append(coords[i - 1] + t * (coords[i] - coords[i - 1]))
            marks.append(len(out) - 1)
        out.append(coords[i])
    return np.array(out), np.array(sorted(set(marks)), dtype=int)


def node(g, log=print, far_snap_m: float | None = None, veto=None) -> dict:
    """Noded network -> {"edges": [(coords, cls, name, difficulty)], "connectors": n, "stats": {...}}.
    far_snap_m (F1): step 4, component-aware snap of the ends still loose after step 3. veto(list of (2, 2) metric
    connectors) -> (water, steep) boolean arrays: connectors refused (None: none refused)."""
    geoms = g.geometry.values
    coords = [np.asarray(shapely.get_coordinates(x)) for x in geoms]
    n = len(coords)
    tree = STRtree(geoms)
    extra: dict[int, list[float]] = {}         # line -> split distances
    # 2. agency lines: cut at crossings with any other line
    agency = np.flatnonzero(g["src"].to_numpy() != "geofabrik-osm")
    if len(agency):
        a_idx, b_idx = tree.query(geoms[agency], predicate="intersects")
        a_idx = agency[a_idx]
        keep = a_idx != b_idx
        for a, b in zip(a_idx[keep], b_idx[keep]):
            pts = shapely.get_parts(shapely.intersection(geoms[a], geoms[b]))
            pts = [p for p in pts if p.geom_type == "Point"]
            for p in pts:
                extra.setdefault(a, []).append(shapely.line_locate_point(geoms[a], p))
                extra.setdefault(b, []).append(shapely.line_locate_point(geoms[b], p))
    # 1. shared vertices and ends; count lines per vertex key
    keys = [_keys(c) for c in coords]
    allk = np.concatenate([np.unique(k) for k in keys])
    uk, cnt = np.unique(allk, return_counts=True)
    shared = set(uk[cnt >= 2].tolist())
    # 3. dangling ends: snap to the nearest other line within SNAP_M
    ends = []
    for i, k in enumerate(keys):
        for pos in (0, -1):
            if k[pos] not in shared and not (pos == -1 and k[0] == k[-1]):
                ends.append((i, pos))
    connectors = []
    best: dict[int, tuple[float, int]] = {}
    pairs: list[tuple[int, int]] = []
    if len(agency):
        pairs += list(zip(a_idx[keep].tolist(), b_idx[keep].tolist()))
    if ends:
        pts = shapely.points(np.array([coords[i][pos] for i, pos in ends]))
        src_i, dst_i = tree.query(pts, predicate="dwithin", distance=SNAP_M)
        for e, j in zip(src_i, dst_i):
            i = ends[e][0]
            if j == i:
                continue
            d = shapely.distance(pts[e], geoms[j])
            if e not in best or d < best[e][0]:
                best[e] = (d, j)
        for e, (d, j) in best.items():
            i, pos = ends[e]
            at = shapely.line_locate_point(geoms[j], pts[e])
            extra.setdefault(j, []).append(at)
            pairs.append((i, j))
            if d > 0.01:
                q = np.asarray(shapely.get_coordinates(shapely.line_interpolate_point(geoms[j], at)))[0]
                connectors.append(np.array([coords[i][pos], q]))
    n20 = len(connectors)                      # step-3 connectors (step 4 appends its own after these)
    far = {"far_connectors": 0, "far_vetoed_water": 0, "far_vetoed_steep": 0}
    if far_snap_m and ends:
        loose = [e for e in range(len(ends)) if e not in best]
        far = _far_snap(geoms, coords, keys, ends, loose, pts, tree, pairs, extra, connectors, far_snap_m, veto, log)
    # insert split points, collect node keys
    nodes = set(shared)
    for i in range(n):
        nodes.add(int(keys[i][0]))
        nodes.add(int(keys[i][-1]))
    for i, ds in extra.items():
        coords[i], marks = _insert(coords[i], ds)
        keys[i] = _keys(coords[i])
        nodes.update(int(v) for v in keys[i][marks])
    for c in connectors:
        nodes.update(int(v) for v in _keys(c))
    # split lines at nodes
    cls = g["cls"].to_numpy()
    names = g["name"].to_numpy()
    diff = g["difficulty"].to_numpy()
    edges = []
    for i in range(n):
        k = keys[i]
        cut = [j for j in range(len(k)) if int(k[j]) in nodes]
        if cut[0] != 0:
            cut.insert(0, 0)
        if cut[-1] != len(k) - 1:
            cut.append(len(k) - 1)
        for a, b in zip(cut[:-1], cut[1:]):
            if b > a:
                edges.append((coords[i][a:b + 1], int(cls[i]), names[i], diff[i]))
    for c in connectors:
        edges.append((c, 3, None, np.nan))
    log(f"  routing: {n} lines, {len(agency)} agency lines, {len(ends)} dangling ends, {n20} connectors, "
        f"{len(edges)} edges")
    stats = {"lines": n, "agency_lines": int(len(agency)), "dangling_ends": len(ends),
             "snapped_ends": n20 + sum(1 for e, (d, _) in best.items() if d <= 0.01) if ends else 0,
             "connectors": n20}
    if far_snap_m:
        stats.update(far, far_snap_m=far_snap_m)
    return {"edges": edges, "stats": stats}


def _far_snap(geoms, coords, keys, ends, loose, pts, tree, pairs, extra, connectors, dmax, veto, log) -> dict:
    """Step 4 (F1): join loose ends to the nearest line of another piece within dmax; appends to extra/connectors."""
    n = len(geoms)
    # pieces before step 4: lines sharing a vertex key, agency crossings and step-3 snaps
    li = np.concatenate([np.full(len(np.unique(k)), i) for i, k in enumerate(keys)])
    lk = np.concatenate([np.unique(k) for k in keys])
    o = np.argsort(lk, kind="stable")
    li, lk = li[o], lk[o]
    same = lk[1:] == lk[:-1]
    a = np.r_[li[:-1][same], [p[0] for p in pairs]].astype(int)
    b = np.r_[li[1:][same], [p[1] for p in pairs]].astype(int)
    comp = _union(n, a, b)
    out = {"far_connectors": 0, "far_vetoed_water": 0, "far_vetoed_steep": 0}
    if not loose:
        return out
    lp = pts[loose]
    s_i, d_j = tree.query(lp, predicate="dwithin", distance=dmax)
    line_of = np.array([ends[e][0] for e in loose])
    ok = comp[d_j] != comp[line_of[s_i]]
    s_i, d_j = s_i[ok], d_j[ok]
    if not len(s_i):
        return out
    d = shapely.distance(lp[s_i], geoms[d_j])
    # up to 3 nearest candidate lines per end
    o = np.lexsort((d, s_i))
    s_i, d_j, d = s_i[o], d_j[o], d[o]
    rank = np.arange(len(s_i)) - np.searchsorted(s_i, s_i)
    sel = rank < 3
    s_i, d_j, d = s_i[sel], d_j[sel], d[sel]
    at = shapely.line_locate_point(geoms[d_j], lp[s_i])
    q = shapely.get_coordinates(shapely.line_interpolate_point(geoms[d_j], at))
    p0 = shapely.get_coordinates(lp[s_i])
    segs = [np.array([p0[k], q[k]]) for k in range(len(s_i))]
    water = steep = np.zeros(len(segs), bool)
    if veto is not None:
        water, steep = veto(segs)
    good = ~water & ~steep
    # nearest first; one connector per pair of pieces (union-find over pieces)
    parent = np.arange(comp.max() + 1)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    done = set()
    tried_bad: dict[int, int] = {}
    for k in np.argsort(d, kind="stable"):
        e = int(s_i[k])
        if e in done:
            continue
        ra, rb = find(comp[line_of[e]]), find(comp[d_j[k]])
        if ra == rb:
            continue
        if not good[k]:
            tried_bad.setdefault(e, k)
            continue
        parent[ra] = rb
        done.add(e)
        j = int(d_j[k])
        extra.setdefault(j, []).append(float(at[k]))
        if d[k] > 0.01:
            connectors.append(segs[k])
        out["far_connectors"] += 1
    for e, k in tried_bad.items():
        if e not in done:
            out["far_vetoed_water"] += int(water[k])
            out["far_vetoed_steep"] += int(steep[k] and not water[k])
    log(f"  routing: far snap {dmax:.0f} m: {len(loose)} loose ends, {out['far_connectors']} joined, "
        f"{out['far_vetoed_water']} refused (water), {out['far_vetoed_steep']} refused (steep)")
    return out


def _dem_sampler(region_id: str, epsg: int):
    import rasterio
    from pyproj import Transformer
    f = paths.DATA / "work" / region_id / "terrain" / f"dem_z{DEM_ZOOM}.tif"
    if not f.exists():
        return None
    ds = rasterio.open(f)
    tr = Transformer.from_crs(epsg, ds.crs, always_xy=True)
    band = None
    nod = ds.nodata

    def sample(xy: np.ndarray) -> np.ndarray:
        nonlocal band
        if band is None:
            band = ds.read(1)          # the z13 grid fits in memory (GY z13: about 1 GB as float32)
        x, y = tr.transform(xy[:, 0], xy[:, 1])
        r, c = rasterio.transform.rowcol(ds.transform, x, y)
        r, c = np.clip(np.asarray(r), 0, band.shape[0] - 1), np.clip(np.asarray(c), 0, band.shape[1] - 1)
        v = band[r, c].astype(float)
        if nod is not None:
            v[v == nod] = np.nan
        v[v < -1000] = np.nan
        return v
    return sample


def _updown(e: np.ndarray, hyst: float = 2.0) -> tuple[float, float]:
    """Ascent and descent along an elevation series with a hysteresis threshold (filters DEM noise)."""
    e = e[~np.isnan(e)]
    if len(e) < 2:
        return 0.0, 0.0
    up = down = 0.0
    ref = e[0]
    for v in e[1:]:
        if v - ref >= hyst:
            up += v - ref
            ref = v
        elif ref - v >= hyst:
            down += ref - v
            ref = v
    return up, down


def _water_veto(region_id: str, epsg: int, log=print):
    """water(segs) -> bool array: more than WATER_VETO_M of the connector on the mask's marine, nochart or inland
    water (mask.gpkg, the pack's own water mask). None if the region has no mask."""
    import pyogrio
    f = paths.mask_gpkg(region_id)
    if not f.exists():
        log("  routing: no mask.gpkg: far snap has no water veto")
        return None
    layers = {n for n, _ in pyogrio.list_layers(f)}
    parts = []
    for lyr in ("marine", "nochart", "inland_water"):
        if lyr in layers:
            w = pyogrio.read_dataframe(f, layer=lyr, columns=[])
            parts.append(shapely.get_parts(w.to_crs(epsg).geometry.values))
    if not parts:
        return None
    polys = np.concatenate(parts)
    polys = polys[~shapely.is_empty(polys)]
    shapely.prepare(polys)
    tree = STRtree(polys)
    step = 1.0

    def water(segs):
        segs = list(segs)
        if not segs:
            return np.zeros(0, bool)
        dense = [shapely.get_coordinates(shapely.segmentize(shapely.linestrings(s), step)) for s in segs]
        who = np.repeat(np.arange(len(segs)), [len(c) for c in dense])
        pts = shapely.points(np.concatenate(dense))
        pi, ti = tree.query(pts)                       # bbox hits; then prepared point-in-polygon
        wet = np.zeros(len(pts), bool)
        wet[pi[shapely.intersects(polys[ti], pts[pi])]] = True
        # metres on water: wet sample points x spacing (the ends count half)
        on = np.bincount(who, weights=wet.astype(float), minlength=len(segs))
        L = np.array([float(np.hypot(*(s[1] - s[0]))) for s in segs])
        n = np.bincount(who, minlength=len(segs))
        return on * L / np.maximum(n - 1, 1) > WATER_VETO_M
    return water


def _steep_veto(region_id: str, epsg: int, log=print):
    """steep(segs) -> bool array: the connector passes a cell where the slope layer's slope (Horn, dem_z14.tif) is
    STEEP_VETO_DEG or more. None if the region has no DEM at that zoom."""
    import rasterio
    from pyproj import Transformer
    from rasterio.windows import Window
    f = paths.DATA / "work" / region_id / "terrain" / f"dem_z{SLOPE_ZOOM}.tif"
    if not f.exists():
        log(f"  routing: no dem_z{SLOPE_ZOOM}.tif: far snap has no steep veto")
        return None
    to_m = Transformer.from_crs(epsg, 3857, always_xy=True)
    to_ll = Transformer.from_crs(epsg, 4326, always_xy=True)

    def steep(segs):
        segs = list(segs)
        if not segs:
            return np.zeros(0, bool)
        with rasterio.open(f) as ds:
            cell = abs(ds.transform.a)
            dense = [shapely.get_coordinates(shapely.segmentize(shapely.linestrings(s), 2.0)) for s in segs]
            who = np.repeat(np.arange(len(segs)), [len(c) for c in dense])
            xy = np.concatenate(dense)
            mx, my = to_m.transform(xy[:, 0], xy[:, 1])
            _, lat = to_ll.transform(xy[:, 0], xy[:, 1])
            r, c = rasterio.transform.rowcol(ds.transform, mx, my)
            r, c = np.asarray(r), np.asarray(c)
            inside = (r >= 1) & (r < ds.height - 1) & (c >= 1) & (c < ds.width - 1)
            slope = np.zeros(len(xy))
            blk = r // 256
            for bv in np.unique(blk[inside]):
                k = np.flatnonzero(inside & (blk == bv))
                r0, r1 = r[k].min() - 1, r[k].max() + 2
                c0, c1 = c[k].min() - 1, c[k].max() + 2
                a = ds.read(1, window=Window(c0, r0, c1 - c0, r1 - r0)).astype(np.float64)
                if ds.nodata is not None:
                    a[a == ds.nodata] = np.nan
                rr, cc = r[k] - r0, c[k] - c0
                z = {(dr, dc): a[rr + dr, cc + dc] for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
                sp = cell * np.cos(np.radians(lat[k]))
                dzdx = ((z[-1, 1] + 2 * z[0, 1] + z[1, 1]) - (z[-1, -1] + 2 * z[0, -1] + z[1, -1])) / (8 * sp)
                dzdy = ((z[1, -1] + 2 * z[1, 0] + z[1, 1]) - (z[-1, -1] + 2 * z[-1, 0] + z[-1, 1])) / (8 * sp)
                s = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
                slope[k] = np.nan_to_num(s, nan=0.0)
        return np.bincount(who, weights=(slope >= STEEP_VETO_DEG).astype(float), minlength=len(segs)) > 0
    return steep


def _veto(region_id: str, epsg: int, log=print):
    water, steep = _water_veto(region_id, epsg, log), _steep_veto(region_id, epsg, log)
    if water is None and steep is None:
        return None

    def veto(segs):
        segs = list(segs)
        z = np.zeros(len(segs), bool)
        return (water(segs) if water else z), (steep(segs) if steep else z)
    return veto


def options(region_id: str) -> dict:
    """rules.routing of the region (F1): {"bridge_roads": bool, "far_snap_m": metres or None}."""
    from . import regions
    r = regions.load().get(region_id)
    o = (r.rules.get("routing") if r else None) or {}
    return {"bridge_roads": bool(o.get("bridge_roads", False)), "far_snap_m": o.get("far_snap_m")}


def build(region_id: str, bbox=None, log=print) -> dict | None:
    opt = options(region_id)
    g = read_lines(region_id, bbox, bridge=opt["bridge_roads"], log=log)
    if g is None or g.empty:
        return None
    veto = _veto(region_id, g.attrs["epsg"], log) if opt["far_snap_m"] else None
    out = from_lines(g, _dem_sampler(region_id, g.attrs["epsg"]), log, far_snap_m=opt["far_snap_m"], veto=veto)
    if opt["bridge_roads"]:
        out["stats"]["bridge_roads"] = True
    return out


def from_lines(g, dem=None, log=print, far_snap_m: float | None = None, veto=None) -> dict:
    """The routing file from walkable lines (metric CRS in g.attrs["epsg"]; columns src, cls, name, difficulty).
    `dem(xy) -> elevations` samples metres at metric coordinates, or None. far_snap_m, veto: node() step 4 (F1)."""
    from pyproj import Transformer

    epsg = g.attrs["epsg"]
    net = node(g, log, far_snap_m=far_snap_m, veto=veto)
    to_ll = Transformer.from_crs(epsg, 4326, always_xy=True)
    node_ix: dict[int, int] = {}
    node_xy: list[np.ndarray] = []
    names: dict[str, int] = {}
    cols = {k: [] for k in ("u", "v", "len", "cls", "name", "diff", "up", "down", "geom", "ele")}
    for c, cl, nm, df in net["edges"]:
        L = float(np.hypot(*np.diff(c, axis=0).T).sum())
        if L < 0.05:
            continue
        ends = []
        for p in (c[0], c[-1]):
            k = int(_keys(p[None])[0])
            if k not in node_ix:
                node_ix[k] = len(node_xy)
                node_xy.append(p)
            ends.append(node_ix[k])
        if dem is not None:
            dense = shapely.get_coordinates(shapely.segmentize(shapely.linestrings(c), 10.0))
            up, down = _updown(dem(dense))
        else:
            up = down = 0.0
        s = np.asarray(shapely.get_coordinates(shapely.simplify(shapely.linestrings(c), SIMPLIFY_M)))
        lon, lat = to_ll.transform(s[:, 0], s[:, 1])
        q = np.rint(np.c_[lon, lat] * SCALE).astype(np.int64)
        ele = dem(s) if dem is not None else np.full(len(s), np.nan)
        cols["u"].append(ends[0])
        cols["v"].append(ends[1])
        cols["len"].append(round(L, 1))
        cols["cls"].append(cl)
        if isinstance(nm, str) and nm.strip():
            nm = " ".join(nm.split())
            cols["name"].append(names.setdefault(nm, len(names)))
        else:
            cols["name"].append(-1)
        cols["diff"].append(int(df) if df == df and df is not None else 0)
        cols["up"].append(round(up, 1))
        cols["down"].append(round(down, 1))
        cols["geom"].append(np.diff(q, axis=0).ravel().tolist())          # deltas from node u, interior + end
        cols["ele"].append([None if v != v else int(round(v)) for v in ele])
    nxy = np.array(node_xy)
    lon, lat = to_ll.transform(nxy[:, 0], nxy[:, 1])
    nq = np.rint(np.c_[lon, lat] * SCALE).astype(np.int64)
    # the first vertex of each edge's geometry must be node u exactly: re-anchor deltas on the quantised node
    for i in range(len(cols["u"])):
        gq = cols["geom"][i]
        # the last vertex must land on node v: fold any rounding drift into the last delta
        tot = np.array(gq, dtype=np.int64).reshape(-1, 2).sum(axis=0) if gq else np.zeros(2, np.int64)
        drift = (nq[cols["v"][i]] - nq[cols["u"][i]]) - tot
        if gq:
            gq[-2] += int(drift[0])
            gq[-1] += int(drift[1])
    comp = components(len(nq), np.array(cols["u"]), np.array(cols["v"]), np.array(cols["len"]))
    out = {"version": VERSION, "scale": SCALE, "classes": CLASSES, "names": list(names),
           "nodes": nq.ravel().tolist(), "edges": cols,
           "stats": {**net["stats"], "nodes": len(nq), "edges": len(cols["u"]),
                     "km": round(sum(cols["len"]) / 1000, 1), **comp, "snap_m": SNAP_M,
                     "dem": f"3DEP zoom-grid z{DEM_ZOOM}" if dem is not None else None}}
    return out


def components(n: int, u: np.ndarray, v: np.ndarray, length: np.ndarray) -> dict:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    if not len(u):
        return {"components": 0, "largest_component_km_share": 0.0}
    m = coo_matrix((np.ones(len(u)), (u, v)), shape=(n, n))
    nc, lab = connected_components(m, directed=False)
    km = np.bincount(lab[u], weights=length, minlength=nc)
    return {"components": int(nc), "largest_component_km_share": round(float(km.max() / km.sum()), 4),
            "top10_components_km_share": round(float(np.sort(km)[-10:].sum() / km.sum()), 4)}


def write(region_id: str, pack_dir: Path, bbox=None, log=print) -> tuple[Path | None, dict]:
    g = build(region_id, bbox, log)
    p = pack_dir / PATH
    if g is None:
        p.unlink(missing_ok=True)
        return None, {}
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(g, separators=(",", ":")), encoding="utf-8")
    tmp.replace(p)
    log(f"  routing: {p.stat().st_size / 1e6:.1f} MB, {g['stats']}")
    return p, g["stats"]
