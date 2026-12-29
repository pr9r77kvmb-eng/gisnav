"""SDB pack layers from the depth rasters (grid.py), decision 0032:

tiles/depth-sdb.pmtiles (vector, z10-13, overzoomed above), source-layers
  sdb_area     depth bands as polygons: drval1_ft / drval2_ft (config/depth_bands.yaml edges; -1..0 = not water)
  sdb_contour  depth contours: depth_ft, depth_m (CONTOURS_FT)
  sdb_spot     spot depths: the shoalest pixel of each lattice cell, depth_ft (whole feet, rounded down), depth_m;
               coarser lattices appear at lower zooms (SPOT_LATTICE)
waterroute/depth-merged.pmtiles: the ENC routing raster (waterroute.py) with SDB depths written into the cells the
  charts leave without coverage (255) where published readings are missing (gisnav.inferred, below). Same format;
  SDB cells carry CONF_SDB (7, "satellite-derived") in the plane-1 code, so the viewer reads them as inferred (orange
  on tap) and draws the route's inferred casing over them. Rasters built before 0049 carry the tile's 4 or 5.

Work is done per z9 block at z13 resolution (4096 px, about 17 m on the ground at 25 N; the rasters are 20 m). A block
warps each MGRS depth tile that touches it (nearest neighbour) and takes the shoalest value where tiles overlap, then
keeps the pixels inside the imagery water mask (`shallow`, GEBCO at most 18 m: the water the picture shows).
Shoal-biased throughout: contours and bands are traced on a 3 x 3 minimum of the raster, Gaussian-smoothed
(SMOOTH_PX), so smoothing moves a line towards deeper water, never over a shoal; small polygons are dropped only in
the bands from DROP_FROM_FT down; spots are the shoalest pixel of their cell.
Routing (decision 0050, owner 2026-12-03: "The router should flag starting at 1.5ft from sat estimates and route up to
1ft tolerance"): the routing raster takes the displayed estimate (grid band 1, the median model) less
SAT_OPEN_MARGIN_FT, in dm rounded down (no whole-feet rounding, no 3 x 3 minimum, no 10th-percentile model), so at
slider D a satellite cell is open exactly when estimate - 1.0 ft >= D (rounded to the safe side by under 0.1 ft); the
viewer flags open satellite cells with estimate - SAT_FLAG_MARGIN_FT < D (thin margin, drawn and costed: viewer
waterrouting.js). Grid band 3 (the 10th-percentile model) is kept only as the routable mask: pixels outside the
model's training range, seen by one scene, or in a tile that failed the 0032 routing gate stay unrouted.
Decision 0051 (owner, 2026-12-04, "use inferred data when no other data is available close by or if the other data
looks prohibitively bad"): (1) where a tile that passed its routing gate has the displayed estimate but band 3 is off
(features outside the model's training range, one scene), the router takes the estimate less SAT_LOOSE_MARGIN_FT,
plane-1 code CONF_SDB_LOOSE (9), flagged in the viewer under the need + 1.5 ft (owner item 42); tiles whose routing
gate failed give none; (2) routing-only rasters (grid.ROUTE_ONLY, sdb/depth-route) feed read_route like any routable
tile and are never drawn.
Where SDB is drawn and routed (decision 0049, owner direction 2026-12-03, question A default; gisnav.inferred): only
where published readings are missing, i.e. no charted sounding, depth contour or dredged area within 250 m; inside ENC
coverage (band 3 and finer) only in a charted depth area, every depth held within that area's DRVAL1-DRVAL2. The
display layers are inferred features (sdb.style: gisnav:inferred, orange, shown under "Inferred features");
the routing merge uses the same mask whether or not the switch is on (question B default). Before 0049 every layer
stopped at the edge of the ENC coverage.

Depth values: feet below MLLW for display (the pack's depth unit); the routing raster codes the estimate less
SAT_OPEN_MARGIN_FT in dm rounded down (route_values), never more than ROUTE_CAP_FT; before 0050 it coded whole feet
of the 10th-percentile model rounded down, after a 3 x 3 minimum.

Two products (owner request of 2026-12-01 for finer depths around Andros, Bimini, the Berry Islands, Grand Bahama and
the Abacos):
  BASE  tiles/depth-sdb.pmtiles     z10-13 from the 20 m rasters (sdb/depth), z9 blocks at z13 resolution
  HD    tiles/depth-sdb-hd.pmtiles  z10-14 from the 10 m rasters (sdb/depth10), z10 blocks at z14 resolution (about
        8.7 m), same source-layers, a contour every foot to 12 ft (the extra ones from z14) and one more spot lattice
Where a 10 m raster has data, BASE is cut away (it keeps a RIM_PX rim under HD so no gap shows) and HD draws that
tile's 10 m depths; where a 20 m tile of another MGRS code overlaps, HD takes the shoaler of the two. The routing
raster takes the shoalest routable estimate of every raster of either resolution that has one for the cell (10 m
rasters are min-resampled onto its grid): a cell the 20 m raster gives a depth is never deeper with the 10 m raster
in, and a cell only the 10 m raster covers takes the 10 m value (independent check of 2026-12-02 against the
0.1.9 raster: 0 cells deeper, 0 blocked cells opened, 66.5 km2 newly filled, 18,637 km2 shoaler by a median 0.3 m).
"""
from __future__ import annotations

import gzip
import json
import math
import time
from pathlib import Path
from typing import NamedTuple

import numpy as np

from .. import paths
from . import grid, refuse_if_held, region, settings, use

