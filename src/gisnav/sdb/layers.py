"""SDB pack layers from the depth rasters (grid.py), decision 0032:

tiles/depth-sdb.pmtiles (vector, z10-13, overzoomed above), source-layers
  sdb_area     depth bands as polygons: drval1_ft / drval2_ft (config/depth_bands.yaml edges; -1..0 = not water)
  sdb_contour  depth contours: depth_ft, depth_m (CONTOURS_FT)
  sdb_spot     spot depths: the shoalest pixel of each lattice cell, depth_ft (whole feet, rounded down), depth_m;
               coarser lattices appear at lower zooms (SPOT_LATTICE)
waterroute/depth-merged.pmtiles: the ENC routing raster (waterroute.py) with SDB depths written into every cell the
  charts leave without coverage (255). Same format; SDB cells carry the tile's confidence code (4 or 5) in the
  CATZOC plane, so the viewer marks routes over them amber like any survey zone C, D or U.

Work is done per z9 block at z13 resolution (4096 px, about 17 m on the ground at 25 N; the rasters are 20 m). A block
warps each MGRS depth tile that touches it (nearest neighbour) and takes the shoalest value where tiles overlap, then
keeps the pixels inside the imagery water mask (`shallow`, GEBCO at most 18 m: the water the picture shows).
Shoal-biased throughout: contours and bands are traced on a 3 x 3 minimum of the raster, Gaussian-smoothed
(SMOOTH_PX), so smoothing moves a line towards deeper water, never over a shoal; small polygons are dropped only in
the bands from DROP_FROM_FT down; spots are the shoalest pixel of their cell; the routing raster takes the 3 x 3
minimum of the routing band, which closes channels narrower than about 50 m as the chart raster closes them.
Every layer stops at the edge of the ENC coverage the routing raster uses (band 3 and finer): there the chart
stands alone.

Depth values: feet below MLLW for display (the pack's depth unit); the routing raster codes whole feet rounded down,
as ceil(ft x 3.048) dm like charted soundings, and never more than ROUTE_CAP_FT.
"""
from __future__ import annotations

import gzip
import json
import time
from pathlib import Path

import numpy as np

from .. import paths
from . import REGION, grid

LAYER = "depth-sdb"
Z_BLOCK, Z_RES = 9, 13
N = 256 << (Z_RES - Z_BLOCK)
SMOOTH_PX = 1.2
CONTOURS_FT = [3, 6, 9, 12, 18, 24, 30]
SPOT_LATTICE = [(256, 10), (128, 11), (64, 12), (32, 13)]     # (cell px at z13 resolution, minzoom); divide N
DROP_FROM_FT = 12.0                                        # small polygons are dropped in this band and deeper only
ROUTE_CAP_FT = 45
MIN_AREA_PX = 12                                           # polygons under this many pixels are dropped
TILE_CFG = {"minzoom": 10, "maxzoom": 13, "extent": 4096, "simplification": 4, "simplification_maxzoom": 2,
            "max_size": 5000000, "buffer": 8}
R = 6378137.0


def workdir() -> Path:
    return paths.work(REGION, "sdb")


def _edges_ft() -> list[float]:
    import yaml
    cfg = paths.REPO / "src" / "gisnav" / "config" / "depth_bands.yaml"
    return yaml.safe_load(cfg.read_text(encoding="utf-8"))["edges_ft"]


def block_bounds(x: int, y: int) -> tuple[float, float, float, float]:
    from ..waterroute import tile_bounds_m
    return tile_bounds_m(Z_BLOCK, x, y)


def _to_lonlat(geoms):
    import shapely
    def f(c):
        return np.c_[np.degrees(c[:, 0] / R), np.degrees(2 * np.arctan(np.exp(c[:, 1] / R)) - np.pi / 2)]
    return shapely.transform(geoms, f)


