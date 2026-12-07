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
import zlib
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
def channel_hubs(cost: np.ndarray, chan: np.ndarray, step: int, origin=(0, 0)) -> list[tuple[int, int]]:
    """One hub per `step` x `step` square holding open channel cells (owner lines, charted and OSM channels): the
    open channel cell nearest the square's centre, so narrow passages along known lines get their own hubs.
    origin: the global work cell (row, col) of cost[0, 0]; the squares are laid in global cells, so overlapping
    blocks of a block build put the same hubs in the same places."""
    ys, xs = np.nonzero(chan & np.isfinite(cost))
    if not len(ys):
        return []
    oy, ox = origin
    by, bx = (ys + oy) // step, (xs + ox) // step
    d = (ys + oy - (by * step + step // 2)) ** 2 + (xs + ox - (bx * step + step // 2)) ** 2
    key = by * (1 << 20) + bx
    o = np.lexsort((d, key))
    first = np.ones(len(o), bool)
    first[1:] = key[o][1:] != key[o][:-1]
    return list(zip(ys[o][first].tolist(), xs[o][first].tolist()))


def hubs(cost: np.ndarray, depth: np.ndarray, spacing: int, chan: np.ndarray | None = None,
         ch_step: int = 0, origin=(0, 0)) -> np.ndarray:
    """(n, 2) rows, cols: lattice points moved to the cheapest open cell within spacing / 3, near shallow bank; and
    channel hubs every ch_step cells along open channel cells. origin: the global work cell (row, col) of
    cost[0, 0]; the lattice and the shallow-bank sampling are laid in global cells (block builds, build_blocks)."""
    from scipy.ndimage import maximum_filter
    H, W = cost.shape
    oy, ox = origin
    r = max(1, spacing // 3)
    shallow = (depth > 0) & (depth < SHALLOW_DM)
    k = max(1, spacing // 8)
    sy, sx = (-oy) % k, (-ox) % k                  # first sampled row / col: a global multiple of k
    near = maximum_filter(shallow[sy::k, sx::k], size=2 * (spacing // k) + 1)
    out = []
    for y in range((spacing // 2 - oy) % spacing, H, spacing):
        for x in range((spacing // 2 - ox) % spacing, W, spacing):
            if not near[min(max(y - sy, 0) // k, near.shape[0] - 1), min(max(x - sx, 0) // k, near.shape[1] - 1)]:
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
        out += channel_hubs(cost, chan, ch_step, origin)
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
    src = node[hs[:, 0] * w + hs[:, 1]] if len(hs) else np.zeros(0, np.int64)
    keep = src >= 0
    hs, src = hs[keep], src[keep]
    if len(src) < 2:                                # no pair to join (open ocean, a block without bank)
        return []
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


def level_paths(w: dict, L: int, spacing: int, ch_step: int, nd=None, origin=(0, 0)) -> dict:
    """One level: hubs, paths (4-connected), timings. origin: see hubs (block builds lay the lattice globally)."""
    t0 = time.time()
    cost, t_edt = level_cost(w, L, nd=nd)
    hs = hubs(cost, w["depth"], spacing, w["chan"], ch_step, origin)
    t1 = time.time()
    pl = voronoi_paths(cost, hs) if len(hs) >= 2 else []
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


# ------------------------------------------------------------------------------------------------ block build
# The whole region (item 32, owner 2026-12-06 "Queue it after #260") in overlapping blocks, so one process stays near
# 4 GB (the Bimini - Andros box, 2.66 deg2, took 6.2 GB one level at a time): each block traces its core plus a margin
# with the hub lattice laid in global work cells (hubs(origin)), so two blocks put the same hubs, and in the overlap
# the same paths, in the same places. A block keeps a connected group of its paths only when the group reaches its
# core (a group lying wholly in its margin is the neighbour's to trace, with more water round it); the router plane is
# the union (per cell the largest value) of every block's. seam_check then labels the open water of the whole region
# at each level and counts the network pieces in each body of water: one network per body is what one seamless build
# gives (voronoi_paths), so a second piece is a break.
CORE_DEG = 1.0
MARGIN_DEG = 0.2
GB_PER_DEG2 = 2.4                           # measured peak of a block process per deg2 of its calc box (see report)
FREE_GB = 4.0                               # never start a block that would leave less memory available than this


def spacing_cells(bbox, spacing_km: float = SPACING_KM) -> tuple[int, int]:
    """(hub spacing, channel hub step) in work cells, one value for the whole region (its middle latitude)."""
    lat = (bbox[1] + bbox[3]) / 2
    return (max(8, int(round(spacing_km * 1000 / cell_m(lat)))),
            max(4, int(round(CH_SPACING_KM * 1000 / cell_m(lat)))))


def block_plan(bbox, core_deg: float = CORE_DEG, margin_deg: float = MARGIN_DEG) -> list[dict]:
    """Blocks tiling bbox: core boxes of about core_deg (a partition of bbox), calc = core + margin_deg, clipped to
    bbox. Ids r<row from north>c<col from west>."""
    W, S, E, N = bbox
    nx, ny = max(1, math.ceil((E - W) / core_deg - 1e-9)), max(1, math.ceil((N - S) / core_deg - 1e-9))
    dx, dy = (E - W) / nx, (N - S) / ny
    r6 = lambda t: [round(v, 6) for v in t]
    out = []
    for j in range(ny):
        for i in range(nx):
            core = (W + i * dx, N - (j + 1) * dy, W + (i + 1) * dx, N - j * dy)
            calc = (max(W, core[0] - margin_deg), max(S, core[1] - margin_deg), min(E, core[2] + margin_deg),
                    min(N, core[3] + margin_deg))
            out.append({"id": f"r{j}c{i}", "core": r6(core), "calc": r6(calc)})
    return out


def _deg2(b) -> float:
    return (b[2] - b[0]) * (b[3] - b[1])


def _core_cells(core) -> tuple[int, int, int, int]:
    """Global work cells (gx0, gy0, gx1, gy1), end exclusive, of a core box."""
    gx0, gy0 = global_cell(core[0], core[3], ZW)
    gx1, gy1 = global_cell(core[2], core[1], ZW)
    return gx0, gy0, gx1 + 1, gy1 + 1


def keep_core_groups(paths_l, x0: int, y0: int, core_cells) -> list:
    """The paths of the connected groups (hubs joined by paths) that reach the core (global cells, end exclusive)."""
    par: dict = {}

    def find(a):
        while par.setdefault(a, a) != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for (a, b), _ in paths_l:
        par[find(a)] = find(b)
    gx0, gy0, gx1, gy1 = core_cells
    reach = set()
    for (a, _), p in paths_l:
        gy, gx = p[:, 0] + y0, p[:, 1] + x0
        if ((gx >= gx0) & (gx < gx1) & (gy >= gy0) & (gy < gy1)).any():
            reach.add(find(a))
    return [(k, p) for k, p in paths_l if find(k[0]) in reach]


def _sha256(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_block(raster: Path, blk: dict, bdir: Path, params: dict, log=print) -> dict:
    """One block (run in its own process by build_blocks): tiles.npz (z11 router plane tiles, "tx_ty"), cells.npz
    (per level the 4-connected path cells in global work cells: gy_L, gx_L, n_L path lengths), features.geojson.gz,
    block.json (stats, the params it was built with, peak memory)."""
    t0 = time.time()
    bdir.mkdir(parents=True, exist_ok=True)
    from .gpu import ndimage
    nd = ndimage()
    w = read_work(raster, blk["calc"])
    x0, y0 = w["x0"], w["y0"]
    cc = _core_cells(blk["core"])
    tiles: dict = {}
    cells: dict = {}
    feats: list = []
    rep_l = []
    for L in params["levels_dm"]:
        r = level_paths(w, L, params["spacing"], params["ch_step"], nd, origin=(y0, x0))
        kept = keep_core_groups(r["paths"], x0, y0, cc)
        for k, t in coarse_plane(kept, w["depth"], x0, y0).items():
            tiles[k] = np.maximum(tiles[k], t) if k in tiles else t
        cells[f"gy_{L}"] = np.concatenate([p[:, 0] + y0 for _, p in kept]).astype(np.int32) if kept else np.zeros(0, np.int32)
        cells[f"gx_{L}"] = np.concatenate([p[:, 1] + x0 for _, p in kept]).astype(np.int32) if kept else np.zeros(0, np.int32)
        cells[f"n_{L}"] = np.array([len(p) for _, p in kept], np.int32)
        f = features(L, kept, w["depth"], x0, y0)
        feats += f
        rep_l.append({"level_dm": L, "hubs": r["hubs"], "paths": len(r["paths"]), "kept": len(kept),
                      "km": round(sum(x["properties"]["km"] for x in f), 1), "s": r["s"]})
    np.savez_compressed(bdir / "tiles.npz", **{f"{x}_{y}": t for (x, y), t in tiles.items()})
    np.savez_compressed(bdir / "cells.npz", **cells)
    with gzip.open(bdir / "features.geojson.gz", "wt", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh)
    peak = _peak_gb()
    rep = {**blk, "params": params, "levels": rep_l, "work_cells": int(w["depth"].size), "coarse_tiles": len(tiles),
           "seconds": round(time.time() - t0, 1), "peak_gb": round(peak, 2), "gpu": bool(nd.gpu)}
    (bdir / "block.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  block {blk['id']}: {rep['seconds']} s, peak {rep['peak_gb']} GB, "
        f"paths {[x['kept'] for x in rep_l]}")
    return rep


def _peak_gb() -> float:
    """Peak resident memory of this process, GB: ru_maxrss on Linux (KiB), the peak working set on Windows (which has
    no module resource; the laptop builds too)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                               "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                               "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        c = PMC()
        c.cb = ctypes.sizeof(c)
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        ok = k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return c.PeakWorkingSetSize / 1024 ** 3 if ok else 0.0
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 ** 2


def _mem_available_gb() -> float:
    if sys.platform == "win32":
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
                (n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile",
                                                  "ullAvailPageFile", "ullTotalVirtual", "ullAvailVirtual",
                                                  "ullAvailExtendedVirtual")]
        m = MS()
        m.dwLength = ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.ullAvailPhys / 1024 ** 3
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024 ** 2
    except OSError:
        pass
    return 1e9


def build_blocks(raster: Path, bbox, out_dir: Path, core_deg: float = CORE_DEG, margin_deg: float = MARGIN_DEG,
                 workers: int = 1, levels=LEVELS, spacing_km: float = SPACING_KM, gpu: bool = False,
                 check: bool = True, region_bbox=None, log=print) -> dict:
    """The whole region in blocks (block_plan), each in its own process, at most `workers` at once and only while the
    memory available stays over FREE_GB after the block's estimate (GB_PER_DEG2 x its area, raised to the largest
    measured). Resumable: a block whose block.json holds the same params is kept. The raster is first copied into
    out_dir/blocks (a rebuild of the work raster during the run cannot change what is traced). Then merge and, with
    check, seam_check; report.json records all of it."""
    import shutil
    import subprocess
    t0 = time.time()
    bd = out_dir / "blocks"
    bd.mkdir(parents=True, exist_ok=True)
    snap = bd / "raster.pmtiles"
    sha = _sha256(raster)
    if not snap.exists() or _sha256(snap) != sha:
        shutil.copyfile(raster, snap)
    spacing, ch_step = spacing_cells(bbox, spacing_km)
    params = {"raster_sha256": sha, "levels_dm": list(levels), "spacing": spacing, "ch_step": ch_step,
              "core_deg": core_deg, "margin_deg": margin_deg, "cost": COST, "detour": DETOUR, "zw": ZW}
    plan = block_plan(bbox, core_deg, margin_deg)
    (bd / "plan.json").write_text(json.dumps({"params": params, "blocks": plan}, indent=1), encoding="utf-8")

    def done(b):
        f = bd / b["id"] / "block.json"
        return f.exists() and json.loads(f.read_text(encoding="utf-8")).get("params") == params
    todo = [b for b in plan if not done(b)]
    shutil.rmtree(bd / "stitch", ignore_errors=True)
    log(f"  {len(plan)} blocks ({core_deg} deg + {margin_deg} deg margin), {len(plan) - len(todo)} done, "
        f"spacing {spacing} cells, raster {sha[:12]}")
    per = GB_PER_DEG2
    running: list = []
    env = dict(os.environ, **({"GISNAV_GPU": "1"} if gpu else {}))
    src_dir = str(Path(__file__).resolve().parents[1])          # the block processes run this very code
    env["PYTHONPATH"] = os.pathsep.join([src_dir] + [v for v in env.get("PYTHONPATH", "").split(os.pathsep) if v])
    while todo or running:
        for p, b, t in list(running):
            if p.poll() is not None:
                running.remove((p, b, t))
                if p.returncode != 0:
                    raise RuntimeError(f"block {b['id']} failed (exit {p.returncode}); see {bd / b['id'] / 'log.txt'}")
                rep = json.loads((bd / b["id"] / "block.json").read_text(encoding="utf-8"))
                per = max(per, rep["peak_gb"] / max(_deg2(b["calc"]), 1e-6))
                log(f"  block {b['id']} done: {rep['seconds']} s, peak {rep['peak_gb']} GB "
                    f"({len(plan) - len(todo) - len(running)}/{len(plan)})")
        while todo and len(running) < workers:
            b = todo[0]
            need = per * _deg2(b["calc"])
            if running and _mem_available_gb() - need < FREE_GB:
                break
            todo.pop(0)
            (bd / b["id"]).mkdir(exist_ok=True)
            lf = (bd / b["id"] / "log.txt").open("w")
            cmd = [sys.executable, "-m", "gisnav.connectors", "block", "--raster", str(snap), "--out",
                   str(bd / b["id"]), "--block", json.dumps(b), "--params", json.dumps(params)]
            running.append((subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env), b, time.time()))
        time.sleep(1.0)
    whole = region_bbox is None or [round(v, 6) for v in region_bbox] == [round(v, 6) for v in bbox]
    rep = merge_blocks(bd, plan, params, out_dir, bbox, coverage="region" if whole else "box", log=log)
    rep["raster"] = str(raster)
    if check:
        first = seam_check(snap, bbox, bd, plan, levels, stitch=True, log=log)
        if first["pass"]:
            rep["seams"] = first
        else:                                       # join the pieces, merge again, check again (no stitching)
            plan2 = plan + [{"id": "stitch"}]
            rep = {**merge_blocks(bd, plan2, params, out_dir, bbox, coverage=rep["coverage"], log=log),
                   "raster": str(raster)}
            rep["seams_before_stitch"] = first
            rep["seams"] = seam_check(snap, bbox, bd, plan2, levels, log=log)
    blocks = [json.loads((bd / b["id"] / "block.json").read_text(encoding="utf-8")) for b in plan]
    rep["blocks"] = {"n": len(plan), "core_deg": core_deg, "margin_deg": margin_deg, "workers": workers,
                     "peak_gb_max": max(b["peak_gb"] for b in blocks),
                     "block_seconds_sum": round(sum(b["seconds"] for b in blocks), 1),
                     "slowest": max(blocks, key=lambda b: b["seconds"])["id"]}
    rep["seconds"] = round(time.time() - t0, 1)
    (out_dir / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  connectors: {json.dumps({k: v for k, v in rep.items() if k not in ('levels', 'seams')})}")
    return rep


def merge_blocks(bd: Path, plan: list[dict], params: dict, out_dir: Path, bbox, coverage: str = "region",
                 log=print) -> dict:
    """connectors.pmtiles (the union of the blocks' router planes, per cell the largest), connectors.geojson (the
    blocks' lines, a line traced the same by two blocks kept once) and the report's common part."""
    tiles: dict = {}
    for b in plan:
        z = np.load(bd / b["id"] / "tiles.npz")
        for k in z.files:
            key = tuple(int(v) for v in k.split("_"))
            t = z[k]
            tiles[key] = np.maximum(tiles[key], t) if key in tiles else t
    pm = out_dir / "connectors.pmtiles"
    size = write_pmtiles(tiles, pm, bbox)
    gj = out_dir / "connectors.geojson"
    tmp = gj.with_suffix(".tmp")
    seen: set = set()
    per_level: dict = {}
    n = dup = 0
    with tmp.open("w", encoding="utf-8") as out:
        out.write('{"type": "FeatureCollection", "features": [')
        for b in plan:
            with gzip.open(bd / b["id"] / "features.geojson.gz", "rt", encoding="utf-8") as fh:
                feats = json.load(fh)["features"]
            for f in feats:
                key = (f["properties"]["level_dm"], json.dumps(f["geometry"]["coordinates"]))
                h = hash(key)
                if h in seen:
                    dup += 1
                    continue
                seen.add(h)
                out.write(("," if n else "") + json.dumps(f))
                n += 1
                L = f["properties"]["level_dm"]
                s = per_level.setdefault(L, {"level_dm": L, "lines": 0, "km": 0.0})
                s["lines"] += 1
                s["km"] += f["properties"]["km"]
        out.write("]}")
    tmp.replace(gj)
    for s in per_level.values():
        s["km"] = round(s["km"], 1)
    rep = {"raster_sha256": params["raster_sha256"], "bbox": list(bbox), "coverage": coverage,
           "spacing_km": SPACING_KM, "spacing_cells": params["spacing"], "levels_dm": params["levels_dm"],
           "levels": [per_level[L] for L in sorted(per_level)], "duplicate_lines_dropped": dup,
           "coarse_tiles": len(tiles), "coarse_cells": int(sum(int((t > 0).sum()) for t in tiles.values())),
           "pmtiles_bytes": size, "geojson_bytes": gj.stat().st_size, "cost": COST}
    log(f"  merged {len(plan)} blocks: {size} bytes, {len(tiles)} tiles, {n} lines ({dup} duplicates dropped)")
    return rep


def read_depth(raster: Path, bbox) -> tuple[np.ndarray, int, int]:
    """Work-grid depth (read_work's, the least of the 4 x 4 fine cells; no data 0) over bbox, and its global origin."""
    from pmtiles.reader import MmapSource, Reader
    gx0, gy1 = global_cell(bbox[0], bbox[1], 14)
    gx1, gy0 = global_cell(bbox[2], bbox[3], 14)
    tx0, ty0, tx1, ty1 = gx0 // TILE, gy0 // TILE, gx1 // TILE, gy1 // TILE
    k = TILE // POOL
    depth = np.zeros(((ty1 - ty0 + 1) * k, (tx1 - tx0 + 1) * k), np.uint8)
    n = TILE * TILE
    memo: dict = {}
    with raster.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                d = rd.get(14, tx, ty)
                if d is None:
                    continue
                key = (len(d), hash(d))                  # open ocean tiles repeat (deduplicated in the archive)
                blk = memo.get(key)
                if blk is None:
                    z = zlib.decompressobj(16 + zlib.MAX_WBITS)          # plane 0 only: stop after it
                    p0 = np.frombuffer(z.decompress(d, n), np.uint8)[:n].reshape(TILE, TILE).copy()
                    p0[p0 == NODATA] = 0
                    blk = p0.reshape(k, POOL, k, POOL).min(axis=(1, 3))
                    if len(memo) < 8192:
                        memo[key] = blk
                depth[(ty - ty0) * k:(ty - ty0 + 1) * k, (tx - tx0) * k:(tx - tx0 + 1) * k] = blk
    return depth, tx0 * k, ty0 * k


def _join(depth: np.ndarray, L: int, src: np.ndarray, dst: np.ndarray, W: int, pad0: int = 300,
          max_cells: float = 16e6):
    """The cheapest path (row, col cells of depth, 4-connected) from a cell of src to a cell of dst (flat keys of
    depth) through cells >= L only, with the connectors' trough term; or None. Searched in a window round src grown
    (x2) until it reaches dst, up to the whole grid. A window over max_cells is searched on a min-pooled grid (f x f
    work cells a cell, f the least that fits): a pooled cell is open only when all its cells are >= L, so the path,
    walked back cell by cell through open pooled cells, stays >= L (two pieces of one sea can lie 100-200 km apart
    across deep water with no hub between, which a seamless build joins by one long tree path)."""
    from scipy.sparse.csgraph import dijkstra
    H = depth.shape[0]
    ys, xs = src // W, src % W
    dy, dx = dst // W, dst % W
    pad = pad0
    while True:
        y0, y1 = max(0, int(ys.min()) - pad), min(H, int(ys.max()) + pad + 1)
        x0, x1 = max(0, int(xs.min()) - pad), min(W, int(xs.max()) + pad + 1)
        whole = y0 == 0 and x0 == 0 and y1 == H and x1 == W
        if ((dy >= y0) & (dy < y1) & (dx >= x0) & (dx < x1)).any():
            f = max(1, math.ceil(math.sqrt((y1 - y0) * (x1 - x0) / max_cells)))
            h, w = (y1 - y0) // f, (x1 - x0) // f
            sub = depth[y0:y0 + h * f, x0:x0 + w * f]
            if f > 1:
                sub = sub.reshape(h, f, w, f).min(axis=(1, 3))
            cost = 1 + COST["a"] * np.clip((L + COST["band"] - sub.astype(np.float32)) / COST["band"], 0, 1)
            cost = np.where(sub >= L, cost, np.inf).astype(np.float32)
            G, flat, _ = grid_graph(cost)
            node = np.full(cost.size, -1, np.int64)
            node[flat] = np.arange(len(flat))

            def nodes(r, c):
                r, c = (r - y0) // f, (c - x0) // f
                ok = (r >= 0) & (c >= 0) & (r < h) & (c < w)
                n = node[r[ok] * w + c[ok]]
                return n, np.flatnonzero(ok)[n >= 0], n[n >= 0]
            _, si, sn = nodes(ys, xs)
            _, ti, tn = nodes(dy, dx)
            if len(sn) and len(tn):
                dist, pred, srcs = dijkstra(G, directed=True, indices=np.unique(sn), min_only=True,
                                            return_predecessors=True)
                if np.isfinite(dist[tn]).any():
                    k = int(np.argmin(dist[tn]))
                    u = int(tn[k])
                    p = [u]
                    while pred[p[-1]] >= 0:
                        p.append(int(pred[p[-1]]))
                    p = p[::-1]
                    a = int(si[np.flatnonzero(sn == p[0])[0]])          # a src cell inside the first pooled cell
                    q = four_connected(np.stack([flat[np.array(p)] // w, flat[np.array(p)] % w], axis=1), sub)
                    out = [(int(ys[a]), int(xs[a]))]
                    for r, c in q.tolist():                              # centres of the pooled cells, in work cells
                        cy, cx = y0 + r * f + f // 2, x0 + c * f + f // 2
                        while out[-1][0] != cy:
                            out.append((out[-1][0] + (1 if cy > out[-1][0] else -1), out[-1][1]))
                        while out[-1][1] != cx:
                            out.append((out[-1][0], out[-1][1] + (1 if cx > out[-1][1] else -1)))
                    e = int(ti[k])
                    ty, tx = int(dy[e]), int(dx[e])
                    while out[-1][0] != ty:
                        out.append((out[-1][0] + (1 if ty > out[-1][0] else -1), out[-1][1]))
                    while out[-1][1] != tx:
                        out.append((out[-1][0], out[-1][1] + (1 if tx > out[-1][1] else -1)))
                    path = np.array(out)
                    if (depth[path[:, 0], path[:, 1]] >= L).all():
                        return path
        if whole:
            return None
        pad *= 2


def seam_check(raster: Path, bbox, bd: Path, plan: list[dict], levels=LEVELS, stitch: bool = False,
               log=print) -> dict:
    """Per level: label the open work cells of the whole region (4-connected: the router's moves, a diagonal only past
    two open side cells, join the same cells), join the blocks' path cells into network pieces (4-neighbours), and
    count the pieces in each body of water. One piece per body is a seamless network; every further piece is listed
    with its place and its distance to the nearest inner block edge (a calc box side inside the region).
    stitch: join every further piece to the largest of its body by the cheapest path through water at the level
    (_join), as a seamless build's network would join them, and write those paths as the pseudo-block bd/stitch
    (merged with the blocks; the check must then be run again without stitch)."""
    from scipy import ndimage as ndi
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    t0 = time.time()
    cache = bd / f"depth-z{ZW}-{_sha256(raster)[:16]}-{'_'.join(f'{v:g}' for v in bbox)}.npz"
    if cache.exists():
        z = np.load(cache)
        depth, X0, Y0 = z["depth"], int(z["x0"]), int(z["y0"])
    else:
        depth, X0, Y0 = read_depth(raster, bbox)
        np.savez(cache, depth=depth, x0=X0, y0=Y0)
    H, W = depth.shape
    log(f"  seam check: work grid {W} x {H}, read {time.time() - t0:.0f} s")
    edges_x, edges_y = set(), set()                # inner calc box sides, global work cells
    for b in (q for q in plan if "calc" in q):         # not the stitch pseudo-block
        c = _core_cells(b["calc"])
        for v, lim in ((b["calc"][0], bbox[0]), (b["calc"][2], bbox[2])):
            if abs(v - lim) > 1e-9:
                edges_x.add(global_cell(v, b["calc"][1], ZW)[0])
        for v, lim in ((b["calc"][1], bbox[1]), (b["calc"][3], bbox[3])):
            if abs(v - lim) > 1e-9:
                edges_y.add(global_cell(b["calc"][0], v, ZW)[1])
        del c
    ex, ey = np.array(sorted(edges_x)), np.array(sorted(edges_y))
    out = []
    stitched: dict = {}
    for L in levels:
        t1 = time.time()
        lab, nlab = ndi.label(depth >= L)
        gy = np.concatenate([np.load(bd / b["id"] / "cells.npz")[f"gy_{L}"] for b in plan]).astype(np.int64)
        gx = np.concatenate([np.load(bd / b["id"] / "cells.npz")[f"gx_{L}"] for b in plan]).astype(np.int64)
        key = np.unique((gy - Y0) * W + (gx - X0))
        if not len(key):
            out.append({"level_dm": L, "pieces": 0, "bodies": 0, "split_bodies": 0, "extra_pieces": []})
            del lab
            continue
        ia, ib = [], []
        for d, ok in ((1, (key % W) < W - 1), (W, key < (H - 1) * W)):
            j = np.searchsorted(key, key + d)
            j = np.minimum(j, len(key) - 1)
            m = ok & (key[j] == key + d)
            ia.append(np.nonzero(m)[0])
            ib.append(j[m])
        ia, ib = np.concatenate(ia), np.concatenate(ib)
        g = coo_matrix((np.ones(len(ia), np.int8), (ia, ib)), shape=(len(key), len(key)))
        npc, pc = connected_components(g, directed=False)
        body = lab.ravel()[key]
        bad_cells = int((body == 0).sum())          # a path cell on closed water: never (the paths keep to it)
        del lab
        if stitch:
            st_l = stitched.setdefault(L, [])
        # pieces per body
        pb = np.full(npc, -1, np.int64)
        pb[pc] = body
        size = np.bincount(pc, minlength=npc)
        order = np.lexsort((-size, pb))
        first = np.ones(npc, bool)
        first[1:] = pb[order][1:] != pb[order][:-1]
        extra = order[~first]
        rows = []
        for p in extra[np.argsort(-size[extra])].tolist():
            sel = key[pc == p]
            cy, cx = sel // W + Y0, sel % W + X0
            my, mx = int(np.median(cy)), int(np.median(cx))
            lon, lat = cell_lonlat(mx + 0.5, my + 0.5, ZW)
            dx = int(np.abs(ex[:, None] - cx[None, :]).min()) if len(ex) else 10 ** 9
            dy = int(np.abs(ey[:, None] - cy[None, :]).min()) if len(ey) else 10 ** 9
            rows.append({"cells": int(size[p]), "at": [round(lon, 4), round(lat, 4)],
                         "edge_km": round(min(dx, dy) * cell_m(lat) / 1000, 1)})
            if stitch:
                main = order[first][np.searchsorted(pb[order][first], pb[p])]
                jp = _join(depth, L, sel, key[pc == main], W)
                rows[-1]["stitch_cells"] = None if jp is None else int(len(jp))
                if jp is not None:
                    st_l.append(((-1, -1), jp))
        out.append({"level_dm": L, "pieces": int(npc), "bodies": int(len(np.unique(body[body > 0]))),
                    "split_bodies": int(len(np.unique(pb[extra]))), "path_cells": int(len(key)),
                    "cells_on_closed": bad_cells, "extra_pieces": rows, "s": round(time.time() - t1, 1)})
        log(f"  seam check {L} dm: {out[-1]['pieces']} pieces in {out[-1]['bodies']} bodies, "
            f"{len(rows)} extra pieces {rows[:5]}")
    res = {"levels": out, "seconds": round(time.time() - t0, 1),
           "pass": all(not r["extra_pieces"] and not r.get("cells_on_closed") for r in out)}
    if stitch:
        sd = bd / "stitch"
        sd.mkdir(exist_ok=True)
        tiles: dict = {}
        cells: dict = {}
        feats: list = []
        for L in levels:
            pl = stitched.get(L, [])
            for k, t in coarse_plane(pl, depth, X0, Y0).items():
                tiles[k] = np.maximum(tiles[k], t) if k in tiles else t
            cells[f"gy_{L}"] = np.concatenate([q[:, 0] + Y0 for _, q in pl]).astype(np.int32) if pl else np.zeros(0, np.int32)
            cells[f"gx_{L}"] = np.concatenate([q[:, 1] + X0 for _, q in pl]).astype(np.int32) if pl else np.zeros(0, np.int32)
            cells[f"n_{L}"] = np.array([len(q) for _, q in pl], np.int32)
            feats += features(L, pl, depth, X0, Y0) if pl else []
        np.savez_compressed(sd / "tiles.npz", **{f"{x}_{y}": t for (x, y), t in tiles.items()})
        np.savez_compressed(sd / "cells.npz", **cells)
        with gzip.open(sd / "features.geojson.gz", "wt", encoding="utf-8") as fh:
            json.dump({"type": "FeatureCollection", "features": feats}, fh)
        res["stitched"] = sum(len(v) for v in stitched.values())
        res["stitch_km"] = round(sum(f["properties"]["km"] for f in feats), 1)
    return res


PILOT_BBOX = (-79.45, 24.55, -77.55, 25.95)    # Bimini - Andros Town (owner item 30)
PACK_PATH = "routing/connectors.pmtiles"


class ConnectorsStale(RuntimeError):
    """The staged connectors do not belong to the pack being assembled (another raster, or the pilot box only)."""


def rebuild_hint(region_id: str) -> str:
    return (f"rebuild them from the raster the pack ships, after `python -m gisnav.channels routing` and before "
            f"`python -m gisnav build --region {region_id} --layers assemble`: `python scripts/peak.py nice -n 10 "
            f"python -m gisnav.connectors blocks --region {region_id} --workers 2` (whole Bahamas: see "
            f"data/work/{region_id}/connectors/report.json for the last run's time and peak); or ship without "
            f"connectors on purpose with GISNAV_CONNECTORS=off")


def ship(region_id: str, pack_dir: Path) -> dict | None:
    """Copy the built connectors into the pack (routing/connectors.pmtiles) and return the manifest entry. Only the
    whole-region build (build_blocks, report coverage "region") traced from the very raster the pack ships
    (routing/depth.pmtiles, by sha256) is copied. Staged connectors of another raster or of a box only (the
    Bimini - Andros pilot) raise ConnectorsStale, so a rebuild never ships the pilot or stale connectors and never
    drops them silently (pg-run #260 note 3). A region without staged connectors ships none. GISNAV_CONNECTORS=off:
    none, on purpose (a stale copy is removed)."""
    import shutil
    import warnings
    wd = paths.DATA / "work" / region_id / "connectors"
    src, rep_f, dst = wd / "connectors.pmtiles", wd / "report.json", pack_dir / PACK_PATH
    depth = pack_dir / "routing" / "depth.pmtiles"
    if os.environ.get("GISNAV_CONNECTORS", "").lower() in ("off", "0", "no"):
        dst.unlink(missing_ok=True)
        warnings.warn("GISNAV_CONNECTORS=off: the pack ships without bank connectors", stacklevel=2)
        return None
    if not (src.exists() and rep_f.exists() and depth.exists()):
        dst.unlink(missing_ok=True)
        return None
    rep = json.loads(rep_f.read_text(encoding="utf-8"))
    why = []
    if rep.get("coverage") != "region":
        why.append(f"they cover the box {rep.get('bbox')} only, not the whole region")
    sha = _sha256(depth)
    if rep.get("raster_sha256") != sha:
        why.append(f"they were traced from raster {str(rep.get('raster_sha256'))[:12]}, the pack ships "
                   f"{sha[:12]} ({depth})")
    if why:
        dst.unlink(missing_ok=True)
        raise ConnectorsStale(f"{src}: not shipped: {'; '.join(why)}. {rebuild_hint(region_id)}")
    shutil.copyfile(src, dst)
    return {"file": PACK_PATH, "format": "gisnav-connectors-v1", "zoom": 11, "levels_dm": rep.get("levels_dm", list(LEVELS)),
            "bbox": rep["bbox"], "note": PLANE_NOTE}


def for_pack(region_id: str, pack_dir: Path) -> Path | None:
    """The connectors the app would load with this pack: the pack's own routing/connectors.pmtiles, else the staged
    whole-region file the next assemble would ship (same raster sha256), else None. For pack tests and benches."""
    own = pack_dir / PACK_PATH
    if own.exists():
        return own
    wd = paths.DATA / "work" / region_id / "connectors"
    src, rep_f, depth = wd / "connectors.pmtiles", wd / "report.json", pack_dir / "routing" / "depth.pmtiles"
    if not (src.exists() and rep_f.exists() and depth.exists()):
        return None
    rep = json.loads(rep_f.read_text(encoding="utf-8"))
    return src if rep.get("coverage") == "region" and rep.get("raster_sha256") == _sha256(depth) else None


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
    k = sub.add_parser("blocks", help="the whole region in overlapping blocks (item 32), merged and seam-checked")
    k.add_argument("--region", default="bahamas")
    k.add_argument("--raster", type=Path, help="default: the raster the next assemble ships (waterroute.ship_source)")
    k.add_argument("--bbox", help="W,S,E,N (default: the region's)")
    k.add_argument("--core-deg", type=float, default=CORE_DEG)
    k.add_argument("--margin-deg", type=float, default=MARGIN_DEG)
    k.add_argument("--workers", type=int, default=1)
    k.add_argument("--levels", help="comma-separated dm (default: all of LEVELS)")
    k.add_argument("--out", type=Path)
    k.add_argument("--gpu", action="store_true")
    k.add_argument("--no-check", action="store_true")
    o = sub.add_parser("block", help="one block (run by blocks)")
    o.add_argument("--raster", type=Path, required=True)
    o.add_argument("--out", type=Path, required=True)
    o.add_argument("--block", required=True)
    o.add_argument("--params", required=True)
    s = sub.add_parser("seams", help="seam check of a finished block build")
    s.add_argument("--region", default="bahamas")
    s.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "block":
        build_block(a.raster, json.loads(a.block), a.out, json.loads(a.params))
        return 0
    if a.cmd == "seams":
        out = a.out or paths.work(a.region, "connectors")
        plan = json.loads((out / "blocks" / "plan.json").read_text(encoding="utf-8"))
        from . import regions
        blocks = plan["blocks"] + ([{"id": "stitch"}] if (out / "blocks" / "stitch" / "cells.npz").exists() else [])
        r = seam_check(out / "blocks" / "raster.pmtiles", tuple(regions.get(a.region).box.bbox), out / "blocks",
                       blocks, tuple(plan["params"]["levels_dm"]))
        (out / "seams.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
        return 0 if r["pass"] else 1
    if a.cmd == "blocks":
        from . import regions, waterroute
        raster = a.raster or waterroute.ship_source(a.region) or paths.PACKS / a.region / "routing" / "depth.pmtiles"
        bbox = tuple(float(v) for v in a.bbox.split(",")) if a.bbox else tuple(regions.get(a.region).box.bbox)
        levels = tuple(int(v) for v in a.levels.split(",")) if a.levels else LEVELS
        rep = build_blocks(raster, bbox, a.out or paths.work(a.region, "connectors"), a.core_deg, a.margin_deg,
                           a.workers, levels, gpu=a.gpu, check=not a.no_check,
                           region_bbox=tuple(regions.get(a.region).box.bbox))
        return 0 if rep.get("seams", {}).get("pass", True) else 1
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