LAYER = "depth-sdb"
Z_BLOCK, Z_RES = 9, 13
N = 256 << (Z_RES - Z_BLOCK)
SMOOTH_PX = 1.2
CONTOURS_FT = [3, 6, 9, 12, 18, 24, 30]
SPOT_LATTICE = [(256, 10), (128, 11), (64, 12), (32, 13)]     # (cell px at z13 resolution, minzoom); divide N
DROP_FROM_FT = 12.0                                        # small polygons are dropped in this band and deeper only
ROUTE_CAP_FT = 45
SAT_OPEN_MARGIN_FT = 1.0      # 0050: a satellite cell is open at draft D when estimate - this >= D
SAT_FLAG_MARGIN_FT = 1.5      # 0050: an open satellite cell with estimate - this < D is flagged (viewer FLAG_FT)
SAT_LOOSE_MARGIN_FT = 2.0     # 0051: outside the routable mask, open at D when estimate - this >= D; flagged under D + 1.5 ft
MIN_AREA_PX = 12                                           # polygons under this many pixels are dropped
TILE_CFG = {"minzoom": 10, "maxzoom": 13, "extent": 4096, "simplification": 4, "simplification_maxzoom": 2,
            "max_size": 5000000, "buffer": 8}
R = 6378137.0
RIM_PX = 2                                                 # BASE pixels kept under the edge of HD


class Prod(NamedTuple):
    layer: str
    res: int                 # metres of the depth rasters it draws
    z_block: int             # work unit: one tile of this zoom ...
    z_res: int               # ... at this zoom's resolution (256 << (z_res - z_block) pixels a side)
    contours_ft: tuple
    lattice: tuple           # (cell px at z_res resolution, minzoom)
    contour_minzoom: int     # contours outside CONTOURS_FT enter the tiles at this zoom

    @property
    def n(self) -> int:
        return 256 << (self.z_res - self.z_block)

    @property
    def tile_cfg(self) -> dict:
        """TILE_CFG at this product's max zoom, with the region's compaction settings (0041) applied."""
        from ..imagery import compaction
        return compaction.tile_cfg(region(), self.layer, {**TILE_CFG, "maxzoom": self.z_res})


BASE = Prod(LAYER, 20, Z_BLOCK, Z_RES, tuple(CONTOURS_FT), tuple(SPOT_LATTICE), 11)
HD = Prod(LAYER + "-hd", 10, 10, 14, tuple(range(1, 13)) + (18, 24, 30),
          ((512, 10), (256, 11), (128, 12), (64, 13), (32, 14)), 14)
PRODUCTS = (BASE, HD)


def workdir() -> Path:
    return paths.work(region(), "sdb")


def _edges_ft() -> list[float]:
    import yaml
    cfg = paths.REPO / "src" / "gisnav" / "config" / "depth_bands.yaml"
    return yaml.safe_load(cfg.read_text(encoding="utf-8"))["edges_ft"]


def block_bounds(x: int, y: int, z: int = Z_BLOCK) -> tuple[float, float, float, float]:
    from ..waterroute import tile_bounds_m
    return tile_bounds_m(z, x, y)


def _to_lonlat(geoms):
    import shapely
    def f(c):
        return np.c_[np.degrees(c[:, 0] / R), np.degrees(2 * np.arctan(np.exp(c[:, 1] / R)) - np.pi / 2)]
    return shapely.transform(geoms, f)


def shoalest(cur: np.ndarray, a: np.ndarray) -> None:
    """cur <- the lesser of cur and a where both have data, a where only a has (0 = not water is the shoalest)."""
    both = (a != grid.NODATA) & (cur != grid.NODATA)
    cur[both] = np.minimum(cur[both], a[both])
    new = (a != grid.NODATA) & (cur == grid.NODATA)
    cur[new] = a[new]


def cut_base(d: np.ndarray, hd_cover: np.ndarray) -> np.ndarray:
    """BASE depths with the HD area removed, less a rim of RIM_PX pixels (HD draws on top of the rim)."""
    from scipy.ndimage import binary_erosion
    inner = binary_erosion(hd_cover, structure=np.ones((3, 3), bool), iterations=RIM_PX, border_value=1)
    out = d.copy()
    out[inner] = grid.NODATA
    return out


def draw_areas():
    """The places a depth may be drawn (rules.sdb.draw_areas, curated/<file>, EPSG:4326) in EPSG:3857; None: everywhere."""
    name = settings().draw_areas
    if not name:
        return None
    import geopandas as gpd
    g = gpd.read_file(paths.REPO / "curated" / name).geometry.to_crs(3857).reset_index(drop=True)
    if not len(g):
        raise ValueError(f"curated/{name} has no areas: every depth would be cut")
    return g


