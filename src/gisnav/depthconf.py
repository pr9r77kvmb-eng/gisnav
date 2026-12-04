"""Depth you can read (decision 0049): wide chart bands, depth confidence, the owner's observations.

    python -m gisnav.depthconf measure --region bahamas|south-florida   # out/depth-confidence/<region>-wide-bands.json
    python -m gisnav.depthconf owner-check                              # out/depth-confidence/owner-check.json
    python -m gisnav.depthconf routing --region bahamas                 # data/work/<region>/waterroute/depth-filled.pmtiles
    python -m gisnav.depthconf cases [--raster R]                       # out/depth-confidence/cases.json (bench routes)
    python -m gisnav.depthconf screenshots [--raster R]                 # docs/screenshots/depth-confidence/ (phone)

Why: the routing raster (waterroute.py) codes a depth area by its shoal limit DRVAL1, so ENC band US4FL2AL's
DEPARE 0-5.4 m around Bimini reads 0 ft (value 1) everywhere, and the SDB merge (sdb.layers) only fills cells the
charts leave uncovered (255). A depth area whose band is WIDE (DRVAL2 - DRVAL1 >= WIDE_M and DRVAL1 < WIDE_TOP_M) says
only "somewhere between": the router cannot tell a 20 ft channel from a drying flat inside it.

Fill rule (owner, 2026-12-03: published figures win; an inferred depth fills only where a figure is lacking or low
confidence, and inside a charted band stays within that band's limits):
  a cell is eligible when its centre lies in a wide band, its routing value is still the band's DRVAL1 value (no
  sounding, hazard, land or dredged area made it shoaler or different), and it touches no dredged area (DRGARE) and
  no other depth area; its new value = max(old, min(candidate, smallest DRVAL2 of the wide bands touching it,
  shoalest sounding in it and its 8 neighbours, hazard cap of the cell));
  candidates, best first: the owner's depth (curated/bahamas-owner-observations.geojson channels and coral-head
  areas with a minimum depth; caution channels and shifting shoals give none), then an accepted satellite-derived
  routing depth (sdb rasters with verdict pass / near, their shoal-biased routing band).
  A fill never lowers a value, never leaves the band, never passes a charted sounding or hazard, and never touches a
  cell outside a wide band: every published figure keeps its value (tests/test_depthconf.py).
Plane 1 of a filled cell carries the source of its depth instead of the band's CATZOC: CONF_SDB (7) or CONF_OWNER (8).
The viewer marks routes over 4-7 amber (C, D, U, satellite inside a band) and reads 8 as the owner's.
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

WIDE_M = 3.0            # a band at least this wide ...
WIDE_TOP_M = 3.0        # ... whose shoal limit is shallower than this (slider depths 1-10 ft fall inside it)
OWNER_BUF_M = 15.0      # an owner channel line counts this far either side (traced to 0.2-3.4 m; width unknown)
CONF_SDB, CONF_OWNER = 7, 8
CONF_NAMES = {1: "A1", 2: "A2", 3: "B", 4: "C", 5: "D", 6: "U", CONF_SDB: "satellite inside a chart band",
              CONF_OWNER: "owner"}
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
    DRVAL2 values where the cell centre lies in one (0 elsewhere); cand: candidate value (0 = none); src: its plane-1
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


def load_observations(path: Path = OBS) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def owner_candidates(feats: list[dict] | None = None):
    """GeoDataFrame EPSG:3857 (v, geometry) of the owner's depth candidates: observation channels buffered
    OWNER_BUF_M, coral-head polygons; and the owner-channel lines of the Channels file that carry a depth."""
    import geopandas as gpd
    import shapely
    feats = load_observations() if feats is None else feats
    rows = []
    from . import channel_review as CR
    for f in list(feats) + [x for x in CR.load_owner()["features"] if x["properties"].get("kind") == "owner-channel"]:
        g, p = f.get("geometry"), f["properties"]
        v = owner_value(p)
        if not g or v is None:
            continue
        geom = shapely.geometry.shape(g)
        rows.append({"v": v, "id": p.get("id"), "geometry": geom})
    if not rows:
        return gpd.GeoDataFrame({"v": [], "id": []}, geometry=[], crs=3857)
    d = gpd.GeoDataFrame(rows, crs=4326).to_crs(3857)
    lat = gpd.GeoSeries([r["geometry"] for r in rows], crs=4326).representative_point().y.to_numpy()
    k = OWNER_BUF_M / np.cos(np.radians(lat))
    d["geometry"] = [q.buffer(kk) if q.geom_type in ("LineString", "MultiLineString") else q
                     for q, kk in zip(d.geometry.values, k)]
    return d


# ---------------------------------------------------------------- one tile

def tile_inputs(x: int, y: int, wide, owner, inp: dict, sdb=None, other=None):
    """(lo, hi, cand, src, cap, excluded) arrays for z14 tile x, y (256 x 256), or None when no wide band touches it.
    wide: GeoDataFrame EPSG:3857 of the wide bands (lo, hi); owner: owner_candidates(); inp: waterroute.load_inputs;
    sdb: callable (x, y) -> (value uint8 256 x 256, 255 none) of the accepted satellite routing depth, or None;
    other: the depth areas that are not wide (EPSG:3857). Conservative throughout: hi is the smallest DRVAL2 of every
    wide band touching the cell; a cell touching any other depth area or a dredged area is excluded; the cap is the
    shoalest sounding in the cell and its 8 neighbours and the hazard cap (3 x 3, waterroute.hazard_caps)."""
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
    # by cell centre; where two bands meet, the smaller lo and the smaller hi win (_burn burns the smallest last)
    lo = W._burn(wide, b, tr, (n, n), all_touched=False, value_col="lo")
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
            m = s > 0
            cand[m], src[m] = s[m], CONF_SDB
    if owner is not None and len(owner):
        ov = W._burn(owner, b, tr, (n, n), all_touched=False, ascending=False, value_col="v")
        if ov is not None:
            m = ov > 0
            cand[m], src[m] = ov[m], CONF_OWNER              # the owner wins over satellite depths
    from scipy.ndimage import minimum_filter
    snd = minimum_filter(W.sounding_caps(inp, b, c, n), size=3, mode="nearest")
    cap = np.minimum(snd, W.hazard_caps(inp, b, tr, c, n))
    dredged = np.zeros((n, n), bool)
    for g in (inp["drgare"], other):
        if g is not None and len(g):
            m = W._burn(g, b, tr, (n, n), value_col=None, all_touched=True)
            if m is not None:
                dredged |= m > 0
    s_ = slice(P, P + W.TILE)
    return lo[s_, s_], hi[s_, s_], cand[s_, s_], src[s_, s_], cap[s_, s_], dredged[s_, s_]


def _unpack(blob: bytes) -> tuple[np.ndarray, np.ndarray, bytes]:
    raw = gzip.decompress(blob)
    return (np.frombuffer(raw[:65536], np.uint8).reshape(256, 256).copy(),
            np.frombuffer(raw[65536:131072], np.uint8).reshape(256, 256).copy(), raw[131072:])


# ---------------------------------------------------------------- satellite candidates

class SdbRoute:
    """Accepted satellite routing depths on the z14 grid, per z14 tile (from sdb.layers.Mosaic, z9 blocks cached)."""

    def __init__(self):
        from .sdb import layers as L
        self.L = L
        self.mos = L.Mosaic()
        self.cache: dict = {}

    def __call__(self, x: int, y: int):
        from .sdb import grid
        L = self.L
        k = 14 - L.Z_BLOCK
        bx, by = x >> k, y >> k
        if (bx, by) not in self.cache:
            r = self.mos.read_route(bx, by)
            if r is None:
                self.cache[(bx, by)] = None
            else:
                from scipy.ndimage import minimum_filter
                rd = r[0]
                low = minimum_filter(np.where(rd == grid.NODATA, 32767, rd).astype(np.int16), size=3, mode="nearest")
                rd = np.where(rd == grid.NODATA, grid.NODATA, low).astype(np.int16)
                self.cache[(bx, by)] = L.route_values(rd).repeat(2, axis=0).repeat(2, axis=1)
        v = self.cache[(bx, by)]
        if v is None:
            return None
        tx, ty = x - (bx << k), y - (by << k)
        return v[ty * 256:(ty + 1) * 256, tx * 256:(tx + 1) * 256]


# ---------------------------------------------------------------- routing pass

def routing_build(region_id: str, log=print, use_sdb: bool = True, out: Path | None = None) -> dict:
    """data/work/<region>/waterroute/depth-filled.pmtiles: waterroute.depth_source(filled=False) with the fill rule
    applied in every z14 tile a wide band touches; z11 tiles above a changed tile are derived again."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from pmtiles.tile import zxy_to_tileid
    from pmtiles.writer import Writer
    from . import waterroute as W
    from .regions import get
    t0 = time.time()
    src, _ = W.depth_source(region_id, filled=False)
    out = out or src.with_name(W.FILLED)
    bbox = get(region_id).box.bbox
    full = paths.work(region_id, "marine") / "marine-full.gpkg"
    wb = wide_bands(full, bbox)
    wide = wb[wb["wide"]].to_crs(3857).reset_index(drop=True)
    wide.sindex
    other = wb[~wb["wide"]].to_crs(3857).reset_index(drop=True)
    other.sindex
    owner = owner_candidates() if region_id == "bahamas" else None
    if owner is not None:
        owner.sindex
    sdb = SdbRoute() if (use_sdb and region_id == "bahamas") else None
    inp = W.load_inputs(full, bbox)
    with src.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        header, meta = rd.header(), rd.metadata()
        tiles = {k: bytes(v) for k, v in all_tiles(MmapSource(fh))}
    st = {"source": src.name, "tiles_checked": 0, "tiles_changed": 0, "cells_owner": 0, "cells_sdb": 0,
          "km2_owner": 0.0, "km2_sdb": 0.0, "wide_km2": round(float(wb.loc[wb["wide"], "km2"].sum()), 1)}
    changed = set()
    for (z, x, y) in sorted(k for k in tiles if k[0] == W.Z_FINE):
        ti = tile_inputs(x, y, wide, owner, inp, sdb, other)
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


