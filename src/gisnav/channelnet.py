"""Imagery-led channel network for the banks (owner principle 2026-12-06, owner item 28; decision 0055, ACCEPTED for
routing by the owner's word 2026-12-07: the pruned pieces are a routing plane, no overlay, no switch).

    python -m gisnav.channelnet pilot [--region bahamas] [--bbox W,S,E,N] [--gpu] [--connectors connectors.pmtiles]
                                      [--raster routing/depth.pmtiles]
        -> data/work/<region>/channelnet/channelnet.geojson, channelnet-own.pmtiles, channelnet-overlay.json, report.json
    assemble: ship() -> planes 1 (pruned pieces) and 2 (zones, gisnav.reef) of routing/connectors.pmtiles (see
              "routing plane")

Owner, 2026-12-06: "the best way to find channels using out chart is with satellite imagery and inferred depth
readings, look at the pictures and infer from the underwater features the bathymetry corroborate with nearby estimates
and then pitch your way through obstructions."

Nothing here opens, closes or changes a depth. The steps:

1. Feature reading (`surface`, `valley`, `centrelines`, `thin`, `chains`). The satellite depth estimate (sdb grid band
   1, also where band 3, the routable mask, is off: the picture shows the channel going on) is read as a surface. A
   trough is where that surface curves down across one direction at some width (the most negative eigenvalue of the
   Hessian at SIGMAS, times sigma squared: about the depth of the trough below its flanks, cm). Its centre-line is the
   ridge of that response (non-maximum suppression across the trough, hysteresis STRONG / WEAK), thinned to one pixel
   and cut into pieces of at most PIECE_PX. The same filter on the picture's darkness says whether the trough shows
   in the photo itself (`seen`), apart from the depth model.
2. Corroboration (`strict_level`, `feature_dm`, `Evidence`). Each piece is checked against the routing raster the
   pack ships, on its fine cells:
     strict_dm  the highest slider level at which fine cells join the piece's two ends inside CORRIDOR_M of it (4-
                connected, as the router's moves): the way a boat would pick through, not the line as drawn;
     line_dm    the least depth on the line as drawn;
     feat_dm    the feature reading: the deepest estimate across the trough, median of FEAT_WIN samples along it
                (one odd pixel does not break a trough, a bar across it does), less the pack's margin; never above
                what charted cells in the corridor allow (published depths win);
     evidence   laser depths (ICESat-2), charted soundings, owner lines, known channels and AIS transits near it,
                hard bottom and loose-estimate shares.
   Class: A strict-open and backed by a source other than the satellite estimate; B strict-open, estimate only;
   C the feature reads open but the raster's cells do not join (a visible channel the per-pixel depths close);
   pieces that read closed either way are dropped.
3. Router plane (`plane`, `write_pmtiles`): z11 tiles in the format of gisnav.connectors (decision 0054), plane 0 the
   strict level per coarse cell, so the router's connector search can follow the pieces; planes 1 and 2 (feature
   level, class) are the proposed v2 and are ignored by today's router. With `--connectors` the bank connectors of
   0054 are merged in: they are the open-bank tier of the same network.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

LEVELS = (10, 13, 16, 19, 25, 31, 46)       # need(3, 4, 5, 6, 8, 10, 15 ft) in dm, as gisnav.connectors
TILE = 256
ZF, ZW, ZC = 14, 13, 11                     # fine cells, work grid (2 x 2 fine, 17 m at lat 25), router coarse grid
NODATA = 255
SURF_CAP_CM = 700                           # the surface is read to 7 m: the banks, not the shelf edge
SIGMAS = (1.0, 2.0, 4.0, 8.0)               # work pixels: troughs about 35 to 280 m wide
STRONG, WEAK = 30.0, 12.0                   # cm of trough below its flanks: seed and continuation of a centre-line
MIN_WATER_CM = 30                           # a centre-line runs over water the estimate shows
SPUR_PX, MIN_PX, PIECE_PX = 6, 18, 90       # spurs dropped, shortest line kept (0.3 km), longest piece (1.5 km)
CORRIDOR_M = 100.0
END_CELLS = 3.0                             # fine cells round a piece's end that count as that end: pieces that share
                                            # an end pixel then join through the same water
FEAT_WIN = 5                                # samples (work pixels) of the along-trough median
FEAT_REACH = 3                              # work pixels either side searched for the trough's deepest estimate
MARGIN_CM = {7: 30.48, 9: 60.96}            # 0050 / 0051: estimate less 1 ft, less 2 ft outside the routable mask
SEEN = 4.0                                  # picture response (per mille of log reflectance) that counts as visible
LASER_M, LASER_TOL_M, LASER_N = 60.0, 0.6, 3
OWNER_M, SOUND_M, AIS_MIN = 150.0, 250.0, 5
CLASS = {"A": 1, "B": 2, "C": 3}
PLANE_NOTE = ("channel network (decision 0055 PROPOSED): z11 tiles; plane 0 the highest slider level (dm) at which the "
              "pack's fine cells join along the traced piece through the coarse cell, 0 = none (format of "
              "gisnav-connectors-v1); plane 1 the feature-read level; plane 2 the class (1 A, 2 B, 3 C). No depth changed")


def need(ft: float) -> int:
    return math.ceil(round(ft * 3.048, 6))


def global_cell(lon: float, lat: float, z: int) -> tuple[float, float]:
    n = TILE * 2 ** z
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360 * n, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def cell_lonlat(gx: float, gy: float, z: int) -> tuple[float, float]:
    n = TILE * 2 ** z
    return gx / n * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * gy / n))))


# ------------------------------------------------------------------------------------------------ feature reading
def surface(est_cm: np.ndarray, deep: np.ndarray | None = None) -> np.ndarray:
    """The depth surface the troughs are read from (cm, float32): the estimate where it shows water, 0 on land, drying
    sand and no data, SURF_CAP_CM where `deep` (water with no estimate that the raster holds deep), capped at
    SURF_CAP_CM. A 3 x 3 median takes single odd pixels out of the shape; depths are never taken from it."""
    from scipy.ndimage import median_filter
    d = np.where(est_cm > 0, est_cm, 0).astype(np.float32)
    if deep is not None:
        d[deep & (est_cm <= 0)] = SURF_CAP_CM
    np.minimum(d, SURF_CAP_CM, out=d)
    return median_filter(d, size=3)


def valley(d: np.ndarray, sigmas=SIGMAS, nd=None) -> tuple[np.ndarray, np.ndarray]:
    """(response, angle): how far the surface d dips across its most curved direction, the largest over `sigmas` of
    sigma^2 x (minus the smallest Hessian eigenvalue), 0 where it does not dip; and the angle of that direction
    (radians, row axis = 0). d is larger in the trough (a depth, or a darkness)."""
    if nd is None:
        from .gpu import ndimage
        nd = ndimage()
    d = np.asarray(d, np.float32)
    best = np.zeros(d.shape, np.float32)
    ang = np.zeros(d.shape, np.float32)
    for s in sigmas:
        hrr = nd.gaussian_filter(d, s, order=(2, 0))
        hcc = nd.gaussian_filter(d, s, order=(0, 2))
        hrc = nd.gaussian_filter(d, s, order=(1, 1))
        r = (np.sqrt(((hrr - hcc) / 2) ** 2 + hrc ** 2) - (hrr + hcc) / 2) * (s * s)
        m = r > best
        best[m] = r[m]
        ang[m] = (0.5 * np.arctan2(2 * hrc, hrr - hcc) + np.pi / 2)[m]
    return best, ang


def ridge(resp: np.ndarray, ang: np.ndarray) -> np.ndarray:
    """Pixels whose response is not below either neighbour across the trough (non-maximum suppression)."""
    dr = np.round(np.cos(ang)).astype(np.intp)
    dc = np.round(np.sin(ang)).astype(np.intp)
    h, w = resp.shape
    rr, cc = np.indices(resp.shape, sparse=True)
    a = resp[np.clip(rr + dr, 0, h - 1), np.clip(cc + dc, 0, w - 1)]
    b = resp[np.clip(rr - dr, 0, h - 1), np.clip(cc - dc, 0, w - 1)]
    return (resp >= a) & (resp >= b) & (resp > 0)


def hysteresis(cand: np.ndarray, resp: np.ndarray, strong: float = STRONG, weak: float = WEAK) -> np.ndarray:
    """Candidate pixels at or over `weak` that hang together (8-connected) with one at or over `strong`."""
    from scipy.ndimage import label
    lab, n = label(cand & (resp >= weak), structure=np.ones((3, 3), bool))
    if not n:
        return np.zeros(cand.shape, bool)
    keep = np.zeros(n + 1, bool)
    keep[np.unique(lab[cand & (resp >= strong)])] = True
    keep[0] = False
    return keep[lab]


def centrelines(d: np.ndarray, nd=None, sigmas=SIGMAS, strong: float = STRONG, weak: float = WEAK,
                block: int = 4096) -> tuple[np.ndarray, np.ndarray]:
    """(mask, response as uint8 cm) of trough centre-lines on the surface d, filtered in blocks with an overlap of four
    of the widest sigma (the GPU holds one block)."""
    h, w = d.shape
    pad = int(4 * max(sigmas)) + 2
    cand = np.zeros(d.shape, bool)
    r8 = np.zeros(d.shape, np.uint8)
    for r0 in range(0, h, block):
        for c0 in range(0, w, block):
            a0, a1, b0, b1 = max(0, r0 - pad), min(h, r0 + block + pad), max(0, c0 - pad), min(w, c0 + block + pad)
            resp, ang = valley(d[a0:a1, b0:b1], sigmas, nd)
            m = ridge(resp, ang)
            sl = (slice(r0 - a0, r0 - a0 + min(block, h - r0)), slice(c0 - b0, c0 - b0 + min(block, w - c0)))
            cand[r0:r0 + block, c0:c0 + block] = m[sl]
            r8[r0:r0 + block, c0:c0 + block] = np.clip(resp[sl], 0, 255).astype(np.uint8)
    cand &= (d >= MIN_WATER_CM) & (d < SURF_CAP_CM)
    return hysteresis(cand, r8, strong, weak), r8


def thin(mask: np.ndarray, max_iter: int = 40) -> np.ndarray:
    """Zhang-Suen thinning to one-pixel lines (8-connected)."""
    m = np.pad(mask, 1).astype(bool)
    for _ in range(max_iter):
        changed = False
        for step in (0, 1):
            p2, p3, p4 = m[:-2, 1:-1], m[:-2, 2:], m[1:-1, 2:]
            p5, p6, p7 = m[2:, 2:], m[2:, 1:-1], m[2:, :-2]
            p8, p9 = m[1:-1, :-2], m[:-2, :-2]
            nb = [p2, p3, p4, p5, p6, p7, p8, p9]
            b = np.zeros(mask.shape, np.uint8)
            for p in nb:
                b += p
            a = np.zeros(mask.shape, np.uint8)
            for p, q in zip(nb, nb[1:] + nb[:1]):
                a += ~p & q
            if step == 0:
                c = ~(p2 & p4 & p6) & ~(p4 & p6 & p8)
            else:
                c = ~(p2 & p4 & p8) & ~(p2 & p6 & p8)
            kill = m[1:-1, 1:-1] & (b >= 2) & (b <= 6) & (a == 1) & c
            if kill.any():
                m[1:-1, 1:-1][kill] = False
                changed = True
        if not changed:
            break
    return m[1:-1, 1:-1]


_ORTH = ((-1, 0), (1, 0), (0, -1), (0, 1))
_DIAG = ((-1, -1), (-1, 1), (1, -1), (1, 1))


def chains(skel: np.ndarray, spur_px: int = SPUR_PX, min_px: int = MIN_PX, piece_px: int = PIECE_PX) -> list[np.ndarray]:
    """The thinned mask as pixel chains ((n, 2) rows, cols) between ends and junctions: a diagonal link is dropped
    where an orthogonal pixel already joins the two; spurs under spur_px at a junction and lines under min_px go;
    chains are cut into pieces of at most piece_px."""
    pts = {(int(r), int(c)) for r, c in zip(*np.nonzero(skel))}
    adj: dict = {}
    for (r, c) in pts:
        n = [(r + dr, c + dc) for dr, dc in _ORTH if (r + dr, c + dc) in pts]
        for dr, dc in _DIAG:
            q = (r + dr, c + dc)
            if q in pts and (r + dr, c) not in pts and (r, c + dc) not in pts:
                n.append(q)
        adj[(r, c)] = n

    def walk():
        seen, out = set(), []
        nodes = [p for p, n in adj.items() if len(n) != 2]
        for p in nodes:
            for q in adj[p]:
                if (p, q) in seen:
                    continue
                ch, a, b = [p, q], p, q
                seen.add((p, q))
                while len(adj[b]) == 2:
                    nx = adj[b][0] if adj[b][1] == a else adj[b][1]
                    a, b = b, nx
                    ch.append(b)
                seen.add((b, a))
                out.append(ch)
        done = {x for ch in out for x in ch}
        for p in adj:                                   # closed loops with no end or junction
            if p in done or len(adj[p]) != 2:
                continue
            ch, a, b = [p, adj[p][0]], p, adj[p][0]
            while b != p and len(ch) <= len(adj):
                nx = adj[b][0] if adj[b][1] == a else adj[b][1]
                a, b = b, nx
                ch.append(b)
            done.update(ch)
            out.append(ch)
        return out

    out = walk()
    if spur_px:                                         # one round: drop short dangling chains at junctions, re-walk
        drop = [ch for ch in out if len(ch) < spur_px
                and ((len(adj[ch[0]]) == 1) != (len(adj[ch[-1]]) == 1))]
        if drop:
            for ch in drop:
                if ch[0] not in adj or ch[-1] not in adj:       # two spurs of one junction pixel
                    continue
                body = ch[1:] if len(adj[ch[0]]) > 2 else ch[:-1]
                for p in body:
                    if p in adj and len(adj[p]) <= 2:
                        for q in adj.pop(p):
                            if q in adj and p in adj[q]:
                                adj[q].remove(p)
            out = walk()
    res = []
    for ch in out:
        if len(ch) < min_px:
            continue
        a = np.array(ch, np.int32)
        k = max(1, math.ceil((len(a) - 1) / piece_px))
        cut = np.linspace(0, len(a) - 1, k + 1).round().astype(int)
        res += [a[i:j + 1] for i, j in zip(cut[:-1], cut[1:]) if j > i]
    return res


# ------------------------------------------------------------------------------------------------ corroboration
def _corridor(shape, rc: np.ndarray, half: float) -> tuple[np.ndarray, np.ndarray]:
    """(corridor mask, distance to the line) on a window of `shape`; rc the line's cells in window coordinates."""
    from scipy.ndimage import distance_transform_edt
    line = np.zeros(shape, bool)
    for a, b in zip(rc[:-1], rc[1:]):
        n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]), 1)) * 2
        t = np.linspace(0, 1, n + 1)
        line[np.round(a[0] + (b[0] - a[0]) * t).astype(int), np.round(a[1] + (b[1] - a[1]) * t).astype(int)] = True
    dist = distance_transform_edt(~line)
    return dist <= half, dist


