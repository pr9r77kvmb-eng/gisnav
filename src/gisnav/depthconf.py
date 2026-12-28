"""Depth you can read (decision 0049): wide chart bands, depth confidence, the owner's observations.

    python -m gisnav.depthconf measure --region bahamas|south-florida   # out/depth-confidence/<region>-wide-bands.json
    python -m gisnav.depthconf owner-check                              # out/depth-confidence/owner-check.json
    python -m gisnav.depthconf routing --region bahamas|south-florida   # data/work/<region>/waterroute/depth-filled.pmtiles
    python -m gisnav.depthconf cases [--raster R]                       # out/depth-confidence/cases.json (bench routes)
    python -m gisnav.depthconf screenshots [--raster R]                 # docs/screenshots/inferred-features/ (phone)
    python -m gisnav.depthconf evaluate [--no-merge]                    # data/work/<region>/depthconf/*-0050-eval

Why: the routing raster (waterroute.py) codes a depth area by its shoal limit DRVAL1, so ENC band US4FL2AL's
DEPARE 0-5.4 m around Bimini reads 0 ft (value 1) everywhere, and the SDB merge (sdb.layers) only fills cells the
charts leave uncovered (255). A depth area whose band is WIDE (DRVAL2 - DRVAL1 >= WIDE_M and DRVAL1 < WIDE_TOP_M) says
only "somewhere between": the router cannot tell a 20 ft channel from a drying flat inside it.

Fill rule (owner, 2026-12-03: published figures win; an inferred depth fills only where a figure is lacking or low
confidence, and inside a charted band stays within that band's limits):
  a cell is eligible when it touches a wide band (all-touched, as waterroute burns the band), its routing value is
  still the smallest DRVAL1 value of the wide bands touching it (no sounding, hazard, land or dredged area made it
  shoaler or different), and it touches no dredged area (DRGARE); its new value = max(old, min(candidate, smallest
  DRVAL2 of the wide bands touching it, smallest DRVAL1 of the other depth areas touching it, shoalest sounding in it
  and its 8 neighbours, hazard cap of the cell)). Band edges (pg-run #308, owner 2026-12-06): until then a cell was
  eligible only when its centre lay in the wide band and it touched no other depth area, so the band's edge cells kept
  charted 0 ft: 1-cell walls along ENC cell edges and seams (US3FL1CH, 78.1667 W and 25.6347 N);
  candidates, best first: the owner's depth (curated/bahamas-owner-observations.geojson channels and coral-head
  areas with a minimum depth; caution channels and shifting shoals give none), then an accepted satellite-derived
  routing depth (sdb rasters with verdict pass / near: the displayed estimate less 1.0 ft, decision 0050) only
  where published readings are missing (gisnav.inferred: no charted sounding, contour or dredged area within 250 m; owner direction
  2026-12-03, questions A and B defaults: the router uses inferred depths exactly where the switch shows them).
  A fill never lowers a value, never leaves the band, never passes a charted sounding or hazard or the DRVAL1 of
  another depth area in the cell, and never touches a cell no wide band touches: every published figure keeps its
  value (tests/test_depthconf.py).
Decision 0051 (owner, 2026-12-04: "use inferred data when no other data is available close by or if the other data
looks prohibitively bad"): a wide band whose shoal limit is charted 0 ft (routing value 1: "somewhere between 0 ft and
DRVAL2", which closes every slider) counts as no figure, so the 250 m readings rule does not hold the satellite
candidate back there; the 3 x 3 sounding cap, the hazard cap and DRVAL2 still do (published figures win).
Plane 1 of a filled cell carries the source of its depth instead of the band's CATZOC: CONF_SDB (7), CONF_SDB_LOOSE (9,
0051: the estimate less 2 ft outside the model's routable mask, flagged under the need + 1.5 ft) or CONF_OWNER (8).
The viewer marks routes over 4-7 amber (C, D, U, satellite inside a band) and reads 8 as the owner's; 11 (deepwater.bridge) is amber too.

Owner depths over satellite-only water (task owner-depth-over-satellite, decisions 0049 / 0050; owner 2026-12-03, east
Andros: "There is a channel and navigable water for a motor boat draught 3-4 feet ... inside the reef line"): along an
owner line with a depth (observation channels with depth_ft_min, owner-channel lines whose review depth_ft is set;
owner_lines), inside its corridor (OWNER_BUF_M either side, cell centres), a cell whose depth is inferred only takes
the owner's value where that is deeper (lift): inferred only = the ENC-only raster has no coverage there (255) and no
published figure touches the cell (band 3+ depth area, dredged area, land or unsurveyed area, depth contour, a
sounding in it or its 8 neighbours, a hazard cap). It never lowers a value and never touches land (0) or a published
cell; a no-data (255) cell takes the owner value only where the run of no-data cells it lies in along the line is at
most SPECK_RUN cells, both ends are water and the cell is not land in the pack's land mask (OSM land, which the
satellite rasters leave as no data). Plane 1 becomes CONF_OWNER.
"""
from __future__ import annotations

import gzip
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from . import paths
from .deepwater import CONF_BRIDGE, CONF_GEBCO   # 10 GEBCO deep water, 11 a bridged gap (decision 0051)

WIDE_M = 3.0            # a band at least this wide ...
WIDE_TOP_M = 3.0        # ... whose shoal limit is shallower than this (slider depths 1-10 ft fall inside it)
OWNER_BUF_M = 15.0      # an owner channel line counts this far either side (traced to 0.2-3.4 m; width unknown)
# owner lift: a run of no-data cells along an owner line at most this long (cells, about 8.7 m), water at both ends,
# takes the owner value. Measured on east Andros (east-andros-inside-reef, 10 m samples of the 0050 evaluation
# raster): the satellite routing mask (pixels outside the model's training range) leaves runs of 1-17 cells over
# water the estimate reads 4-7 m deep near Long Cay; 24 cells is about 210 m.
SPECK_RUN = 24
CONF_SDB, CONF_OWNER, CONF_SDB_LOOSE = 7, 8, 9
CONF_NAMES = {1: "A1", 2: "A2", 3: "B", 4: "C", 5: "D", 6: "U", CONF_SDB: "satellite inside a chart band",
              CONF_OWNER: "owner", CONF_SDB_LOOSE: "satellite estimate outside the routable mask (less 2 ft, flagged)",
              CONF_GEBCO: "GEBCO deep water", CONF_BRIDGE: "bridged, inferred (depth copied from the bank end)"}
BAD_FLOOR = 1           # 0051: a wide band whose shoal limit codes 1 (charted 0 ft) is no figure: readings rule off
OBS = paths.REPO / "curated" / "bahamas-owner-observations.geojson"
OUT = paths.REPO / "out" / "depth-confidence"
FT = 0.3048


# ---------------------------------------------------------------- the rule (pure)

def band_values(drval1_m, drval2_m) -> tuple[int, int]:
    """(lo, hi) routing values of a depth band: lo as waterroute codes DRVAL1; hi = DRVAL2 in whole charted feet,
    never deeper than DRVAL2."""
    from .waterroute import charted_ft, enc_ft
    return enc_ft(charted_ft(drval1_m)), enc_ft(charted_ft(drval2_m))


def is_wide(drval1_m, drval2_m) -> bool:
    try:
        a, b = float(drval1_m), float(drval2_m)
    except (TypeError, ValueError):
        return False
    return not (math.isnan(a) or math.isnan(b)) and 0 <= a < WIDE_TOP_M and b - a >= WIDE_M - 1e-9


