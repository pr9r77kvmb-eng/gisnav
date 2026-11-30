"""Route-planning graph (owner item O5, option A): trails and minor roads noded into one walkable network.

Written by the assemble step to packs/<id>/routing/trails.json (format: docs/pack-format.md section 1). The viewers
snap taps to it and fill the route between taps with the shortest path.

Noding, in a metric CRS (UTM zone of the region centre):
1. a vertex shared by two lines (OSM junctions share nodes) or a line end is a graph node;
2. a line from a source other than OSM (USFS, NPS) is cut where it crosses any other line: agency lines do not share
   vertices with OSM;
3. a dangling end (touched by no other line) within SNAP_M of another line is joined to the nearest point on it by a
   short connector edge (measured for O5: 90 % of GY and 95 % of SF trail ends meet another line within 20 m).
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
SIDEWALK = {"footway", "steps"}  # unnamed ones outside protected areas are town sidewalks: left out
# index used in the file; road = minor or service road, major = tertiary to trunk (a walk along it is a last resort)
CLASSES = ["trail", "track", "road", "connector", "major"]
DEM_ZOOM = 13
SCALE = 1e5                      # lon/lat stored as integers of 1e-5 degree (about 1 m)


def _utm(bbox) -> int:
    lon = (bbox[0] + bbox[2]) / 2
    return 32600 + int((lon + 180) // 6) + 1


def read_lines(region_id: str, bbox=None):
    """Walkable lines -> GeoDataFrame (LineStrings, metric CRS) with cls, name, difficulty, src."""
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
                                   columns=["src", "name", "subclass", "difficulty", "access", "foot"],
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
        r = pyogrio.read_dataframe(f, layer="transportation", columns=["src", "name", "class", "subclass", "access"],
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
    g = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=parts[0].crs)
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
        g = g.drop(index=road[drop]).reset_index(drop=True)
    elif len(road):
        g = g.drop(index=road).reset_index(drop=True)
    g.attrs["epsg"] = epsg
    return g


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


def node(g, log=print) -> dict:
    """Noded network -> {"edges": [(coords, cls, name, difficulty)], "connectors": n, "stats": {...}}."""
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
    if ends:
        pts = shapely.points(np.array([coords[i][pos] for i, pos in ends]))
        src_i, dst_i = tree.query(pts, predicate="dwithin", distance=SNAP_M)
        best: dict[int, tuple[float, int]] = {}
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
            if d > 0.01:
                q = np.asarray(shapely.get_coordinates(shapely.line_interpolate_point(geoms[j], at)))[0]
                connectors.append(np.array([coords[i][pos], q]))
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
    log(f"  routing: {n} lines, {len(agency)} agency lines, {len(ends)} dangling ends, {len(connectors)} connectors, "
        f"{len(edges)} edges")
    return {"edges": edges, "stats": {"lines": n, "agency_lines": int(len(agency)), "dangling_ends": len(ends),
                                      "snapped_ends": len(connectors) + sum(1 for e, (d, _) in best.items() if d <= 0.01)
                                      if ends else 0, "connectors": len(connectors)}}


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


def build(region_id: str, bbox=None, log=print) -> dict | None:
    g = read_lines(region_id, bbox)
    if g is None or g.empty:
        return None
    return from_lines(g, _dem_sampler(region_id, g.attrs["epsg"]), log)


def from_lines(g, dem=None, log=print) -> dict:
    """The routing file from walkable lines (metric CRS in g.attrs["epsg"]; columns src, cls, name, difficulty).
    `dem(xy) -> elevations` samples metres at metric coordinates, or None."""
    from pyproj import Transformer

    epsg = g.attrs["epsg"]
    net = node(g, log)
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
