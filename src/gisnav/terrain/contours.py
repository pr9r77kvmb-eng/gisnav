"""Contours: traced per zoom on a DEM whose grid suits that zoom, simplified to a visual-error tolerance,
thinned (tiny closed rings dropped), then tiled with GDAL's MVT/PMTiles writer (one OGR layer per zoom, all
mapped to the vector layer `contours`)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .grid import res

FT = 0.3048


def smooth_to_feet(dem: Path, dest: Path, sigma_px: float, scale: float = 1 / FT, strip: int = 4096) -> Path:
    """Gaussian-smoothed DEM converted to feet (contouring input), processed in strips with a halo."""
    import rasterio
    from rasterio.windows import Window
    from scipy.ndimage import gaussian_filter
    if dest.exists():
        return dest
    halo = int(np.ceil(4 * sigma_px)) + 1
    tmp = dest.with_suffix(".part.tif")
    with rasterio.open(dem) as src:
        prof = src.profile | {"dtype": "float32", "nodata": -99999.0, "compress": "deflate", "predictor": 3,
                              "tiled": True, "blockxsize": 512, "blockysize": 512, "BIGTIFF": "IF_SAFER"}
        nd = src.nodata
        with rasterio.open(tmp, "w", **prof) as dst:
            for r0 in range(0, src.height, strip):
                n = min(strip, src.height - r0)
                a0, a1 = max(0, r0 - halo), min(src.height, r0 + n + halo)
                a = src.read(1, window=Window(0, a0, src.width, a1 - a0)).astype(np.float32)
                bad = (a == nd) if nd is not None else np.zeros(a.shape, bool)
                bad |= ~np.isfinite(a)
                if sigma_px > 0:
                    w = gaussian_filter((~bad).astype(np.float32), sigma_px)
                    v = gaussian_filter(np.where(bad, 0, a), sigma_px)
                    with np.errstate(invalid="ignore", divide="ignore"):
                        a = np.where(w > 0.5, v / np.maximum(w, 1e-6), np.nan)
                a = a * scale
                a[bad | ~np.isfinite(a)] = -99999.0
                dst.write(a[r0 - a0:r0 - a0 + n].astype(np.float32), 1, window=Window(0, r0, src.width, n))
    tmp.replace(dest)
    return dest


def trace(dem_ft: Path, gpkg: Path, layer: str, interval: float, offset: float = 0.0) -> None:
    """gdal ContourGenerateEx -> line layer with integer field ele_ft."""
    from osgeo import gdal, ogr, osr
    gdal.UseExceptions()
    ds = gdal.Open(str(dem_ft))
    drv = ogr.GetDriverByName("GPKG")
    out = drv.Open(str(gpkg), 1) if gpkg.exists() else drv.CreateDataSource(str(gpkg))
    if out.GetLayerByName(layer) is not None:
        out.DeleteLayer(layer)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(3857)
    lyr = out.CreateLayer(layer, srs, ogr.wkbLineString)
    lyr.CreateField(ogr.FieldDefn("id", ogr.OFTInteger))
    lyr.CreateField(ogr.FieldDefn("ele_ft", ogr.OFTReal))
    out.StartTransaction()
    gdal.ContourGenerateEx(ds.GetRasterBand(1), lyr, options=[
        f"LEVEL_INTERVAL={interval}", f"LEVEL_BASE={offset}", "ID_FIELD=0", "ELEV_FIELD=1", "NODATA=-99999"])
    out.CommitTransaction()
    out = None


class Clipper:
    """Fast line clipping to a large (multi)polygon: the polygon is cut into grid cells (STRtree of small pieces);
    lines wholly inside a piece are kept as they are, only lines crossing a piece boundary are intersected."""

    def __init__(self, geom, cell: float = 20000.0):
        import shapely
        xmin, ymin, xmax, ymax = geom.bounds
        pieces = []
        for x in np.arange(xmin, xmax, cell):
            for y in np.arange(ymin, ymax, cell):
                p = shapely.clip_by_rect(geom, x, y, min(x + cell, xmax), min(y + cell, ymax))
                if not p.is_empty:
                    pieces.extend(shapely.get_parts(p))
        self.pieces = np.array([p for p in pieces if p.geom_type == "Polygon" and not p.is_empty], dtype=object)
        shapely.prepare(self.pieces)
        self.tree = shapely.STRtree(self.pieces)

    def clip(self, lines):
        """Returns (source line indexes, clipped geometries); a line split over pieces appears once per piece."""
        import shapely
        li, pi = self.tree.query(lines, predicate="intersects")
        g, p = lines[li], self.pieces[pi]
        inside = shapely.contains_properly(p, g)
        out = g.copy()
        cut = ~inside
        out[cut] = shapely.intersection(g[cut], p[cut])
        keep = ~shapely.is_empty(out)
        return li[keep], out[keep]


def generalise(gpkg: Path, src_layer: str, z: int, cfg: dict, clip=None, src_id: str = "",
               src_date: str = "", index_only: bool = False, field: str = "ele", min_ring_px: float = 8.0,
               min_line_px: float = 3.0):
    """Read traced lines, keep the zoom's set, simplify at tolerance_px * pixel size, drop rings/lines too small to see.
    field = 'ele' (land) or 'depth' (lake: ele_ft holds depth in feet, positive down)."""
    import geopandas as gpd
    import shapely
    g = gpd.read_file(gpkg, layer=src_layer, engine="pyogrio")
    if g.empty:
        return g
    ft = np.rint(g["ele_ft"].to_numpy()).astype(int)
    g = g.assign(_ft=ft)
    if index_only:
        g = g[g["_ft"] % cfg["index_ft"] == 0]
    px = res(z)
    # 1. simplify whole traced lines; 2. thin by visible size (before clipping, so clip seams never drop slivers);
    # 3. clip to the land rule; 4. keep line parts only.
    geom = shapely.simplify(g.geometry.values, cfg["tolerance_px"] * px, preserve_topology=False)
    length = shapely.length(geom)
    closed = shapely.is_closed(geom)
    keep = np.where(closed, length >= min_ring_px * px, length >= min_line_px * px) & ~shapely.is_empty(geom)
    g, geom = g[keep], geom[keep]
    if clip is not None:
        clipper = clip if isinstance(clip, Clipper) else Clipper(clip)
        idx, geom = clipper.clip(geom)
        g = g.iloc[idx]
    g = g.set_geometry(gpd.GeoSeries(geom, crs=g.crs, index=g.index)).explode(index_parts=False)
    g = g[(g.geom_type == "LineString") & ~g.geometry.is_empty]
    ftv = g["_ft"].to_numpy()
    out = gpd.GeoDataFrame({
        f"{field}_m": np.round(ftv * FT, 2), f"{field}_ft": ftv.astype(np.int32),
        "index": (ftv % cfg["index_ft"] == 0), "src": src_id, "src_date": src_date}, geometry=g.geometry.values,
        crs=g.crs)
    return out


def to_pmtiles(gpkg: Path, layers_by_zoom: dict[int, str], target: str, out: Path, extra: dict | None = None,
               description: str = "", extent: int = 4096, buffer: int = 80) -> None:
    """Tile one OGR layer per zoom into a single vector layer `target` (GDAL PMTiles = MVT writer).
    extra: {ogr_layer: {target_name, minzoom, maxzoom}} for more target layers."""
    from osgeo import gdal
    gdal.UseExceptions()
    conf = {lyr: {"target_name": target, "minzoom": z, "maxzoom": z} for z, lyr in layers_by_zoom.items()}
    conf.update(extra or {})
    zs = [v["minzoom"] for v in conf.values()] + [v["maxzoom"] for v in conf.values()]
    tmp = out.with_suffix(".part.pmtiles")
    if tmp.exists():
        tmp.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)
    gdal.VectorTranslate(str(tmp), str(gpkg), format="PMTiles", layers=list(conf),
                         datasetCreationOptions=[f"MINZOOM={min(zs)}", f"MAXZOOM={max(zs)}",
                                                 f"CONF={json.dumps(conf)}", "MAX_SIZE=1000000",
                                                 "MAX_FEATURES=500000", f"NAME={target}", f"EXTENT={extent}", f"BUFFER={buffer}",
                                                 f"DESCRIPTION={description}"])
    tmp.replace(out)