class Mosaic:
    """Depth tiles and the product mask, served per z9 block."""

    def __init__(self):
        import geopandas as gpd
        import pyogrio
        import rasterio
        import shapely
        from rasterio.warp import transform_bounds
        self.tiles = []
        for p in sorted(grid.workdir().glob("*.tif"), reverse=True):   # reverse: gdal draws later sources on top
            if p.stem.endswith(".tmp"):
                continue
            with rasterio.open(p) as ds:
                self.tiles.append((p, shapely.box(*transform_bounds(ds.crs, 3857, *ds.bounds, densify_pts=21))))
        sh = pyogrio.read_dataframe(paths.mask_gpkg(REGION), layer="shallow")
        self.mask = gpd.GeoSeries(sh.geometry, crs=4326).explode(index_parts=False).to_crs(3857).reset_index(drop=True)
        self.mask.sindex

    def blocks(self) -> list[tuple[int, int]]:
        import mercantile
        import shapely
        from pyproj import Transformer
        tr = Transformer.from_crs(3857, 4326, always_xy=True)
        out = set()
        for _, b in self.tiles:
            w, s, e, n = tr.transform_bounds(*b.bounds)
            for t in mercantile.tiles(w, s, e, n, zooms=Z_BLOCK):
                bb = shapely.box(*block_bounds(t.x, t.y))
                if bb.intersects(b) and len(self.mask.sindex.query(bb, predicate="intersects")):
                    out.add((t.x, t.y))
        return sorted(out)

    def read(self, x: int, y: int):
        """(depth cm, conf, routing depth cm) for block x, y, int16 / uint8 / int16 with grid.NODATA outside data or
        mask; None when empty. Where tiles overlap the shoalest value wins in both depth bands (0 = not water is the
        shoalest of all) and the lower confidence (higher code) is kept."""
        import shapely
        from osgeo import gdal
        from rasterio.features import rasterize
        from rasterio.transform import from_bounds
        gdal.UseExceptions()
        b = block_bounds(x, y)
        bb = shapely.box(*b)
        src = [str(p) for p, e in self.tiles if e.intersects(bb)]
        idx = self.mask.sindex.query(bb, predicate="intersects")
        if not src or not len(idx):
            return None
        d = np.full((N, N), grid.NODATA, np.int16)
        r = np.full((N, N), grid.NODATA, np.int16)
        c = np.zeros((N, N), np.int16)
        for f in src:
            ds = gdal.Warp("", f, format="MEM", dstSRS="EPSG:3857", outputBounds=b, width=N, height=N,
                           resampleAlg="near", srcNodata=grid.NODATA, dstNodata=grid.NODATA)
            for k, cur in ((1, d), (3, r)):
                a = ds.GetRasterBand(k).ReadAsArray()
                both = (a != grid.NODATA) & (cur != grid.NODATA)
                cur[both] = np.minimum(cur[both], a[both])
                new = (a != grid.NODATA) & (cur == grid.NODATA)
                cur[new] = a[new]
            c = np.maximum(c, ds.GetRasterBand(2).ReadAsArray())
        m = rasterize(((g, 1) for g in self.mask.iloc[idx].values), out_shape=(N, N), transform=from_bounds(*b, N, N),
                      fill=0, dtype="uint8").astype(bool)
        d[~m] = grid.NODATA
        r[~m] = grid.NODATA
        if not (d != grid.NODATA).any():
            return None
        return d, np.where(d > 0, c, 0).astype(np.uint8), r


# ---------------------------------------------------------------- vectors

def _contour(arr: np.ndarray, b, levels: list[float], polygons: bool):
    """GDAL contours of a float array (NaN = no data) on block bounds b -> (geometries in EPSG:3857, lo, hi)."""
    import shapely
    from osgeo import gdal, ogr, osr
    gdal.UseExceptions()
    nd = -9999.0
    a = np.where(np.isfinite(arr), arr, nd).astype(np.float32)
    drv = gdal.GetDriverByName("MEM")
    ds = drv.Create("", N, N, 1, gdal.GDT_Float32)
    res = (b[2] - b[0]) / N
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


def spots(d: np.ndarray, b) -> list[tuple[float, float, int, int]]:
    """(x, y in EPSG:3857, depth cm, minzoom): per lattice the shoalest water pixel of each cell at least half water;
    a pixel already chosen by a coarser lattice keeps its lower minzoom."""
    res = (b[2] - b[0]) / N
    wat = d > 0
    big = np.where(wat, d, 32767).astype(np.int32)
    seen, out = set(), []
    for cell, mz in SPOT_LATTICE:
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


def block_vectors(d: np.ndarray, b) -> dict:
    import geopandas as gpd
    import shapely
    from scipy.ndimage import gaussian_filter, minimum_filter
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
    g, lo, _ = _contour(smw, b, CONTOURS_FT, False)
    if len(g):
        c = gpd.GeoDataFrame({"depth_ft": lo.astype(int)}, geometry=g, crs=3857)
        c = c[c.geometry.length >= 12 * res]
        c["depth_m"] = (c.depth_ft * 0.3048).round(1)
        out["sdb_contour"] = c
    sp = spots(d, b)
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

