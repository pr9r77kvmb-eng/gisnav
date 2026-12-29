"""Where an inferred depth may appear (decision 0049, owner direction 2026-12-03).

    python -m gisnav.inferred report --region bahamas|south-florida    # out/inferred/<region>-extent.json

Owner: "only in places where depth readings are missing, not just sparse, we should give our best inference contours
and measures". Missing (owner question A; 250 m, owner 2026-12-04): no published sounding (SOUNDG), depth contour (DEPCNT) or dredged
area (DRGARE, a published depth too) within MISSING_M of the place, counting every chart the pack carries
(marine-full.gpkg: bands 3-5). Inside a charted depth area an inferred depth stays within the area's limits
(CLAUDE.md, published depths win: `clamp_to_bands`); inside chart coverage with no depth area (land, unsurveyed) none
appears.

One mask serves every consumer (owner question B default, "the router uses inferred depths exactly where the switch
would show them"):
  sdb.layers      the satellite-depth vector layers (drawn under "Inferred features") and the routing merge
                  of satellite depths into cells the charts leave uncovered;
  depthconf       the 0049 fill of wide chart bands with satellite depths (the owner's own depths are not inferences
                  and are not masked: owner question C default).

The mask is a raster on the caller's grid (EPSG:3857 bounds, n x n cells, row 0 north): readings are burnt into a grid
padded by MISSING_M and a Euclidean distance transform gives each cell centre its distance to the nearest reading,
scaled to ground metres by cos(latitude) row by row. Error: about one cell (17-20 m at the SDB grids) on a 250 m rule.
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from . import paths

MISSING_M = 250.0                     # owner, 2026-12-04 (0049 A): no published reading within 250 m
BBOX_PAD_DEG = 0.02                   # readings this far outside the region still count (about 2 km)
READING_LAYERS = ("soundg", "depcnt", "drgare")
OUT = paths.REPO / "out" / "inferred"
R = 6378137.0


def _lat(y_m):
    return np.degrees(np.arctan(np.sinh(np.asarray(y_m, float) / R)))


class Readings:
    """The published depth readings of a region (EPSG:3857), with a spatial index, and the missing-reading mask."""

    def __init__(self, geoms=None, region_id: str | None = None, bbox=None, gpkg: Path | None = None):
        import geopandas as gpd
        if geoms is None:
            if bbox is not None:
                bbox = (bbox[0] - BBOX_PAD_DEG, bbox[1] - BBOX_PAD_DEG, bbox[2] + BBOX_PAD_DEG, bbox[3] + BBOX_PAD_DEG)
            geoms = load_readings(gpkg or paths.work(region_id, "marine") / "marine-full.gpkg", bbox)
        self.g = gpd.GeoSeries(list(geoms), crs=3857) if not isinstance(geoms, gpd.GeoSeries) else geoms.to_crs(3857)
        self.g = self.g[self.g.notna() & ~self.g.is_empty].reset_index(drop=True)
        self.g.sindex

    def missing(self, bounds, n: int, ny: int | None = None) -> np.ndarray:
        """bool (ny, n): True where no reading lies within MISSING_M (ground metres) of the cell centre."""
        import shapely
        from rasterio.features import rasterize
        from rasterio.transform import from_bounds
        from scipy.ndimage import distance_transform_edt
        x0, y0, x1, y1 = bounds
        ny = ny or n
        cx, cy = (x1 - x0) / n, (y1 - y0) / ny
        # 1 ground metre is 1 / cos(lat) EPSG:3857 metres; pad by the widest the window needs
        pad_m = MISSING_M / math.cos(math.radians(float(np.max(np.abs(_lat([y0, y1]))))))
        px, py = int(math.ceil(pad_m / cx)) + 1, int(math.ceil(pad_m / cy)) + 1
        b = (x0 - px * cx, y0 - py * cy, x1 + px * cx, y1 + py * cy)
        idx = self.g.sindex.query(shapely.box(*b), predicate="intersects")
        if not len(idx):
            return np.ones((ny, n), bool)
        W, H = n + 2 * px, ny + 2 * py
        geoms = [q for q in shapely.clip_by_rect(self.g.iloc[idx].values, *b) if not q.is_empty]
        if not geoms:
            return np.ones((ny, n), bool)
        hit = rasterize(((g, 1) for g in geoms), out_shape=(H, W),
                        transform=from_bounds(*b, W, H), fill=0, all_touched=True, dtype="uint8")
        if not hit.any():
            return np.ones((ny, n), bool)
        d = distance_transform_edt(hit == 0, sampling=(cy, cx))[py:py + ny, px:px + n]
        rows = y1 - (np.arange(ny) + 0.5) * cy
        ground = d * np.cos(np.radians(_lat(rows)))[:, None]
        return ground > MISSING_M


def load_readings(full_gpkg: Path, bbox=None):
    """Published depth readings (soundings, depth contours, dredged areas) as a GeoSeries in EPSG:3857."""
    import geopandas as gpd
    import pandas as pd
    import pyogrio
    if not Path(full_gpkg).exists():
        return gpd.GeoSeries([], crs=3857)
    have = set(pyogrio.list_layers(full_gpkg)[:, 0])
    parts = []
    for lay in READING_LAYERS:
        if lay in have:
            g = pyogrio.read_dataframe(full_gpkg, layer=lay, bbox=tuple(bbox) if bbox is not None else None,
                                       columns=[])
            parts.append(g.geometry[g.geometry.notna()].to_crs(3857))
    if not parts:
        return gpd.GeoSeries([], crs=3857)
    return gpd.GeoSeries(pd.concat(parts, ignore_index=True), crs=3857)


def depth_bands(full_gpkg: Path, bbox=None):
    """Charted depth areas (DEPARE, band 3+) in EPSG:3857 with lo_cm / hi_cm (DRVAL1 / DRVAL2 in cm; a missing
    DRVAL2 reads as no deep limit)."""
    import pyogrio
    from .waterroute import MIN_BAND
    g = pyogrio.read_dataframe(full_gpkg, layer="depare", bbox=tuple(bbox) if bbox is not None else None,
                               columns=["drval1_m", "drval2_m", "band"])
    g = g[g.geometry.notna() & (g["band"].fillna(0) >= MIN_BAND)]
    g = g[g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
    lo = g["drval1_m"].astype(float).fillna(0.0).clip(lower=0.0)
    hi = g["drval2_m"].astype(float).fillna(10000.0)
    g["lo_cm"] = np.floor(lo * 100).astype(int)
    g["hi_cm"] = np.floor(hi * 100).astype(int)
    return g.to_crs(3857).reset_index(drop=True)


def band_limits(bands, bounds, n: int, ny: int | None = None):
    """(lo_cm, hi_cm) int32 (ny, n) of the depth area at each cell centre, -1 where none. Where areas overlap the
    narrower limits win (the larger lo, the smaller hi): never outside any band that holds the cell."""
    import shapely
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    ny = ny or n
    lo = np.full((ny, n), -1, np.int32)
    hi = np.full((ny, n), -1, np.int32)
    if bands is None or not len(bands):
        return lo, hi
    idx = bands.sindex.query(shapely.box(*bounds), predicate="intersects")
    if not len(idx):
        return lo, hi
    tr = from_bounds(*bounds, n, ny)
    sub = bands.iloc[idx]
    # rasterize burns later shapes over earlier ones: order so the narrowest limit is burnt last
    lo_r = rasterize(((g, v + 1) for g, v in sorted(zip(sub.geometry.values, sub["lo_cm"]), key=lambda t: t[1])),
                     out_shape=(ny, n), transform=tr, fill=0, dtype="int32")
    hi_r = rasterize(((g, v + 1) for g, v in sorted(zip(sub.geometry.values, sub["hi_cm"]), key=lambda t: -t[1])),
                     out_shape=(ny, n), transform=tr, fill=0, dtype="int32")
    m = lo_r > 0
    lo[m], hi[m] = lo_r[m] - 1, hi_r[m] - 1
    return lo, hi


def clamp_to_bands(depth_cm: np.ndarray, lo: np.ndarray, hi: np.ndarray, nodata: int) -> np.ndarray:
    """An inferred depth (cm, `nodata` where none) held inside the charted band at each cell: never shoaler than its
    DRVAL1, never deeper than its DRVAL2. Cells without a band are unchanged. A band whose DRVAL1 does not fit the
    depth grid's integer type (e.g. int16: DRVAL1 over 327 m, the walls of the Tongue of the Ocean) gets no inferred
    depth at all: no satellite model reads that deep, and a cast would wrap (red-team 2026-12-03)."""
    out = depth_cm.copy()
    top = np.iinfo(depth_cm.dtype).max if np.issubdtype(depth_cm.dtype, np.integer) else np.inf
    m = (lo >= 0) & (depth_cm != nodata)
    deep = m & (lo >= top)
    m &= ~deep
    out[m] = np.clip(depth_cm[m].astype(np.int64), lo[m], np.maximum(hi[m], lo[m]).clip(max=top)).astype(out.dtype)
    out[deep] = nodata
    return out


def inferred_where(depth_cm: np.ndarray, missing: np.ndarray, covered: np.ndarray, lo: np.ndarray, hi: np.ndarray,
                   nodata: int) -> np.ndarray:
    """The rule on one window: an inferred depth stays only where readings are missing, and inside chart coverage only
    in a charted depth area, held within its limits. covered: cells inside the ENC coverage (M_COVR, band 3+)."""
    keep = missing & (~covered | (lo >= 0))
    out = clamp_to_bands(depth_cm, lo, hi, nodata)
    out[~keep] = nodata
    return out


# ---------------------------------------------------------------- report (owner question A)

def _grid(bbox, cell_m: float):
    """EPSG:3857 bounds and size of a grid over a lon/lat bbox with cells about cell_m on the ground."""
    from pyproj import Transformer
    t = Transformer.from_crs(4326, 3857, always_xy=True)
    x0, y0 = t.transform(bbox[0], bbox[1])
    x1, y1 = t.transform(bbox[2], bbox[3])
    c = cell_m / math.cos(math.radians((bbox[1] + bbox[3]) / 2))
    n, ny = int(math.ceil((x1 - x0) / c)), int(math.ceil((y1 - y0) / c))
    return (x0, y1 - ny * c, x0 + n * c, y1), n, ny, c


def _cell_km2(bounds, ny: int, c: float) -> np.ndarray:
    rows = bounds[3] - (np.arange(ny) + 0.5) * c
    return (c * np.cos(np.radians(_lat(rows)))) ** 2 / 1e6


def _burn(geoms, bounds, n, ny):
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return np.zeros((ny, n), bool)
    return rasterize(((g, 1) for g in geoms), out_shape=(ny, n), transform=from_bounds(*bounds, n, ny), fill=0,
                     dtype="uint8") > 0


def sdb_cover(bounds, n, ny, region_id: str | None = None):
    """Cells (on this grid) where an accepted satellite routing depth exists (the region's SDB, sdb.layers.Mosaic),
    read per z9 block at z13 and reduced by `any`."""
    from . import sdb
    from .sdb import grid, layers as L
    if region_id:
        with sdb.using(region_id):
            return sdb_cover(bounds, n, ny)
    mos = L.Mosaic()
    out = np.zeros((ny, n), bool)
    from rasterio.transform import from_bounds
    from rasterio.warp import Resampling, reproject
    tr_out = from_bounds(*bounds, n, ny)
    for bx, by in mos.blocks(L.BASE, every=True):
        r = mos.read_route(bx, by)
        if r is None:
            continue
        has = (r[0] != grid.NODATA).astype("uint8")
        b = L.block_bounds(bx, by)
        dst = np.zeros((ny, n), "uint8")
        reproject(has, dst, src_transform=from_bounds(*b, has.shape[1], has.shape[0]), src_crs="EPSG:3857",
                  dst_transform=tr_out, dst_crs="EPSG:3857", resampling=Resampling.max)
        out |= dst > 0
    return out


def has_sdb(region_id: str) -> bool:
    """The region has satellite depths (regions.yaml rules.sdb) that may route (sdb.routes: shipped, rules.sdb.ship, and not
    for the map only, rules.sdb.routing) and at least one depth raster built. The rasters of a held or map-only region
    reach neither the router nor a report's default."""
    from . import sdb
    if region_id not in sdb.REGIONS or not sdb.routes(region_id):
        return False
    w = paths.DATA / "work" / region_id / "sdb"             # no mkdir (grid.workdir would make the folders)
    return any(p for d in ("depth", "depth10", "depth-route") if (w / d).is_dir()
               for p in (w / d).glob("*.tif") if not p.stem.endswith(".tmp"))


def report(region_id: str, cell_m: float = 100.0, log=print, sdb: bool | None = None) -> dict:
    """Area (km2) where inferred depths may appear under owner question A (no published reading within 250 m) and
    under the current extent (no band 3+ chart coverage), on a grid of about cell_m."""
    import pyogrio
    from .regions import get
    t0 = time.time()
    bbox = get(region_id).box.bbox
    full = paths.work(region_id, "marine") / "marine-full.gpkg"
    bounds, n, ny, c = _grid(bbox, cell_m)
    km2 = _cell_km2(bounds, ny, c)[:, None]
    area = lambda m: round(float((m * km2).sum()), 1)
    rd = Readings(region_id=region_id, bbox=bbox)
    miss = rd.missing(bounds, n, ny)
    bands = depth_bands(full, bbox)
    lo, hi = band_limits(bands, bounds, n, ny)
    from .depthconf import is_wide
    wide = bands[[is_wide(a / 100, b / 100) for a, b in zip(bands["lo_cm"], bands["hi_cm"])]]
    in_wide = _burn(wide.geometry.values, bounds, n, ny)
    import geopandas as gpd
    cov = None
    if full.exists() and "m_covr" in set(pyogrio.list_layers(full)[:, 0]):
        from .waterroute import MIN_BAND
        g = pyogrio.read_dataframe(full, layer="m_covr", bbox=tuple(bbox))
        g = g[g["band"].fillna(0) >= MIN_BAND]
        if "catcov" in g.columns:
            g = g[g["catcov"].fillna(1).astype(int) == 1]
        cov = gpd.GeoSeries(g.geometry.values, crs=4326).to_crs(3857).values
    covered = _burn(cov if cov is not None else [], bounds, n, ny)
    charted_water = lo >= 0
    st = {"region": region_id, "cell_m": cell_m, "rule": f"no published sounding, depth contour or dredged area within "
          f"{MISSING_M / 1000:g} km", "readings": int(len(rd.g)),
          "chart_cover_km2": area(covered), "charted_water_km2": area(charted_water),
          "charted_water_missing_km2": area(charted_water & miss),
          "charted_under_18m_km2": area(charted_water & (lo < 1800)),
          "charted_under_18m_missing_km2": area(charted_water & (lo < 1800) & miss),
          "wide_bands_km2": area(in_wide), "wide_bands_missing_km2": area(in_wide & miss)}
    # by band width and depth (south-florida sizing, 2026-12-05): narrow = a charted depth area that is not wide
    narrow = charted_water & ~in_wide
    sh = lo < 1800
    st.update({"narrow_bands_km2": area(narrow), "narrow_bands_missing_km2": area(narrow & miss),
               "wide_bands_under_18m_missing_km2": area(in_wide & sh & miss),
               "narrow_bands_under_18m_missing_km2": area(narrow & sh & miss)})
    use_sdb = has_sdb(region_id) if sdb is None else sdb
    if use_sdb:
        s = sdb_cover(bounds, n, ny, region_id)
        rule_a = s & miss & (~covered | charted_water)
        st["sdb"] = {"sdb_km2": area(s),
                     "current_extent_km2": area(s & ~covered),
                     "rule_a_km2": area(rule_a),
                     "rule_a_outside_charts_km2": area(rule_a & ~covered),
                     "rule_a_inside_charted_bands_km2": area(rule_a & covered),
                     "rule_a_inside_wide_bands_km2": area(rule_a & in_wide),
                     "current_extent_removed_by_rule_a_km2": area(s & ~covered & ~miss)}
    else:
        st["sdb"] = None
    st["seconds"] = round(time.time() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{region_id}-extent.json").write_text(json.dumps(st, indent=1), encoding="utf-8", newline="\n")
    log(json.dumps(st))
    return st


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m gisnav.inferred")
    ap.add_argument("cmd", choices=["report"])
    ap.add_argument("--region", default="bahamas")
    ap.add_argument("--cell", type=float, default=100.0)
    ap.add_argument("--no-sdb", action="store_true")
    a = ap.parse_args(argv)
    report(a.region, a.cell, sdb=False if a.no_sdb else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