def fill(cur: np.ndarray, zoc: np.ndarray, lo: np.ndarray, hi: np.ndarray, cand: np.ndarray, src: np.ndarray,
         cap: np.ndarray, dredged: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The fill rule on one tile. cur, zoc: routing value and plane-1 code (uint8); lo, hi: the wide band's DRVAL1 /
    DRVAL2 values where a band touches the cell (0 elsewhere); cand: candidate value (0 = none); src: its plane-1
    code; cap: shoalest sounding / hazard cap of the cell (32767 = none); dredged: cells in a DRGARE.
    Returns (new cur, new zoc, changed mask)."""
    cur16 = cur.astype(np.int16)
    elig = (lo > 0) & (hi > lo) & (cur16 == lo) & (cand > 0)
    if dredged is not None:
        elig &= ~dredged
    new = np.minimum(np.minimum(cand.astype(np.int16), hi.astype(np.int16)), cap.astype(np.int16))
    up = elig & (new > cur16)
    out, oz = cur.copy(), zoc.copy()
    out[up] = new[up].astype(np.uint8)
    oz[up] = src[up].astype(np.uint8)
    return out, oz, up


def owner_value(props: dict) -> int | None:
    """Candidate routing value of an owner observation, or None: channels and coral-head areas with a stated minimum
    depth give it; caution channels (never preferred), shifting shoals and drying flats give none."""
    from .waterroute import enc_ft
    kind = props.get("kind")
    if kind not in ("channel", "coral-heads", "owner-channel"):
        return None
    d = props.get("depth_ft_min", props.get("depth_ft"))
    if d is None or props.get("shifting"):
        return None
    return enc_ft(float(math.floor(float(d))))


def lift(cur: np.ndarray, zoc: np.ndarray, enc: np.ndarray, corr: np.ndarray, published: np.ndarray,
         speck_ok: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The owner lift on one tile. cur, zoc: routing value and plane-1 code; enc: the ENC-only raster's value (255 =
    no chart coverage); corr: the owner value inside an owner corridor (0 outside); published: cells a published
    figure touches; speck_ok: no-data cells whose run along the line is an isolated speck with water at both ends.
    Returns (new cur, new zoc, changed mask)."""
    from .waterroute import NODATA
    c16 = cur.astype(np.int16)
    inferred = (enc == NODATA) & ~published & (corr > 0)
    up = inferred & (cur != NODATA) & (c16 >= 1) & (c16 < corr)
    up |= inferred & (cur == NODATA) & speck_ok
    out, oz = cur.copy(), zoc.copy()
    out[up] = corr[up].astype(np.uint8)
    oz[up] = CONF_OWNER
    return out, oz, up


def speck_mask(vals: np.ndarray, cand: np.ndarray, dirs: np.ndarray, run: int = SPECK_RUN) -> np.ndarray:
    """Cells of cand (bool) whose no-data run along the unit direction dirs[..., (dcol, drow)] is at most run cells,
    with a water cell (1-251) at both ends; vals: the routing values around (255 no data, 0 land)."""
    from .waterroute import DEEP, NODATA
    ok = np.zeros(cand.shape, bool)
    h, w = vals.shape
    for r, c in zip(*np.nonzero(cand)):
        dc, dr = dirs[r, c]
        ends = []
        for sgn in (1, -1):
            for k in range(1, run + 1):
                rr, cc = int(round(r + sgn * k * dr)), int(round(c + sgn * k * dc))
                if not (0 <= rr < h and 0 <= cc < w):
                    break
                v = int(vals[rr, cc])
                if v != NODATA:
                    ends.append((k, 1 <= v <= DEEP))
                    break
        ok[r, c] = len(ends) == 2 and ends[0][1] and ends[1][1] and ends[0][0] + ends[1][0] - 1 <= run
    return ok


# ---------------------------------------------------------------- inputs

def wide_bands(full_gpkg: Path, bbox=None):
    """DEPARE (band 3 and finer, as the routing raster uses) in EPSG:4326 with wide, lo, hi, km2."""
    import pyogrio
    from .waterroute import MIN_BAND
    g = pyogrio.read_dataframe(full_gpkg, layer="depare", bbox=tuple(bbox) if bbox is not None else None,
                               columns=["drval1_m", "drval2_m", "band", "cell"])
    g = g[g.geometry.notna() & (g["band"].fillna(0) >= MIN_BAND)].copy()
    g = g[g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    g["wide"] = [is_wide(a, b) for a, b in zip(g["drval1_m"], g["drval2_m"])]
    v = [band_values(a, b) if w else (0, 0) for a, b, w in zip(g["drval1_m"], g["drval2_m"], g["wide"])]
    g["lo"] = [a for a, _ in v]
    g["hi"] = [b for _, b in v]
    g["km2"] = g.to_crs(6933).area / 1e6
    return g.reset_index(drop=True)


def other_floor(g) -> list[int]:
    """Routing value of each depth area's DRVAL1 (waterroute codes: no DRVAL1 or drying = LAND), the cap a narrow band
    puts on a wide-band cell it touches."""
    from .waterroute import charted_ft, enc_ft
    return [enc_ft(charted_ft(m)) for m in g["drval1_m"]]


def load_observations(path: Path = OBS) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def _owner_rows(feats: list[dict] | None = None, owner: dict | None = None) -> list[dict]:
    """(v, id, geometry EPSG:4326) of every owner feature with a depth candidate (owner_value): the observations and
    the owner-channel lines of the Channels file (owner: that file's content, default channel_review.load_owner())."""
    import shapely
    feats = load_observations() if feats is None else feats
    if owner is None:
        from . import channel_review as CR
        owner = CR.load_owner()
    rows = []
    for f in list(feats) + [x for x in owner["features"] if x["properties"].get("kind") == "owner-channel"]:
        g, p = f.get("geometry"), f["properties"]
        v = owner_value(p)
        if not g or v is None:
            continue
        rows.append({"v": v, "id": p.get("id"), "geometry": shapely.geometry.shape(g)})
    return rows


def _corridors(rows: list[dict]):
    """GeoDataFrame EPSG:3857 (v, id, line, geometry = corridor OWNER_BUF_M ground metres either side) of line rows
    (v, id, geometry EPSG:4326)."""
    import geopandas as gpd
    rows = [r for r in rows if r["geometry"].geom_type in ("LineString", "MultiLineString")]
    if not rows:
        return gpd.GeoDataFrame({"v": [], "id": [], "line": []}, geometry=[], crs=3857)
    d = gpd.GeoDataFrame(rows, crs=4326)
    lat = d.geometry.representative_point().y.to_numpy()
    d = d.to_crs(3857)
    d["line"] = d.geometry.values
    d["geometry"] = [q.buffer(OWNER_BUF_M / np.cos(np.radians(la))) for q, la in zip(d["line"].values, lat)]
    return d.reset_index(drop=True)


def owner_lines(feats: list[dict] | None = None, owner: dict | None = None):
    """GeoDataFrame EPSG:3857 (v, id, line, geometry = corridor OWNER_BUF_M ground metres either side) of the owner
    lines with a depth, for the lift over satellite-only water."""
    return _corridors(_owner_rows(feats, owner))


def bridge_lines(bbox, owner: dict | None = None, passages: Path | None = None):
    """GeoDataFrame EPSG:3857 (v, id, line, corridor) of the owner's vetted lines in bbox, with or without a depth,
    for the deep-water bridge (deepwater.bridge; 0051 amendment 2026-12-05): the owner-channel lines of the Channels
    file (channels.owner_rows; caution lines and waypoints are not routed) and the offshore passages
    (channels.passage_rows). v = the line's own depth (owner_value), DEEP where it states none."""
    from . import channels as C
    from .waterroute import DEEP
    rows = []
    for r in C.owner_rows(bbox, owner)[0] + C.passage_rows(bbox, **({} if passages is None else {"path": passages})):
        if r["kind"] not in ("owner-channel", "passage"):
            continue
        v = owner_value({"kind": r["kind"], "depth_ft": r["depth_ft"]})
        rows.append({"v": DEEP if v is None else v, "id": r.get("owner_id") or r.get("name"),
                     "geometry": r["geometry"]})
    return _corridors(rows)


WARN_KINDS = ("shoal", "drying-flats", "caution-channel", "coral-heads")   # the owner's own warnings


def owner_warnings(feats: list[dict] | None = None):
    """GeoDataFrame EPSG:3857 of the owner's warning observations (WARN_KINDS: polygons as drawn, lines and points
    buffered OWNER_BUF_M): the owner lift treats them as published, so an owner channel depth never raises a shoal,
    drying flat, caution channel or coral-head patch the owner flagged."""
    import geopandas as gpd
    import shapely
    feats = load_observations() if feats is None else feats
    gs = [shapely.geometry.shape(f["geometry"]) for f in feats
          if f.get("geometry") and f["properties"].get("kind") in WARN_KINDS]
    if not gs:
        return gpd.GeoDataFrame(geometry=[], crs=3857)
    d = gpd.GeoDataFrame(geometry=gs, crs=4326)
    lat = d.geometry.representative_point().y.to_numpy()
    d = d.to_crs(3857)
    d["geometry"] = [q if q.geom_type in ("Polygon", "MultiPolygon") else q.buffer(OWNER_BUF_M / np.cos(np.radians(la)))
                     for q, la in zip(d.geometry.values, lat)]
    return d.reset_index(drop=True)


def owner_candidates(feats: list[dict] | None = None):
    """GeoDataFrame EPSG:3857 (v, geometry) of the owner's depth candidates: observation channels buffered
    OWNER_BUF_M, coral-head polygons; and the owner-channel lines of the Channels file that carry a depth."""
    import geopandas as gpd
    rows = _owner_rows(feats)
    if not rows:
        return gpd.GeoDataFrame({"v": [], "id": []}, geometry=[], crs=3857)
    d = gpd.GeoDataFrame(rows, crs=4326).to_crs(3857)
    lat = gpd.GeoSeries([r["geometry"] for r in rows], crs=4326).representative_point().y.to_numpy()
    k = OWNER_BUF_M / np.cos(np.radians(lat))
    d["geometry"] = [q.buffer(kk) if q.geom_type in ("LineString", "MultiLineString") else q
                     for q, kk in zip(d.geometry.values, k)]
    return d


# ---------------------------------------------------------------- one tile

def sat_candidates(s: np.ndarray, missing: np.ndarray, lo: np.ndarray) -> np.ndarray:
    """Satellite candidates (routing values, 0 none) kept where published readings are missing (0049) or where the
    cell's only figure is a wide band charted from 0 ft (lo == BAD_FLOOR, decision 0051)."""
    return np.where(missing | (lo == BAD_FLOOR), s, 0).astype(s.dtype)


def tile_inputs(x: int, y: int, wide, owner, inp: dict, sdb=None, other=None, rule=None):
    """(lo, hi, cand, src, cap, excluded) arrays for z14 tile x, y (256 x 256), or None when no wide band touches it.
    wide: GeoDataFrame EPSG:3857 of the wide bands (lo, hi); owner: owner_candidates(); inp: waterroute.load_inputs;
    sdb: callable (x, y) -> (value uint8 256 x 256, 255 none) of the accepted satellite routing depth, or None;
    other: the depth areas that are not wide (EPSG:3857); rule: gisnav.inferred.Readings, satellite candidates only
    where its missing() mask holds (0049 owner direction; the owner's depths are not inferences and are not masked). Conservative throughout: hi is the smallest DRVAL2 of every
    wide band touching the cell; a cell touching a dredged area is excluded; the cap is the shoalest sounding in the
    cell and its 8 neighbours, the hazard cap (3 x 3, waterroute.hazard_caps) and the smallest DRVAL1 of every other
    depth area touching the cell (column d1, other_floor)."""
    import shapely
    from rasterio.transform import from_bounds
    from . import waterroute as W
    x0, y0, x1, y1 = W.tile_bounds_m(W.Z_FINE, x, y)
    c = (x1 - x0) / W.TILE
    P = 1
    b = (x0 - P * c, y0 - P * c, x1 + P * c, y1 + P * c)
    n = W.TILE + 2 * P
    tr = from_bounds(*b, n, n)
    if not len(wide.sindex.query(shapely.box(*b), predicate="intersects")):
        return None
    # all-touched, as waterroute.render_tile burns the bands: a cell a band only touches reads that band's DRVAL1 in
    # the routing raster too, so it must be eligible. By cell centre, the last cell of a band whose edge ends inside it
    # (an ENC cell edge next to water the charts leave uncovered, or a seam with another wide band) kept DRVAL1:
    # charted 0 ft, a 1-cell wall (US3FL1CH at 78.1667 W, owner 2026-12-06: "Fix the 40m, there's a way around").
    # Where two bands meet, the smaller lo and the smaller hi win (_burn burns the smallest last).
    lo = W._burn(wide, b, tr, (n, n), all_touched=True, value_col="lo")
    hi = W._burn(wide, b, tr, (n, n), all_touched=True, value_col="hi")
    if lo is None or not (lo > 0).any():
        return None
    lo = np.where(lo > 0, lo, 0)
    hi = np.where((hi > 0) & (lo > 0), hi, 0)
    cand = np.zeros((n, n), np.int16)
    src = np.zeros((n, n), np.uint8)
    if sdb is not None:
        sv = sdb(x, y)
        if sv is not None:
            s = np.zeros((n, n), np.int16)
            s[P:P + W.TILE, P:P + W.TILE] = np.where((sv != W.NODATA) & (sv > W.LAND), sv, 0)
            if rule is not None:
                s[P:P + W.TILE, P:P + W.TILE] = sat_candidates(s[P:P + W.TILE, P:P + W.TILE],
                                                               rule.missing((x0, y0, x1, y1), W.TILE),
                                                               lo[P:P + W.TILE, P:P + W.TILE])
            m = s > 0
            sc = np.zeros((n, n), np.uint8)
            codes = sdb.code(x, y) if hasattr(sdb, "code") else None
            sc[P:P + W.TILE, P:P + W.TILE] = CONF_SDB if codes is None else np.where(codes == CONF_SDB_LOOSE,
                                                                                     CONF_SDB_LOOSE, CONF_SDB)
            cand[m], src[m] = s[m], sc[m]
    if owner is not None and len(owner):
        ov = W._burn(owner, b, tr, (n, n), all_touched=False, ascending=False, value_col="v")
        if ov is not None:
            m = ov > 0
            cand[m], src[m] = ov[m], CONF_OWNER              # the owner wins over satellite depths
    from scipy.ndimage import minimum_filter
    snd = minimum_filter(W.sounding_caps(inp, b, c, n), size=3, mode="nearest")
    cap = np.minimum(snd, W.hazard_caps(inp, b, tr, c, n))
    dredged = np.zeros((n, n), bool)
    g = inp["drgare"]
    if g is not None and len(g):
        m = W._burn(g, b, tr, (n, n), value_col=None, all_touched=True)
        if m is not None:
            dredged |= m > 0
    # a cell another (narrow) depth area touches: never deeper than that area's DRVAL1, its published shoal limit.
    # It was excluded before 2026-12-06 (pg-run #308): the cell kept the wide band's DRVAL1, charted 0 ft, so every
    # seam between a 0 ft wide band and a deeper narrow band was a 1-cell wall at 0 ft (US3FL1CH: 25.6346 N,
    # 78.167-78.187 W).
    if other is not None and len(other):
        o = other if "d1" in other else other.assign(d1=other_floor(other))
        m = W._burn(o, b, tr, (n, n), all_touched=True, value_col="d1")
        if m is not None:
            cap = np.where(m >= 0, np.minimum(cap, m), cap)
    s_ = slice(P, P + W.TILE)
    return lo[s_, s_], hi[s_, s_], cand[s_, s_], src[s_, s_], cap[s_, s_], dredged[s_, s_]


def _padded(get, x: int, y: int, P: int) -> np.ndarray:
    """Plane 0 of z14 tile x, y with P cells of its neighbours around it; get(x, y) -> 256 x 256 or None (all 255)."""
    from .waterroute import NODATA, TILE
    big = np.full((3 * TILE, 3 * TILE), NODATA, np.uint8)
    for j in (-1, 0, 1):
        for i in (-1, 0, 1):
            t = get(x + i, y + j)
            if t is not None:
                big[(j + 1) * TILE:(j + 2) * TILE, (i + 1) * TILE:(i + 2) * TILE] = t
    return big[TILE - P:2 * TILE + P, TILE - P:2 * TILE + P].copy()


def _line_dirs(lines, b, c: float, cells: np.ndarray) -> np.ndarray:
    """Unit direction (dcol, drow) of the nearest owner line at each cell of `cells` (bool, grid of bounds b, cell c)."""
    import shapely
    dirs = np.zeros(cells.shape + (2,), np.float64)
    rows, cols = np.nonzero(cells)
    if not len(rows):
        return dirs
    pts = shapely.points(b[0] + (cols + 0.5) * c, b[3] - (rows + 0.5) * c)
    geoms = lines["line"].values
    near = shapely.STRtree(geoms).query_nearest(pts, all_matches=False)
    for k, gi in zip(near[0], near[1]):
        ln = geoms[gi]
        d = ln.project(pts[k])
        p1, p2 = ln.interpolate(max(d - 5.0, 0.0)), ln.interpolate(min(d + 5.0, ln.length))
        vx, vy = p2.x - p1.x, p2.y - p1.y
        nrm = math.hypot(vx, vy)
        if nrm > 0:
            dirs[rows[k], cols[k]] = (vx / nrm, -vy / nrm)
    return dirs


def owner_tile(x: int, y: int, lines, inp: dict, vals_get, enc_get):
    """(corr, published, speck_ok, enc) arrays for z14 tile x, y (256 x 256), or None when no owner corridor holds a
    cell centre there. lines: owner_lines(); inp: waterroute.load_inputs (plus "depcnt", depth contours, EPSG:3857);
    vals_get / enc_get: (x, y) -> plane 0 of that tile of the raster being filled / of the ENC-only raster, None when
    absent (all 255). Where corridors overlap the shoaler owner value wins."""
    from rasterio.transform import from_bounds
    from scipy.ndimage import minimum_filter
    from . import waterroute as W
    P = SPECK_RUN + 1
    x0, y0, x1, y1 = W.tile_bounds_m(W.Z_FINE, x, y)
    c = (x1 - x0) / W.TILE
    b = (x0 - P * c, y0 - P * c, x1 + P * c, y1 + P * c)
    n = W.TILE + 2 * P
    tr = from_bounds(*b, n, n)
    corr = W._burn(lines, b, tr, (n, n), all_touched=False, ascending=False, value_col="v")
    s_ = slice(P, P + W.TILE)
    if corr is None or not (corr[s_, s_] > 0).any():
        return None
    corr = np.where(corr > 0, corr, 0).astype(np.int16)
    pub = np.zeros((n, n), bool)
    for key in ("areas", "drgare", "land", "depcnt", "osm_land", "owner_warn"):
        g = inp.get(key)
        if g is not None and len(g):
            m = W._burn(g, b, tr, (n, n), value_col=None, all_touched=True)
            if m is not None:
                pub |= m > 0
    pub |= minimum_filter(W.sounding_caps(inp, b, c, n), size=3, mode="nearest") < 32767
    pub |= W.hazard_caps(inp, b, tr, c, n) < 32767
    vals, enc = _padded(vals_get, x, y, P), _padded(enc_get, x, y, P)
    cand = np.zeros((n, n), bool)
    cand[s_, s_] = ((vals == W.NODATA) & (enc == W.NODATA) & ~pub & (corr > 0))[s_, s_]
    speck = speck_mask(vals, cand, _line_dirs(lines, b, c, cand)) if cand.any() else cand
    return corr[s_, s_], pub[s_, s_], speck[s_, s_], enc[s_, s_]


def load_contours(full_gpkg: Path, bbox):
    """DEPCNT (band 3 and finer) in EPSG:3857, for the owner lift's published mask."""
    import geopandas as gpd
    import pyogrio
    from .waterroute import MIN_BAND
    if "depcnt" not in set(pyogrio.list_layers(full_gpkg)[:, 0]):
        return gpd.GeoDataFrame(geometry=[], crs=3857)
    pad = 0.01
    g = pyogrio.read_dataframe(full_gpkg, layer="depcnt", columns=["band"],
                               bbox=(bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad))
    g = g[g.geometry.notna() & ~g.geometry.is_empty & (g["band"].fillna(0) >= MIN_BAND)]
    out = g[["geometry"]].to_crs(3857).reset_index(drop=True)
    out.sindex
    return out


def load_mask_land(region_id: str, bbox):
    """The pack's land mask (mask GeoPackage layer "land", OSM land) in EPSG:3857, or None when the region has none:
    the satellite rasters leave it as no data, so the lift's speck rule must never read it as a gap in the water."""
    import geopandas as gpd
    import pyogrio
    try:
        f = paths.mask_gpkg(region_id)
    except Exception:                                          # a region without a mask
        return None
    if not f.exists() or "land" not in set(pyogrio.list_layers(f)[:, 0]):
        return None
    g = pyogrio.read_dataframe(f, layer="land", bbox=tuple(bbox))
    g = gpd.GeoDataFrame(geometry=g.geometry.values, crs=g.crs or 4326).to_crs(3857).reset_index(drop=True)
    g.sindex
    return g


def _unpack(blob: bytes) -> tuple[np.ndarray, np.ndarray, bytes]:
    raw = gzip.decompress(blob)
    return (np.frombuffer(raw[:65536], np.uint8).reshape(256, 256).copy(),
            np.frombuffer(raw[65536:131072], np.uint8).reshape(256, 256).copy(), raw[131072:])


# ---------------------------------------------------------------- satellite candidates

class SdbRoute:
    """Accepted satellite routing depths on the z14 grid, per z14 tile (from sdb.layers.Mosaic, z9 blocks cached):
    the displayed estimate less sdb.layers.SAT_OPEN_MARGIN_FT where it is routable (decision 0050; no 3 x 3 minimum),
    the same values the uncovered-cell merge writes."""

    def __init__(self, region_id: str | None = None):
        from . import sdb
        from .sdb import layers as L
        self.L = L
        self.region = region_id or sdb.region()
        with sdb.using(self.region):
            self.mos = L.Mosaic()
        self.cache: dict = {}

    def _block(self, x: int, y: int):
        L = self.L
        k = 14 - L.Z_BLOCK
        bx, by = x >> k, y >> k
        if (bx, by) not in self.cache:
            from . import sdb
            with sdb.using(self.region):
                r = self.mos.read_route(bx, by)
            self.cache[(bx, by)] = None if r is None else tuple(a.repeat(2, axis=0).repeat(2, axis=1)
                                                                for a in (L.route_values(r[0]), r[1]))
        return self.cache[(bx, by)], x - (bx << k), y - (by << k)

    def __call__(self, x: int, y: int):
        v, tx, ty = self._block(x, y)
        return None if v is None else v[0][ty * 256:(ty + 1) * 256, tx * 256:(tx + 1) * 256]

    def code(self, x: int, y: int):
        """Plane-1 codes of z14 tile x, y: CONF_SDB or CONF_SDB_LOOSE (decision 0051), 0 none."""
        v, tx, ty = self._block(x, y)
        return None if v is None else v[1][ty * 256:(ty + 1) * 256, tx * 256:(tx + 1) * 256]


# ---------------------------------------------------------------- routing pass

def sdb_router(region_id: str, use_sdb: bool = True) -> SdbRoute | None:
    """The satellite candidates of the routing pass: only where the region's rasters exist and may ship (has_sdb;
    a held region, rules.sdb.ship not true, routes on the charts alone)."""
    from .inferred import has_sdb
    return SdbRoute(region_id) if (use_sdb and has_sdb(region_id)) else None


def routing_build(region_id: str, log=print, use_sdb: bool = True, out: Path | None = None, src: Path | None = None,
                  enc: Path | None = None, lines=None, full: Path | None = None, bbox=None, warn=None,
                  blines=None) -> dict:
    """data/work/<region>/waterroute/depth-filled.pmtiles: waterroute.depth_source(filled=False) (or src) with the
    fill rule applied in every z14 tile a wide band touches, then the owner lift (owner_tile, lift) along every owner
    line with a depth, against the ENC-only raster enc (default waterroute.work_files()[0]; the lift is skipped
    without it) and outside the owner's warnings (warn, default owner_warnings() in the Bahamas); z11 tiles above a
    changed tile are derived again. In deepwater.REGIONS the GEBCO deep water is filled last and bridged to the
    banks along the owner's vetted lines (blines, default bridge_lines(bbox))."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from pmtiles.tile import zxy_to_tileid
    from pmtiles.writer import Writer
    from . import waterroute as W
    from .regions import get
    t0 = time.time()
    if src is None:
        src, _ = W.depth_source(region_id, filled=False)
    out = out or src.with_name(W.FILLED)
    enc = enc or W.work_files(region_id)[0]
    bbox = get(region_id).box.bbox if bbox is None else bbox
    full = full or paths.work(region_id, "marine") / "marine-full.gpkg"
    # read with the pad waterroute.load_inputs uses: the tiles reach past bbox, and a band beyond it that the raster
    # burnt must be in wide / other here too, or an edge cell there could fill without its cap (red-team, #308)
    pad = 0.01
    wb = wide_bands(full, (bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad))
    import shapely
    in_box = wb.intersects(shapely.box(*bbox))
    wide = wb[wb["wide"]].to_crs(3857).reset_index(drop=True)
    wide.sindex
    other = wb[~wb["wide"]].to_crs(3857).reset_index(drop=True)
    other["d1"] = other_floor(other)
    other.sindex
    owner = owner_candidates() if region_id == "bahamas" else None
    if owner is not None:
        owner.sindex
    # satellite candidates in every region with SDB rasters (bahamas 0032, south-florida 0052); the owner's depths and
    # lift below stay Bahamas-only (curated Bahamas observations)
    sdb = sdb_router(region_id, use_sdb)
    from .inferred import Readings
    rule = Readings(region_id=region_id, bbox=bbox) if sdb is not None else None
    inp = W.load_inputs(full, bbox)
    with src.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        header, meta = rd.header(), rd.metadata()
        tiles = {k: bytes(v) for k, v in all_tiles(MmapSource(fh))}
    st = {"source": src.name, "tiles_checked": 0, "tiles_changed": 0, "cells_owner": 0, "cells_sdb": 0,
          "km2_owner": 0.0, "km2_sdb": 0.0, "wide_km2": round(float(wb.loc[wb["wide"] & in_box, "km2"].sum()), 1)}
    changed = set()
    for (z, x, y) in sorted(k for k in tiles if k[0] == W.Z_FINE):
        ti = tile_inputs(x, y, wide, owner, inp, sdb, other, rule)
        if ti is None:
            continue
        st["tiles_checked"] += 1
        lo, hi, cand, srcp, cap, dredged = ti
        if not (cand > 0).any():
            continue
        dep, zoc, rest = _unpack(tiles[(z, x, y)])
        nd, nz, up = fill(dep, zoc, lo, hi, cand, srcp, cap, dredged)
        if not up.any():
            continue
        lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 0.5) / 2 ** z))))
        cell_km2 = (W.WORLD / 2 ** z / W.TILE * math.cos(math.radians(lat))) ** 2 / 1e6
        for code, key in ((CONF_OWNER, "owner"), (CONF_SDB, "sdb")):
            k_ = int((up & (nz == code)).sum())
            st[f"cells_{key}"] += k_
            st[f"km2_{key}"] += k_ * cell_km2
        tiles[(z, x, y)] = gzip.compress(nd.tobytes() + nz.tobytes() + rest, compresslevel=9, mtime=0)
        changed.add((x, y))
        st["tiles_changed"] += 1
    # owner depths over satellite-only water (owner_tile, lift)
    lines = (owner_lines() if region_id == "bahamas" else None) if lines is None else lines
    st.update(lift_tiles=0, cells_lift=0, cells_lift_speck=0, km2_lift=0.0)
    from . import deepwater
    gebco = region_id in deepwater.REGIONS and deepwater.GEBCO.exists()
    if gebco or (lines is not None and len(lines) and enc.exists()):       # the published mask of lift and bridge
        inp["depcnt"] = load_contours(full, bbox)
        inp["osm_land"] = load_mask_land(region_id, bbox)
        inp["owner_warn"] = (owner_warnings() if region_id == "bahamas" else None) if warn is None else warn
    if lines is not None and len(lines) and enc.exists():
        er = W.Raster(enc)
        base = dict(tiles)                       # specks are judged on the values before the lift

        def vget(tx, ty):
            bl = base.get((W.Z_FINE, tx, ty))
            return None if bl is None else _unpack(bl)[0]

        def eget(tx, ty):
            t = er.tile(W.Z_FINE, tx, ty)
            return None if t is None else t[0]
        keys = set()
        for g in lines.to_crs(4326).geometry.values:
            keys |= set(W.tiles_for_bbox(W.Z_FINE, g.bounds))
        for x, y in sorted(keys):
            k3 = (W.Z_FINE, x, y)
            if k3 not in tiles:
                continue
            oi = owner_tile(x, y, lines, inp, vget, eget)
            if oi is None:
                continue
            corr, pub, speck, encv = oi
            dep, zoc, rest = _unpack(tiles[k3])
            nd, nz, up = lift(dep, zoc, encv, corr, pub, speck)
            if not up.any():
                continue
            lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 0.5) / 2 ** W.Z_FINE))))
            cell_km2 = (W.WORLD / 2 ** W.Z_FINE / W.TILE * math.cos(math.radians(lat))) ** 2 / 1e6
            st["lift_tiles"] += 1
            st["cells_lift"] += int(up.sum())
            st["cells_lift_speck"] += int((up & (dep == W.NODATA)).sum())
            st["km2_lift"] += int(up.sum()) * cell_km2
            tiles[k3] = gzip.compress(nd.tobytes() + nz.tobytes() + rest, compresslevel=9, mtime=0)
            changed.add((x, y))
        er.close()
        st["km2_lift"] = round(st["km2_lift"], 3)
    elif lines is not None and len(lines):
        log(f"  owner lift skipped: no ENC-only raster {enc}")
    # deep water between the banks (decision 0051 item 5): GEBCO, far from every published or inferred depth
    # then the gap is bridged along the owner's vetted lines only (amendment 2026-12-05)
    if gebco:
        st.update(deepwater.apply(tiles, changed, log))
        st.update(deepwater.bridge(tiles, changed, bridge_lines(bbox) if blines is None else blines, inp, log))
    f = 2 ** (W.Z_FINE - W.Z_COARSE)
    for cx, cy in {(x // f, y // f) for x, y in changed}:
        fine = {}
        for dx in range(f):
            for dy in range(f):
                bl = tiles.get((W.Z_FINE, cx * f + dx, cy * f + dy))
                if bl is not None:
                    fine[(cx * f + dx, cy * f + dy)] = _unpack(bl)[0]
        cz = W.coarse_from_fine(fine, cx, cy)
        old = tiles.get((W.Z_COARSE, cx, cy))
        rest = gzip.decompress(old)[65536:] if old is not None else np.zeros(65536, np.uint8).tobytes()
        tiles[(W.Z_COARSE, cx, cy)] = gzip.compress(cz.tobytes() + rest, compresslevel=9, mtime=0)
    st["km2_owner"], st["km2_sdb"] = round(st["km2_owner"], 2), round(st["km2_sdb"], 2)
    meta = dict(meta)
    meta["filled"] = W.FILL_NOTE
    if st.get("gebco_cells"):
        meta["gebco"] = (f"cells without any value where the GEBCO 2026 grid reads {deepwater.DEEP_M:g} m or deeper "
                         f"and nothing shallower, nor any routing value, lies within {deepwater.CLEAR_M:g} m: deeper "
                         f"than 25 m, plane-1 code {deepwater.CONF_GEBCO} (decision 0051)")
    if st.get("bridge_cells"):
        meta["gebco_bridge"] = deepwater.BRIDGE_NOTE
    tmp = out.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for (z, x, y), data in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(z, x, y), data)
        w.finalize(header, meta)
    tmp.replace(out)
    st["seconds"] = round(time.time() - t0, 1)
    out.with_name("depth-filled-report.json").write_text(json.dumps(st, indent=1), encoding="utf-8", newline="\n")
    log(f"  depth fill: {json.dumps(st)}")
    return st


# ---------------------------------------------------------------- evaluation chain (decision 0050, owner lift)

EVAL = "depthconf"        # data/work/<region>/depthconf/: evaluation rasters, never shipped


def graft_planes(depth: Path, planes: Path, out: Path) -> dict:
    """out = depth's planes 0-1 with planes 2 and up (0044 hard bottom, 0047 channels) of the same tile of `planes`:
    those planes do not depend on the depth values, so an evaluation raster routes like the shipping chain would."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from pmtiles.tile import zxy_to_tileid
    from pmtiles.writer import Writer
    with depth.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        header, meta = rd.header(), dict(rd.metadata())
        tiles = {k: bytes(v) for k, v in all_tiles(MmapSource(fh))}
    with planes.open("rb") as fh:
        pm = dict(Reader(MmapSource(fh)).metadata())
        extra = {k: bytes(v) for k, v in all_tiles(MmapSource(fh)) if k in tiles}
    n = 2 * 65536
    k_ = 0
    for key, bl in extra.items():
        e = gzip.decompress(bl)
        if len(e) > n:
            tiles[key] = gzip.compress(gzip.decompress(tiles[key])[:n] + e[n:], compresslevel=6, mtime=0)
            k_ += 1
    for m in ("bottom", "channels"):
        if m in pm:
            meta[m] = pm[m]
    tmp = out.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for (z, x, y), data in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(z, x, y), data)
        w.finalize(header, meta)
    tmp.replace(out)
    return {"tiles": len(tiles), "grafted": k_}


def evaluate(region_id: str = "bahamas", log=print, merge: bool = True) -> dict:
    """The 0050 merge (estimate less 1 ft) and this module's fill and owner lift on the region's data, written under
    data/work/<region>/depthconf/ (depth-merged-0050-eval, depth-filled-0050-eval, depth-channels-0050-eval with the
    shipping raster's hard-bottom and channel planes). Nothing that ships is touched."""
    from . import waterroute as W
    from .channels import ROUTING_RASTER
    d = paths.work(region_id, EVAL)
    enc = W.work_files(region_id)[0]
    merged, filled, chan = (d / f"depth-{k}-0050-eval.pmtiles" for k in ("merged", "filled", "channels"))
    rep = {}
    if merge or not merged.exists():
        from . import sdb
        from .sdb import layers as L
        with sdb.using(region_id):                          # the region's rasters, mask and readings
            mos = L.Mosaic()
            rep["merge"] = L.merge_routing(mos, mos.blocks(L.BASE, every=True), enc, merged, log)
    rep["fill"] = routing_build(region_id, log, out=filled, src=merged, enc=enc)
    rep["graft"] = graft_planes(filled, enc.with_name(ROUTING_RASTER), chan)
    (d / "eval-0050-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  eval: {json.dumps(rep)[:800]}")
    return rep


# ---------------------------------------------------------------- measurement

def _area_name(region_id: str, lon: float, lat: float) -> str:
    if region_id == "bahamas":
        from .channel_review import area_of
        return area_of(lon, lat)
    return f"{lat:.1f}N {abs(lon):.1f}W"


def sdb_cover_share(wide4326, step: int = 5) -> dict:
    """km2 of the wide bands an accepted SDB raster has a routing depth for (sampled every `step` pixels of the 20 m
    rasters), and that depth's distribution there (ft)."""
    import rasterio
    import shapely
    from pyproj import Transformer
    from .sdb import grid
    u = shapely.union_all(wide4326.geometry.values)
    shapely.prepare(u)
    hit = 0
    tot = 0
    vals = []
    for f in sorted(grid.workdir(20).glob("*.tif")):
        if f.stem.endswith(".tmp"):
            continue
        with rasterio.open(f) as ds:
            r = ds.read(3)[::step, ::step]
            rows, cols = np.nonzero(r > 0)
            if not len(rows):
                continue
            xs, ys = rasterio.transform.xy(ds.transform, rows * step, cols * step)
            lon, lat = Transformer.from_crs(ds.crs, 4326, always_xy=True).transform(np.asarray(xs), np.asarray(ys))
            ins = shapely.contains_xy(u, lon, lat)
            px_km2 = (ds.res[0] * step) ** 2 / 1e6
            hit += int(ins.sum()) * px_km2
            vals.append(r[rows[ins], cols[ins]] / 100 / FT)
            tot += len(rows) * px_km2
    v = np.concatenate(vals) if vals else np.array([])
    return {"km2": round(hit, 1), "sdb_routing_km2_sampled": round(tot, 1),
            "depth_ft_pct_5_25_50_75_95": [round(float(q), 1) for q in np.percentile(v, [5, 25, 50, 75, 95])]
            if len(v) else []}


def measure(region_id: str, log=print, cases: bool = True) -> dict:
    from .regions import get
    bbox = get(region_id).box.bbox
    full = paths.work(region_id, "marine") / "marine-full.gpkg"
    g = wide_bands(full, bbox)
    w = g[g["wide"]]
    rep = {"region": region_id, "rule": {"wide_m": WIDE_M, "drval1_below_m": WIDE_TOP_M},
           "depare_km2": round(float(g["km2"].sum()), 1), "wide_km2": round(float(w["km2"].sum()), 1)}
    rep["by_band_m"] = {f"{a:g}-{b:g}": round(float(k), 1) for (a, b), k in
                        w.groupby(["drval1_m", "drval2_m"])["km2"].sum().sort_values(ascending=False).items()}
    rep["by_cell"] = {str(k): round(float(v), 1) for k, v in
                      w.groupby("cell")["km2"].sum().sort_values(ascending=False).items()}
    pts = w.to_crs(3857).representative_point().to_crs(4326)
    names = [_area_name(region_id, p.x, p.y) for p in pts]
    rep["by_area"] = {k: round(float(v), 1) for k, v in
                      w.assign(area=names).groupby("area")["km2"].sum().sort_values(ascending=False).items()}
    # where SDB stands: the merge fills only uncovered cells, so none of this water has a satellite depth today
    rep["sdb_today_km2"] = 0.0
    if region_id == "bahamas" and len(w):
        rep["sdb_accepted_over_wide"] = sdb_cover_share(w)
    if cases:
        rep["cases"] = route_cases(region_id, w, log=log)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{region_id}-wide-bands.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  {region_id}: {rep['wide_km2']:,} km2 in wide bands of {rep['depare_km2']:,} km2 depth areas")
    return rep


def route_cases(region_id: str, wide4326, raster: Path | None = None, log=print) -> dict:
    """The 0039 / 0044 / 0047 bench cases (channel_cases.CASES) of the region on the raster that would ship: km of
    route inside wide bands and red (shallow) km at the owner's 4 ft."""
    import geopandas as gpd
    import shapely
    from . import channel_cases as CC
    from . import routebench as RB
    from .channels import routing_source
    ras = raster or routing_source(region_id)
    wr = ras.with_name("depth-channels.pmtiles")
    if raster is None and wr.exists() and wr.stat().st_mtime >= ras.stat().st_mtime:
        ras = wr
    u = shapely.union_all(wide4326.to_crs(3857).geometry.values)
    out = {}
    for name, (reg, pts) in CC.CASES.items():
        if reg != region_id:
            continue
        legs = list(zip(pts, pts[1:]))
        res = RB.run_legs(legs, CC.DFT, ras, {})
        wk = 0.0
        for r in res:
            if r["coords"] and len(r["coords"]) > 1:
                ln = gpd.GeoSeries([shapely.LineString(r["coords"])], crs=4326).to_crs(3857).iloc[0]
                k = math.cos(math.radians(sum(c[1] for c in r["coords"]) / len(r["coords"])))
                wk += ln.intersection(u).length * k / 1000
        out[name] = {"raster": ras.name, "found": all(r["found"] for r in res),
                     "km": round(sum(r["km"] for r in res), 2), "shallow_km": round(sum(r["shallow_km"] for r in res), 2),
                     "thin_km": round(sum(r.get("thin_km") or 0 for r in res), 2),
                     "wide_band_km": round(wk, 2)}
        log(f"  {name}: {out[name]}")
    return out


# ---------------------------------------------------------------- owner check

def _raster_reader(path: Path):
    from pmtiles.reader import MmapSource, Reader
    fh = path.open("rb")
    rd = Reader(MmapSource(fh))
    cache = {}

    def at(lon: float, lat: float) -> tuple[int, int, int]:
        from .waterroute import Z_FINE
        n = 2 ** Z_FINE
        gx = int((lon + 180) / 360 * n * 256)
        gy = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n * 256)
        k = (gx >> 8, gy >> 8)
        if k not in cache:
            b = rd.get(Z_FINE, *k)
            cache[k] = gzip.decompress(b) if b else None
        t = cache[k]
        if t is None:
            return 255, 0, 7
        i = (gy & 255) * 256 + (gx & 255)
        bottom = t[2 * 65536 + i] if len(t) > 2 * 65536 else 7
        return t[i], t[65536 + i], bottom
    return at


