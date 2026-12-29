"""Water routing depth raster (decision 0027): ENC depth objects -> routing/depth.pmtiles.

    python -m gisnav.waterroute pilot      # 0027 step 1: Biscayne Bay sub-box of south-florida, report to stdout
    python -m gisnav.waterroute rebuild <region>   # rebuild data/work/<region>/waterroute/depth.pmtiles in place

One raster serves every slider value. Fine level z14 (256 x 256 cells per tile, 8.7 m at lat 25), coarse level z11
(deepest value per 8 x 8 fine cells). Each tile is two 256 x 256 uint8 planes, row-major, north row first:
  plane 0  depth: 0 = land / drying / no DRVAL1 / UNSARE / blocking hazard; 1-250 = ceil(charted ft x 3.048) dm
           with charted 0 ft water coded 1 (water that never passes, unlike 0 = land), charted 3 ft = 10;
           251 = deeper than 25.0 m; 255 = no ENC depth coverage (M_COVR)
  plane 1  CATZOC code 1-6 (A1, A2, B, C, D, U), 0 = none
  plane 2  (and 3 at z11) hard bottom, only in tiles that have some (decision 0044, gisnav.bottom)
gzip-compressed, PMTiles tile_type UNKNOWN. A tile absent from the archive is all 255 / 0.
The viewer test for slider d ft: cell >= need(d) = ceil(d x 3.048), and cell != 255.

Rasterisation is conservative (all-touched, the shoalest value wins in a cell), so a channel narrower than about
two cells closes instead of letting a path clip its bank; except dredged areas (DRGARE, decision 0047), whose
depth goes to every cell whose centre they contain, so a narrow dredged channel stays open at its charted depth. Hazards (WRECKS, OBSTRN, UWTROC): VALSOU unknown or
WATLEV 1, 2, 4, 5 block their cells and the 8 neighbours (value 0); a known VALSOU caps those cells at its value.
Soundings cap their own cell. Inputs: data/work/<region>/marine/marine-full.gpkg (finest band per location, 0003),
band 3 or finer only (0027: band 2 and coarser is no depth coverage, 255).

Pipeline step marine.depth (0027 step 2) writes data/work/<region>/waterroute/depth.pmtiles and depth-report.json
(stats, sounding datum per cell); the assemble step ships it as routing/depth.pmtiles with a manifest "routing" entry.
"""
from __future__ import annotations

import gzip
import json
import math
from pathlib import Path

import numpy as np

from . import paths

Z_FINE, Z_COARSE, TILE = 14, 11, 256
LAND, DEEP, NODATA = 0, 251, 255
MAX_DM = 250
MIN_BAND = 3                        # 0027: band 2 (1:700k+) is too coarse for routing
PACK_PATH = "routing/depth.pmtiles"
BOTTOM_NOTE = ("tiles with hard bottom carry a third plane (z14: cells to the nearest Allen Coral Atlas Coral/Algae or "
               "Rock cell, Rubble, Rock, cells to the nearest marked coral head (0064); z11: their counts per 8 x 8 "
               "cells); the router keeps off it (decision 0044)")
CHANNEL_NOTE = ("tiles near a known channel carry plane 4 (z14: cells to the nearest channel cell, 0 in one, 64 = 64 "
                "or more; z11: coarse cells to the nearest block holding one, 8 = 8 or more; tiles with it carry "
                "planes 2-3 too); the router prefers channel cells (decision 0047, gisnav.channels)")
FILL_NOTE = ("cells a wide chart depth band touches (DRVAL2 - DRVAL1 >= 3 m, DRVAL1 < 3 m) take the "
             "owner's depth or an accepted satellite-derived depth, never shoaler than DRVAL1, never deeper than "
             "DRVAL2, a charted sounding, a hazard or another depth area's DRVAL1; plane 1 codes 7 (satellite, inside "
             "a band) and 8 (owner) (decision 0049, gisnav.depthconf); along owner lines with a depth, cells with no "
             "chart coverage and no published figure take the owner's depth where it is deeper, code 8 "
             "(decisions 0049 / 0050)")
FORMAT = "gisnav-depth-v1"
# S-57 VERDAT / DSPM SDAT codes seen in NOAA cells (S-57 Appendix A attribute VERDAT)
SDAT = {3: "MSL", 5: "MLW", 12: "MLLW", 13: "LW", 16: "MHW", 23: "LAT", 24: "local datum"}
HAZARDS = ("wrecks", "obstrn", "uwtroc")
BLOCK_WATLEV = {1, 2, 4, 5}         # partly submerged at HW, always dry, covers and uncovers, awash
R = 6378137.0
WORLD = 2 * math.pi * R


def enc_ft(ft: float | None) -> int:
    """Charted whole feet -> cell value. None or below 0 (drying) -> LAND; beyond 25.0 m -> DEEP."""
    if ft is None or (isinstance(ft, float) and math.isnan(ft)) or ft < 0:
        return LAND
    dm = math.ceil(round(ft * 3.048, 6))
    return DEEP if dm > MAX_DM else max(dm, 1)


def need(d_ft: float) -> int:
    return math.ceil(round(d_ft * 3.048, 6))