class Mosaic:
    """Depth tiles of both resolutions and the product mask, served per block."""

    def __init__(self):
        import geopandas as gpd
        import pyogrio
        import rasterio
        import shapely
        from rasterio.warp import transform_bounds
        self.tiles = {}
        dirs = {20: grid.workdir(20), 10: grid.workdir(10), "route": grid.route_only_path("x").parent}
        for res, d in dirs.items():
            self.tiles[res] = []
            for p in sorted(d.glob("*.tif"), reverse=True):
                if p.stem.endswith(".tmp") or (res == "route" and p.stem not in settings().route_only):
                    continue
                with rasterio.open(p) as ds:
                    self.tiles[res].append((p, shapely.box(*transform_bounds(ds.crs, 3857, *ds.bounds, densify_pts=21))))
        # tiles through the 0032 routing gate (0051: only these give loose, band-1-only routing depths)
        self.gate = set()
        from . import model
        for res in (20, 10):
            f = model.run_file("fit-report.json", res)
            if not f.exists() and self.tiles[res]:     # skipping it lost 5,000 km2 of routed shallow water without a word
                raise RuntimeError(f"{f} is missing: the {res} m depth rasters need it to know which tiles may route")
            if f.exists():
                self.gate |= {(res, c) for c, r in json.loads(f.read_text(encoding="utf-8"))["tiles"].items()
                              if grid.routes(c, r)}
        sh = pyogrio.read_dataframe(paths.mask_gpkg(region()), layer="shallow")
        self.mask = gpd.GeoSeries(sh.geometry, crs=4326).explode(index_parts=False).to_crs(3857).reset_index(drop=True)
        self.mask.sindex
        self.only = draw_areas()                       # EPSG:3857 polygons outside which nothing is served, or None

    def blocks(self, prod: Prod = BASE, every: bool = False) -> list[tuple[int, int]]:
        """Blocks of the product's rasters that touch the mask; `every`: of the rasters of both resolutions."""
        import mercantile
        import shapely
        from pyproj import Transformer
        tr = Transformer.from_crs(3857, 4326, always_xy=True)
        out = set()
        for _, b in (self.tiles[20] + self.tiles[10] + self.tiles["route"] if every else self.tiles[prod.res]):
            w, s, e, n = tr.transform_bounds(*b.bounds)
            for t in mercantile.tiles(w, s, e, n, zooms=prod.z_block):
                bb = shapely.box(*block_bounds(t.x, t.y, prod.z_block))
                if (bb.intersects(b) and len(self.mask.sindex.query(bb, predicate="intersects"))
                        and (self.only is None or len(self.only.sindex.query(bb, predicate="intersects")))):
                    out.add((t.x, t.y))
        return sorted(out)

    def _warp(self, f, b, n: int, alg: str = "near"):
        """The raster on the block grid. Keep the returned dataset in a variable while reading its bands: a band of
        a dataset that has gone out of scope is a dangling pointer in the GDAL bindings."""
        from osgeo import gdal
        gdal.UseExceptions()
        return gdal.Warp("", str(f), format="MEM", dstSRS="EPSG:3857", outputBounds=b, width=n, height=n,
                         resampleAlg=alg, srcNodata=grid.NODATA, dstNodata=grid.NODATA)

    def _band(self, f, b, n: int, band: int, alg: str = "near") -> np.ndarray:
        ds = self._warp(f, b, n, alg)
        return ds.GetRasterBand(band).ReadAsArray()

    def _mask(self, b, n: int, idx) -> np.ndarray:
        from rasterio.features import rasterize
        from rasterio.transform import from_bounds
        burn = lambda geoms: rasterize(((g, 1) for g in geoms), out_shape=(n, n), transform=from_bounds(*b, n, n), fill=0,
                                       dtype="uint8").astype(bool)
        m = burn(self.mask.iloc[idx].values)
        if self.only is not None:
            import shapely
            k = self.only.sindex.query(shapely.box(*b), predicate="intersects")
            m &= burn(self.only.iloc[k].values) if len(k) else False
        return m

    def _touch(self, x: int, y: int, prod: Prod):
        import shapely
        b = block_bounds(x, y, prod.z_block)
        bb = shapely.box(*b)
        src = {res: [p for p, e in self.tiles[res] if e.intersects(bb)] for res in (20, 10, "route")}
        return b, src, self.mask.sindex.query(bb, predicate="intersects")

    def read(self, x: int, y: int, prod: Prod = BASE):
        """(depth cm int16, conf uint8) of the product in block x, y, grid.NODATA outside data or mask; None when
        empty. Overlapping tiles: the shoalest depth (0 = not water is the shoalest of all) and the lower confidence
        (higher code). BASE loses the pixels HD draws (cut_base); HD takes its 10 m tiles and, where a 20 m tile of
        another MGRS code overlaps them, the shoaler of the two."""
        b, src, idx = self._touch(x, y, prod)
        n = prod.n
        if not src[prod.res] or not len(idx):
            return None
        d = np.full((n, n), grid.NODATA, np.int16)
        c = np.zeros((n, n), np.int16)
        for f in src[prod.res]:
            ds = self._warp(f, b, n)
            shoalest(d, ds.GetRasterBand(1).ReadAsArray())
            c = np.maximum(c, ds.GetRasterBand(2).ReadAsArray())
        if prod.res == 20 and src[10]:
            cover = np.zeros((n, n), bool)
            for f in src[10]:
                cover |= self._band(f, b, n, 1) != grid.NODATA
            d = cut_base(d, cover)
        elif prod.res == 10:
            own = {p.stem for p in src[10]}
            have = d != grid.NODATA
            for f in src[20]:
                if f.stem in own:
                    continue
                ds = self._warp(f, b, n)
                a = ds.GetRasterBand(1).ReadAsArray()
                a[~have] = grid.NODATA                   # only inside the 10 m data: HD never grows past its tiles
                shoalest(d, a)
                c = np.maximum(c, np.where(have, ds.GetRasterBand(2).ReadAsArray(), 0))
        d[~self._mask(b, n, idx)] = grid.NODATA
        if not (d != grid.NODATA).any():
            return None
        return d, np.where(d > 0, c, 0).astype(np.uint8)

    def read_route(self, x: int, y: int):
        """(routing depth cm int16, plane-1 code uint8) on the BASE grid (decision 0050, 0051): the shoalest of every
        tile of either resolution and of the routing-only tiles; per tile route_pixels() (band 3 the routable mask,
        code CONF_SDB; with the tile through its routing gate, band-1-only water less the extra margin, code
        CONF_SDB_LOOSE). 10 m rasters are min-resampled (a nearest-neighbour pick would skip shoal pixels)."""
        b, src, idx = self._touch(x, y, BASE)
        n = BASE.n
        if not (src[20] or src[10] or src["route"]) or not len(idx):
            return None
        r = np.full((n, n), grid.NODATA, np.int16)
        c = np.zeros((n, n), np.uint8)
        for res, alg in ((20, "near"), (10, "min"), ("route", "near")):
            for f in src[res]:
                ds = self._warp(f, b, n, alg)
                a, ac = route_pixels(ds.GetRasterBand(1).ReadAsArray(), ds.GetRasterBand(3).ReadAsArray(),
                                     loose=(res, f.stem) in self.gate)
                take = (a != grid.NODATA) & ((r == grid.NODATA) | (a < r))
                r[take], c[take] = a[take], ac[take]
        m = ~self._mask(b, n, idx)
        r[m], c[m] = grid.NODATA, 0
        if not (r != grid.NODATA).any():
            return None
        return r, np.where(r > 0, c, 0).astype(np.uint8)


# ---------------------------------------------------------------- vectors