def sample_points(geom, step_m: float = 20.0) -> list[tuple[float, float]]:
    """Points every step_m along a line, or on a step_m lattice inside a polygon (lon, lat)."""
    import shapely
    if geom.geom_type in ("LineString", "MultiLineString"):
        k = 111320 * math.cos(math.radians(geom.centroid.y))
        n = max(2, int(geom.length * k / step_m))
        return [(p.x, p.y) for p in (geom.interpolate(i / (n - 1), normalized=True) for i in range(n))]
    x0, y0, x1, y1 = geom.bounds
    dy = step_m / 111320
    dx = dy / math.cos(math.radians((y0 + y1) / 2))
    xs, ys = np.meshgrid(np.arange(x0, x1, dx), np.arange(y0, y1, dy))
    m = shapely.contains_xy(geom, xs.ravel(), ys.ravel())
    return list(zip(xs.ravel()[m], ys.ravel()[m]))


def sdb_model_at(code: str, pts: list[tuple[float, float]], res: int) -> dict | None:
    """The tile's own colour-to-depth models (median and routing quantile) applied at the points, in ft below MLLW
    (as grid.predict_tile: minus the tide offset Z0), whatever the tile's verdict; water pixels only."""
    import joblib
    import rasterio
    from pyproj import Transformer
    from .sdb import grid, model, refl
    p = refl.tile_path(code, res)
    mf = model.run_file("models.joblib", res)
    if not p.exists() or not mf.exists():
        return None
    mdl = joblib.load(mf).get(code)
    if mdl is None:
        return None
    with rasterio.open(p) as ds:
        xs, ys = Transformer.from_crs(4326, ds.crs, always_xy=True).transform([a for a, _ in pts], [b for _, b in pts])
        vals = np.array([v for v in ds.sample(list(zip(xs, ys)), indexes=[1, 2, 3, 4])], np.float32)
    ok = model.water(vals[:, 1], vals[:, 3]) & (vals[:, 0] > 0)
    if not ok.any():
        return {"n": 0}
    f = model.features(vals[ok, 0], vals[ok, 1], vals[ok, 2], vals[ok, 3])
    z0 = grid.z0_at(float(np.mean([a for a, _ in pts])), float(np.mean([b for _, b in pts])))
    med = (mdl["median"].predict(f) - z0) / FT
    rte = (np.minimum(mdl["route"].predict(f), mdl["median"].predict(f)) - z0) / FT
    q = lambda a: [round(float(v), 1) for v in np.percentile(a, [10, 50, 90])]   # noqa: E731
    return {"n": int(ok.sum()), "median_ft_p10_50_90": q(med), "route_ft_p10_50_90": q(rte), "z0_m": round(z0, 3)}