def strict_level(depth: np.ndarray, rc: np.ndarray, half: float, levels=LEVELS, free: np.ndarray | None = None) -> int:
    """The highest of `levels` at which cells of `depth` (dm, NODATA / 0 closed) join the first and the last point of
    the line rc (cells of this window, each end taken with the cells within END_CELLS of it) inside `half` cells of
    the line, moving through edges only (the router's rule: a
    diagonal needs both side cells). `free`: cells counted open at every level. 0 = none."""
    from scipy.ndimage import label
    cor, dist = _corridor(depth.shape, rc, half)
    ok = (depth != NODATA) & (depth > 0)
    ends = []
    for p in (rc[0], rc[-1]):
        e = np.zeros(depth.shape, bool)
        r0, c0 = int(p[0]), int(p[1])
        er = min(half, END_CELLS)
        h = int(math.ceil(er))
        a0, a1 = max(0, r0 - h), min(depth.shape[0], r0 + h + 1)
        b0, b1 = max(0, c0 - h), min(depth.shape[1], c0 + h + 1)
        rr, cc = np.ogrid[a0:a1, b0:b1]
        e[a0:a1, b0:b1] = (rr - r0) ** 2 + (cc - c0) ** 2 <= er * er
        ends.append(e & cor)
    for lv in sorted(levels, reverse=True):
        op = cor & ok & (depth >= lv)
        if free is not None:
            op |= cor & free
        lab, n = label(op)
        if n and np.intersect1d(lab[ends[0] & op], lab[ends[1] & op]).size:
            return int(lv)
    return 0