# ---------------------------------------------------------------- phone screenshots (for the owner to choose a scheme)

SHOTS = paths.REPO / "docs" / "screenshots" / "depth-confidence"
SCHEMES = {
    # name: (high, medium, low, fill opacity of high)
    "a-blue-orange": ("#0072B2", "#56B4E9", "#E69F00", 0.35),      # recommended (Okabe-Ito; colour-blind safe, no red)
    "b-grey-density": ("#ffffff", "#9a9a9a", "#303030", 0.0),      # darker = less known; no hue at all
    "c-red-green": ("#1a9850", "#fee08b", "#d73027", 0.35),        # the owner's first idea, for comparison
}
PLACES = {
    # name: (pack, zoom, (lon, lat) centre, (lon, lat) tapped)
    "bimini-entrance": ("bahamas", 14.6, (-79.3025, 25.7160), (-79.302466, 25.712741)),
    "bimini-coral-heads": ("bahamas", 13.6, (-79.262, 25.775), (-79.262, 25.775)),
    "calabash-cay": ("bahamas", 13.6, (-77.9100, 24.9120), (-77.9122, 24.9181)),
    "sf-black-point-channel": ("south-florida", 14.2, (-80.3200, 25.5330), (-80.3217, 25.5325)),
}
CONF_LAYERS = ("marine-m-qual", "marine-m-qual-label", "marine-depare-wide", "marine-depare-wide-label")