def owner_check(log=print) -> dict:
    """Each owner observation against the pack (routing raster that would ship: value, plane 1, bottom plane), the
    published chart (bands, soundings) and the Bimini tile's satellite model (17RPJ: verdict fail, never drawn)."""
    import geopandas as gpd
    import pyogrio
    import shapely
    from .channels import routing_source
    from .sdb import model
    from .waterroute import charted_ft
    reg = "bahamas"
    ras = routing_source(reg)
    wr = ras.with_name("depth-channels.pmtiles")
    if wr.exists() and wr.stat().st_mtime >= ras.stat().st_mtime:
        ras = wr
    at = _raster_reader(ras)
    full = paths.work(reg, "marine") / "marine-full.gpkg"
    fit = json.loads(model.run_file("fit-report.json").read_text(encoding="utf-8"))["tiles"]
    out = {"raster": ras.name, "sdb_tile": "17RPJ",
           "sdb_tile_verdict": {k: fit.get("17RPJ", {}).get(k) for k in ("verdict", "model", "routing")},
           "features": {}}
    loc = fit.get("17RPJ", {}).get("local_loto", {})
    out["sdb_tile_fit"] = {"mae_1_10m": loc.get("1-10", {}).get("mae"), "p90_1_10m": loc.get("1-10", {}).get("p90"),
                           "bias_1_10m": loc.get("1-10", {}).get("bias"), "danger": loc.get("danger"),
                           "criteria_pass": {"mae": 0.5, "p90": 1.5, "bias": 0.3, "danger": 0.02}}
    for f in load_observations():
        p, g = f["properties"], f.get("geometry")
        rec = {"kind": p.get("kind"), "owner": {k: p[k] for k in p if k.startswith("depth_ft") or k == "shifting"}}
        if not g:
            rec["note"] = "no geometry: not checked"
            out["features"][p["id"]] = rec
            continue
        geom = shapely.geometry.shape(g)
        pts = sample_points(geom, 20.0 if geom.geom_type != "Polygon" else 60.0)
        v = np.array([at(a, b) for a, b in pts])
        ft = np.where((v[:, 0] > 0) & (v[:, 0] < 251), np.floor(v[:, 0] / 3.048 + 1e-9), np.nan)
        rec["pack"] = {"points": len(pts), "value_counts": {int(k): int(c) for k, c in zip(*np.unique(v[:, 0], return_counts=True))},
                       "reads_0ft_share": round(float((v[:, 0] == 1).mean()), 3),
                       "ft_p10_50_90": [round(float(q), 1) for q in np.nanpercentile(ft, [10, 50, 90])] if np.isfinite(ft).any() else None,
                       "plane1_counts": {int(k): int(c) for k, c in zip(*np.unique(v[:, 1], return_counts=True))},
                       "hard_bottom_share": round(float(((v[:, 2] & 7) == 0).mean()), 3)}
        bb = geom.buffer(0.0005).bounds
        dep = pyogrio.read_dataframe(full, layer="depare", bbox=bb, columns=["drval1_m", "drval2_m", "band", "cell"])
        dep = dep[dep.intersects(geom)]
        rec["chart_bands"] = sorted({f"{r.cell} band {int(r.band)}: {r.drval1_m:g}-{r.drval2_m:g} m "
                                     f"({charted_ft(r.drval1_m):g}-{charted_ft(r.drval2_m):g} ft)"
                                     for r in dep.itertuples()})
        sg = pyogrio.read_dataframe(full, layer="soundg", bbox=geom.buffer(0.0003).bounds, columns=["depth_m", "band"])
        sg = sg.explode(index_parts=False)
        near = sg[gpd.GeoSeries(sg.geometry, crs=4326).to_crs(3857).distance(
            gpd.GeoSeries([geom], crs=4326).to_crs(3857).iloc[0]) <= 30]
        rec["chart_soundings_within_30m_ft"] = sorted(charted_ft(m) for m in near["depth_m"])
        rec["sdb_17RPJ_20m"] = sdb_model_at("17RPJ", pts, 20)
        rec["sdb_17RPJ_10m"] = sdb_model_at("17RPJ", pts, 10)
        out["features"][p["id"]] = rec
        log(f"  {p['id']}: {json.dumps({k: rec[k] for k in ('pack', 'chart_bands')})[:400]}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "owner-check.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    return out


# ---------------------------------------------------------------- phone screenshots (0049 owner direction)

SHOTS = paths.REPO / "docs" / "screenshots" / "inferred-features"
PLACES = {
    # name: (pack, zoom, (lon, lat) centre, (lon, lat) tapped)
    "bimini-entrance": ("bahamas", 14.6, (-79.3025, 25.7160), (-79.302466, 25.712741)),
    "bimini-coral-heads": ("bahamas", 13.6, (-79.262, 25.775), (-79.262, 25.775)),
    "calabash-cay": ("bahamas", 13.6, (-77.9100, 24.9120), (-77.9122, 24.9181)),
    "sf-black-point-channel": ("south-florida", 14.2, (-80.3200, 25.5330), (-80.3217, 25.5325)),
}


def restyle(st: dict, palette: str = "day") -> dict:
    """A built pack style drawn as this checkout's fragments draw it: every layer the fragments still define takes their
    paint, layout, zooms and metadata (inferred layers hidden, as compose() ships them), retired groups are dropped and
    the presets are recomputed. Sources, layer order and data stay the pack's own, so nothing under packs/ changes."""
    from . import style as G
    frag = {}
    for f in G.load_fragments():
        night = f.get("night", {})
        for lyr in f["layers"]:
            ly = json.loads(json.dumps(lyr))
            if palette == "night" and ly["id"] in night:
                ly.setdefault("paint", {}).update(night[ly["id"]])
            if ly.get("metadata", {}).get(G.INFERRED):
                ly.setdefault("layout", {})["visibility"] = "none"
            frag[ly["id"]] = ly
    out = []
    for lyr in st["layers"]:
        if lyr.get("metadata", {}).get("gisnav:group") in G.RETIRED_GROUPS:
            continue
        # split parts (decision 0017) keep their own id and source; match on the id without the part suffix
        base = lyr["id"] if lyr["id"] in frag else next((k for k in frag if lyr["id"].startswith(k + "-")), None)
        if base is not None and lyr.get("source"):
            f = frag[base]
            lyr = {**{k: v for k, v in lyr.items() if k not in ("paint", "layout", "minzoom", "maxzoom", "metadata")},
                   **{k: json.loads(json.dumps(f[k])) for k in ("paint", "layout", "minzoom", "maxzoom", "metadata")
                      if k in f}}
        out.append(lyr)
    st["layers"] = out
    st.setdefault("metadata", {})["gisnav:presets"] = G.presets(
        {x.get("metadata", {}).get("gisnav:group", "other") for x in out})
    return st


def screenshots(raster: Path | None = None, places=None, modes=None, out: Path = SHOTS, log=print) -> list[Path]:
    """Phone screenshots (390 x 844 CSS px, 2x) of each place with "Inferred features" off and on, Boating
    view, the tap readout open: the app served from this checkout with the built packs, their styles restyled in
    flight (restyle()) and, for the Bahamas, the routing raster `raster` if given; nothing under packs/ changes. The
    satellite-depth data drawn is the pack's (its extent changes only when the jobs in 0049 run)."""
    import socket
    import threading

    import uvicorn
    from playwright.sync_api import sync_playwright

    from .routebench import _range_reply
    from .serve import create_app
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    body = Path(raster).read_bytes() if raster else None
    out.mkdir(parents=True, exist_ok=True)
    done = []
    settle = "window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()"
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for place, (pack, z, (lon, lat), tap) in PLACES.items():
            if places and place not in places:
                continue
            for mode in ("off", "on"):
                if modes and mode not in modes:
                    continue
                ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                                     has_touch=True)
                page = ctx.new_page()
                errs = []
                page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
                page.route(f"**/packs/{pack}/styles/*.json", lambda route: route.fulfill(
                    status=200, body=json.dumps(restyle(route.fetch().json())), content_type="application/json"))
                if body is not None and pack == "bahamas":
                    page.route(f"**/packs/{pack}/routing/depth.pmtiles",
                               lambda route: _range_reply(route, body, "application/octet-stream"))
                page.goto(f"http://127.0.0.1:{port}/?sw=0&pack={pack}#map={z}/{lat}/{lon}")
                page.wait_for_selector("body[data-ready='1']", timeout=120_000)
                # the menu is closed at phone width: drive the controls the way a tap would
                # one view since 2b40542 (no #preset menu): only the inferred-features switch is set
                page.evaluate("""(on) => {
                    const c = document.querySelector('#inferred'); if (c.checked !== on) { c.checked = on;
                    c.dispatchEvent(new Event('change')); } }""", mode == "on")
                if page.locator("#panel").is_visible():
                    page.click("#panel-toggle")
                page.evaluate("() => document.querySelectorAll('.maplibregl-ctrl-attrib')"
                              ".forEach((a) => a.classList.remove('maplibregl-compact-show'))")
                page.wait_for_function(settle, timeout=120_000)
                xy = page.evaluate("([x, y]) => { const p = window.gisnav.map.project([x, y]); return [p.x, p.y]; }",
                                   list(tap))
                page.mouse.click(xy[0], xy[1])
                try:
                    page.wait_for_selector(".maplibregl-popup [data-summary='depth']", timeout=20_000)
                except Exception:
                    log(f"  {place} {mode}: no depth readout at the tap")
                time.sleep(1.5)
                f = out / f"{place}-inferred-{mode}.jpg"
                page.screenshot(path=str(f), type="jpeg", quality=72)
                done.append(f)
                if errs:
                    log(f"  {place} {mode}: page errors {errs}")
                ctx.close()
        br.close()
    server.should_exit = True
    log(f"  {len(done)} screenshots in {out}")
    return done


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m gisnav.depthconf")
    ap.add_argument("cmd", choices=["measure", "owner-check", "routing", "cases", "screenshots", "evaluate"])
    ap.add_argument("--no-merge", action="store_true")
    ap.add_argument("--places", nargs="*")
    ap.add_argument("--modes", nargs="*", choices=["off", "on"])
    ap.add_argument("--region", default="bahamas")
    ap.add_argument("--no-cases", action="store_true")
    ap.add_argument("--no-sdb", action="store_true")
    ap.add_argument("--raster", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "measure":
        measure(a.region, cases=not a.no_cases)
    elif a.cmd == "owner-check":
        owner_check()
    elif a.cmd == "routing":
        routing_build(a.region, use_sdb=not a.no_sdb)
    elif a.cmd == "evaluate":
        evaluate(a.region, merge=not a.no_merge)
    elif a.cmd == "screenshots":
        screenshots(a.raster, a.places, a.modes)
    elif a.cmd == "cases":
        full = paths.work(a.region, "marine") / "marine-full.gpkg"
        from .regions import get
        g = wide_bands(full, get(a.region).box.bbox)
        r = route_cases(a.region, g[g["wide"]], raster=a.raster)
        OUT.mkdir(parents=True, exist_ok=True)
        f = OUT / "cases.json"
        prev = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        prev[f"{a.region}:{(a.raster.name if a.raster else 'shipping')}"] = r
        f.write_text(json.dumps(prev, indent=1), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