def _contour(arr: np.ndarray, b, levels: list[float], polygons: bool):
    """GDAL contours of a float array (NaN = no data) on block bounds b -> (geometries in EPSG:3857, lo, hi)."""
    import shapely
    from osgeo import gdal, ogr, osr
    gdal.UseExceptions()
    nd = -9999.0
    n = arr.shape[0]
    a = np.where(np.isfinite(arr), arr, nd).astype(np.float32)
    drv = gdal.GetDriverByName("MEM")
    ds = drv.Create("", n, n, 1, gdal.GDT_Float32)
    res = (b[2] - b[0]) / n
    ds.SetGeoTransform((b[0], res, 0, b[3], 0, -res))
    ds.GetRasterBand(1).WriteArray(a)
    ds.GetRasterBand(1).SetNoDataValue(nd)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(3857)
    vds = ogr.GetDriverByName("MEM" if ogr.GetDriverByName("MEM") else "Memory").CreateDataSource("")
    lyr = vds.CreateLayer("c", srs, ogr.wkbMultiPolygon if polygons else ogr.wkbLineString)
    for f in ("lo", "hi"):
        lyr.CreateField(ogr.FieldDefn(f, ogr.OFTReal))
    opts = [f"FIXED_LEVELS={','.join(str(v) for v in levels)}", f"NODATA={nd}"]
    opts += ["POLYGONIZE=YES", "ELEV_FIELD_MIN=lo", "ELEV_FIELD_MAX=hi"] if polygons else ["ELEV_FIELD=lo"]
    gdal.ContourGenerateEx(ds.GetRasterBand(1), lyr, options=opts)
    g, lo, hi = [], [], []
    for f in lyr:
        geom = f.GetGeometryRef()
        if geom is None or geom.IsEmpty():
            continue
        g.append(bytes(geom.ExportToWkb()))
        lo.append(f.GetField("lo"))
        hi.append(f.GetField("hi") if polygons else f.GetField("lo"))
    return shapely.from_wkb(g), np.array(lo, float), np.array(hi, float)


def spots(d: np.ndarray, b, lattice=None) -> list[tuple[float, float, int, int]]:
    """(x, y in EPSG:3857, depth cm, minzoom): per lattice the shoalest water pixel of each cell at least half water;
    a pixel already chosen by a coarser lattice keeps its lower minzoom."""
    N = d.shape[0]
    res = (b[2] - b[0]) / N
    wat = d > 0
    big = np.where(wat, d, 32767).astype(np.int32)
    seen, out = set(), []
    for cell, mz in (lattice or SPOT_LATTICE):
        n = N // cell
        blk = big[:n * cell, :n * cell].reshape(n, cell, n, cell).transpose(0, 2, 1, 3).reshape(n, n, cell * cell)
        share = wat[:n * cell, :n * cell].reshape(n, cell, n, cell).transpose(0, 2, 1, 3).reshape(n, n, -1).mean(axis=2)
        k = blk.argmin(axis=2)
        for i, j in zip(*np.nonzero(share >= 0.5)):
            r, c = i * cell + k[i, j] // cell, j * cell + k[i, j] % cell
            if (r, c) in seen:
                continue
            seen.add((r, c))
            out.append((b[0] + (c + 0.5) * res, b[3] - (r + 0.5) * res, int(d[r, c]), mz))
    return out


def block_vectors(d: np.ndarray, b, prod: Prod = BASE) -> dict:
    import geopandas as gpd
    import shapely
    from scipy.ndimage import gaussian_filter, minimum_filter
    N = d.shape[0]
    valid = d != grid.NODATA
    shoal = minimum_filter(np.where(valid, d, 32767).astype(np.int16), size=3, mode="nearest")
    ft = np.where(valid, shoal / 30.48, 0.0).astype(np.float32)
    w = gaussian_filter(valid.astype(np.float32), SMOOTH_PX)
    sm = np.where(valid, gaussian_filter(ft, SMOOTH_PX) / np.maximum(w, 1e-6), np.nan)
    sm = np.where(valid, np.minimum(sm, d / 30.48), np.nan)     # smoothing may deepen nothing: a shoal keeps its depth
    sm[valid & (d == 0)] = -1.0                       # not water stays not water, with a sharp edge
    res = (b[2] - b[0]) / N
    edges = _edges_ft()
    # GDAL (3.13) writes one multipolygon per pair of consecutive levels, tagged with the pair's upper level, and
    # nothing below the first or above the last level (checked on a ramp, tests/test_sdb.py): hence the outer levels.
    inner = [-0.5] + [float(e) for e in edges if e > 0]
    lv = [-100.0] + inner + [1000.0]
    g, up, _ = _contour(sm, b, lv, True)
    out = {}
    if len(g):
        g = shapely.make_valid(g)
        a = gpd.GeoDataFrame({"up": up}, geometry=g, crs=3857).explode(index_parts=False)
        a = a[a.geom_type == "Polygon"]
        k = np.array([int(np.argmin(np.abs(np.array(lv[1:]) - v))) for v in a.up.values], int)
        d1 = np.array([-1.0, 0.0] + inner[1:])               # not water, then the band edges
        d2 = np.array([0.0] + inner[1:] + [999.0])
        a["drval1_ft"], a["drval2_ft"] = d1[k], d2[k]
        # a small deep patch may go (its hole shows the tint under it); a small shoal never does
        a = a[(a.drval1_ft < DROP_FROM_FT) | (a.geometry.area >= MIN_AREA_PX * res * res)]
        a["geometry"] = shapely.orient_polygons(a.geometry.values, exterior_cw=False)
        out["sdb_area"] = a[["drval1_ft", "drval2_ft", "geometry"]]
    smw = np.where(sm < 0, 0.0, sm)                   # contours: not-water counts as depth 0
    g, lo, _ = _contour(smw, b, list(prod.contours_ft), False)
    if len(g):
        c = gpd.GeoDataFrame({"depth_ft": lo.astype(int)}, geometry=g, crs=3857)
        c = c[c.geometry.length >= 12 * res]
        c["depth_m"] = (c.depth_ft * 0.3048).round(1)
        if prod.contour_minzoom > 11:                 # the extra contours enter the tiles later (build splits on mz)
            c["mz"] = np.where(c.depth_ft.isin(CONTOURS_FT), 11, prod.contour_minzoom)
        out["sdb_contour"] = c
    sp = spots(d, b, prod.lattice)
    if sp:
        s = np.array(sp, float)
        p = gpd.GeoDataFrame({"depth_ft": np.floor(s[:, 2] / 30.48).astype(int), "depth_m": (s[:, 2] / 100).round(1),
                              "mz": s[:, 3].astype(int)}, geometry=shapely.points(s[:, 0], s[:, 1]), crs=3857)
        out["sdb_spot"] = p
    for k_, v in out.items():
        v["geometry"] = _to_lonlat(v.geometry.values)
        out[k_] = v.set_crs(4326, allow_override=True)
    return out


