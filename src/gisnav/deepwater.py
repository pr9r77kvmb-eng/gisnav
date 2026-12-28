"""Deep water between the banks for the router (decision 0051 item 5; owner, 2026-12-04, chat: "Yes, GEBCO deep water").

The Bahamas routing raster has no value (255) over the deep water between the banks: the pack's ENC cells cover only
Bimini and Cay Sal (0026), and the satellite depths stop at the imagery water mask (GEBCO at most 18 m). Tongue of the
Ocean, the Northwest and Northeast Providence Channels and Exuma Sound were closed to every route.

Rule: a z14 routing cell still at 255 becomes DEEP (251, "more than 25 m") with plane-1 code CONF_GEBCO when
  - the GEBCO 2026 grid (data/raw/gebco/gebco_2026_bahamas_elev.tif, 15 arc-seconds) reads DEEP_M or deeper at the
    cell and every GEBCO pixel within CLEAR_M of it does too (bank edges, reefs and land are shallower than DEEP_M, so
    a cell near them stays closed); the distance is taken between pixel centres plus half a pixel diagonal;
  - no cell of the raster that holds a value (charted, satellite, owner) lies within CLEAR_M (a published or
    inferred depth near by is never overruled; the gap between it and the deep water stays closed).
The viewer marks routes over CONF_GEBCO amber, as unsurveyed water, and says GEBCO on tap. The map does not change.

The gap is opened along the owner's vetted lines only (0051 amendment 2026-12-05; owner, box conductor session: "Open
along owner lines"). By the rule above at least CLEAR_M of no data separates the deep water from every bank, so no
route could reach it (router verification 2026-12-05, finding 3). bridge():
  - lines: the owner-channel lines of curated/bahamas-channels-owner.geojson and the passages of
    curated/passages.geojson (depthconf.bridge_lines), each with its corridor of depthconf.OWNER_BUF_M either side;
  - a run of no-data cells along a line is bridged when routed water (a value of 1 or more that is not GEBCO's) lies
    at one end of it and GEBCO deep water at the other; runs between two banks, two deep basins, or ending at land or
    at the line's end stay closed;
  - the cells that open are the no-data cells whose centre lies in the corridor of that stretch of the line and that
    no published figure touches (depthconf.owner_tile: depth area, dredged area, charted land or unsurveyed area,
    depth contour, a sounding in the cell or its 8 neighbours, a hazard in the cell or its 8 neighbours, the pack's
    OSM land mask, the owner's own shoal / drying / coral / caution warnings). A cell with a value never changes;
  - value: the shoaler of the two ends (the routed end; the other is DEEP) and the line's own depth where it states
    one; plane 1 = CONF_BRIDGE, "bridged, inferred" (owner, 2026-12-28, item 30; until then CONF_OWNER, "owner's
    observation, high confidence"): the owner vouched for the line, nobody measured this depth;
  - all or nothing: the router steps 8-connected without cutting corners, so the opened cells must join the two ends
    4-connected inside the corridor. Where a hazard, land or a warning cuts the corridor the run opens no cell and is
    listed in the build report (bridge_blocked).
Away from the owner's lines the gap stays closed.
"""
from __future__ import annotations

import gzip
import math

import numpy as np

from . import paths

DEEP_M = 30.0            # GEBCO depth at and around the cell
CLEAR_M = 500.0          # from GEBCO water shallower than DEEP_M, land, and any routing cell with a value
CONF_GEBCO = 10          # plane-1 code: GEBCO deep water (amber in the viewer)
CONF_BRIDGE = 11         # plane-1 code: a bridged gap, depth copied from its shoaler end (inferred, amber in the viewer)
GEBCO = paths.DATA / "raw" / "gebco" / "gebco_2026_bahamas_elev.tif"
from .pipelines import regions_with as _regions_with
REGIONS = _regions_with("deep_water")     # regions.yaml pipelines (decision 0056); was {"bahamas"}
BRIDGE_NOTE = ("along the owner's channel lines and passages, the no-data cells of the line's corridor between routed "
               "water and GEBCO deep water take the shoaler end's value (and no more than the line's own depth), "
               f"plane-1 code {CONF_BRIDGE} (bridged, inferred: not measured); never land, a published figure or a cell beside a charted hazard "
               "(decision 0051, amendments 2026-12-05 and 2026-12-28)")


