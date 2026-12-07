"""Bank connectors (owner items 28 and 30, 2026-12-06; decision 0054 PROPOSED): a network of trough paths across the
shallow banks, traced from the pack's own routing raster, for the water router's connector search.

    python -m gisnav.connectors build --region bahamas [--bbox W,S,E,N] [--spacing-km 5] [--jobs N] [--gpu]
        -> data/work/<region>/connectors/connectors.pmtiles, connectors.geojson, report.json

Owner, 2026-12-06: "find specifically a series of connectors in those shallow nooks/inter-reef passages the Bahamas is
know for. It's easy to look at the sat imagery and draw smooth lines between features to get to a destination." and
"don't override satellite data". So nothing here opens, closes or changes a depth: every connector runs only through
cells the raster already holds at or above its level, and carries the least depth it crosses.

Method (input: routing/depth.pmtiles as shipped, planes 0 depth, 1 source code, 2 hard bottom, 4 channel distance):
1. Work grid z12 (4 x 4 fine cells, 35 m at lat 25): depth = the least of the 4 x 4 (no data and land close), so any
   line inside open work cells crosses only fine cells at least as deep. Passages narrower than about 35 m are lost
   (on the Bimini - Andros box the fine and the work grid join the same water at 3 and 4 ft; z11, 70 m, does not).
2. Levels LEVELS (dm = need(ft) of the slider's 3, 4, 5, 6, 8, 10 and 15 ft). At each level L a cell is open when its
   depth is >= L. Cost of a step = its length x the mean of its two cells' costs:
     1 + A x (share of BAND dm above L the cell lacks)        prefer depth over the level (troughs)
       + B x (1 - clearance / R)                               keep off the shoal edge (R work cells)
       + H in Allen Coral Atlas coral / rock (margin fading)   prefer sand (decision 0044's classes)
       + S on loose satellite estimates (code 9)
     x CH in a known channel cell (owner lines, charted and OSM channels: plane 4 = 0), so connectors join them.
   Diagonal steps only where both side cells are open (the router's move rule).
3. Hubs: a square lattice of `spacing_km`, each point moved to the cheapest open cell within a third of the spacing,
   kept where shallow bank (< SHALLOW_DM) lies within the spacing; and one hub per CH_SPACING_KM square along the open
   cells of known channels and owner lines, so narrow passages along them get hubs of their own.
4. One Dijkstra from all hubs at once gives every open cell its nearest hub by cost (a geodesic Voronoi diagram); each
   pair of hubs whose regions touch is joined by the cheapest path across their border (the geodesic Delaunay graph).
   The regions tile each body of open water, so every hub of it is joined to the others: the network has no gap where
   the water has none. A pair's path more than DETOUR x the straight distance is dropped unless the minimum spanning
   tree of the crossings needs it. Paths that meet share troughs: the union is a road network through deeper water.
5. Router plane (z11, the router's coarse grid, one uint8 plane per tile; tiles without connectors are absent):
   for each coarse cell, the largest over the paths through it of the least depth (dm) that path crosses inside the
   cell; 0 = none. Paths are made 4-connected first (a diagonal step takes the deeper side cell), so the coarse cells
   of a path form a chain the router's coarse search can follow. The router opens nothing by it: it only searches
   along cells >= the slider (waterrouting.js, connector search) and then runs its own fine search there.
6. Drawing: the paths string-pulled inside the open cells of their level (connectors.geojson; level, min_dm, km).
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np

from . import paths

LEVELS = (10, 13, 16, 19, 25, 31, 46)       # need(3, 4, 5, 6, 8, 10, 15 ft), dm
SHALLOW_DM = 46                             # 15 ft: the banks (owner: "shallow (less than 15feet)")
COST = {"a": 1.0, "band": 15, "b": 1.0, "r": 3, "h": 2.0, "hm": 3, "s": 0.5, "ch": 0.6}
SPACING_KM = 5.0
CH_SPACING_KM = 2.0                         # hubs along known channel / owner lines
DETOUR = 2.5
ZW = 12                                     # work grid zoom (4 x 4 fine cells, 35 m at lat 25)
TILE = 256
NODATA = 255
PLANE_NOTE = ("connectors (decision 0054): z11 tiles, one plane: per coarse cell the largest least depth (dm, as "
              "plane 0) of the connector paths through it, 0 = none; traced from this pack's routing raster, no depth "
              "changed")

_G: dict = {}                               # read-only arrays shared with forked workers


def need(ft: float) -> int:
    return math.ceil(round(ft * 3.048, 6))


def global_cell(lon, lat, z):
    n = TILE * 2 ** z
    s = math.sin(math.radians(lat))
    return (int(math.floor((lon + 180) / 360 * n)),
            int(math.floor((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n)))


def cell_lonlat(gx, gy, z):
    n = TILE * 2 ** z
    return gx / n * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * gy / n))))


def cell_m(lat, z=ZW):
    return 40075016.686 * math.cos(math.radians(lat)) / (TILE * 2 ** z)


# ------------------------------------------------------------------------------------------------ reading
POOL = 1 << (14 - ZW)                       # fine cells per work cell side


def read_work(raster: Path, bbox) -> dict:
    """Work arrays over bbox (whole z14 tiles): depth (least of POOL x POOL fine cells; no data and 0 -> 0), loose
    (any code 9), hard (least fine bottom distance code, 7 = none), chan (any channel cell), the global work origin."""
    from pmtiles.reader import MmapSource, Reader
    gx0, gy1 = global_cell(bbox[0], bbox[1], 14)
    gx1, gy0 = global_cell(bbox[2], bbox[3], 14)
    tx0, ty0, tx1, ty1 = gx0 // TILE, gy0 // TILE, gx1 // TILE, gy1 // TILE
    k = TILE // POOL
    H, W = (ty1 - ty0 + 1) * k, (tx1 - tx0 + 1) * k
    depth = np.zeros((H, W), np.uint8)
    loose = np.zeros((H, W), bool)
    hard = np.full((H, W), 7, np.uint8)
    chan = np.zeros((H, W), bool)
    n = TILE * TILE
    blk = lambda a: a.reshape(k, POOL, k, POOL)
    with raster.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                d = rd.get(14, tx, ty)
                if d is None:
                    continue
                a = np.frombuffer(gzip.decompress(d), np.uint8)
                p0 = a[:n].reshape(TILE, TILE).copy()
                p0[p0 == NODATA] = 0
                r, c = (ty - ty0) * k, (tx - tx0) * k
                depth[r:r + k, c:c + k] = blk(p0).min(axis=(1, 3))
                loose[r:r + k, c:c + k] = (blk(a[n:2 * n].reshape(TILE, TILE)) == 9).any(axis=(1, 3))
                if len(a) >= 3 * n:
                    hard[r:r + k, c:c + k] = (blk(a[2 * n:3 * n].reshape(TILE, TILE)) & 7).min(axis=(1, 3))
                if len(a) >= 5 * n:
                    chan[r:r + k, c:c + k] = (blk(a[4 * n:5 * n].reshape(TILE, TILE)) == 0).any(axis=(1, 3))
    return {"depth": depth, "loose": loose, "hard": hard, "chan": chan, "x0": tx0 * k, "y0": ty0 * k,
            "tiles": (tx0, ty0, tx1, ty1)}


# ------------------------------------------------------------------------------------------------ cost
def level_cost(w: dict, L: int, cm: dict = COST, nd=None) -> tuple[np.ndarray, float]:
    """(cost float32, inf where closed; seconds in the distance transform) at level L."""
    if nd is None:
        from .gpu import ndimage
        nd = ndimage()
    d = w["depth"]
    op = d >= L
    t = time.time()
    clr = np.asarray(nd.distance_transform_edt(op), dtype=np.float32)
    t_edt = time.time() - t
    c = 1 + cm["a"] * np.clip((L + cm["band"] - d.astype(np.float32)) / cm["band"], 0, 1)
    c += cm["b"] * np.clip(1 - (clr - 1) / cm["r"], 0, 1)
    del clr
    hm = cm["hm"]
    hc = w["hard"].astype(np.float32)
    c += np.where(hc <= hm, cm["h"] * (hm + 1 - hc) / (hm + 1), 0).astype(np.float32)
    c += np.where(w["loose"], cm["s"], 0).astype(np.float32)
    c *= np.where(w["chan"], cm["ch"], 1).astype(np.float32)
    c = c.astype(np.float32)
    c[~op] = np.inf
    return c, t_edt


# ------------------------------------------------------------------------------------------------ hubs
def channel_hubs(cost: np.ndarray, chan: np.ndarray, step: int) -> list[tuple[int, int]]:
    """One hub per `step` x `step` square holding open channel cells (owner lines, charted and OSM channels): the
    open channel cell nearest the square's centre, so narrow passages along known lines get their own hubs."""
    ys, xs = np.nonzero(chan & np.isfinite(cost))
    if not len(ys):
        return []
    by, bx = ys // step, xs // step
    d = (ys - (by * step + step // 2)) ** 2 + (xs - (bx * step + step // 2)) ** 2
    key = by * (1 << 20) + bx
    o = np.lexsort((d, key))
    first = np.ones(len(o), bool)
    first[1:] = key[o][1:] != key[o][:-1]
    return list(zip(ys[o][first].tolist(), xs[o][first].tolist()))


def hubs(cost: np.ndarray, depth: np.ndarray, spacing: int, chan: np.ndarray | None = None,
         ch_step: int = 0) -> np.ndarray:
    """(n, 2) rows, cols: lattice points moved to the cheapest open cell within spacing / 3, near shallow bank; and
    channel hubs every ch_step cells along open channel cells."""
    from scipy.ndimage import maximum_filter
    H, W = cost.shape
    r = max(1, spacing // 3)
    shallow = (depth > 0) & (depth < SHALLOW_DM)
    k = max(1, spacing // 8)
    near = maximum_filter(shallow[::k, ::k], size=2 * (spacing // k) + 1)
    out = []
    for y in range(spacing // 2, H, spacing):
        for x in range(spacing // 2, W, spacing):
            if not near[min(y // k, near.shape[0] - 1), min(x // k, near.shape[1] - 1)]:
                continue
            y0, y1, x0, x1 = max(0, y - r), min(H, y + r + 1), max(0, x - r), min(W, x + r + 1)
            win = cost[y0:y1, x0:x1]
            if not np.isfinite(win).any():
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1]
            score = np.where(np.isfinite(win), win + 1e-3 * np.hypot(yy - y, xx - x) / r, np.inf)
            i = int(np.argmin(score))
            out.append((y0 + i // (x1 - x0), x0 + i % (x1 - x0)))
    if chan is not None and ch_step:
        out += channel_hubs(cost, chan, ch_step)
    return np.array(sorted(set(out)), dtype=np.int64).reshape(-1, 2)


# ------------------------------------------------------------------------------------------------ paths
DIRS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def grid_graph(cost: np.ndarray):
    """(csr graph over the open cells, flat index of each node): the router's moves (8 neighbours, a diagonal only
    past two open side cells), weight = step length x the mean of the two cells' costs."""
    from scipy.sparse import csr_matrix
    op = np.isfinite(cost)
    h, w = cost.shape
    flat = np.flatnonzero(op)
    idx = np.full(h * w, -1, np.int32)
    idx[flat] = np.arange(len(flat), dtype=np.int32)
    idx = idx.reshape(h, w)
    ia, ib, wt = [], [], []
    for dy, dx in DIRS:
        ys, ye = max(0, -dy), h - max(0, dy)
        xs, xe = max(0, -dx), w - max(0, dx)
        a = op[ys:ye, xs:xe] & op[ys + dy:ye + dy, xs + dx:xe + dx]
        if dy and dx:
            a &= op[ys + dy:ye + dy, xs:xe] & op[ys:ye, xs + dx:xe + dx]
        ia.append(idx[ys:ye, xs:xe][a])
        ib.append(idx[ys + dy:ye + dy, xs + dx:xe + dx][a])
        L = math.sqrt(2) if dy and dx else 1.0
        wt.append((L * 0.5 * (cost[ys:ye, xs:xe][a] + cost[ys + dy:ye + dy, xs + dx:xe + dx][a])).astype(np.float32))
        del a
    n = len(flat)
    ia, ib, wt = np.concatenate(ia), np.concatenate(ib), np.concatenate(wt)
    G = csr_matrix((wt, (ia, ib)), shape=(n, n))
    return G, flat, (ia, ib, wt)


def voronoi_paths(cost: np.ndarray, hs: np.ndarray, detour: float = DETOUR) -> list[tuple[int, int, np.ndarray]]:
    """Connector paths between hubs whose regions touch (the geodesic Delaunay graph): one Dijkstra from all hubs at
    once labels every open cell with its nearest hub (by cost); for each pair of touching regions the cheapest
    crossing joins the two hubs. Every hub of a body of open water is joined to the others there (the regions tile
    it), so the network has no gap where the water itself has none. A pair's path more than `detour` x the straight
    distance is dropped unless it is needed for that (the pair is in the minimum spanning tree of the crossings)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra, minimum_spanning_tree
    G, flat, (ia, ib, wt) = grid_graph(cost)
    h, w = cost.shape
    node = np.full(h * w, -1, np.int64)
    node[flat] = np.arange(len(flat))
    src = node[hs[:, 0] * w + hs[:, 1]]
    keep = src >= 0
    hs, src = hs[keep], src[keep]
    dist, pred, sources = dijkstra(G, directed=True, indices=src, min_only=True, return_predecessors=True)
    del G
    hub_of = np.full(len(flat), -1, np.int64)
    hub_of[src] = np.arange(len(src))
    lab = np.where(sources >= 0, hub_of[np.maximum(sources, 0)], -1)
    la, lb = lab[ia], lab[ib]
    m = (la >= 0) & (lb >= 0) & (la < lb)
    tot = dist[ia[m]] + wt[m] + dist[ib[m]]
    pa, pb, ua, ub = la[m], lb[m], ia[m], ib[m]
    del ia, ib, wt, la, lb
    key = pa * len(src) + pb
    o = np.lexsort((tot, key))
    first = np.ones(len(o), bool)
    first[1:] = key[o][1:] != key[o][:-1]
    sel = o[first]
    pa, pb, ua, ub, tot = pa[sel], pb[sel], ua[sel], ub[sel], tot[sel]
    mst = minimum_spanning_tree(coo_matrix((tot, (pa, pb)), shape=(len(src), len(src)))).tocoo()
    in_mst = set(zip(np.minimum(mst.row, mst.col).tolist(), np.maximum(mst.row, mst.col).tolist()))
    rows, cols = flat // w, flat % w

    def trace(u):
        p = [u]
        while pred[p[-1]] >= 0:
            p.append(pred[p[-1]])
        return p
    out = []
    for a, b, u, v in zip(pa.tolist(), pb.tolist(), ua.tolist(), ub.tolist()):
        p = np.array(trace(u)[::-1] + trace(v))
        pr, pc = rows[p], cols[p]
        straight = max(1.0, float(np.hypot(*(hs[a] - hs[b]))))
        if (a, b) not in in_mst and np.hypot(np.diff(pr), np.diff(pc)).sum() > detour * straight:
            continue
        out.append((a, b, np.stack([pr, pc], axis=1)))
    return out


def four_connected(p: np.ndarray, depth: np.ndarray) -> np.ndarray:
    """The path with a side cell inserted at every diagonal step (the deeper of the two; both are open by the move
    rule), so the coarse cells it passes form a 4-connected chain."""
    out = [p[0]]
    for a, b in zip(p[:-1], p[1:]):
        if a[0] != b[0] and a[1] != b[1]:
            s1, s2 = (a[0], b[1]), (b[0], a[1])
            out.append(np.array(s1 if depth[s1] >= depth[s2] else s2))
        out.append(b)
    return np.array(out)


def level_paths(w: dict, L: int, spacing: int, ch_step: int, nd=None) -> dict:
    """One level: hubs, paths (4-connected), timings."""
    t0 = time.time()
    cost, t_edt = level_cost(w, L, nd=nd)
    hs = hubs(cost, w["depth"], spacing, w["chan"], ch_step)
    t1 = time.time()
    pl = voronoi_paths(cost, hs)
    del cost
    p4 = [((a, b), four_connected(p, w["depth"])) for a, b, p in pl]
    return {"level": L, "hubs": len(hs), "paths": p4, "edt_s": round(t_edt, 2), "search_s": round(time.time() - t1, 1),
            "s": round(time.time() - t0, 1)}


def _level_job_star(args):
    L, spacing, ch_step = args
    return level_paths(_G["w"], L, spacing, ch_step)


# ------------------------------------------------------------------------------------------------ outputs
def coarse_plane(paths_l: list[tuple[int, np.ndarray]], depth: np.ndarray, x0: int, y0: int) -> dict:
    """{(tx, ty): 256 x 256 uint8} z11 tiles: per coarse cell the largest over paths of the least depth that path
    crosses inside the cell (fine depths >= the work cell's least, so the figure is a lower bound)."""
    tiles: dict = {}
    for _, p in paths_l:
        d = depth[p[:, 0], p[:, 1]].astype(np.int64)
        gx, gy = (p[:, 1] + x0) >> (ZW - 11), (p[:, 0] + y0) >> (ZW - 11)
        key = gx * (1 << 22) + gy
        u, inv = np.unique(key, return_inverse=True)
        mn = np.full(len(u), 255, np.int64)
        np.minimum.at(mn, inv, d)
        for k, v in zip(u.tolist(), mn.tolist()):
            cx, cy = k >> 22, k & ((1 << 22) - 1)
            t = tiles.get((cx >> 8, cy >> 8))
            if t is None:
                t = tiles[(cx >> 8, cy >> 8)] = np.zeros((TILE, TILE), np.uint8)
            if v > t[cy & 255, cx & 255]:
                t[cy & 255, cx & 255] = min(v, 251)
    return tiles


def _clear(op: np.ndarray, a, b) -> bool:
    """Every work cell the segment a-b (row, col) touches is open (supercover, both side cells at a corner)."""
    y, x = int(a[0]), int(a[1])
    dy, dx = abs(int(b[0]) - y), abs(int(b[1]) - x)
    sy, sx = (1 if b[0] > y else -1 if b[0] < y else 0), (1 if b[1] > x else -1 if b[1] < x else 0)
    if not op[y, x]:
        return False
    ix = iy = 0
    while ix < dx or iy < dy:
        d = ((0.5 + ix) / dx if dx else math.inf) - ((0.5 + iy) / dy if dy else math.inf)
        if dx and (dy == 0 or d < -1e-12):
            x += sx; ix += 1
        elif dy and (dx == 0 or d > 1e-12):
            y += sy; iy += 1
        else:
            if not (op[y, x + sx] and op[y + sy, x]):
                return False
            x += sx; y += sy; ix += 1; iy += 1
        if not op[y, x]:
            return False
    return True


def pull(op: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Greedy string-pulling inside the open cells (as the router's stringPull)."""
    n = len(p)
    if n < 3:
        return p
    out, i = [p[0]], 0
    while i < n - 1:
        lo, step = i + 1, 1
        while lo + step < n and _clear(op, p[i], p[lo + step]):
            lo += step
            step *= 2
        hi = min(lo + step, n - 1)
        while hi > lo + 1:
            m = (lo + hi) // 2
            if _clear(op, p[i], p[m]):
                lo = m
            else:
                hi = m
        if hi != lo and _clear(op, p[i], p[hi]):
            lo = hi
        out.append(p[lo])
        i = lo
    return np.array(out)


def features(level: int, paths_l, depth, x0, y0) -> list[dict]:
    op = depth >= level
    out = []
    for (i, j), p in paths_l:
        q = pull(op, p)
        ll = [cell_lonlat(c + x0 + 0.5, r + y0 + 0.5, ZW) for r, c in q]
        km = sum(math.hypot((b[0] - a[0]) * 111.32 * math.cos(math.radians(a[1])), (b[1] - a[1]) * 110.57)
                 for a, b in zip(ll[:-1], ll[1:]))
        out.append({"type": "Feature", "properties": {"level_dm": level, "min_dm": int(depth[p[:, 0], p[:, 1]].min()),
                                                     "km": round(km, 3), "hubs": [int(i), int(j)]},
                    "geometry": {"type": "LineString", "coordinates": [[round(a, 6), round(b, 6)] for a, b in ll]}})
    return out


def write_pmtiles(tiles: dict, out: Path, bbox) -> int:
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    tmp = out.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for (x, y), t in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(11, *kv[0])):
            w.write_tile(zxy_to_tileid(11, x, y), gzip.compress(t.tobytes(), compresslevel=9, mtime=0))
        e7 = lambda v: int(round(v * 1e7))
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP, "min_zoom": 11,
                    "max_zoom": 11, "min_lon_e7": e7(bbox[0]), "min_lat_e7": e7(bbox[1]), "max_lon_e7": e7(bbox[2]),
                    "max_lat_e7": e7(bbox[3]), "center_zoom": 11, "center_lon_e7": e7((bbox[0] + bbox[2]) / 2),
                    "center_lat_e7": e7((bbox[1] + bbox[3]) / 2)},
                   {"name": "gisnav connectors", "format": "gisnav-connectors-v1", "planes": ["connector least depth dm"],
                    "note": PLANE_NOTE, "levels_dm": list(LEVELS)})
    tmp.replace(out)
    return out.stat().st_size


def build(raster: Path, bbox, out_dir: Path, spacing_km: float = SPACING_KM, levels=LEVELS, jobs: int = 0,
          log=print) -> dict:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = jobs or 3                        # levels at once: about 5 GB each on the Bimini - Andros box
    w = read_work(raster, bbox)
    t_read = time.time() - t0
    lat = (bbox[1] + bbox[3]) / 2
    spacing = max(8, int(round(spacing_km * 1000 / cell_m(lat))))
    ch_step = max(4, int(round(CH_SPACING_KM * 1000 / cell_m(lat))))
    log(f"  work grid z{ZW}: {w['depth'].shape[1]} x {w['depth'].shape[0]} cells, read {t_read:.1f} s; hub spacing "
        f"{spacing} cells")
    from .gpu import ndimage
    nd = ndimage()
    tiles: dict = {}
    feats: list = []
    rep_l = []
    _G["w"] = w
    if jobs == 1 or nd.gpu:
        res = (level_paths(w, L, spacing, ch_step, nd) for L in levels)
    else:
        import multiprocessing as mp
        pool = mp.get_context("fork").Pool(min(jobs, len(levels)))
        res = pool.imap(_level_job_star, [(L, spacing, ch_step) for L in levels])
    for r in res:
        L = r["level"]
        for k, t in coarse_plane([(None, p) for _, p in r["paths"]], w["depth"], w["x0"], w["y0"]).items():
            tiles[k] = np.maximum(tiles[k], t) if k in tiles else t
        f = features(L, r["paths"], w["depth"], w["x0"], w["y0"])
        feats += f
        rep_l.append({"level_dm": L, "hubs": r["hubs"], "paths": len(r["paths"]),
                      "km": round(sum(x["properties"]["km"] for x in f), 1), "edt_s": r["edt_s"],
                      "search_s": r["search_s"], "s": r["s"]})
        log(f"  level {L} dm: {rep_l[-1]}")
    if not (jobs == 1 or nd.gpu):
        pool.close()
        pool.join()
    _G.clear()
    pm = out_dir / "connectors.pmtiles"
    size = write_pmtiles(tiles, pm, bbox)
    gj = out_dir / "connectors.geojson"
    gj.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    import hashlib
    h = hashlib.sha256()
    with raster.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    rep = {"raster": str(raster), "raster_sha256": h.hexdigest(), "bbox": list(bbox), "spacing_km": spacing_km,
           "levels_dm": list(levels), "levels": rep_l,
           "coarse_tiles": len(tiles), "coarse_cells": int(sum(int((t > 0).sum()) for t in tiles.values())),
           "pmtiles_bytes": size, "geojson_bytes": gj.stat().st_size, "gpu": bool(nd.gpu),
           "work_cells": int(w["depth"].size), "seconds": round(time.time() - t0, 1), "cost": COST}
    (out_dir / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  connectors: {json.dumps({k: v for k, v in rep.items() if k != 'levels'})}")
    return rep


PILOT_BBOX = (-79.45, 24.55, -77.55, 25.95)    # Bimini - Andros Town (owner item 30)
PACK_PATH = "routing/connectors.pmtiles"


def ship(region_id: str, pack_dir: Path) -> dict | None:
    """Copy the built connectors into the pack (routing/connectors.pmtiles) and return the manifest entry, only when
    they were traced from the very raster the pack ships (routing/depth.pmtiles, by sha256); else remove a stale
    copy. The router never opens a cell by a connector, but connectors of another raster would guide it badly."""
    import hashlib
    import shutil
    wd = paths.work(region_id, "connectors")
    src, rep_f, dst = wd / "connectors.pmtiles", wd / "report.json", pack_dir / PACK_PATH
    depth = pack_dir / "routing" / "depth.pmtiles"
    ok = src.exists() and rep_f.exists() and depth.exists()
    if ok:
        rep = json.loads(rep_f.read_text(encoding="utf-8"))
        h = hashlib.sha256()
        with depth.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        ok = rep.get("raster_sha256") == h.hexdigest()
    if not ok:
        dst.unlink(missing_ok=True)
        return None
    shutil.copyfile(src, dst)
    return {"file": PACK_PATH, "format": "gisnav-connectors-v1", "zoom": 11, "levels_dm": rep.get("levels_dm", list(LEVELS)),
            "bbox": rep["bbox"], "note": PLANE_NOTE}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.connectors")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--region", default="bahamas")
    b.add_argument("--raster", type=Path)
    b.add_argument("--bbox", help="W,S,E,N (default: the region's)")
    b.add_argument("--spacing-km", type=float, default=SPACING_KM)
    b.add_argument("--jobs", type=int, default=0)
    b.add_argument("--out", type=Path)
    b.add_argument("--gpu", action="store_true", help="distance transform on the GPU (GISNAV_GPU=1)")
    b.add_argument("--levels", help="comma-separated dm (default: all of LEVELS)")
    a = ap.parse_args(argv)
    if a.gpu:
        os.environ["GISNAV_GPU"] = "1"
    raster = a.raster or paths.PACKS / a.region / "routing" / "depth.pmtiles"
    if a.bbox:
        bbox = tuple(float(v) for v in a.bbox.split(","))
    else:
        from . import regions
        bbox = tuple(regions.get(a.region).box.bbox)
    out = a.out or paths.work(a.region, "connectors")
    levels = tuple(int(v) for v in a.levels.split(",")) if a.levels else LEVELS
    build(raster, bbox, out, a.spacing_km, levels=levels, jobs=a.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