def scheme_style(st: dict, scheme: str) -> dict:
    """A built pack style with the Data quality group as this branch draws it (marine fragment), switched on, in the
    scheme's colours."""
    from .marine import style as MS
    hi, me, lo, op = SCHEMES[scheme]
    frag = {x["id"]: json.loads(json.dumps(x)) for x in MS.fragment()["layers"] if x["id"] in CONF_LAYERS}
    q = frag["marine-m-qual"]
    q["paint"]["fill-color"] = ["match", ["get", "catzoc"], [1, 2], hi, 3, me, lo]
    q["paint"]["fill-opacity"] = ["match", ["get", "catzoc"], [1, 2], op, 0.35]
    frag["marine-depare-wide"]["paint"]["line-color"] = lo
    for x in frag.values():
        x.setdefault("layout", {})["visibility"] = "visible"
    out = [x for x in st["layers"] if x["id"] not in CONF_LAYERS]
    i = next((k for k, x in enumerate(out) if x["id"] == "marine-overscale"), len(out) - 1) + 1
    st["layers"] = out[:i] + [frag[k] for k in CONF_LAYERS] + out[i:]
    return st


def owner_overlay() -> dict:
    """The owner's lines (Channels file) and coral-head area as one GeoJSON for a preview overlay."""
    from . import channel_review as CR
    feats = [{"type": "Feature", "geometry": f["geometry"],
              "properties": {"kind": f["properties"]["kind"], "label": f["properties"]["name"]}}
             for f in CR.load_owner()["features"]]
    for f in load_observations():
        if f["properties"].get("kind") == "coral-heads" and f.get("geometry"):
            p = f["properties"]
            feats.append({"type": "Feature", "geometry": f["geometry"],
                          "properties": {"kind": "coral", "label": f"Coral heads {p['depth_ft_min']}-{p['depth_ft_max']} ft (owner)"}})
    return {"type": "FeatureCollection", "features": feats}