class GebcoDeep:
    """GEBCO pixels that are DEEP_M deep or more with every pixel within CLEAR_M deep too (lon/lat grid)."""

    def __init__(self, path=GEBCO):
        import rasterio
        from scipy.ndimage import distance_transform_edt
        with rasterio.open(path) as ds:
            elev = ds.read(1)
            self.tr = ds.transform
            self.shape = elev.shape
            lat0 = (ds.bounds.bottom + ds.bounds.top) / 2
        deep = elev <= -DEEP_M
        dy = abs(self.tr.e) * 110_700.0
        dx = self.tr.a * 111_320.0 * math.cos(math.radians(lat0 - 1.0))      # the wider (southern) end: conservative
        dist = distance_transform_edt(deep, sampling=(dy, dx))
        self.ok = dist > CLEAR_M + 0.5 * math.hypot(dx, dy)

    def at(self, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
        col = np.floor((lon - self.tr.c) / self.tr.a).astype(np.int64)
        row = np.floor((lat - self.tr.f) / self.tr.e).astype(np.int64)
        inside = (row >= 0) & (row < self.shape[0]) & (col >= 0) & (col < self.shape[1])
        out = np.zeros(lon.shape, bool)
        out[inside] = self.ok[row[inside], col[inside]]
        return out

    def tiles(self, z: int) -> set[tuple[int, int]]:
        """z tiles holding an ok pixel centre or touched by one (a pixel is wider than a z14 tile's tenth)."""
        rows, cols = np.nonzero(self.ok)
        lon = self.tr.c + (cols + 0.5) * self.tr.a
        lat = self.tr.f + (rows + 0.5) * self.tr.e
        n = 2 ** z
        out = set()
        hw, hh = abs(self.tr.a) / 2, abs(self.tr.e) / 2
        for ox in (-hw, hw):
            for oy in (-hh, hh):
                x = np.floor((lon + ox + 180) / 360 * n).astype(np.int64)
                s = np.sin(np.radians(lat + oy))
                y = np.floor((0.5 - np.log((1 + s) / (1 - s)) / (4 * np.pi)) * n).astype(np.int64)
                out |= set(zip(x.tolist(), y.tolist()))
        return out


def cell_mask(g: GebcoDeep, vals_padded: np.ndarray, x: int, y: int, P: int) -> np.ndarray:
    """256 x 256 bool: cells of z14 tile x, y that take DEEP. vals_padded: routing values of the tile with P cells of
    its neighbours around it (255 where none)."""
    from scipy.ndimage import distance_transform_edt
    from . import waterroute as W
    gx = x * W.TILE + np.arange(W.TILE) + 0.5
    gy = y * W.TILE + np.arange(W.TILE) + 0.5
    lon = np.broadcast_to(np.array([W.cell_lonlat(v, 0, W.Z_FINE)[0] for v in gx])[None, :], (W.TILE, W.TILE))
    lat = np.broadcast_to(np.array([W.cell_lonlat(0, v, W.Z_FINE)[1] for v in gy])[:, None], (W.TILE, W.TILE))
    m = g.at(lon, lat)
    if not m.any():
        return m
    m &= vals_padded[P:P + W.TILE, P:P + W.TILE] == W.NODATA
    have = vals_padded != W.NODATA
    if have.any():
        cell_m = W.WORLD / 2 ** W.Z_FINE / W.TILE * math.cos(math.radians(float(lat.min())))
        d = distance_transform_edt(~have) * cell_m
        m &= d[P:P + W.TILE, P:P + W.TILE] > CLEAR_M
    return m


def apply(tiles: dict, changed: set, log=print) -> dict:
    """Fill the deep-water cells of `tiles` ({(z, x, y): gzip blob}) in place, adding z14 tiles where there were none;
    the (x, y) of every changed z14 tile goes into `changed`."""
    from . import waterroute as W
    from .depthconf import _padded, _unpack
    g = GebcoDeep()
    cell_m = W.WORLD / 2 ** W.Z_FINE / W.TILE * math.cos(math.radians(27.6))
    P = int(math.ceil(CLEAR_M / cell_m)) + 1
    base = {(x, y): b for (z, x, y), b in tiles.items() if z == W.Z_FINE}
    cache: dict = {}

    def get(tx, ty):
        if (tx, ty) not in cache:
            bl = base.get((tx, ty))
            cache[(tx, ty)] = None if bl is None else _unpack(bl)[0]
        return cache[(tx, ty)]

    st = {"gebco_tiles_new": 0, "gebco_tiles_changed": 0, "gebco_cells": 0}
    for x, y in sorted(g.tiles(W.Z_FINE)):
        vals = _padded(get, x, y, P)
        m = cell_mask(g, vals, x, y, P)
        if not m.any():
            continue
        bl = base.get((x, y))
        if bl is None:
            dep = np.full((W.TILE, W.TILE), W.NODATA, np.uint8)
            zoc = np.zeros((W.TILE, W.TILE), np.uint8)
            rest = b""
            st["gebco_tiles_new"] += 1
        else:
            dep, zoc, rest = _unpack(bl)
            st["gebco_tiles_changed"] += 1
        dep[m], zoc[m] = W.DEEP, CONF_GEBCO
        tiles[(W.Z_FINE, x, y)] = gzip.compress(dep.tobytes() + zoc.tobytes() + rest, compresslevel=9, mtime=0)
        changed.add((x, y))
        st["gebco_cells"] += int(m.sum())
    st["gebco_km2"] = round(st["gebco_cells"] * (W.WORLD / 2 ** W.Z_FINE / W.TILE * math.cos(math.radians(24.5))) ** 2
                            / 1e6, 0)
    log(f"  gebco deep water: {st}")
    return st


# ---------------------------------------------------------------- the bridge along the owner's lines

def line_cells(line, c: float) -> tuple[np.ndarray, np.ndarray]:
    """(cells (n, 2) int64 global z14 (gx, gy), dist (n,) metres along the line) of the cells a LineString
    (EPSG:3857) passes, in order, sampled every half cell; c: cell size in EPSG:3857 metres."""
    import shapely
    from . import waterroute as W
    d = np.linspace(0.0, line.length, max(int(math.ceil(line.length / (c / 2))), 1) + 1)
    pts = shapely.line_interpolate_point(line, d)
    g = np.stack([np.floor((shapely.get_x(pts) + W.WORLD / 2) / c), np.floor((W.WORLD / 2 - shapely.get_y(pts)) / c)],
                 axis=1).astype(np.int64)
    keep = np.ones(len(g), bool)
    keep[1:] = (g[1:] != g[:-1]).any(axis=1)
    return g[keep], d[keep]


def bridge_runs(dep: np.ndarray, zoc: np.ndarray) -> list[tuple[int, int, int]]:
    """Runs of no-data cells along a line that have routed water at one end and GEBCO deep water at the other.
    dep, zoc: value and plane-1 code of the line's cells in order. Returns (i, j, v): the run is cells i .. j - 1,
    cells i - 1 and j are its two ends, v the value of the routed end."""
    from . import waterroute as W
    gebco = (dep == W.DEEP) & (zoc == CONF_GEBCO)
    water = (dep >= 1) & (dep <= W.DEEP) & ~gebco
    nod = dep == W.NODATA
    out, i, n = [], 0, len(dep)
    while i < n:
        if not nod[i]:
            i += 1
            continue
        j = i
        while j < n and nod[j]:
            j += 1
        if i > 0 and j < n:
            a, b = i - 1, j
            if (water[a] and gebco[b]) or (gebco[a] and water[b]):
                out.append((i, j, int(dep[a] if water[a] else dep[b])))
        i = j
    return out


def _joined(open_cells: set, start: tuple[int, int], goal: tuple[int, int]) -> set:
    """Cells of open_cells joined 4-connected to start, when goal is among them; else the empty set."""
    if start not in open_cells or goal not in open_cells:
        return set()
    seen, stack = {start}, [start]
    while stack:
        x, y = stack.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if q in open_cells and q not in seen:
                seen.add(q)
                stack.append(q)
    return seen if goal in seen else set()


def bridge(tiles: dict, changed: set, lines, inp: dict, log=print) -> dict:
    """Open the gap between routed water and GEBCO deep water along the owner's lines (module docstring), in place in
    `tiles` ({(z, x, y): gzip blob}, after apply()); the (x, y) of every changed z14 tile goes into `changed`.
    lines: depthconf.bridge_lines(); inp: waterroute.load_inputs plus depcnt, osm_land, owner_warn."""
    import geopandas as gpd
    from shapely.ops import substring
    from . import waterroute as W
    from .depthconf import OWNER_BUF_M, _unpack, owner_tile
    st = {"bridge_lines": 0 if lines is None else int(len(lines)), "bridge_runs": 0, "bridge_cells": 0,
          "bridge_tiles": 0, "bridges": [], "bridge_blocked": []}
    if lines is None or not len(lines):
        return st
    c = W.WORLD / 2 ** W.Z_FINE / W.TILE
    cache: dict = {}

    def get(tx, ty):
        if (tx, ty) not in cache:
            bl = tiles.get((W.Z_FINE, tx, ty))
            cache[(tx, ty)] = None if bl is None else _unpack(bl)[:2]
        return cache[(tx, ty)]

    def vget(tx, ty):
        t = get(tx, ty)
        return None if t is None else t[0]

    runs = []                                    # every run is found on the raster as it is before any bridge
    for lid, lv, geom in zip(lines["id"], lines["v"], lines["line"]):
        for part in (geom.geoms if geom.geom_type == "MultiLineString" else [geom]):
            if part.length <= 0:
                continue
            cells, dist = line_cells(part, c)
            dep = np.full(len(cells), W.NODATA, np.uint8)
            zoc = np.zeros(len(cells), np.uint8)
            tx, ty = cells[:, 0] // W.TILE, cells[:, 1] // W.TILE
            for k in sorted(set(zip(tx.tolist(), ty.tolist()))):
                t = get(*k)
                if t is not None:
                    m = (tx == k[0]) & (ty == k[1])
                    dep[m] = t[0][cells[m, 1] % W.TILE, cells[m, 0] % W.TILE]
                    zoc[m] = t[1][cells[m, 1] % W.TILE, cells[m, 0] % W.TILE]
            for i, j, v in bridge_runs(dep, zoc):
                seg = substring(part, float(dist[i - 1]), float(dist[j]))
                lat = W.cell_lonlat(float(cells[i, 0]), float(cells[i, 1]), W.Z_FINE)[1]
                k = math.cos(math.radians(lat))
                runs.append({"id": lid, "v": min(v, int(lv)), "line": seg, "geometry": seg.buffer(OWNER_BUF_M / k),
                             "ends": (tuple(cells[i - 1].tolist()), tuple(cells[j].tolist())),
                             "m": round(seg.length * k)})
    writes: dict = {}                            # (gx, gy) -> value; where two runs meet the shoaler wins
    for r in runs:
        one = gpd.GeoDataFrame({"v": [r["v"]], "id": [r["id"]], "line": [r["line"]]}, geometry=[r["geometry"]],
                               crs=3857)
        x0, y0, x1, y1 = r["geometry"].bounds
        ts = c * W.TILE
        fill, passable = set(), set(r["ends"])
        for x, y in ((x, y) for x in range(int((x0 + W.WORLD / 2) // ts), int((x1 + W.WORLD / 2) // ts) + 1)
                     for y in range(int((W.WORLD / 2 - y1) // ts), int((W.WORLD / 2 - y0) // ts) + 1)):
            oi = owner_tile(x, y, one, inp, vget, lambda *_: None)
            if oi is None:
                continue
            corr, pub = oi[0], oi[1]
            t = vget(x, y)
            vals = np.full((W.TILE, W.TILE), W.NODATA, np.uint8) if t is None else t
            for mask, dst in (((corr > 0) & ~pub & (vals == W.NODATA), fill),
                              ((corr > 0) & (vals >= 1) & (vals <= W.DEEP), passable)):
                rr, cc = np.nonzero(mask)
                dst.update(zip((x * W.TILE + cc).tolist(), (y * W.TILE + rr).tolist()))
        got = _joined(fill | passable, *r["ends"]) & fill
        rec = {"id": r["id"], "m": r["m"], "v": r["v"]}
        if not got:
            st["bridge_blocked"].append(rec)
            continue
        st["bridge_runs"] += 1
        st["bridges"].append({**rec, "cells": len(got)})
        for q in got:
            writes[q] = min(writes.get(q, W.DEEP), r["v"])
    by_tile: dict = {}
    for (gx, gy), v in writes.items():
        by_tile.setdefault((gx // W.TILE, gy // W.TILE), []).append((gy % W.TILE, gx % W.TILE, v))
    for (x, y), cells in sorted(by_tile.items()):
        bl = tiles.get((W.Z_FINE, x, y))
        if bl is None:
            dep, zoc, rest = (np.full((W.TILE, W.TILE), W.NODATA, np.uint8), np.zeros((W.TILE, W.TILE), np.uint8), b"")
        else:
            dep, zoc, rest = _unpack(bl)
        a = np.array(cells)
        assert (dep[a[:, 0], a[:, 1]] == W.NODATA).all()          # a cell with a value never changes
        dep[a[:, 0], a[:, 1]], zoc[a[:, 0], a[:, 1]] = a[:, 2], CONF_BRIDGE
        tiles[(W.Z_FINE, x, y)] = gzip.compress(dep.tobytes() + zoc.tobytes() + rest, compresslevel=9, mtime=0)
        changed.add((x, y))
    st["bridge_cells"], st["bridge_tiles"] = len(writes), len(by_tile)
    log(f"  gebco bridge along owner lines: {st['bridge_runs']} runs, {st['bridge_cells']} cells, "
        f"{len(st['bridge_blocked'])} blocked")
    return st