def feature_dm(thalweg_cm: np.ndarray, margin_cm: float, win: int = FEAT_WIN) -> int:
    """The feature reading of a piece (dm, rounded down): the least, along the trough, of the median of `win`
    neighbouring samples of its deepest estimate, less the margin. A single odd sample does not set it; a bar as long
    as half the window does."""
    from scipy.ndimage import median_filter
    t = np.asarray(thalweg_cm, np.float32)
    if len(t) >= win:
        t = median_filter(t, size=win, mode="nearest")
    return max(0, int(math.floor((float(t.min()) - margin_cm) / 10)))


def to_level(dm: int, levels=LEVELS) -> int:
    """The highest slider level not over dm (0 = under the lowest)."""
    return max((lv for lv in levels if lv <= dm), default=0)


@dataclass
class Evidence:
    laser_n: int = 0                # ICESat-2 bins within LASER_M
    laser_d: float | None = None    # median laser depth minus estimate, m (the laser is not reduced to the datum)
    sound_n: int = 0                # charted soundings within SOUND_M
    sound_min_dm: int | None = None
    owner: bool = False             # an owner line within OWNER_M
    chan: float = 0.0               # share of the piece on known channel cells (plane 4 of the routing raster)
    ais: int = 0                    # most AIS transits (2023) in a cell along it
    hard: float = 0.0               # share over hard bottom (coral, rock: plane 2)
    loose: float = 0.0              # share on loose estimates (code 9)
    seen: float = 0.0               # share where the picture itself shows the trough
    charted: float = 0.0            # share on cells whose depth is a published figure (code under 7)

    def backed(self) -> list[str]:
        """The sources other than the satellite estimate that support passage here."""
        out = []
        if self.owner:
            out.append("owner")
        if self.chan >= 0.3:
            out.append("channel")
        if self.ais >= AIS_MIN:
            out.append("ais")
        if self.laser_n >= LASER_N and self.laser_d is not None and self.laser_d >= -LASER_TOL_M:
            out.append("laser")
        if self.charted >= 0.5:
            out.append("chart")
        return out


def classify(strict_dm: int, feat_dm: int, ev: Evidence, floor: int = LEVELS[0]) -> str | None:
    """A, B, C or None (dropped): see the module text."""
    if strict_dm >= floor:
        return "A" if ev.backed() else "B"
    if feat_dm >= floor:
        return "C"
    return None


@dataclass
class Piece:
    rc: np.ndarray                  # work-grid pixels (rows, cols)
    strict_dm: int = 0
    line_dm: int = 0
    feat_dm: int = 0
    cls: str | None = None
    km: float = 0.0
    resp: float = 0.0               # median trough response, cm
    ev: Evidence = field(default_factory=Evidence)


def tag(rc: np.ndarray, w: dict) -> Piece:
    """One piece checked against the routing raster and the evidence layers in w (see `read_inputs`)."""
    p = Piece(rc=rc)
    f = rc.astype(np.int64) * 2 + 1                                 # fine cells (a work pixel is 2 x 2 of them)
    half = CORRIDOR_M / w["fine_m"]
    pad = int(math.ceil(half)) + 2
    H, W = w["dep14"].shape
    r0, r1 = max(0, int(f[:, 0].min()) - pad), min(H, int(f[:, 0].max()) + pad + 1)
    c0, c1 = max(0, int(f[:, 1].min()) - pad), min(W, int(f[:, 1].max()) + pad + 1)
    dep = np.asarray(w["dep14"][r0:r1, c0:c1])
    code = np.asarray(w["code14"][r0:r1, c0:c1])
    loc = f - (r0, c0)
    p.strict_dm = strict_level(dep, loc, half)
    v = dep[loc[:, 0], loc[:, 1]]
    p.line_dm = 0 if (v == NODATA).any() else int(v.min())
    sat = (code == 7) | (code == 9)
    chart_dm = strict_level(dep, loc, half, free=sat & (dep != NODATA))     # what published cells alone allow
    r, c = rc[:, 0], rc[:, 1]
    cd = w["code"][r, c]
    p.ev.loose = float((cd == 9).mean())
    p.ev.charted = float(((cd > 0) & (cd < 7)).mean())
    p.ev.hard = float((w["hard"][r, c] <= 1).mean())
    p.ev.chan = float(w["chan"][r, c].mean())
    p.ev.seen = float((w["seen"][r, c] >= SEEN).mean()) if "seen" in w else 0.0
    p.ev.owner = bool(w["owner"][r, c].any()) if "owner" in w else False
    p.ev.ais = int(w["ais"][r, c].max()) if "ais" in w else 0
    margin = MARGIN_CM[9] if p.ev.loose > 0.5 else MARGIN_CM[7]
    p.feat_dm = min(to_level(feature_dm(w["thal"][r, c], margin)), chart_dm)
    p.feat_dm = max(p.feat_dm, p.strict_dm)
    if w.get("laser") is not None:
        tree, depth_m = w["laser"]
        idx = sorted({i for ix in tree.query_ball_point(rc[::3].astype(float), LASER_M / w["work_m"]) for i in ix})
        if idx:
            rr = np.clip(np.round(tree.data[idx]).astype(int), 0, np.array(w["est"].shape) - 1)
            e = w["est"][rr[:, 0], rr[:, 1]].astype(np.float32)     # each laser bin against the estimate at its pixel
            ok = e > 0
            p.ev.laser_n = int(ok.sum())
            if ok.any():
                p.ev.laser_d = round(float(np.median(depth_m[idx][ok] - e[ok] / 100)), 2)
    if w.get("sound") is not None:
        tree, dm = w["sound"]
        idx = sorted({i for ix in tree.query_ball_point(rc[::3].astype(float), SOUND_M / w["work_m"]) for i in ix})
        p.ev.sound_n = len(idx)
        if idx:
            p.ev.sound_min_dm = int(dm[idx].min())
    step = np.hypot(np.diff(r), np.diff(c))
    p.km = round(float(step.sum()) * w["work_m"] / 1000, 3)
    p.resp = float(np.median(w["resp"][r, c]))
    p.cls = classify(p.strict_dm, p.feat_dm, p.ev)
    return p


# ------------------------------------------------------------------------------------------------ router plane
def _four(rc: np.ndarray) -> np.ndarray:
    """The cells of a polyline as a 4-connected chain (a diagonal step goes through one side cell)."""
    out = [tuple(rc[0])]
    for a, b in zip(rc[:-1], rc[1:]):
        r, c = int(a[0]), int(a[1])
        while (r, c) != (int(b[0]), int(b[1])):
            dr, dc = int(b[0]) - r, int(b[1]) - c
            if abs(dr) >= abs(dc):
                r += 1 if dr > 0 else -1
            else:
                c += 1 if dc > 0 else -1
            out.append((r, c))
    return np.array(out, np.int64)


def plane(pieces: list[Piece], x0: int, y0: int, base: dict | None = None) -> dict:
    """{(tx, ty): (3, 256, 256) uint8} z11 tiles: plane 0 strict level, 1 feature level, 2 class, the largest where
    pieces meet. x0, y0: the work grid's global origin. `base`: tiles of gisnav.connectors (one plane) merged into
    plane 0 and 1 (their paths are strict by construction)."""
    tiles: dict = {}

    def tile(k):
        if k not in tiles:
            tiles[k] = np.zeros((3, TILE, TILE), np.uint8)
        return tiles[k]

    f = 1 << (ZW - ZC)
    for p in pieces:
        if p.cls is None:
            continue
        g = _four((p.rc + (y0, x0)) // f)
        for (gy, gx) in {(int(a), int(b)) for a, b in g}:
            t = tile((gx // TILE, gy // TILE))
            yy, xx = gy % TILE, gx % TILE
            if p.strict_dm >= t[0, yy, xx] and (p.strict_dm > t[0, yy, xx] or not t[2, yy, xx]
                                                or CLASS[p.cls] < t[2, yy, xx]):
                t[2, yy, xx] = CLASS[p.cls]
            t[0, yy, xx] = max(t[0, yy, xx], p.strict_dm)
            t[1, yy, xx] = max(t[1, yy, xx], p.feat_dm)
    for k, b in (base or {}).items():
        t = tile(k)
        new = b > t[0]
        t[2][new & (t[2] == 0)] = CLASS["B"]
        t[0] = np.maximum(t[0], b)
        t[1] = np.maximum(t[1], b)
    return tiles


def write_pmtiles(tiles: dict, out: Path, bbox, planes: int = 1) -> int:
    """`planes` = 1 writes plane 0 alone: the file gisnav.connectors writes, which today's router reads."""
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    tmp = out.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for (x, y), t in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(ZC, *kv[0])):
            w.write_tile(zxy_to_tileid(ZC, x, y), gzip.compress(t[:planes].tobytes(), compresslevel=9, mtime=0))
        e7 = lambda v: int(round(v * 1e7))
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP, "min_zoom": ZC,
                    "max_zoom": ZC, "min_lon_e7": e7(bbox[0]), "min_lat_e7": e7(bbox[1]), "max_lon_e7": e7(bbox[2]),
                    "max_lat_e7": e7(bbox[3]), "center_zoom": ZC, "center_lon_e7": e7((bbox[0] + bbox[2]) / 2),
                    "center_lat_e7": e7((bbox[1] + bbox[3]) / 2)},
                   {"name": "gisnav channel network (pilot)",
                    "format": "gisnav-connectors-v1" if planes == 1 else "gisnav-channelnet-v2-pilot",
                    "planes": ["strict level dm", "feature level dm", "class"][:planes], "note": PLANE_NOTE,
                    "levels_dm": list(LEVELS)})
    tmp.replace(out)
    return out.stat().st_size