OVERLAY_JS = """(gj) => { const m = window.gisnav.map;
  m.addSource('owner-preview', { type: 'geojson', data: gj });
  m.addLayer({ id: 'owner-coral', type: 'line', source: 'owner-preview', filter: ['==', ['get', 'kind'], 'coral'],
    paint: { 'line-color': '#0072B2', 'line-width': 2, 'line-dasharray': [1, 1] } });
  m.addLayer({ id: 'owner-line', type: 'line', source: 'owner-preview', filter: ['==', ['get', 'kind'], 'owner-channel'],
    paint: { 'line-color': '#0072B2', 'line-width': 4 } });
  m.addLayer({ id: 'owner-caution', type: 'line', source: 'owner-preview', filter: ['==', ['get', 'kind'], 'owner-caution'],
    paint: { 'line-color': '#000000', 'line-width': 3, 'line-dasharray': [2, 2] } });
  m.addLayer({ id: 'owner-label', type: 'symbol', source: 'owner-preview',
    layout: { 'text-field': ['get', 'label'], 'text-size': 12, 'symbol-placement': 'line', 'text-font': ['Open Sans Semibold'] },
    filter: ['!=', ['get', 'kind'], 'coral'], paint: { 'text-color': '#0b2540', 'text-halo-color': '#fff', 'text-halo-width': 1.5 } });
  m.addLayer({ id: 'owner-coral-label', type: 'symbol', source: 'owner-preview', filter: ['==', ['get', 'kind'], 'coral'],
    layout: { 'text-field': ['get', 'label'], 'text-size': 12, 'text-font': ['Open Sans Semibold'] },
    paint: { 'text-color': '#0b2540', 'text-halo-color': '#fff', 'text-halo-width': 1.5 } });
}"""


def screenshots(raster: Path | None = None, places=None, schemes=None, out: Path = SHOTS, log=print) -> list[Path]:
    """Phone screenshots (390 x 844 CSS px, 2x) of each place in each scheme with the tap readout open: the app served
    from this checkout with the built packs; the style's Data quality group, the Bahamas routing raster (`raster`,
    e.g. the band-filled one) and the owner's lines are replaced or added in flight, so nothing under packs/ changes."""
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
    overlay = owner_overlay()
    out.mkdir(parents=True, exist_ok=True)
    done = []
    settle = "window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()"
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for place, (pack, z, (lon, lat), tap) in PLACES.items():
            if places and place not in places:
                continue
            for scheme in SCHEMES:
                if schemes and scheme not in schemes:
                    continue
                ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                                     has_touch=True)
                page = ctx.new_page()
                errs = []
                page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
                # a one-argument handler: Playwright passes (route, request) to a two-argument one
                page.route(f"**/packs/{pack}/styles/*.json", (lambda sc: lambda route: route.fulfill(
                    status=200, body=json.dumps(scheme_style(route.fetch().json(), sc)),
                    content_type="application/json"))(scheme))
                if body is not None and pack == "bahamas":
                    page.route(f"**/packs/{pack}/routing/depth.pmtiles",
                               lambda route: _range_reply(route, body, "application/octet-stream"))
                page.goto(f"http://127.0.0.1:{port}/?sw=0&pack={pack}#map={z}/{lat}/{lon}")
                page.wait_for_selector("body[data-ready='1']", timeout=120_000)
                page.evaluate("() => { const s = document.querySelector('#preset'); s.value = 'imagery'; "
                              "s.dispatchEvent(new Event('change')); }")
                page.evaluate("""() => { const li = [...document.querySelectorAll('#layers li')]
                    .find((l) => l.textContent.includes('Data quality'));
                    const cb = li && li.querySelector('input');
                    if (cb && !cb.checked) { cb.checked = true; cb.dispatchEvent(new Event('change')); } }""")
                if page.locator("#panel").is_visible():
                    page.click("#panel-toggle")
                page.evaluate("() => document.querySelectorAll('.maplibregl-ctrl-attrib')"
                              ".forEach((a) => a.classList.remove('maplibregl-compact-show'))")
                if pack == "bahamas":
                    page.evaluate(OVERLAY_JS, overlay)
                page.wait_for_function(settle, timeout=120_000)
                xy = page.evaluate("([x, y]) => { const p = window.gisnav.map.project([x, y]); return [p.x, p.y]; }",
                                   list(tap))
                page.mouse.click(xy[0], xy[1])
                try:
                    page.wait_for_selector(".maplibregl-popup [data-summary='depth']", timeout=20_000)
                except Exception:
                    log(f"  {place} {scheme}: no depth readout at the tap")
                time.sleep(1.5)
                f = out / f"{place}-{scheme}.jpg"
                page.screenshot(path=str(f), type="jpeg", quality=72)
                done.append(f)
                if errs:
                    log(f"  {place} {scheme}: page errors {errs}")
                ctx.close()
        br.close()
    server.should_exit = True
    log(f"  {len(done)} screenshots in {out}")
    return done


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m gisnav.depthconf")
    ap.add_argument("cmd", choices=["measure", "owner-check", "routing", "cases", "screenshots"])
    ap.add_argument("--places", nargs="*")
    ap.add_argument("--schemes", nargs="*")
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
    elif a.cmd == "screenshots":
        screenshots(a.raster, a.places, a.schemes)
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