def charted_ft(m) -> float | None:
    """Stored metres -> charted whole feet. NOAA converts feet-compiled values by truncating to 0.1 m (12 ft =
    3.6576 -> 3.6, 18 ft -> 5.4, 15 ft -> 4.5; SF marine-full.gpkg 2026-11-30: 3.6 m 1,285 soundings vs 3.7 m 43),
    so the charted value is the smallest whole foot f with m <= f x 0.3048 < m + 0.1. A value no whole foot
    truncates to (metric compilation) rounds down to whole feet (shoal side)."""
    try:
        m = float(m)
    except (TypeError, ValueError):
        return None
    if math.isnan(m):
        return None
    f = math.ceil(m / 0.3048 - 1e-9)
    if f * 0.3048 < m + 0.1 - 1e-9:
        return float(f)
    return float(math.floor(m / 0.3048 + 1e-9))


# ---------------------------------------------------------------- tile geometry (Web Mercator, XYZ, y down)

def tile_bounds_m(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    s = WORLD / 2 ** z
    x0 = -WORLD / 2 + x * s
    y1 = WORLD / 2 - y * s
    return x0, y1 - s, x0 + s, y1


def tiles_for_bbox(z: int, bbox) -> list[tuple[int, int]]:
    import mercantile
    return [(t.x, t.y) for t in mercantile.tiles(*bbox, zooms=z)]


# ---------------------------------------------------------------- inputs

def load_inputs(full_gpkg: Path, bbox) -> dict:
    """Depth objects in bbox (lon/lat), reprojected to EPSG:3857, with their cell values."""
    import geopandas as gpd
    import pyogrio
    pad = 0.01
    b = (bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad)
    layers = set(pyogrio.list_layers(full_gpkg)[:, 0])

    def rd(name, cols):
        if name not in layers:
            return gpd.GeoDataFrame({c: [] for c in cols}, geometry=[], crs=4326).to_crs(3857)
        has_band = "band" in set(pyogrio.read_info(full_gpkg, layer=name)["fields"])
        use = list(dict.fromkeys([*cols, "band"])) if has_band else cols
        g = pyogrio.read_dataframe(full_gpkg, layer=name, bbox=b, columns=use)
        g = g[g.geometry.notna() & ~g.geometry.is_empty]
        if has_band:
            g = g[g["band"].fillna(0) >= MIN_BAND]
        return g.to_crs(3857)

    out = {}
    areas = []
    for name in ("depare", "drgare"):
        g = rd(name, ["drval1_m"])
        g = g[g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
        g["v"] = [enc_ft(charted_ft(m)) for m in g["drval1_m"]]
        areas.append(g[["v", "geometry"]])
    import pandas as pd
    out["areas"] = gpd.GeoDataFrame(pd.concat(areas, ignore_index=True), crs=3857)
    out["drgare"] = gpd.GeoDataFrame(areas[1][areas[1]["v"] > LAND].reset_index(drop=True), crs=3857)
    out["covr"] = rd("m_covr", ["band"])
    land = [rd("lndare", ["band"]), rd("unsare", ["band"])]
    out["land"] = gpd.GeoDataFrame(pd.concat([x[["geometry"]] for x in land], ignore_index=True), crs=3857)
    s = rd("soundg", ["depth_m"])
    s = s.explode(index_parts=False)
    s["v"] = [enc_ft(charted_ft(m)) for m in s["depth_m"]]
    out["soundg"] = s[["v", "geometry"]]
    hz = []
    for name in HAZARDS:
        g = rd(name, ["valsou_m", "watlev"])
        wl = g["watlev"].map(lambda w: {int(c) for c in str(w).split(",") if c.strip().isdigit()}
                             if w is not None and str(w) != "nan" else set())
        known = g["valsou_m"].notna() & ~wl.map(lambda s_: bool(s_ & BLOCK_WATLEV))
        g["v"] = [enc_ft(charted_ft(m)) if k else LAND for m, k in zip(g["valsou_m"], known)]
        g["cls"] = name
        hz.append(g[["cls", "v", "geometry"]])
    out["hazards"] = gpd.GeoDataFrame(pd.concat(hz, ignore_index=True), crs=3857)
    q = rd("m_qual", ["catzoc"])
    q = q[q.geometry.geom_type.isin(["Polygon", "MultiPolygon"]) & q["catzoc"].notna()]
    q["v"] = q["catzoc"].astype(int)
    out["mqual"] = q[["v", "geometry"]]
    for k in out:
        out[k].sindex   # build the spatial index once
    return out


# ---------------------------------------------------------------- rendering

def _burn(gdf, bounds, transform, shape, all_touched=True, ascending=False, value_col="v"):
    """Rasterise gdf rows touching bounds; later rows overwrite earlier ones. ascending=False sorts by value
    descending so the smallest value is burnt last (shoalest wins)."""
    from rasterio.features import rasterize
    import shapely
    idx = gdf.sindex.query(shapely.box(*bounds), predicate="intersects")
    if len(idx) == 0:
        return None
    sub = gdf.iloc[idx]
    if value_col is not None:
        sub = sub.sort_values(value_col, ascending=ascending, kind="stable")
        shapes = list(zip(sub.geometry.values, sub[value_col].astype(int)))
    else:
        shapes = [(g, 1) for g in sub.geometry.values]
    return rasterize(shapes, out_shape=shape, transform=transform, fill=0 if value_col is None else -1,
                     all_touched=all_touched, dtype="int16")


def render_tile(inp: dict, x: int, y: int, z: int = Z_FINE) -> tuple[np.ndarray, np.ndarray] | None:
    """(depth, catzoc) uint8 256 x 256 for one tile; None when the tile has no ENC coverage at all."""
    from rasterio.transform import from_bounds
    x0, y0, x1, y1 = tile_bounds_m(z, x, y)
    c = (x1 - x0) / TILE
    P = 1                                           # one-cell pad: hazard neighbours and edges match across tiles
    b = (x0 - P * c, y0 - P * c, x1 + P * c, y1 + P * c)
    n = TILE + 2 * P
    tr = from_bounds(*b, n, n)
    cov = _burn(inp["covr"], b, tr, (n, n), value_col=None)
    if cov is None or not cov.any():
        return None
    dep = np.full((n, n), NODATA, dtype=np.int16)
    dep[cov > 0] = LAND
    a = _burn(inp["areas"], b, tr, (n, n))
    if a is not None:
        m = a >= 0
        dep[m] = a[m]
    # Dredged channels (decision 0047): a water cell whose centre lies in a DRGARE takes its depth, so the shoal banks
    # that touch a narrow channel do not close it. It never opens a cell the areas left land, drying or uncovered;
    # land, soundings and hazards below still cap it.
    dg = _burn(inp["drgare"], b, tr, (n, n), all_touched=False) if "drgare" in inp and len(inp["drgare"]) else None
    if dg is not None:
        m = (dg > LAND) & (dep > LAND) & (dep != NODATA)
        dep[m] = dg[m]
    ld = _burn(inp["land"], b, tr, (n, n), value_col=None)
    if ld is not None:
        dep[ld > 0] = LAND
    _cap_points(dep, inp["soundg"], b, c, n, water_only=True)
    hz = hazard_caps(inp, b, tr, c, n)
    water = (dep != NODATA) & (dep != LAND)
    dep[water] = np.minimum(dep[water], hz[water])
    q = _burn(inp["mqual"], b, tr, (n, n), ascending=True)   # worst code last: wins on shared edges
    zoc = np.zeros((n, n), dtype=np.int16) if q is None else np.where(q >= 0, q, 0)
    sl = slice(P, P + TILE)
    return dep[sl, sl].astype(np.uint8), zoc[sl, sl].astype(np.uint8)


def hazard_caps(inp: dict, b, tr, c, n) -> np.ndarray:
    """(n, n) int16 cap of each cell from the hazards (32767 = none): a hazard blocks (0) or caps (its VALSOU) its cell
    and the 8 neighbours."""
    from scipy.ndimage import minimum_filter
    hz = np.full((n, n), 32767, dtype=np.int16)
    pts = inp["hazards"][inp["hazards"].geometry.geom_type.isin(["Point", "MultiPoint"])]
    ext = inp["hazards"][~inp["hazards"].geometry.geom_type.isin(["Point", "MultiPoint"])]
    _cap_points(hz, pts.explode(index_parts=False) if len(pts) else pts, b, c, n, water_only=False)
    e = _burn(ext, b, tr, (n, n)) if len(ext) else None
    if e is not None:
        m = e >= 0
        hz[m] = np.minimum(hz[m], e[m])
    return minimum_filter(hz, size=3, mode="nearest")


def sounding_caps(inp: dict, b, c, n) -> np.ndarray:
    """(n, n) int16: the shoalest charted sounding in each cell (32767 = none)."""
    s = np.full((n, n), 32767, dtype=np.int16)
    _cap_points(s, inp["soundg"], b, c, n, water_only=False)
    return s


def _cap_points(arr: np.ndarray, gdf, b, c, n, water_only: bool) -> None:
    """arr[cell] = min(arr[cell], v) for each point; water_only: LAND / NODATA cells are left alone."""
    import shapely
    if gdf is None or len(gdf) == 0:
        return
    idx = gdf.sindex.query(shapely.box(*b), predicate="intersects")
    if len(idx) == 0:
        return
    sub = gdf.iloc[idx]
    xs = shapely.get_x(sub.geometry.values)
    ys = shapely.get_y(sub.geometry.values)
    cols = np.floor((xs - b[0]) / c).astype(int)
    rows = np.floor((b[3] - ys) / c).astype(int)
    ok = (cols >= 0) & (cols < n) & (rows >= 0) & (rows < n)
    for r_, c_, v in zip(rows[ok], cols[ok], sub["v"].to_numpy()[ok]):
        cur = arr[r_, c_]
        if water_only and cur in (LAND, NODATA):
            continue                                # soundings on land / outside coverage change nothing
        arr[r_, c_] = min(cur, v)


def coarse_from_fine(fine: dict[tuple[int, int], np.ndarray], cx: int, cy: int) -> np.ndarray | None:
    """z11 depth plane: the deepest value (0-251) of each 8 x 8 block of z14 cells; 255 where all are NODATA."""
    f = 2 ** (Z_FINE - Z_COARSE)
    big = np.full((TILE * f, TILE * f), NODATA, dtype=np.uint8)
    hit = False
    for dx in range(f):
        for dy in range(f):
            t = fine.get((cx * f + dx, cy * f + dy))
            if t is not None:
                big[dy * TILE:(dy + 1) * TILE, dx * TILE:(dx + 1) * TILE] = t
                hit = True
    if not hit:
        return None
    blk = big.reshape(TILE, f, TILE, f).transpose(0, 2, 1, 3).reshape(TILE, TILE, f * f)
    valid = np.where(blk == NODATA, -1, blk.astype(np.int16)).max(axis=2)
    return np.where(valid < 0, NODATA, valid).astype(np.uint8)


def pack_tile(depth: np.ndarray, zoc: np.ndarray) -> bytes:
    return gzip.compress(depth.tobytes() + zoc.tobytes(), compresslevel=9, mtime=0)


def build(full_gpkg: Path, bbox, out: Path, log=print) -> dict:
    """Render every z14 tile of bbox with coverage, derive z11, write the PMTiles archive. Returns stats."""
    import time

    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    t0 = time.time()
    inp = load_inputs(full_gpkg, bbox)
    fine, zocs = {}, {}
    for x, y in tiles_for_bbox(Z_FINE, bbox):
        r = render_tile(inp, x, y)
        if r is not None:
            fine[(x, y)], zocs[(x, y)] = r
    t_render = time.time() - t0
    blobs, uniq = {}, {}
    for (x, y), d in fine.items():
        blobs[(Z_FINE, x, y)] = pack_tile(d, zocs[(x, y)])
    f = 2 ** (Z_FINE - Z_COARSE)
    for cx, cy in {(x // f, y // f) for x, y in fine}:
        c = coarse_from_fine(fine, cx, cy)
        if c is not None:
            blobs[(Z_COARSE, cx, cy)] = pack_tile(c, np.zeros_like(c))
    out.parent.mkdir(parents=True, exist_ok=True)
    if not blobs:                                   # no band 3+ coverage: no raster (ship() then skips the pack)
        out.unlink(missing_ok=True)
        log("depth raster: no band 3+ depth coverage, nothing written")
        return {"fine_tiles": 0, "coarse_tiles": 0, "unique_blobs": 0, "file_bytes": 0,
                "render_s": round(t_render, 1), "total_s": round(time.time() - t0, 1)}
    tmp = out.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for (z, x, y), data in sorted(blobs.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(z, x, y), data)
            uniq.setdefault(data, 0)
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP,
                    "min_zoom": Z_COARSE, "max_zoom": Z_FINE,
                    "min_lon_e7": int(bbox[0] * 1e7), "min_lat_e7": int(bbox[1] * 1e7),
                    "max_lon_e7": int(bbox[2] * 1e7), "max_lat_e7": int(bbox[3] * 1e7),
                    "center_zoom": Z_COARSE, "center_lon_e7": int((bbox[0] + bbox[2]) / 2 * 1e7),
                    "center_lat_e7": int((bbox[1] + bbox[3]) / 2 * 1e7)},
                   {"name": "gisnav depth raster", "format": FORMAT, "planes": ["depth", "catzoc"],
                    "encoding": "uint8 256x256 x2, gzip; depth 0 land/blocked, 1-250 dm = ceil(ft x 3.048), "
                                "251 > 25 m, 255 no coverage; catzoc 1-6"})
    tmp.replace(out)
    st = {"fine_tiles": len(fine), "coarse_tiles": sum(1 for k in blobs if k[0] == Z_COARSE),
          "unique_blobs": len(uniq), "file_bytes": out.stat().st_size,
          "fine_bytes": sum(len(v) for k, v in blobs.items() if k[0] == Z_FINE),
          "coarse_bytes": sum(len(v) for k, v in blobs.items() if k[0] == Z_COARSE),
          "render_s": round(t_render, 1), "total_s": round(time.time() - t0, 1)}
    log(f"depth raster: {json.dumps(st)}")
    return st


# ---------------------------------------------------------------- pipeline step and pack shipping (0027 step 2)

from .pipelines import regions_with as _regions_with
REGIONS = _regions_with("depth_raster")     # regions.yaml pipelines (decision 0056); was SF, bahamas, salish-cascades   # Bahamas: Cay Sal / Bimini cells (0026); 0027 step 7, owner
# reviews its datum report. salish-cascades: as SF (decision 0040 D4); Canadian water has no chart (255)


def cell_datums(cell_recs: list[dict], names: set[str]) -> dict[str, dict]:
    """Sounding datum (DSPM SDAT) of each named cell, read from the cell file with updates applied."""
    from osgeo import gdal
    from .marine.catalog import base_path
    gdal.UseExceptions()
    out = {}
    for r in cell_recs:
        if r["name"] not in names:
            continue
        ds = gdal.OpenEx(str(base_path(r)), gdal.OF_VECTOR, open_options=["UPDATES=APPLY"])
        f = ds.GetLayerByName("DSID").GetNextFeature()
        code = f.GetField("DSPM_SDAT") if f is not None else None
        out[r["name"]] = {"band": r["band"], "sdat": code, "datum": SDAT.get(code, f"code {code}")}
        del ds
    return out


def work_files(region_id: str, tiny: bool = False) -> tuple[Path, Path]:
    w = paths.work(region_id, "waterroute")
    tag = "-tiny" if tiny else ""
    return w / f"depth{tag}.pmtiles", w / f"depth-report{tag}.json"


def run_step(ctx) -> None:
    """marine.depth: the region's depth raster and its report (stats, sounding datum per contributing cell)."""
    import pyogrio
    tiny = bool(ctx.tiny_bbox)
    full = ctx.work("marine") / ("tiny/marine-full.gpkg" if tiny else "marine-full.gpkg")
    raster, report = work_files(ctx.region.id, tiny)
    st = build(full, ctx.bbox, raster, log=ctx.log)
    cov = pyogrio.read_dataframe(full, layer="m_covr", bbox=tuple(ctx.bbox), columns=["cell", "band"],
                                 read_geometry=False)
    names = set(cov.loc[cov["band"] >= MIN_BAND, "cell"])
    from .marine import steps as msteps
    datums = cell_datums(msteps.ensure_cells(ctx), names)
    other = sorted(n for n, d in datums.items() if d["datum"] != "MLLW")
    rep = {"format": FORMAT, "bbox": list(ctx.bbox), "stats": st, "cells": datums, "non_mllw": other}
    report.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    ctx.log(f"depth raster: {len(datums)} cells, sounding datum not MLLW: {other or 'none'}")


FILLED = "depth-filled.pmtiles"


def fill_inputs(region_id: str) -> list[Path]:
    """Files the band fill and owner lift (decision 0049) read besides their base raster: a newer one makes
    depth-filled stale. The pack's land mask (the lift's OSM land) is included where the region has one."""
    cur, w = paths.REPO / "curated", paths.DATA / "work" / region_id          # no mkdir (paths.work makes one)
    out = [w / "marine" / "marine-full.gpkg", cur / "bahamas-owner-observations.geojson",
           cur / "bahamas-channels-owner.geojson", w / "sdb" / "depth" / "grid-report.json",
           w / "sdb" / "depth10" / "grid-report.json"]
    try:
        out.append(paths.mask_gpkg(region_id))
    except Exception:                                                       # a region without a mask
        pass
    return out


def _sdb_held(region_id: str) -> bool:
    """A region whose satellite depths are held or for the map only (sdb.routes): a merged raster left on disk is not shipped."""
    from . import sdb
    return region_id in sdb.REGIONS and not sdb.routes(region_id)


def depth_source(region_id: str, filled: bool = True) -> tuple[Path, bool]:
    """(raster, sdb): the depth raster that ships before hard bottom is added. Bahamas (decision 0032): cells the
    charts leave without coverage carry satellite-derived depths. The merged raster is built from the ENC raster by
    sdb.layers; an ENC raster newer than it wins until the merge is redone. filled (decision 0049): the band-filled
    raster gisnav.depthconf writes from that one (owner and satellite depths inside wide chart bands) wins while it
    is newer than it and than every fill input (fill_inputs); filled=False gives the raster the fill starts from."""
    raster = work_files(region_id)[0]
    merged = raster.with_name("depth-merged.pmtiles")
    base, sdb = raster, False
    if merged.exists() and not _sdb_held(region_id) and (not raster.exists()
                                                         or merged.stat().st_mtime >= raster.stat().st_mtime):
        base, sdb = merged, True
    fl = raster.with_name(FILLED)
    if filled and fl.exists() and base.exists() and fl.stat().st_mtime >= max(
            [base.stat().st_mtime] + [f.stat().st_mtime for f in fill_inputs(region_id) if f.exists()]):
        return fl, sdb
    return base, sdb


def ship_source(region_id: str) -> Path | None:
    """The raster ship() copies into the pack (depth, then hard bottom and channel planes when current), or None when
    the region has none. gisnav.connectors traces from this file before assembly (decision 0054)."""
    pick = _ship_pick(region_id)
    return pick[0] if pick else None


def _ship_pick(region_id: str) -> tuple[Path, bool, bool, bool, bool] | None:
    """(raster, sdb, filled, bottom, chan) of the raster that ships, or None."""
    raster, report = work_files(region_id)
    if not raster.exists() or not report.exists():
        return None
    raster, sdb = depth_source(region_id)
    filled = raster.name == FILLED
    # Hard bottom (decision 0044): gisnav.bottom routing adds a third plane to the raster that would ship; it wins
    # while it is newer than that raster (a rebuilt depth or SDB raster drops the plane until routing is rerun).
    with_bottom = raster.with_name("depth-bottom.pmtiles")
    bottom = with_bottom.exists() and with_bottom.stat().st_mtime >= raster.stat().st_mtime
    if bottom:
        raster = with_bottom
    # Channels (decision 0047): gisnav.channels routing adds plane 4 to that raster; it wins while it is newer than
    # that raster and than the channel layer, and was built from that raster. A stale one is skipped with a warning.
    with_ch = raster.with_name("depth-channels.pmtiles")
    ch_rep = with_ch.with_name("depth-channels-report.json")
    ch_gpkg = paths.work(region_id, "channels") / "channels.gpkg"
    chan = (with_ch.exists() and ch_rep.exists() and with_ch.stat().st_mtime >= raster.stat().st_mtime
            and (not ch_gpkg.exists() or with_ch.stat().st_mtime >= ch_gpkg.stat().st_mtime)
            and json.loads(ch_rep.read_text(encoding="utf-8")).get("source") == raster.name)
    if chan:
        raster = with_ch
    elif with_ch.exists():
        import warnings
        warnings.warn(f"{with_ch} is stale (older than {raster.name} or channels.gpkg, or built from another "
                      f"raster): shipping without channels; rerun python -m gisnav.channels routing --region "
                      f"{region_id}", stacklevel=3)
    return raster, sdb, filled, bottom, chan


def ship(region_id: str, pack_dir: Path) -> dict | None:
    """Copy the built raster into the pack (routing/depth.pmtiles) and return its manifest entry; remove a stale
    copy when the region has none."""
    import shutil
    dst = pack_dir / PACK_PATH
    pick = _ship_pick(region_id)
    if pick is None:
        dst.unlink(missing_ok=True)
        return None
    raster, sdb, filled, bottom, chan = pick
    report = work_files(region_id)[1]
    if not dst.exists() or dst.read_bytes() != raster.read_bytes():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(raster, dst)
    rep = json.loads(report.read_text(encoding="utf-8"))
    datums: dict[str, list[str]] = {}
    for name, d in sorted(rep["cells"].items()):
        datums.setdefault(d["datum"], []).append(name)
    return {"file": PACK_PATH, "format": FORMAT, "fine_zoom": Z_FINE, "coarse_zoom": Z_COARSE,
            "depth_unit": "dm, ceil(charted ft x 3.048)", "min_band": MIN_BAND,
            "sounding_datum": {k: len(v) for k, v in datums.items()},
            "cells_not_mllw": rep["non_mllw"],
            **({"sdb": "cells without chart coverage where no published reading lies within 250 m: satellite-derived "
                       "depths below MLLW, the displayed estimate less 1 ft in dm rounded down, plane-1 code 7 "
                       "(decisions 0032, 0049, 0050; rasters merged before 0050: whole feet of the 10th-percentile "
                       "model rounded down; before 0049: code 4 or 5)"} if sdb else {}),
            **({"filled": FILL_NOTE} if filled else {}),
            **({"bottom": BOTTOM_NOTE} if bottom else {}),
            **({"channels": CHANNEL_NOTE} if chan else {})}


# ---------------------------------------------------------------- reading back (tests, pilot measurements)

class Raster:
    """Random access to a depth PMTiles archive by lon/lat (fine level)."""

    def __init__(self, path: Path):
        from pmtiles.reader import MmapSource, Reader
        self._f = path.open("rb")
        self._rd = Reader(MmapSource(self._f))
        self._cache: dict = {}

    def tile(self, z: int, x: int, y: int) -> tuple[np.ndarray, np.ndarray] | None:
        k = (z, x, y)
        if k not in self._cache:
            d = self._rd.get(z, x, y)
            if d is None:
                self._cache[k] = None
            else:
                a = np.frombuffer(gzip.decompress(d), dtype=np.uint8)
                n = TILE * TILE              # depth, catzoc; a third plane (hard bottom, decision 0044) is in bottom()
                self._cache[k] = (a[:n].reshape(TILE, TILE), a[n:2 * n].reshape(TILE, TILE),
                                  a[2 * n:3 * n].reshape(TILE, TILE) if len(a) >= 3 * n else None)
        return self._cache[k]

    def cell(self, lon: float, lat: float, z: int = Z_FINE) -> tuple[int, int]:
        """(depth, catzoc) at a point; (255, 0) outside the archive."""
        gx, gy = global_cell(lon, lat, z)
        t = self.tile(z, gx // TILE, gy // TILE)
        if t is None:
            return NODATA, 0
        return int(t[0][gy % TILE, gx % TILE]), int(t[1][gy % TILE, gx % TILE])

    def bottom(self, lon: float, lat: float) -> int:
        """Fine hard-bottom code at a point (decision 0044, gisnav.bottom): 7 where the tile has no bottom plane."""
        gx, gy = global_cell(lon, lat, Z_FINE)
        t = self.tile(Z_FINE, gx // TILE, gy // TILE)
        if t is None or t[2] is None:
            return 7
        return int(t[2][gy % TILE, gx % TILE])

    def close(self):
        self._rd = None                  # drops the memory map with it (Windows keeps a mapped file locked)
        self._cache.clear()
        self._f.close()


def global_cell(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = TILE * 2 ** z
    x = (lon + 180) / 360 * n
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    return int(math.floor(x)), int(math.floor(y))


def cell_lonlat(gx: float, gy: float, z: int) -> tuple[float, float]:
    n = TILE * 2 ** z
    lon = gx / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * gy / n))))
    return lon, lat


def grid(r: Raster, bbox, z: int = Z_FINE) -> tuple[np.ndarray, int, int]:
    """Mosaic of the depth plane over bbox: (array, gx0, gy0) in global cell coordinates."""
    gx0, gy1 = global_cell(bbox[0], bbox[1], z)
    gx1, gy0 = global_cell(bbox[2], bbox[3], z)
    tx0, ty0, tx1, ty1 = gx0 // TILE, gy0 // TILE, gx1 // TILE, gy1 // TILE
    a = np.full(((ty1 - ty0 + 1) * TILE, (tx1 - tx0 + 1) * TILE), NODATA, dtype=np.uint8)
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            t = r.tile(z, tx, ty)
            if t is not None:
                a[(ty - ty0) * TILE:(ty - ty0 + 1) * TILE, (tx - tx0) * TILE:(tx - tx0 + 1) * TILE] = t[0]
    return a, tx0 * TILE, ty0 * TILE


def astar(ok: np.ndarray, start: tuple[int, int], goal: tuple[int, int], max_exp: int = 5_000_000):
    """8-connected A* on a boolean grid (row, col); octile heuristic, length cost. Returns the cell path or None.
    Reference implementation for the pilot's connectivity checks (the viewer has its own JS search)."""
    import heapq
    H, W = ok.shape
    if not (ok[start] and ok[goal]):
        return None
    D2 = math.sqrt(2)

    def h(p):
        dy, dx = abs(p[0] - goal[0]), abs(p[1] - goal[1])
        return max(dx, dy) + (D2 - 1) * min(dx, dy)
    g = {start: 0.0}
    came = {}
    pq = [(h(start), start)]
    exp = 0
    while pq:
        _, p = heapq.heappop(pq)
        if p == goal:
            path = [p]
            while p in came:
                p = came[p]
                path.append(p)
            return path[::-1]
        exp += 1
        if exp > max_exp:
            return None
        gp = g[p]
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if not dx and not dy:
                    continue
                q = (p[0] + dy, p[1] + dx)
                if not (0 <= q[0] < H and 0 <= q[1] < W) or not ok[q]:
                    continue
                if dx and dy and not (ok[p[0] + dy, p[1]] and ok[p[0], p[1] + dx]):
                    continue                    # no corner cutting between two blocked cells
                ng = gp + (D2 if dx and dy else 1.0)
                if ng < g.get(q, 1e18):
                    g[q] = ng
                    came[q] = p
                    heapq.heappush(pq, (ng + h(q), q))
    return None


def pilot_box() -> list[float]:
    from .regions import get
    return get("south-florida").sub_boxes["biscayne-bay"].bbox


def pilot_paths() -> tuple[Path, Path]:
    w = paths.work("south-florida", "waterroute")
    return paths.DATA / "work" / "south-florida" / "marine" / "marine-full.gpkg", w / "pilot-depth.pmtiles"


# Biscayne Bay places for the pilot's connectivity check (lon, lat; approximate, snapped to the nearest open cell)
PILOT_PLACES = {
    "Dinner Key": (-80.2310, 25.7255), "Crandon Marina": (-80.1560, 25.7180),
    "Matheson Hammock": (-80.2530, 25.6790), "Stiltsville": (-80.1720, 25.6530),
    "Black Point Marina": (-80.3290, 25.5370), "Homestead Bayfront": (-80.3320, 25.4620),
    "Boca Chita": (-80.1790, 25.5240), "Elliott Key harbor": (-80.1860, 25.4530),
}
PILOT_LEGS = [("Dinner Key", "Crandon Marina"), ("Dinner Key", "Black Point Marina"),
              ("Matheson Hammock", "Stiltsville"), ("Black Point Marina", "Boca Chita"),
              ("Crandon Marina", "Homestead Bayfront"), ("Homestead Bayfront", "Elliott Key harbor")]


def _vector_value(areas_ll, pts):
    """Shoalest encoded DEPARE/DRGARE value containing each point (LAND if none)."""
    import shapely
    tree = shapely.STRtree(areas_ll.geometry.values)
    pi, ai = tree.query(pts, predicate="within")
    v = np.full(len(pts), -1, dtype=int)
    vals = areas_ll["v"].to_numpy()
    for i, a in zip(pi, ai):
        v[i] = vals[a] if v[i] < 0 else min(v[i], vals[a])
    return v


def pilot_report(raster: Path, full_gpkg: Path, bbox, n_points: int = 1000, seed: int = 7, log=print) -> dict:
    """0027 step 1 measurements: cell vs raw DEPARE at random points, navigable area per slider value (vector vs
    raster), and A* connectivity between PILOT_PLACES at 4 and 6 ft."""
    import time

    import shapely
    inp = load_inputs(full_gpkg, bbox)
    areas_ll = inp["areas"].to_crs(4326)
    r = Raster(raster)
    rng = np.random.default_rng(seed)
    # 1. random points inside charted water of the box
    bx = shapely.box(*bbox)
    water = areas_ll[areas_ll["v"] > LAND].geometry.intersection(bx)
    water = water[~water.is_empty]
    tot = water.area.sum()
    pts = []
    while len(pts) < n_points:
        cand = shapely.points(rng.uniform(bbox[0], bbox[2], 4000), rng.uniform(bbox[1], bbox[3], 4000))
        tree = shapely.STRtree(water.values)
        hit = np.unique(tree.query(cand, predicate="within")[0])
        pts += list(cand[hit])
    pts = np.array(pts[:n_points], dtype=object)
    vec = _vector_value(areas_ll, pts)
    ras = np.array([r.cell(p.x, p.y)[0] for p in pts])
    cmp_ = {"points": n_points, "equal": int((ras == vec).sum()), "raster_shoaler": int((ras < vec).sum()),
            "raster_deeper": int(((ras > vec) & (ras != NODATA)).sum()), "nodata": int((ras == NODATA).sum()),
            "raster_blocked_where_vector_open": int(((ras == LAND) & (vec > LAND)).sum())}
    # 2. navigable area per slider value
    g, gx0, gy0 = grid(r, bbox)
    H, Wd = g.shape
    lat_rows = np.array([cell_lonlat(gx0, gy0 + i + 0.5, Z_FINE)[1] for i in range(H)])
    cell_km2 = (WORLD / (TILE * 2 ** Z_FINE) * np.cos(np.radians(lat_rows)) / 1000) ** 2
    # restrict raster counting to the bbox
    c0, r1 = global_cell(bbox[0], bbox[1], Z_FINE)
    c1, r0 = global_cell(bbox[2], bbox[3], Z_FINE)
    sl = (slice(r0 - gy0, r1 - gy0 + 1), slice(c0 - gx0, c1 - gx0 + 1))
    gb, ck = g[sl], cell_km2[sl[0]]
    from pyproj import Geod
    geod = Geod(ellps="WGS84")
    area = {}
    for d in (3, 4, 5, 6, 7, 9, 12, 16):
        nd = need(d)
        vw = areas_ll[areas_ll["v"] >= nd].geometry.intersection(bx)
        vw = shapely.union_all(vw[~vw.is_empty].values)
        v_km2 = abs(geod.geometry_area_perimeter(vw)[0]) / 1e6 if not vw.is_empty else 0.0
        ok = (gb >= nd) & (gb != NODATA)
        r_km2 = float((ok * ck[:, None]).sum())
        area[d] = {"vector_km2": round(v_km2, 2), "raster_km2": round(r_km2, 2),
                   "loss_pct": round(100 * (1 - r_km2 / v_km2), 2) if v_km2 else None}
    # 3. connectivity
    legs = []
    for d in (4, 6):
        ok = (g >= need(d)) & (g != NODATA)
        for a, b in PILOT_LEGS:
            sa, da = _snap(ok, PILOT_PLACES[a], gx0, gy0)
            sb, db = _snap(ok, PILOT_PLACES[b], gx0, gy0)
            t = time.time()
            path = astar(ok, sa, sb) if sa and sb else None
            dt_ = time.time() - t
            km = None
            if path:
                km = 0.0
                for (y1, x1), (y2, x2) in zip(path, path[1:]):
                    lo1, la1 = cell_lonlat(gx0 + x1 + 0.5, gy0 + y1 + 0.5, Z_FINE)
                    lo2, la2 = cell_lonlat(gx0 + x2 + 0.5, gy0 + y2 + 0.5, Z_FINE)
                    km += geod.inv(lo1, la1, lo2, la2)[2] / 1000
            lo_a, la_a = PILOT_PLACES[a]
            lo_b, la_b = PILOT_PLACES[b]
            legs.append({"d_ft": d, "from": a, "to": b, "snap_m": [da, db], "found": bool(path),
                         "km": round(km, 2) if km else None,
                         "straight_km": round(geod.inv(lo_a, la_a, lo_b, la_b)[2] / 1000, 2),
                         "cells": len(path) if path else None, "py_s": round(dt_, 2)})
    r.close()
    rep = {"bbox": bbox, "water_area_deg2": tot, "points": cmp_, "area": area, "legs": legs}
    log(json.dumps(rep, indent=1))
    return rep


def _snap(ok: np.ndarray, lonlat, gx0: int, gy0: int, max_cells: int = 60):
    """Nearest open cell to a place within max_cells (about 500 m, straight-line: a disc, as the viewer's
    waterrouting.js nearest()); ((row, col), metres) or (None, None). Pilot report only: it does not follow the
    viewer's snap by connectivity (router review 2026-12-05)."""
    gx, gy = global_cell(*lonlat, Z_FINE)
    r0, c0 = gy - gy0, gx - gx0
    H, Wd = ok.shape
    rs = slice(max(r0 - max_cells, 0), min(r0 + max_cells + 1, H))
    cs = slice(max(c0 - max_cells, 0), min(c0 + max_cells + 1, Wd))
    sub = np.argwhere(ok[rs, cs])
    if not len(sub):
        return None, None
    sub = sub + [rs.start, cs.start]
    dd = np.hypot(sub[:, 0] - r0, sub[:, 1] - c0)
    i = int(dd.argmin())
    if dd[i] > max_cells:
        return None, None
    best = (tuple(int(v) for v in sub[i]), dd[i])
    cm = WORLD / (TILE * 2 ** Z_FINE) * math.cos(math.radians(lonlat[1]))
    return best[0], round(float(best[1] * cm))


def rebuild(region_id: str, log=print) -> dict:
    """Rebuild the region's depth raster in place from marine-full.gpkg (e.g. after a rasterisation rule changed,
    decision 0047) and refresh the stats of its report; the sounding-datum part of the report is kept."""
    from .regions import get
    full = paths.work(region_id, "marine") / "marine-full.gpkg"
    raster, report = work_files(region_id)
    rep = json.loads(report.read_text(encoding="utf-8"))
    tmp = raster.with_name("depth-rebuild.pmtiles")
    st = build(full, get(region_id).box.bbox, tmp, log=log)
    tmp.replace(raster)
    rep["stats"] = st
    report.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return st


if __name__ == "__main__":
    import sys
    src, out = pilot_paths()
    if sys.argv[1:2] == ["rebuild"]:            # python -m gisnav.waterroute rebuild <region>
        rebuild(sys.argv[2])
    elif sys.argv[1:] == ["pilot"]:
        print(json.dumps(build(src, pilot_box(), out), indent=1))
    elif sys.argv[1:] == ["report"]:
        rep = pilot_report(out, src, pilot_box(), log=lambda *_: None)
        (out.parent / "pilot-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
        print(json.dumps(rep, indent=1))