def read_plane(f: Path) -> dict:
    """{(tx, ty): (256, 256) uint8}: plane 0 of a connectors / channel network file."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    out = {}
    with f.open("rb") as fh:
        for (z, x, y), d in all_tiles(MmapSource(fh)):
            out[(x, y)] = np.frombuffer(gzip.decompress(d), np.uint8)[:TILE * TILE].reshape(TILE, TILE).copy()
    return out


def simplify(rc: np.ndarray, tol: float = 0.75) -> np.ndarray:
    """Douglas-Peucker on a pixel chain."""
    keep = np.zeros(len(rc), bool)
    keep[[0, -1]] = True
    stack = [(0, len(rc) - 1)]
    p = rc.astype(np.float64)
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = p[i], p[j]
        ab = b - a
        n = math.hypot(*ab) or 1.0
        d = np.abs(ab[0] * (p[i + 1:j, 1] - a[1]) - ab[1] * (p[i + 1:j, 0] - a[0])) / n
        k = int(d.argmax())
        if d[k] > tol:
            keep[i + 1 + k] = True
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return rc[keep]


def features(pieces: list[Piece], x0: int, y0: int) -> list[dict]:
    out = []
    for p in pieces:
        if p.cls is None:
            continue
        ll = [cell_lonlat(c + x0 + 0.5, r + y0 + 0.5, ZW) for r, c in simplify(p.rc)]
        pr = {"cls": p.cls, "strict_dm": p.strict_dm, "feat_dm": p.feat_dm, "line_dm": p.line_dm, "km": p.km,
              "trough_cm": round(p.resp), "backed": p.ev.backed()}
        pr.update({k: (round(v, 2) if isinstance(v, float) else v) for k, v in asdict(p.ev).items()})
        out.append({"type": "Feature", "properties": pr,
                    "geometry": {"type": "LineString", "coordinates": [[round(a, 6), round(b, 6)] for a, b in ll]}})
    return out


# ------------------------------------------------------------------------------------------------ pilot inputs
PILOT_BBOX = (-79.30, 24.60, -77.70, 25.90)     # the Bimini - Andros bank (pg-run #309)


def sha256(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_inputs(region: str, bbox, cache: Path | None = None, log=print, raster: Path | None = None) -> dict:
    """The pilot's arrays over bbox (whole z14 tiles). Work grid (z13): est (sdb band 1, cm, median of the 10 m
    pixels; -32768 none), b2 b3 b4 (reflectance x 10000), depth dm / code / hard / chan pooled from the routing raster
    (least, largest, least, any); fine grid (z14): dep14, code14 as shipped. Arrays are cached as .npy in `cache`,
    keyed by the box and the routing raster's sha256 (a rebuilt raster is read again). raster: the routing raster
    (default: the published pack's routing/depth.pmtiles)."""
    from osgeo import gdal
    from . import paths
    gdal.UseExceptions()
    cache = cache or paths.work(region, "channelnet") / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    raster = Path(raster or paths.PACKS / region / "routing" / "depth.pmtiles")
    gx0, gy1 = global_cell(bbox[0], bbox[1], ZF)
    gx1, gy0 = global_cell(bbox[2], bbox[3], ZF)
    tx0, ty0, tx1, ty1 = int(gx0) // TILE, int(gy0) // TILE, int(gx1) // TILE, int(gy1) // TILE
    H14, W14 = (ty1 - ty0 + 1) * TILE, (tx1 - tx0 + 1) * TILE
    H, W = H14 // 2, W14 // 2
    meta = {"bbox": list(bbox), "tiles": [tx0, ty0, tx1, ty1], "raster_sha256": sha256(raster)}
    mf = cache / "grid.json"
    names = ("est", "b2", "b3", "b4", "dep", "code", "hard", "chan", "dep14", "code14")
    if not (mf.exists() and json.loads(mf.read_text()) == meta and all((cache / f"{n}.npy").exists() for n in names)):
        from pmtiles.reader import MmapSource, Reader
        k, n = TILE // 2, TILE * TILE
        dep = np.zeros((H, W), np.uint8)
        code = np.zeros((H, W), np.uint8)
        hard = np.full((H, W), 7, np.uint8)
        chan = np.zeros((H, W), bool)
        dep14 = np.lib.format.open_memmap(cache / "dep14.npy", "w+", np.uint8, (H14, W14))
        code14 = np.lib.format.open_memmap(cache / "code14.npy", "w+", np.uint8, (H14, W14))
        dep14[:] = NODATA
        blk = lambda a: a.reshape(k, 2, k, 2)
        with raster.open("rb") as fh:
            rd = Reader(MmapSource(fh))
            for ty in range(ty0, ty1 + 1):
                for tx in range(tx0, tx1 + 1):
                    d = rd.get(ZF, tx, ty)
                    if d is None:
                        continue
                    a = np.frombuffer(gzip.decompress(d), np.uint8)
                    p0 = a[:n].reshape(TILE, TILE)
                    r, c = (ty - ty0) * TILE, (tx - tx0) * TILE
                    dep14[r:r + TILE, c:c + TILE] = p0
                    code14[r:r + TILE, c:c + TILE] = a[n:2 * n].reshape(TILE, TILE)
                    p0 = np.where(p0 == NODATA, 0, p0)
                    r, c = r // 2, c // 2
                    dep[r:r + k, c:c + k] = blk(p0).min(axis=(1, 3))
                    code[r:r + k, c:c + k] = blk(a[n:2 * n].reshape(TILE, TILE)).max(axis=(1, 3))
                    if len(a) >= 3 * n:
                        hard[r:r + k, c:c + k] = (blk(a[2 * n:3 * n].reshape(TILE, TILE)) & 7).min(axis=(1, 3))
                    if len(a) >= 5 * n:
                        chan[r:r + k, c:c + k] = (blk(a[4 * n:5 * n].reshape(TILE, TILE)) == 0).any(axis=(1, 3))
        dep14.flush()
        code14.flush()
        for nm, a in (("dep", dep), ("code", code), ("hard", hard), ("chan", chan)):
            np.save(cache / f"{nm}.npy", a)
        world = 2 * math.pi * 6378137.0
        res = world / (TILE * 2 ** ZW)
        ox, oy = -world / 2 + tx0 * k * res, world / 2 - ty0 * k * res

        def warp(files, band, alg, dtype, nodata):
            out = None
            for f in files:
                ds = gdal.Warp("", str(f), format="MEM", dstSRS="EPSG:3857", width=W, height=H, resampleAlg=alg,
                               outputBounds=(ox, oy - H * res, ox + W * res, oy), srcBands=[band], dstNodata=nodata,
                               outputType=dtype)
                a = ds.GetRasterBand(1).ReadAsArray()
                ds = None
                if out is None:
                    out = a
                else:
                    m = out == nodata
                    out[m] = a[m]
            return out if out is not None else np.full((H, W), nodata)

        def hits(f) -> bool:                                        # the raster's footprint meets the box
            e = gdal.Info(str(f), format="json").get("wgs84Extent", {}).get("coordinates")
            if not e:
                return True
            xs, ys = [p[0] for p in e[0]], [p[1] for p in e[0]]
            return min(xs) < bbox[2] and max(xs) > bbox[0] and min(ys) < bbox[3] and max(ys) > bbox[1]

        sdb = paths.work(region, "sdb")
        codes = sorted({f.stem for d in ("depth10", "depth", "depth-route") for f in (sdb / d).glob("*.tif")})
        est_f = [next(sdb / d / f"{c}.tif" for d in ("depth10", "depth", "depth-route") if (sdb / d / f"{c}.tif").exists())
                 for c in codes]
        np.save(cache / "est.npy", warp([f for f in est_f if hits(f)], 1, "med", gdal.GDT_Int16, -32768))
        refl = [f for f in sorted((sdb / "refl").glob("*.tif")) if hits(f)]
        for b, nm in ((1, "b2"), (2, "b3"), (3, "b4")):
            np.save(cache / f"{nm}.npy", warp(refl, b, "bilinear", gdal.GDT_UInt16, 0))
        mf.write_text(json.dumps(meta))
        log(f"  inputs written to {cache}")
    w = {n: np.load(cache / f"{n}.npy", mmap_mode="r") for n in names}
    lat = (bbox[1] + bbox[3]) / 2
    cm = 40075016.686 * math.cos(math.radians(lat))
    w.update(x0=tx0 * TILE // 2, y0=ty0 * TILE // 2, work_m=cm / (TILE * 2 ** ZW), fine_m=cm / (TILE * 2 ** ZF),
             bbox=tuple(bbox), raster=str(raster), raster_sha256=meta["raster_sha256"])
    return w


def work_rc(w: dict, lon, lat) -> tuple[np.ndarray, np.ndarray]:
    """Work-grid row and column (float) of lon / lat arrays."""
    n = TILE * 2 ** ZW
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    s = np.sin(np.radians(lat))
    return (0.5 - np.log((1 + s) / (1 - s)) / (4 * np.pi)) * n - w["y0"], (lon + 180) / 360 * n - w["x0"]


def _burn(shape, lines_rc, radius: float) -> np.ndarray:
    from scipy.ndimage import binary_dilation
    m = np.zeros(shape, bool)
    for r, c in lines_rc:
        for i in range(len(r) - 1):
            n = int(max(abs(r[i + 1] - r[i]), abs(c[i + 1] - c[i]), 1)) + 1
            rr = np.round(np.linspace(r[i], r[i + 1], n)).astype(int)
            cc = np.round(np.linspace(c[i], c[i + 1], n)).astype(int)
            ok = (rr >= 0) & (rr < shape[0]) & (cc >= 0) & (cc < shape[1])
            m[rr[ok], cc[ok]] = True
    k = int(math.ceil(radius))
    yy, xx = np.ogrid[-k:k + 1, -k:k + 1]
    return binary_dilation(m, structure=(yy * yy + xx * xx) <= radius * radius)


def read_evidence(region: str, w: dict, log=print) -> None:
    """Adds the evidence layers to w: owner (lines of curated/<region>-channels-owner.geojson within OWNER_M), ais
    (transits 2023), laser (ICESat-2 bins: KD-tree in work pixels, depth m), sound (charted soundings, dm). Each is
    left out where its source is missing."""
    from scipy.spatial import cKDTree
    from . import paths
    shape = w["est"].shape
    f = paths.REPO / "curated" / f"{region}-channels-owner.geojson"
    if f.exists():
        lines = []
        for ft in json.loads(f.read_text(encoding="utf-8"))["features"]:
            g = ft["geometry"]
            if g["type"] == "LineString" and ft["properties"].get("kind") == "owner-channel":
                lines.append(work_rc(w, [p[0] for p in g["coordinates"]], [p[1] for p in g["coordinates"]]))
        w["owner"] = _burn(shape, lines, OWNER_M / w["work_m"])
    f = paths.raw("marinecadastre-ais-transits") / f"{region}-ais-transit-count-2023.tif"
    if f.exists():
        from osgeo import gdal
        world = 2 * math.pi * 6378137.0
        res = world / (TILE * 2 ** ZW)
        ox, oy = -world / 2 + w["x0"] * res, world / 2 - w["y0"] * res
        ds = gdal.Warp("", str(f), format="MEM", dstSRS="EPSG:3857", width=shape[1], height=shape[0],
                       outputBounds=(ox, oy - shape[0] * res, ox + shape[1] * res, oy), resampleAlg="near",
                       dstNodata=0, outputType=gdal.GDT_UInt16)
        w["ais"] = ds.GetRasterBand(1).ReadAsArray()
    try:
        from .sdb import atl24
        a = atl24.load(w["bbox"], log=lambda *_: None)
        if len(a):
            r, c = work_rc(w, a.lon.values, a.lat.values)
            w["laser"] = (cKDTree(np.c_[r, c]), (a.surface_h.values - a.ortho_h.values).astype(np.float32))
    except Exception as e:                                             # no bins on this machine
        log(f"  no laser evidence ({type(e).__name__})")
    f = paths.work(region, "marine") / "marine-full.gpkg"
    if f.exists():
        import pyogrio
        s = pyogrio.read_dataframe(f, layer="soundg", bbox=tuple(w["bbox"]), columns=["depth_m"])
        s = s[s.depth_m.notna()].explode(index_parts=False)
        if len(s):
            r, c = work_rc(w, s.geometry.x.values, s.geometry.y.values)
            w["sound"] = (cKDTree(np.c_[r, c]), np.round(s.depth_m.values * 10).astype(np.int32))


def trace(w: dict, nd=None, log=print) -> tuple[list[np.ndarray], dict]:
    """Feature reading over the whole work grid: adds resp, seen, thal to w and returns the pieces' pixel chains."""
    from scipy.ndimage import maximum_filter
    t0 = time.time()
    est = np.asarray(w["est"])
    deep = (est == -32768) & (np.asarray(w["dep"]) >= 100)
    d = surface(est, deep)
    t1 = time.time()
    mask, w["resp"] = centrelines(d, nd)
    del d
    t2 = time.time()
    b3 = np.asarray(w["b3"]).astype(np.float32)
    dark = np.where(b3 > 0, -1000 * np.log(np.maximum(b3, 1) / 10000), 0).astype(np.float32)
    del b3
    h, wd = dark.shape
    seen = np.zeros(dark.shape, np.uint8)
    pad, blk = int(4 * max(SIGMAS)) + 2, 4096
    for r0 in range(0, h, blk):
        for c0 in range(0, wd, blk):
            a0, a1, b0, b1 = max(0, r0 - pad), min(h, r0 + blk + pad), max(0, c0 - pad), min(wd, c0 + blk + pad)
            resp, _ = valley(dark[a0:a1, b0:b1], SIGMAS, nd)
            seen[r0:r0 + blk, c0:c0 + blk] = np.clip(resp[r0 - a0:r0 - a0 + blk, c0 - b0:c0 - b0 + blk], 0, 255)
    del dark
    w["seen"] = seen
    t3 = time.time()
    skel = thin(mask)
    t4 = time.time()
    ch = chains(skel)
    w["thal"] = maximum_filter(est, size=2 * FEAT_REACH + 1)
    t5 = time.time()
    rep = {"surface_s": round(t1 - t0, 1), "valley_s": round(t2 - t1, 1), "picture_s": round(t3 - t2, 1),
           "thin_s": round(t4 - t3, 1), "chains_s": round(t5 - t4, 1), "centre_px": int(skel.sum()), "pieces": len(ch)}
    log(f"  trace: {rep}")
    return ch, rep


_W: dict = {}


def _tag_job(i: int) -> Piece:
    return tag(_W["chains"][i], _W["w"])


def tag_all(ch: list[np.ndarray], w: dict, jobs: int = 0) -> list[Piece]:
    """Every chain tagged; forked workers share the arrays (no fork on Windows: in this process, one by one; the bank
    still traces `procs` boxes at once)."""
    import multiprocessing as mp
    if jobs == 1 or len(ch) < 200 or "fork" not in mp.get_all_start_methods():
        return [tag(c, w) for c in ch]
    _W.update(chains=ch, w=w)
    try:
        with mp.get_context("fork").Pool(jobs or min(8, os.cpu_count() or 1)) as pool:
            return pool.map(_tag_job, range(len(ch)), chunksize=200)
    finally:
        _W.clear()


def summary(pieces: list[Piece]) -> dict:
    out: dict = {"pieces": len(pieces), "km": round(sum(p.km for p in pieces), 1), "dropped": 0, "classes": {}}
    for p in pieces:
        if p.cls is None:
            out["dropped"] += 1
            continue
        c = out["classes"].setdefault(p.cls, {"pieces": 0, "km": 0.0, "by_level_km": {}})
        c["pieces"] += 1
        c["km"] = round(c["km"] + p.km, 1)
        lv = str(p.strict_dm if p.cls != "C" else p.feat_dm)
        c["by_level_km"][lv] = round(c["by_level_km"].get(lv, 0) + p.km, 1)
    return out


def pilot(region: str, bbox, out_dir: Path, connectors: Path | None = None, jobs: int = 0, log=print,
          raster: Path | None = None) -> dict:
    from .gpu import ndimage
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    w = read_inputs(region, bbox, log=log, raster=raster)
    read_evidence(region, w, log=log)
    t_in = time.time() - t0
    nd = ndimage()
    ch, rep_t = trace(w, nd, log)
    t1 = time.time()
    pieces = tag_all(ch, w, jobs)
    t_tag = time.time() - t1
    base = read_plane(connectors) if connectors else None
    own = plane(pieces, w["x0"], w["y0"])
    size_own = write_pmtiles(own, out_dir / "channelnet-own.pmtiles", bbox)
    tiles = plane(pieces, w["x0"], w["y0"], base)
    size_v1 = write_pmtiles(tiles, out_dir / "channelnet.pmtiles", bbox)
    size_v2 = write_pmtiles(tiles, out_dir / "channelnet-v2.pmtiles", bbox, planes=3)
    gj = out_dir / "channelnet.geojson"
    gj.write_text(json.dumps({"type": "FeatureCollection", "features": features(pieces, w["x0"], w["y0"])}),
                  encoding="utf-8")
    ov = out_dir / "channelnet-overlay.json"
    ov.write_text(json.dumps(overlay(features(pieces, w["x0"], w["y0"]), bbox), separators=(",", ":")),
                  encoding="utf-8")
    rep = {"region": region, "bbox": list(bbox), "raster": w["raster"], "raster_sha256": w["raster_sha256"],
           "gpu": bool(nd.gpu), "work_cells": int(w["est"].size),
           "inputs_s": round(t_in, 1), "trace": rep_t, "tag_s": round(t_tag, 1), "seconds": round(time.time() - t0, 1),
           "network": summary(pieces), "with_connectors": bool(base),
           "own_coarse_cells": int(sum(int((t[0] > 0).sum()) for t in own.values())),
           "coarse_cells": int(sum(int((t[0] > 0).sum()) for t in tiles.values())),
           "own_pmtiles_bytes": size_own, "pmtiles_bytes": size_v1, "v2_pmtiles_bytes": size_v2,
           "geojson_bytes": gj.stat().st_size, "geojson_gz_bytes": len(gzip.compress(gj.read_bytes())),
           "overlay_bytes": ov.stat().st_size, "overlay_gz_bytes": len(gzip.compress(ov.read_bytes()))}
    (out_dir / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  channel network: {json.dumps(rep)}")
    return rep


# ------------------------------------------------------------------------------------------------ the whole bank
# Owner, 2026-12-07: "Also upgrade the router for the rest of the Bahamas bank" (pg-run #332). The pilot box (2 deg2,
# 81 M work cells) took 2.5-2.7 GB; the banks are traced the same way in BANK_STEP-degree boxes, one process each (a
# box peaks near 2 GB, well under the 12 GB a build step may take on the shared box), read BOX_PAD wider so a trough at
# the edge keeps its context; a piece belongs to the box its middle point lies in, so none is kept twice. Boxes that no
# satellite estimate reaches are skipped. `python -m gisnav.channelnet bank` -> the same staged files as the pilot
# (channelnet.geojson, report.json with "boxes"), which assemble ships (`ship`).
BANK_STEP = 1.0
BOX_PAD = 0.03


def est_footprints(region: str) -> list[tuple]:
    """(W, S, E, N) of every satellite-estimate tile of the region (the inputs of `read_inputs`)."""
    from osgeo import gdal
    from . import paths
    gdal.UseExceptions()
    sdb = paths.work(region, "sdb")
    out = []
    for c in sorted({f.stem for d in ("depth10", "depth", "depth-route") for f in (sdb / d).glob("*.tif")}):
        f = next(sdb / d / f"{c}.tif" for d in ("depth10", "depth", "depth-route") if (sdb / d / f"{c}.tif").exists())
        e = gdal.Info(str(f), format="json").get("wgs84Extent", {}).get("coordinates")
        if e:
            xs, ys = [p[0] for p in e[0]], [p[1] for p in e[0]]
            out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


def bank_boxes(region: str, step: float = BANK_STEP, foot: list | None = None) -> list[tuple]:
    """The region's box split into step-degree boxes (whole multiples of step) that meet a satellite-estimate tile."""
    from . import regions
    rb = regions.get(region).box.bbox
    foot = est_footprints(region) if foot is None else foot
    w0, s0 = math.floor(rb[0] / step) * step, math.floor(rb[1] / step) * step
    out = []
    y = s0
    while y < rb[3]:
        x = w0
        while x < rb[2]:
            b = (round(max(x, rb[0]), 4), round(max(y, rb[1]), 4), round(min(x + step, rb[2]), 4),
                 round(min(y + step, rb[3]), 4))
            if any(f[0] < b[2] and f[2] > b[0] and f[1] < b[3] and f[3] > b[1] for f in foot):
                out.append(b)
            x += step
        y += step
    return out


def box_name(b) -> str:
    return "box_{:+.2f}_{:+.2f}".format(b[0], b[1]).replace("+", "p").replace("-", "m").replace(".", "")


def mid_in(coords, core) -> bool:
    """The middle vertex of a line lies in core (W <= x < E, S <= y < N): the one box a piece belongs to."""
    x, y = coords[len(coords) // 2]
    return core[0] <= x < core[2] and core[1] <= y < core[3]


def trace_box(region: str, core, raster: Path, cache: Path, jobs: int = 0, log=print) -> tuple[list[dict], dict]:
    """One box of the bank: the pilot's steps over core read BOX_PAD wider; (features of the pieces that belong to the
    box, report)."""
    from .gpu import ndimage
    t0 = time.time()
    rd = (core[0] - BOX_PAD, core[1] - BOX_PAD, core[2] + BOX_PAD, core[3] + BOX_PAD)
    w = read_inputs(region, rd, cache=cache, log=log, raster=raster)
    if not (np.asarray(w["est"]) > 0).any():
        return [], {"box": list(core), "pieces": 0, "seconds": round(time.time() - t0, 1), "empty": True}
    read_evidence(region, w, log=log)
    nd = ndimage()
    ch, rep_t = trace(w, nd, log)
    pieces = tag_all(ch, w, jobs)
    live = [p for p in pieces if p.cls is not None]
    fs = features(live, w["x0"], w["y0"])
    mine = [i for i, f in enumerate(fs) if mid_in(f["geometry"]["coordinates"], core)]
    feats = [fs[i] for i in mine]
    rep = {"box": list(core), "work_cells": int(w["est"].size), "trace": rep_t, "pieces": len(feats),
           "network": summary([live[i] for i in mine]), "raster_sha256": w["raster_sha256"],
           "seconds": round(time.time() - t0, 1)}
    return feats, rep


def _box_main(a) -> int:
    """`box`: one box in its own process (the bank driver runs several at once); writes <out>/<name>.json."""
    from . import paths
    core = tuple(float(v) for v in a.core.split(","))
    raster = Path(a.raster or paths.PACKS / a.region / "routing" / "depth.pmtiles")
    wd = a.out or paths.work(a.region, "channelnet")
    cache = wd / "cache" / box_name(core)
    feats, rep = trace_box(a.region, core, raster, cache, a.jobs)
    try:
        import resource
        rep["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    except Exception:                                                   # noqa: BLE001  (not on Windows)
        pass
    out = wd / "boxes" / f"{box_name(core)}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps({"report": rep, "features": feats}), encoding="utf-8")
    tmp.replace(out)
    if a.drop_cache:
        import shutil
        shutil.rmtree(cache, ignore_errors=True)
    print(json.dumps({k: v for k, v in rep.items() if k != "network"}))
    return 0


def bank(region: str, out_dir: Path, raster: Path | None = None, procs: int = 3, jobs: int = 4, boxes=None,
         drop_cache: bool = True, log=print) -> dict:
    """Every box of the bank traced (`procs` boxes at once, each its own process), then merged into the staged files
    the pilot writes. A box whose file is of this raster already is not traced again (a stopped run goes on)."""
    import subprocess
    from . import paths
    t0 = time.time()
    raster = Path(raster or paths.PACKS / region / "routing" / "depth.pmtiles")
    sha = sha256(raster)
    boxes = boxes or bank_boxes(region)
    out_dir.mkdir(parents=True, exist_ok=True)
    bdir = out_dir / "boxes"

    def done(b) -> bool:
        f = bdir / f"{box_name(b)}.json"
        if not f.exists():
            return False
        try:
            return json.loads(f.read_text(encoding="utf-8"))["report"].get("raster_sha256") == sha
        except (ValueError, KeyError):
            return False
    todo = [b for b in boxes if not done(b)]
    log(f"  channel network bank: {len(boxes)} boxes, {len(todo)} to trace on raster {sha[:12]}")
    running: list = []
    env = {**os.environ, "PYTHONPATH": str(paths.REPO / "src") + os.pathsep + os.environ.get("PYTHONPATH", "")}
    while todo or running:
        while todo and len(running) < procs:
            b = todo.pop(0)
            cmd = [sys.executable, "-m", "gisnav.channelnet", "box", "--region", region,
                   "--core=" + ",".join(str(v) for v in b), "--raster", str(raster), "--out", str(out_dir),
                   "--jobs", str(jobs)]
            if drop_cache:
                cmd.append("--drop-cache")
            running.append((b, subprocess.Popen(cmd, env=env)))
        time.sleep(2)
        for b, p in list(running):
            if p.poll() is not None:
                running.remove((b, p))
                log(f"  box {box_name(b)}: exit {p.returncode}")
                if p.returncode:
                    raise ChannelnetError(f"box {b} failed (exit {p.returncode})")
    feats, reps = [], []
    for b in boxes:
        d = json.loads((bdir / f"{box_name(b)}.json").read_text(encoding="utf-8"))
        feats += d["features"]
        reps.append(d["report"])
    gj = out_dir / "channelnet.geojson"
    gj.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    bb = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
    by_cls: dict = {}
    for f in feats:
        c = by_cls.setdefault(f["properties"]["cls"], {"pieces": 0, "km": 0.0})
        c["pieces"] += 1
        c["km"] = round(c["km"] + f["properties"]["km"], 1)
    rep = {"region": region, "bbox": bb, "boxes": [list(b) for b in boxes], "raster": str(raster),
           "raster_sha256": sha, "box_reports": reps, "seconds": round(time.time() - t0, 1),
           "network": {"pieces": len(feats), "km": round(sum(f["properties"]["km"] for f in feats), 1),
                       "classes": by_cls},
           "peak_rss_mb": max((r.get("peak_rss_mb", 0) for r in reps), default=0),
           "geojson_bytes": gj.stat().st_size}
    (out_dir / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  channel network bank: {json.dumps(rep['network'])}, peak {rep['peak_rss_mb']} MB per box")
    return rep


# ------------------------------------------------------------------------------------------------ routing plane
# Owner, 2026-12-07 (live test of 0.1.24): "Fix the router, delete the channel data not useful for routing [...] when
# this work is done remove the option to display channels, the router will be how we see only the ones that get used
# to get us to our destination." Decision 0055 amendment 2026-12-07. What ships, at assemble, for the traced box:
#   routing/connectors.pmtiles   the bank connectors of 0054 as staged (plane 0), plane 1 the traced A / B pieces kept
#                                by gisnav.reef.prune (their strict level, dm), plane 2 the zones of gisnav.reef (outside
#                                the reef line, reef front, drying banks). Plane 1 is read always (no switch): by the
#                                connector search (0054) and by the route marking (a stretch on a piece open at the
#                                slider is not marked thin or loose); plane 2 by the cost of every cell.
# No overlay: routing/channelnet.json is no longer shipped (an old one is removed). Class C is in no plane: those stay
# candidates in the owner's channel review (0048). GISNAV_CHANNELNET=off ships the connectors as staged.
from .pipelines import params as _params, regions_with as _regions_with
SHIP_REGIONS = {rid: _params(rid, "channel_network")["mode"]          # step channel_network (decision 0056); the
                for rid in sorted(_regions_with("channel_network"))}  # Bahamas: `bank`, traced in boxes (pg-run #332)
OVERLAY_PATH = "routing/channelnet.json"
FORMAT_OVERLAY = "gisnav-channelnet-overlay-v1"
FORMAT_CONNECTORS_V2 = "gisnav-connectors-v2"
FORMAT_CONNECTORS_V3 = "gisnav-connectors-v3"
LEVEL_FT = {need(f): f for f in (3, 4, 5, 6, 8, 10, 15)}
BACKED_TEXT = {"owner": "owner line", "channel": "known channel", "ais": "AIS traffic 2023",
               "laser": "ICESat-2 laser depths", "chart": "charted depths"}
OVERLAY_NOTE = ("pilot (decision 0055): channel centre-lines traced from the shape of the satellite depth surface and "
                "checked on this pack's routing cells. c: A cells join at s (dm, a slider level) and another source "
                "backs it (b); B cells join, satellite estimate only; C the picture reads f but the pack's cells close "
                "it (not routed; a candidate in the channel review). No depth changed")
PLANES_V2 = ["connector least depth dm (0054)", "imagery-traced strict level dm (0055 pilot; read only while the "
             "viewer's pilot switch is on)"]
PLANES_V3 = ["connector least depth dm (0054)", "imagery-traced strict level dm, pieces kept for routing (0055 "
             "amendment 2026-12-07)", "zone bits: 1 outside the reef line, 4 reef front, 2 drying bank (gisnav.reef)"]


class ChannelnetError(RuntimeError):
    """The traced network cannot be shipped with this pack (and could not be traced again)."""


def overlay(feats: list[dict], bbox) -> dict:
    """The viewer's overlay: per piece c (class), s (strict level dm), f (feature level dm), l (least depth on the line
    as drawn, dm), km, b (backing sources, comma-separated), n (laser bins), a (most AIS transits); coordinates to 5
    decimals (about 1 m)."""
    out = []
    for f in feats:
        p = f["properties"]
        cs = []
        for x, y in f["geometry"]["coordinates"]:
            c = [round(x, 5), round(y, 5)]
            if not cs or cs[-1] != c:
                cs.append(c)
        if len(cs) < 2:
            continue
        out.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": cs},
                    "properties": {"c": p["cls"], "s": p["strict_dm"], "f": p["feat_dm"], "l": p.get("line_dm", 0),
                                   "km": round(p["km"], 2), "b": ",".join(p.get("backed") or []),
                                   "n": p.get("laser_n", 0), "a": p.get("ais", 0)}})
    return {"type": "FeatureCollection", "gisnav_channelnet": {"format": FORMAT_OVERLAY, "pilot": True,
            "bbox": [round(v, 4) for v in bbox], "level_ft": {str(k): v for k, v in LEVEL_FT.items()},
            "backed_text": BACKED_TEXT, "note": OVERLAY_NOTE}, "features": out}


def read_tiles(f: Path) -> dict:
    """{(tx, ty): (planes, 256, 256) uint8} of a z11 connectors file, every plane a tile holds."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    out = {}
    with f.open("rb") as fh:
        for (z, x, y), d in all_tiles(MmapSource(fh)):
            a = np.frombuffer(gzip.decompress(d), np.uint8)
            out[(x, y)] = a[:a.size // (TILE * TILE) * TILE * TILE].reshape(-1, TILE, TILE).copy()
    return out


def merge_connectors(base: dict, own: dict) -> dict:
    """Connector tiles with the traced pieces as plane 1. base: {(tx, ty): (256, 256) or (n, 256, 256)} plane 0 of
    the connectors of 0054 (as staged; tiles may be absent); own: {(tx, ty): (256, 256)} the traced pieces' strict
    level. A tile the pieces cross gets two planes (plane 0 as it was, zeros where 0054 had no tile); every other tile
    stays one plane, byte for byte. Today's router and every reader of plane 0 see the connectors of 0054 unchanged."""
    out = {}
    for k, t in base.items():
        out[k] = (t if t.ndim == 2 else t[0]).astype(np.uint8)[None]
    for k, o in own.items():
        if not o.any():
            continue
        p0 = out[k][0] if k in out else np.zeros((TILE, TILE), np.uint8)
        out[k] = np.stack([p0, o.astype(np.uint8)])
    return out


def write_connectors_v2(tiles: dict, out: Path, bbox, levels_dm, note: str, fmt: str = FORMAT_CONNECTORS_V2,
                        planes: list | None = None) -> int:
    """tiles: {(tx, ty): (1 to 3, 256, 256)}; each tile is written with the planes it has."""
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    tmp = out.with_name(out.name + ".tmp")
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for (x, y), t in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(ZC, *kv[0])):
            w.write_tile(zxy_to_tileid(ZC, x, y), gzip.compress(np.ascontiguousarray(t).tobytes(), compresslevel=9,
                                                                 mtime=0))
        e7 = lambda v: int(round(v * 1e7))
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP, "min_zoom": ZC,
                    "max_zoom": ZC, "min_lon_e7": e7(bbox[0]), "min_lat_e7": e7(bbox[1]), "max_lon_e7": e7(bbox[2]),
                    "max_lat_e7": e7(bbox[3]), "center_zoom": ZC, "center_lon_e7": e7((bbox[0] + bbox[2]) / 2),
                    "center_lat_e7": e7((bbox[1] + bbox[3]) / 2)},
                   {"name": "gisnav connectors", "format": fmt, "planes": planes or PLANES_V2, "note": note,
                    "levels_dm": list(levels_dm)})
    tmp.replace(out)
    return out.stat().st_size