# ---------------------------------------------------------------- routing raster

def routable(est: np.ndarray, route: np.ndarray) -> np.ndarray:
    """The estimate (grid band 1, cm) where the routing band (band 3) holds a value, grid.NODATA elsewhere (decision
    0050: band 3 is the routable mask only)."""
    return np.where(route == grid.NODATA, grid.NODATA, est).astype(np.int16)


CONF_SDB_LOOSE = 9    # 0051: band-1-only satellite depth (estimate less SAT_LOOSE_MARGIN_FT), flagged under need + 1.5 ft


def route_pixels(est: np.ndarray, route: np.ndarray, loose: bool) -> tuple[np.ndarray, np.ndarray]:
    """One tile's routing depth (cm, grid.NODATA none) and plane-1 code (decision 0051): the estimate where band 3 holds
    a value (code CONF_SDB; 0 = not water); if loose (the tile passed its routing gate), where band 3 is off over water
    the estimate shows (band 1 > 0) the estimate less SAT_LOOSE_MARGIN_FT - SAT_OPEN_MARGIN_FT, at least 1 cm, so
    route_values() leaves it SAT_LOOSE_MARGIN_FT under the estimate (code CONF_SDB_LOOSE)."""
    d = routable(est, route)
    c = np.where(d != grid.NODATA, CONF_SDB, 0).astype(np.uint8)
    if loose:
        lz = (route == grid.NODATA) & (est != grid.NODATA) & (est > 0)
        extra = (SAT_LOOSE_MARGIN_FT - SAT_OPEN_MARGIN_FT) * 30.48
        d = d.copy()
        d[lz] = np.maximum(np.floor(est[lz].astype(np.float64) - extra), 1).astype(np.int16)
        c[lz] = CONF_SDB_LOOSE
    return d.astype(np.int16), c


def route_values(d: np.ndarray, margin_ft: float = SAT_OPEN_MARGIN_FT) -> np.ndarray:
    """Estimate cm -> routing cell values (waterroute format, decision 0050): 0 not water, 255 no data, else the dm
    of (estimate - margin_ft) rounded down, at least 1 and at most ROUTE_CAP_FT. Safe side: at slider D a cell is
    open (v >= need(D) = ceil(3.048 D)) only if estimate - margin_ft >= D."""
    dm = np.floor((d.astype(np.float64) - margin_ft * 30.48) / 10.0 + 1e-9)
    v = np.clip(dm, 1, math.ceil(round(ROUTE_CAP_FT * 3.048, 6))).astype(np.int16)
    v = np.where(d > 0, v, 0)
    return np.where(d == grid.NODATA, 255, v).astype(np.uint8)


def _unpack(blob: bytes):
    a = np.frombuffer(gzip.decompress(blob), np.uint8)
    return a[:65536].reshape(256, 256).copy(), a[65536:].reshape(256, 256).copy()


CONF_SDB = 7          # plane-1 code of a satellite-derived routing depth (gisnav.depthconf.CONF_SDB)


class InferredRule:
    """The 0049 rule on SDB grids (gisnav.inferred): published readings, charted depth areas and ENC coverage of the
    region, loaded once."""

    def __init__(self, region_id: str | None = None):
        import geopandas as gpd
        from .. import inferred as I
        region_id = region_id or region()
        self.I = I
        full = paths.work(region_id, "marine") / "marine-full.gpkg"
        bbox = paths_bbox()
        self.rd = I.Readings(region_id=region_id, bbox=bbox)
        self.bands = I.depth_bands(full, bbox) if full.exists() else None
        if self.bands is not None:
            self.bands.sindex
        enc = enc_cover()
        self.cover = gpd.GeoSeries([enc], crs=4326).to_crs(3857).values[0] if enc is not None else None

    def missing(self, b, n: int) -> np.ndarray:
        return self.rd.missing(b, n)

    def apply(self, d: np.ndarray, b, n: int) -> np.ndarray:
        """Depths (cm, grid.NODATA none) of one block kept only where the rule allows, clamped to charted bands."""
        import shapely
        miss = self.missing(b, n)
        lo, hi = self.I.band_limits(self.bands, b, n)
        cov = np.zeros((n, n), bool)
        if self.cover is not None:
            part = shapely.clip_by_rect(self.cover, *b)
            if not part.is_empty:
                cov = self.I._burn([part], b, n, n)
        return self.I.inferred_where(d, miss, cov, lo, hi, grid.NODATA)