def route_values(d: np.ndarray) -> np.ndarray:
    """Depth cm -> routing cell values (waterroute format): 0 not water, 255 no data, else ceil(whole ft x 3.048) dm
    with the feet rounded down, at least 1 and at most ROUTE_CAP_FT."""
    ft = np.minimum(np.floor(np.maximum(d, 0) / 30.48), ROUTE_CAP_FT)
    v = np.ceil(np.round(ft * 3.048, 6)).astype(np.int16)
    v = np.where(d > 0, np.maximum(v, 1), 0)
    return np.where(d == grid.NODATA, 255, v).astype(np.uint8)


def _unpack(blob: bytes):
    a = np.frombuffer(gzip.decompress(blob), np.uint8)
    return a[:65536].reshape(256, 256).copy(), a[65536:].reshape(256, 256).copy()


def merge_routing(mos: Mosaic, blocks, enc: Path, out: Path, log=print) -> dict:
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
    st = {"enc_fine": len(blobs), "sdb_fine": 0, "sdb_cells": 0, "blocks": 0}
    k = zf - Z_BLOCK
    for bx, by in blocks:
        r = mos.read(bx, by)
        if r is None:
            continue
        from scipy.ndimage import minimum_filter
        _, c, rd = r
        low = minimum_filter(np.where(rd == grid.NODATA, 32767, rd).astype(np.int16), size=3, mode="nearest")
        rd = np.where(rd == grid.NODATA, grid.NODATA, low).astype(np.int16)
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
                    "sdb": f"cells without chart coverage filled from Sentinel-2 derived depths (decision 0032), "
                           f"whole feet rounded down, at most {ROUTE_CAP_FT} ft; catzoc 4 or 5"})
    tmp.replace(out)
    st.update(fine_tiles=sum(1 for k_ in blobs if k_[0] == zf), coarse_tiles=len(coarse), file_bytes=out.stat().st_size,
              sdb_km2=round(st["sdb_cells"] * (2 * np.pi * R / (256 << zf) * np.cos(np.radians(24.3))) ** 2 / 1e6, 0))
    log(f"routing raster: {json.dumps(st)}")
    return st


def paths_bbox() -> list[float]:
    from ..regions import get
    return get(REGION).box.bbox


# ---------------------------------------------------------------- build

def enc_cover(min_band: int | None = None):
    """Union of the ENC coverage (M_COVR) the routing raster uses (waterroute.MIN_BAND and finer), EPSG:4326; None
    when the pack has none. No SDB layer is drawn there."""
    from .. import waterroute
    min_band = waterroute.MIN_BAND if min_band is None else min_band
    import pyogrio
    import shapely
    f = paths.work(REGION, "marine") / "marine-full.gpkg"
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