def _off() -> bool:
    return os.environ.get("GISNAV_CHANNELNET", "").lower() in ("off", "0", "no")


def ship(region_id: str, pack_dir: Path, conn: dict | None, log=print, retrace: bool = True) -> dict | None:
    """At assemble, after the connectors are copied (gisnav.connectors.ship). Prunes the traced pieces
    (gisnav.reef.prune), writes them as plane 1 and the zones (gisnav.reef.zones) as plane 2 of
    routing/connectors.pmtiles, and removes an old routing/channelnet.json (no overlay since 2026-12-07); returns
    {"overlay": None, "connectors": the connectors entry updated, or None}. The network must be traced from the very
    raster the pack ships: when the staged trace (data/work/<region>/channelnet/report.json) is of another raster it is
    traced again here (`bank`: 51 boxes of about 1 minute and 1.7 GB each, 3 at once, so about 20 minutes on the
    pg-compute box), or with retrace=False ChannelnetError is raised. None for a region outside the traced boxes, a pack without a routing raster, or GISNAV_CHANNELNET=off."""
    from . import paths, reef
    ov = pack_dir / OVERLAY_PATH
    ov.unlink(missing_ok=True)                     # owner, 2026-12-07: no channel display
    depth = pack_dir / "routing" / "depth.pmtiles"
    if _off() or region_id not in SHIP_REGIONS or not depth.exists():
        if _off():
            log("  channel network: GISNAV_CHANNELNET=off, not shipped")
        return None
    wd = paths.DATA / "work" / region_id / "channelnet"
    rep_f = wd / "report.json"
    rep = json.loads(rep_f.read_text(encoding="utf-8")) if rep_f.exists() else {}
    sha = sha256(depth)
    if rep.get("raster_sha256") != sha or not (wd / "channelnet.geojson").exists():
        why = (f"traced from raster {str(rep.get('raster_sha256'))[:12]}, the pack ships {sha[:12]}" if rep
               else "not traced yet")
        if not retrace:
            raise ChannelnetError(f"{wd}: {why}. Run `python -m gisnav.channelnet bank --raster {depth}` or set "
                                  f"GISNAV_CHANNELNET=off")
        log(f"  channel network: {why}; tracing the banks again on the pack's raster (about 20 minutes)")
        try:
            rep = bank(region_id, wd, raster=depth, log=log)
        except Exception as e:                                         # inputs missing on this machine
            raise ChannelnetError(f"{wd}: {why}, and the trace failed ({type(e).__name__}: {e}). Run `python -m "
                                  f"gisnav.channelnet bank --raster {depth}` where the satellite inputs are, or set "
                                  f"GISNAV_CHANNELNET=off") from e
    feats = json.loads((wd / "channelnet.geojson").read_text(encoding="utf-8"))["features"]
    kept, prep = reef.prune(feats, depth, pack_dir, reef.bank_polygons(region_id, depth, log=log), log=log)
    (wd / "channelnet-kept.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": kept}),
                                                encoding="utf-8")
    cf = pack_dir / conn["file"] if conn else None
    if cf is None or not cf.exists():
        log("  channel network: no connectors in this pack, so no router plane")
        return None
    zt, zrep = reef.zones(region_id, depth, log=log)
    tiles = reef.add_zone_plane(merge_connectors(read_tiles(cf), reef.plane_of(kept)), zt)
    size = write_connectors_v2(tiles, cf, conn.get("bbox") or rep["bbox"], conn.get("levels_dm", LEVELS),
                               (conn.get("note") or "") + "; plane 1: " + PLANE_NOTE + "; plane 2: " + reef.NOTE,
                               fmt=FORMAT_CONNECTORS_V3, planes=PLANES_V3)
    new_conn = {k: v for k, v in conn.items() if k != "pilot_plane"}
    new_conn.update({"format": FORMAT_CONNECTORS_V3, "planes": PLANES_V3, "channel_plane": 1, "zone_plane": 2,
                     "network": {"bbox": rep["bbox"], "raster_sha256": sha, **prep},
                     "zones": {"bits": {"outside the reef": reef.ZONE_OUT, "drying bank": reef.ZONE_BANK,
                                        "reef front": reef.ZONE_FRONT}, **zrep}})
    log(f"  channel network: connectors v3 {size:,} B ({sum(1 for t in tiles.values() if t.shape[0] >= 2)} tiles with "
        f"plane 1, {sum(1 for t in tiles.values() if t.shape[0] == 3)} with plane 2)")
    return {"overlay": None, "connectors": new_conn}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.channelnet")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("pilot")
    b.add_argument("--region", default="bahamas")
    b.add_argument("--bbox", help="W,S,E,N (default: the Bimini - Andros bank)")
    b.add_argument("--out", type=Path)
    b.add_argument("--connectors", type=Path, help="connectors.pmtiles of gisnav.connectors (0054) to merge in")
    b.add_argument("--jobs", type=int, default=0)
    b.add_argument("--gpu", action="store_true", help="the trough filter on the GPU (GISNAV_GPU=1)")
    b.add_argument("--raster", type=Path, help="routing raster (default: the published pack's; assemble traces again "
                   "on the raster it ships when they differ)")
    k = sub.add_parser("bank", help="every box of the region's banks (pg-run #332), merged into the staged files")
    k.add_argument("--region", default="bahamas")
    k.add_argument("--raster", type=Path)
    k.add_argument("--out", type=Path)
    k.add_argument("--procs", type=int, default=3, help="boxes at once (each its own process, about 2 GB)")
    k.add_argument("--jobs", type=int, default=4, help="tagging workers per box")
    k.add_argument("--keep-cache", action="store_true", help="keep each box's input arrays (about 1 GB a box)")
    x = sub.add_parser("box", help="one box (run by `bank`)")
    x.add_argument("--region", default="bahamas")
    x.add_argument("--core", required=True)
    x.add_argument("--raster", type=Path)
    x.add_argument("--out", type=Path)
    x.add_argument("--jobs", type=int, default=4)
    x.add_argument("--drop-cache", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "box":
        return _box_main(a)
    if a.cmd == "bank":
        from . import paths
        bank(a.region, a.out or paths.work(a.region, "channelnet"), a.raster, a.procs, a.jobs,
             drop_cache=not a.keep_cache)
        return 0
    if a.gpu:
        os.environ["GISNAV_GPU"] = "1"
    from . import paths
    bbox = tuple(float(v) for v in a.bbox.split(",")) if a.bbox else PILOT_BBOX
    pilot(a.region, bbox, a.out or paths.work(a.region, "channelnet"), a.connectors, a.jobs, raster=a.raster)
    return 0


if __name__ == "__main__":
    sys.exit(main())