def merge_routing(mos: Mosaic, blocks, enc: Path, out: Path, log=print, rule: InferredRule | None = None) -> dict:
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    from .. import waterroute as W
    zf, zc = W.Z_FINE, W.Z_COARSE
    encb, header = {}, None
    if enc.exists():
        with enc.open("rb") as f:
            src = MmapSource(f)
            header = Reader(src).header()
            encb = {k: bytes(v) for k, v in all_tiles(src)}
    blobs = {k: v for k, v in encb.items() if k[0] == zf}
    st = {"enc_fine": len(blobs), "sdb_fine": 0, "sdb_cells": 0, "blocks": 0, "rule": "0049 missing readings"}
    rule = rule or InferredRule()
    k = zf - Z_BLOCK
    for bx, by in blocks:
        r = mos.read_route(bx, by)
        if r is None:
            continue
        rd, c = r
        # 0049: only where readings are missing; 0050: the estimate itself, no 3 x 3 minimum
        rd[~rule.missing(block_bounds(bx, by), rd.shape[0])] = grid.NODATA
        if not (rd != grid.NODATA).any():
            continue
        c = np.where(rd != grid.NODATA, np.where(c == CONF_SDB_LOOSE, CONF_SDB_LOOSE, CONF_SDB), 0).astype(np.uint8)
        v = route_values(rd).repeat(2, axis=0).repeat(2, axis=1)       # z13 resolution -> z14 cells
        c2 = c.repeat(2, axis=0).repeat(2, axis=1)
        st["blocks"] += 1
        for ty in range(1 << k):
            for tx in range(1 << k):
                sv = v[ty * 256:(ty + 1) * 256, tx * 256:(tx + 1) * 256]
                if (sv == 255).all():
                    continue
                key = (zf, (bx << k) + tx, (by << k) + ty)
                sz = c2[ty * 256:(ty + 1) * 256, tx * 256:(tx + 1) * 256]
                if key in blobs:
                    ed, ez = _unpack(blobs[key])
                    fill = ed == 255
                    ed[fill], ez[fill] = sv[fill], np.where(sv[fill] == 255, 0, sz[fill])
                    st["sdb_cells"] += int((fill & (sv != 255)).sum())
                else:
                    ed, ez = sv, np.where(sv == 255, 0, sz).astype(np.uint8)
                    st["sdb_cells"] += int((sv != 255).sum())
                    st["sdb_fine"] += 1
                blobs[key] = W.pack_tile(ed, ez.astype(np.uint8))
    f = 1 << (zf - zc)
    coarse = {}
    for cx, cy in sorted({(x // f, y // f) for (_, x, y) in blobs}):
        fine = {}
        for dx in range(f):
            for dy in range(f):
                bl = blobs.get((zf, cx * f + dx, cy * f + dy))
                if bl is not None:
                    fine[(cx * f + dx, cy * f + dy)] = _unpack(bl)[0]
        cz = W.coarse_from_fine(fine, cx, cy)
        if cz is not None:
            coarse[(zc, cx, cy)] = W.pack_tile(cz, np.zeros_like(cz))
    blobs.update(coarse)
    bbox = paths_bbox()
    tmp = out.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for (z, x, y), data in sorted(blobs.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(z, x, y), data)
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP, "min_zoom": zc, "max_zoom": zf,
                    "min_lon_e7": int(bbox[0] * 1e7), "min_lat_e7": int(bbox[1] * 1e7),
                    "max_lon_e7": int(bbox[2] * 1e7), "max_lat_e7": int(bbox[3] * 1e7), "center_zoom": zc,
                    "center_lon_e7": int((bbox[0] + bbox[2]) / 2 * 1e7), "center_lat_e7": int((bbox[1] + bbox[3]) / 2 * 1e7)},
                   {"name": "gisnav depth raster", "format": W.FORMAT, "planes": ["depth", "catzoc"],
                    "encoding": "uint8 256x256 x2, gzip; depth 0 land/blocked, 1-250 dm = ceil(ft x 3.048), "
                                "251 > 25 m, 255 no coverage; catzoc 1-6",
                    "routing_rule": f"0050: estimate - {SAT_OPEN_MARGIN_FT:g} ft",
                    "sdb": f"cells without chart coverage filled from Sentinel-2 derived depths (decision 0032) where "
                           f"no published sounding, contour or dredged area lies within 250 m (decision 0049), "
                           f"the displayed estimate less {SAT_OPEN_MARGIN_FT:g} ft in dm rounded down (decision 0050; flagged in "
                           f"the viewer under {SAT_FLAG_MARGIN_FT:g} ft below the keel), at most {ROUTE_CAP_FT} ft; "
                           f"plane-1 code {CONF_SDB}; outside the routable mask (decision 0051) the estimate less "
                           f"{SAT_LOOSE_MARGIN_FT:g} ft, code {CONF_SDB_LOOSE}, flagged in the viewer under the keel "
                           f"+ 1.5 ft (owner item 42); routing-only tiles {', '.join(settings().route_only) or 'none'} (0051)"})
    tmp.replace(out)
    st.update(fine_tiles=sum(1 for k_ in blobs if k_[0] == zf), coarse_tiles=len(coarse), file_bytes=out.stat().st_size,
              sdb_km2=round(st["sdb_cells"] * (2 * np.pi * R / (256 << zf) * np.cos(np.radians(24.3))) ** 2 / 1e6, 0))
    log(f"routing raster: {json.dumps(st)}")
    return st


def paths_bbox() -> list[float]:
    from ..regions import get
    return get(region()).box.bbox


# ---------------------------------------------------------------- build

def enc_cover(min_band: int | None = None):
    """Union of the ENC coverage (M_COVR) the routing raster uses (waterroute.MIN_BAND and finer), EPSG:4326; None
    when the pack has none. No SDB layer is drawn there."""
    from .. import waterroute
    min_band = waterroute.MIN_BAND if min_band is None else min_band
    import pyogrio
    import shapely
    f = paths.work(region(), "marine") / "marine-full.gpkg"
    if not f.exists() or "m_covr" not in set(pyogrio.list_layers(f)[:, 0]):
        return None
    g = pyogrio.read_dataframe(f, layer="m_covr")
    g = g[g["band"].fillna(0) >= min_band]
    if "catcov" in g.columns:
        g = g[g["catcov"].fillna(1).astype(int) == 1]
    if not len(g):
        return None
    u = shapely.union_all(shapely.make_valid(g.geometry.values))
    shapely.prepare(u)
    return u


def _summary(res: int, only: set[str] | None = None) -> dict:
    """Validation figures of a fit run for the manifest notes; `only`: the tiles this product draws."""
    from . import model
    rep = json.loads(model.run_file("fit-report.json", res).read_text(encoding="utf-8"))
    shipped = {c: r for c, r in rep["tiles"].items() if r["verdict"] in grid.ZOC and (only is None or c in only)}
    key = lambda r: r["local_loto" if r["model"] == "local" else "pooled_loto"]["1-10"]
    return {"rep": rep, "shipped": shipped, "mae": sorted(key(r)["mae"] for r in shipped.values()),
            "p90": sorted(key(r)["p90"] for r in shipped.values()), "n": sum(key(r)["n"] for r in shipped.values()),
            "near": sorted(c for c, r in shipped.items() if r["verdict"] == "near"),
            "routed": sorted(c for c, r in shipped.items() if grid.routes(c, r)),
            "left": sorted(c for c, r in rep["tiles"].items() if r["verdict"] not in grid.ZOC)}


def manifest_part(outs: dict) -> dict:
    """sdb/manifest-part.json: the depth-sdb layers ({Prod: pmtiles path}) and their sources, with the validation
    summary in the notes."""
    import datetime as dt
    from ..imagery import s2
    from ..land import tiles as LT
    from . import atl24, model, refl
    grans = sorted({f.name.split("-", 1)[1][:4] for f in (atl24.root() / "bins").glob("*/*.csv.gz")})
    today = dt.date.today().isoformat()
    s2e = s2.source_entry(s2.plan(cache_only=True, job=refl.job()))
    if settings().s2_job == "-sdb":                       # scenes of their own, not those of the pack's pictures (0052)
        s2e = {**s2e, "id": s2e["id"] + "-depths"}
    src = [s2e,
           {"id": atl24.SOURCE_ID, "name": "NASA ICESat-2 ATL24 along-track coastal and nearshore bathymetry "
                                             "(NSIDC DAAC), read through the OpenAltimetry API",
            "url": "https://nsidc.org/data/atl24",
            "licence": "NASA open data (free and open; cite doi:10.5067/ATLAS/ATL24.003). Used to calibrate and "
                       "check the depths; no ATL24 data is in the pack",
            "edition": f"passes {grans[0]}-{grans[-1]}" if grans else "passes", "edition_date": None, "retrieved": today}]
    from . import extra
    src += [extra.CREDITS[n] for n in settings().extra_inputs]        # decision 0059: outside depth grids as model inputs
    named = [extra.CREDITS[n]["name"].split(",")[0] for n in settings().extra_inputs if n != "tcarta"]
    credit = " " + extra.CREDITS["tcarta"]["licence"] if "tcarta" in settings().extra_inputs else ""    # the approved sentence
    layers = []
    for prod, out in outs.items():
        hd = prod.res != 20
        v = _summary(prod.res, {p.stem for p in grid.workdir(prod.res).glob("*.tif")} if hd else None)
        cz = ", ".join(map(str, CONTOURS_FT))
        layers.append({
            "id": prod.layer, "file": f"tiles/{prod.layer}.pmtiles", "kind": "vector", "encoding": "mvt",
            "minzoom": TILE_CFG["minzoom"], "maxzoom": prod.z_res, "bounds": LT.bounds(out),
            "sources": [s["id"] for s in src], "vector_layers": LT.vector_layer_names(out),
            "description": ("Satellite-derived depths at 10 m around Andros, Bimini, the Berry Islands, Grand Bahama "
                            "and the Abacos" if hd else f"Satellite-derived depths over the {settings().water}") + f": depth bands, contours at {cz} ft" + (" and every foot to 12 ft from z14"
                            if hd else "") + " and spot depths in feet below MLLW, estimated from the Sentinel-2 "
                            f"{prod.res} m reflectance median with a model calibrated on ICESat-2 ATL24 laser depths; "
                            + ("the model also reads the depths of " + " and ".join(named) + " (decision 0059); " if named else "") +
                            f"depths of {grid.CAP_CM / 100:g} m or more read as {grid.CAP_CM / 100:g} m. Decision 0032." + credit,
            "notes": f"{len(v['shipped'])} of {len(v['rep']['tiles'])} Sentinel-2 tiles "
                     + ("drawn at 10 m (the others keep the 20 m layer)" if hd else "shipped")
                     + f". Check on ICESat-2 tracks left out of the calibration, depths 1-10 m, {v['n']:,} samples: "
                     f"median absolute error per tile {v['mae'][0]:.2f}-{v['mae'][-1]:.2f} m (median tile "
                     f"{v['mae'][len(v['mae']) // 2]:.2f} m), 90th percentile error {v['p90'][0]:.2f}-{v['p90'][-1]:.2f} m. "
                     + (settings().check_note + " " if settings().check_note else "") +
                     f"Lower-confidence tiles (near miss): {v['near'] or 'none'}; "
                     + ("" if hd else f"tiles without depths: {v['left'] or 'none'}. ")
                     + (f"Routing depths (decision 0050: the estimate less {SAT_OPEN_MARGIN_FT:g} ft, flagged under "
                        f"{SAT_FLAG_MARGIN_FT:g} ft below the keel) from {len(v['routed'])} tiles that passed the 0032 "
                        f"routing gate. " if settings().routing else "Display only: the router does not use them (decision 0052). ")
                     + f"Overzoom above z{prod.z_res}."})
    part = {"layers": layers, "sources": src}
    (workdir() / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    return part


def gpkg_path(prod: Prod = BASE) -> Path:
    return workdir() / f"{prod.layer}.gpkg"


_W: dict = {}


def _job(arg):
    """One block in a worker process: read the mosaic, keep the depths the 0049 rule allows (readings missing;
    inside chart coverage only in a charted depth area, held within its limits), trace the vectors."""
    rid, name, x, y = arg
    prod = next(p for p in PRODUCTS if p.layer == name)
    if _W.get("region") != rid:                 # a worker process starts on the default region (spawn on Windows)
        use(rid)
        _W.update(region=rid, mos=Mosaic(), rule=InferredRule())
    r = _W["mos"].read(x, y, prod)
    if r is None:
        return {}
    b = block_bounds(x, y, prod.z_block)
    d = _W["rule"].apply(r[0], b, prod.n)
    if not (d != grid.NODATA).any():
        return {}
    return dict(block_vectors(d, b, prod))


def build(log=print, blocks=None, out_pm: Path | None = None, prod: Prod = BASE, workers: int = 6) -> dict:
    """One product's vector tiles. Blocks are traced in `workers` processes and written in block order."""
    import concurrent.futures as cf
    import pyogrio
    from ..land import tiles as LT
    t0 = time.time()
    bl = blocks or Mosaic().blocks(prod)
    log(f"sdb layers {prod.layer}: {len(bl)} z{prod.z_block} blocks at z{prod.z_res} resolution")
    gp = gpkg_path(prod)
    gp.unlink(missing_ok=True)
    names, n = set(), {"sdb_area": 0, "sdb_contour": 0, "sdb_spot": 0}
    with cf.ProcessPoolExecutor(max(1, min(workers, len(bl)))) as ex:
        for i, vec in enumerate(ex.map(_job, [(region(), prod.layer, x, y) for x, y in bl])):
            for k, g in vec.items():
                if "mz" in g.columns:
                    first = 11 if k == "sdb_contour" else None
                    parts = {(k if mz == first else f"{k}__z{mz}"): g[g.mz == mz].drop(columns="mz")
                             for mz in sorted(g.mz.unique())}
                else:
                    parts = {k: g}
                for name, part in parts.items():
                    if len(part):
                        pyogrio.write_dataframe(part, gp, layer=name, append=name in names,
                                                promote_to_multi=k == "sdb_area")
                        names.add(name)
                n[k] += len(g)
            if i % 10 == 0:
                log(f"  block {i + 1}/{len(bl)}: {n}")
    conf = {}
    for name in sorted(names):
        base, _, z = name.partition("__z")
        mz = int(z) if z else (TILE_CFG["minzoom"] if base == "sdb_area" else 11)
        conf[name] = {"target_name": base, "minzoom": mz, "maxzoom": prod.z_res}
    out = out_pm or (paths.pack(region()) / "tiles" / f"{prod.layer}.pmtiles")
    LT.gdal_pmtiles(gp, out, conf, f"Satellite-derived depths, {prod.res} m (Sentinel-2, calibrated with ICESat-2 "
                    "ATL24).", log, name=prod.layer, tile_cfg=prod.tile_cfg)
    return {"features": n, "pmtiles_bytes": out.stat().st_size, "blocks": len(bl), "seconds": round(time.time() - t0, 1)}


def retile(log=print) -> dict:
    """Rewrite both products' PMTiles from their existing GeoPackages with the current tile config (compaction
    settings, 0041). No tracing: the features are the ones the last `layers` run wrote. The manifest part is
    unchanged (same layers, zooms and bounds)."""
    refuse_if_held()                                 # pack files: not for a held region (rules.sdb.ship)
    from ..land import tiles as LT
    res = {}
    for prod in PRODUCTS:
        gp, conf_p = gpkg_path(prod), gpkg_path(prod).with_suffix(".conf.json")
        out = paths.pack(region()) / "tiles" / f"{prod.layer}.pmtiles"
        if not gp.exists() or not conf_p.exists():
            log(f"sdb retile: {prod.layer} skipped, no {gp.name} (run python -m gisnav.sdb layers)")
            continue
        before = out.stat().st_size if out.exists() else None
        conf = json.loads(conf_p.read_text(encoding="utf-8"))
        LT.gdal_pmtiles(gp, out, conf, f"Satellite-derived depths, {prod.res} m (Sentinel-2, calibrated with "
                        "ICESat-2 ATL24).", log, name=prod.layer, tile_cfg=prod.tile_cfg)
        res[prod.layer] = {"bytes_before": before, "bytes": out.stat().st_size, "tile_cfg": prod.tile_cfg}
    log(f"sdb retile: {json.dumps(res)}")
    return res


def build_all(log=print, routing: bool = True, workers: int = 6) -> dict:
    """Both products, the merged routing raster and the manifest part."""
    refuse_if_held()                                 # pack files: not for a held region (rules.sdb.ship)
    from .. import waterroute as W
    t0 = time.time()
    mos = Mosaic()
    log(f"sdb layers: {len(mos.tiles[20])} depth tiles at 20 m, {len(mos.tiles[10])} at 10 m")
    res, outs = {}, {}
    for prod in PRODUCTS:
        out = paths.pack(region()) / "tiles" / f"{prod.layer}.pmtiles"
        if not mos.tiles[prod.res]:
            out.unlink(missing_ok=True)
            continue
        res[prod.layer] = build(log, mos.blocks(prod), prod=prod, workers=workers)
        outs[prod] = out
    if routing and settings().routing:
        enc, _ = W.work_files(region())
        res["routing"] = merge_routing(mos, mos.blocks(BASE, every=True), enc,
                                       paths.work(region(), "waterroute") / "depth-merged.pmtiles", log)
    manifest_part(outs)
    from . import overview
    res[overview.LAYER] = overview.build(log, workers=min(workers, 4))      # its figures are these layers' pixels
    res["seconds"] = round(time.time() - t0, 1)
    (workdir() / "layers-report.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="\n")
    log(f"sdb layers: {json.dumps(res)[:600]}")
    return res


def routing_only(log=print) -> dict:
    """The merged routing raster alone (decision 0050 job: the vector layers do not change) and the manifest part
    (its routing note) from the products already built."""
    refuse_if_held()                                 # pack files: not for a held region (rules.sdb.ship)
    if not settings().routing:
        raise SystemExit(f"{region()}: satellite depths are for the map only (rules.sdb.routing false): no routing raster")
    from .. import waterroute as W
    mos = Mosaic()
    enc, _ = W.work_files(region())
    st = merge_routing(mos, mos.blocks(BASE, every=True), enc, paths.work(region(), "waterroute") / "depth-merged.pmtiles",
                       log)
    outs = {prod: paths.pack(region()) / "tiles" / f"{prod.layer}.pmtiles" for prod in PRODUCTS}
    manifest_part({k: v for k, v in outs.items() if v.exists()})
    return st