def manifest_part(res: dict, out: Path) -> dict:
    """sdb/manifest-part.json: the depth-sdb layer and its sources, with the validation summary in the notes."""
    import datetime as dt
    from ..imagery import s2
    from ..land import tiles as LT
    from . import atl24, model, refl
    rep = json.loads((model.workdir() / "fit-report.json").read_text(encoding="utf-8"))
    shipped = {c: r for c, r in rep["tiles"].items() if r["verdict"] in grid.ZOC}
    key = lambda r: r["local_loto" if r["model"] == "local" else "pooled_loto"]["1-10"]
    mae = sorted(key(r)["mae"] for r in shipped.values())
    p90 = sorted(key(r)["p90"] for r in shipped.values())
    nsamp = sum(key(r)["n"] for r in shipped.values())
    near = sorted(c for c, r in shipped.items() if r["verdict"] == "near")
    routed = sorted(c for c, r in shipped.items() if r.get("routing"))
    left = sorted(c for c, r in rep["tiles"].items() if r["verdict"] not in grid.ZOC)
    grans = sorted({f.name.split("-", 1)[1][:4] for f in (atl24.root() / "bins").glob("*/*.csv.gz")})
    today = dt.date.today().isoformat()
    s2e = s2.source_entry(s2.plan(cache_only=True, job=refl.JOB))
    src = [s2e,
           {"id": atl24.SOURCE_ID, "name": "NASA ICESat-2 ATL24 along-track coastal and nearshore bathymetry "
                                             "(NSIDC DAAC), read through the OpenAltimetry API",
            "url": "https://nsidc.org/data/atl24",
            "licence": "NASA open data (free and open; cite doi:10.5067/ATLAS/ATL24.003). Used to calibrate and "
                       "check the depths; no ATL24 data is in the pack",
            "edition": f"passes {grans[0]}-{grans[-1]}" if grans else "passes", "edition_date": None, "retrieved": today}]
    layer = {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt",
             "minzoom": TILE_CFG["minzoom"], "maxzoom": TILE_CFG["maxzoom"], "bounds": LT.bounds(out),
             "sources": [s["id"] for s in src], "vector_layers": LT.vector_layer_names(out),
             "description": "Satellite-derived depths over the imagery water (to GEBCO 18 m): depth bands, contours "
                            f"at {', '.join(map(str, CONTOURS_FT))} ft and spot depths in feet below MLLW, estimated "
                            "from the Sentinel-2 20 m reflectance median with a model calibrated on ICESat-2 ATL24 "
                            f"laser depths; depths of {grid.CAP_CM / 100:g} m or more read as {grid.CAP_CM / 100:g} m. "
                            "Decision 0032.",
             "notes": f"{len(shipped)} of {len(rep['tiles'])} Sentinel-2 tiles shipped. Check on ICESat-2 tracks left "
                      f"out of the calibration, depths 1-10 m, {nsamp:,} samples: median absolute error per tile "
                      f"{mae[0]:.2f}-{mae[-1]:.2f} m (median tile {mae[len(mae) // 2]:.2f} m), 90th percentile error "
                      f"{p90[0]:.2f}-{p90[-1]:.2f} m. Lower-confidence tiles (near miss): {near or 'none'}; tiles "
                      f"without depths: {left or 'none'}. Routing depths (10th-percentile model, held-out false-open "
                      f"rate at most {model.ROUTE_FALSE_OPEN:.0%} at 1-3 m) from {len(routed)} tiles. "
                      f"Overzoom above z{TILE_CFG['maxzoom']}."}
    part = {"layers": [layer], "sources": src}
    (workdir() / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    return part


def gpkg_path() -> Path:
    return workdir() / "depth-sdb.gpkg"


def build(log=print, blocks=None, routing: bool = True, out_pm: Path | None = None) -> dict:
    import pandas as pd
    import pyogrio
    from ..land import tiles as LT
    from .. import waterroute as W
    t0 = time.time()
    mos = Mosaic()
    bl = blocks or mos.blocks()
    log(f"sdb layers: {len(mos.tiles)} depth tiles, {len(bl)} z{Z_BLOCK} blocks")
    gp = gpkg_path()
    gp.unlink(missing_ok=True)
    names, n = set(), {"sdb_area": 0, "sdb_contour": 0, "sdb_spot": 0}
    enc = enc_cover()
    for i, (x, y) in enumerate(bl):
        r = mos.read(x, y)
        if r is None:
            continue
        for k, g in block_vectors(r[0], block_bounds(x, y)).items():
            if enc is not None:                          # inside chart coverage the chart stands alone
                hit = g.intersects(enc)
                if hit.any():
                    g = g.copy()
                    g.loc[hit, "geometry"] = g.geometry[hit].difference(enc)
                    g = g[~g.geometry.is_empty].explode(index_parts=False)
                    g = g[g.geom_type.isin(["Polygon"] if k == "sdb_area" else ["LineString", "Point"])]
            parts = {k: g} if k != "sdb_spot" else {f"sdb_spot__z{mz}": g[g.mz == mz].drop(columns="mz")
                                                     for mz in sorted(g.mz.unique())}
            for name, part in parts.items():
                if len(part):
                    pyogrio.write_dataframe(part, gp, layer=name, append=name in names, promote_to_multi=k == "sdb_area")
                    names.add(name)
            n[k] += len(g)
        if i % 10 == 0:
            log(f"  block {i + 1}/{len(bl)}: {n}")
    conf = {}
    for name in sorted(names):
        base, _, z = name.partition("__z")
        mz = int(z) if z else (TILE_CFG["minzoom"] if base == "sdb_area" else 11)
        conf[name] = {"target_name": base, "minzoom": mz, "maxzoom": TILE_CFG["maxzoom"]}
    out = out_pm or (paths.pack(REGION) / "tiles" / f"{LAYER}.pmtiles")
    LT.gdal_pmtiles(gp, out, conf, "Satellite-derived depths (Sentinel-2, calibrated with ICESat-2 ATL24).", log,
                    name=LAYER, tile_cfg=TILE_CFG)
    res = {"features": n, "pmtiles_bytes": out.stat().st_size, "blocks": len(bl)}
    if routing:
        enc, _ = W.work_files(REGION)
        res["routing"] = merge_routing(mos, bl, enc, paths.work(REGION, "waterroute") / "depth-merged.pmtiles", log)
    if out_pm is None:
        manifest_part(res, out)
    res["seconds"] = round(time.time() - t0, 1)
    (workdir() / "layers-report.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="\n")
    log(f"sdb layers: {json.dumps(res)[:400]}")
    return res
