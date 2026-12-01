"""Water at most N m deep without ENC (bahamas; decision 0023 PROPOSED; research: data/work/bahamas/research/
depth-sources.md).

Depth model: GEBCO 2026 grid (15 arc-sec; over the Bahamas banks 98.7 % of the 0-18 m cells are TID 16, satellite-
derived "optical" depths), contoured at -cap m by gdal_contour (linear interpolation between cell centres; polygon mode needs a level above as well). The
polygon of elevation >= -cap includes land cells, so near-shore water that a 450 m cell calls land stays in; it is then
cut to OSM marine water (coastmask). No widening past the line (owner: no padding beyond 18 m without asking).

Writes layer `shallow` (kind = `gebco_le_<cap>m`) into the region's mask.gpkg and `shallow-stats.json` beside it.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pyogrio
import shapely

from . import paths
from .mask import _union, area_km2, read_layer
from .regions import get

GEBCO_ELEV = paths.DATA / "raw" / "gebco" / "gebco_2026_bahamas_elev.tif"
GEBCO_TID = paths.DATA / "raw" / "gebco" / "gebco_2026_bahamas_tid.tif"


UPSAMPLE = 8      # bilinear resample to 1/8 cell (~55 m) before contouring, so the polygon follows the bilinear
                  # surface; contouring the raw 450 m cells cuts a deep corner off a cell differently (checked:
                  # 35 of 20,000 points up to 107 m deeper than the cap by bilinear)


def contour_ge(elev_tif: Path, level: float, upsample: int = UPSAMPLE) -> shapely.Geometry:
    """Polygon where the grid, bilinear between cell centres, is >= level, EPSG:4326."""
    import rasterio
    with tempfile.TemporaryDirectory() as d:
        src = elev_tif
        if upsample > 1:
            with rasterio.open(elev_tif) as ds:
                w, h = ds.width * upsample, ds.height * upsample
            src = Path(d) / "up.tif"
            subprocess.run(["gdalwarp", "-q", "-r", "bilinear", "-ts", str(w), str(h), "-ot", "Float32",
                            "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE", str(elev_tif), str(src)], check=True)
        out = Path(d) / "c.gpkg"
        subprocess.run(["gdal_contour", "-q", "-p", "-amin", "emin", "-amax", "emax", "-fl", str(level), "20000",
                        str(src), str(out)], check=True)
        gdf = pyogrio.read_dataframe(out)
    keep = gdf[gdf["emin"] >= level - 1e-6]
    return shapely.make_valid(_union(list(keep.geometry)))


def bilinear(elev_tif: Path, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Bilinear interpolation of the grid between cell centres (NaN outside)."""
    import rasterio
    with rasterio.open(elev_tif) as ds:
        a = ds.read(1).astype(np.float64)
        inv = ~ds.transform
    c, r = inv * (np.asarray(lon), np.asarray(lat))
    c, r = np.asarray(c) - 0.5, np.asarray(r) - 0.5
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    fc, fr = c - c0, r - r0
    ok = (c0 >= 0) & (r0 >= 0) & (c0 + 1 < a.shape[1]) & (r0 + 1 < a.shape[0])
    c0, r0 = np.clip(c0, 0, a.shape[1] - 2), np.clip(r0, 0, a.shape[0] - 2)
    v = (a[r0, c0] * (1 - fc) * (1 - fr) + a[r0, c0 + 1] * fc * (1 - fr) + a[r0 + 1, c0] * (1 - fc) * fr
         + a[r0 + 1, c0 + 1] * fc * fr)
    return np.where(ok, v, np.nan)


def nearest(tif: Path, lon, lat) -> np.ndarray:
    import rasterio
    with rasterio.open(tif) as ds:
        a = ds.read(1)
        inv = ~ds.transform
    c, r = inv * (np.asarray(lon), np.asarray(lat))
    return a[np.clip(np.floor(r).astype(int), 0, a.shape[0] - 1), np.clip(np.floor(c).astype(int), 0, a.shape[1] - 1)]


def random_points(g: shapely.Geometry, n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = g.bounds
    shapely.prepare(g)
    out = []
    while len(out) < n:
        p = np.column_stack([rng.uniform(x0, x1, 4 * n), rng.uniform(y0, y1, 4 * n)])
        hit = shapely.contains_xy(g, p[:, 0], p[:, 1])
        out.extend(p[hit].tolist())
    return np.array(out[:n])


def build(region_id: str = "bahamas", log=print) -> dict:
    rules = get(region_id).rules
    cap = float(rules["imagery_depth_cap_m"])
    crs = rules["metric_crs"]
    ge = contour_ge(GEBCO_ELEV, -cap)
    marine = read_layer(region_id, "marine")
    shallow = shapely.make_valid(ge.intersection(marine))
    mg = paths.mask_gpkg(region_id)
    import geopandas as gpd
    parts = [p for p in shapely.get_parts(shallow) if p.geom_type == "Polygon" and not p.is_empty]
    gdf = gpd.GeoDataFrame({"kind": [f"gebco_le_{cap:g}m"] * len(parts)}, geometry=parts, crs=4326)
    pyogrio.write_dataframe(gdf, mg, layer="shallow", geometry_type="MultiPolygon", promote_to_multi=True)
    # check: sampled depth model inside the mask (bilinear and nearest cell); deeper than the cap = violation
    pts = random_points(shallow, 20000, seed=18)
    bl = bilinear(GEBCO_ELEV, pts[:, 0], pts[:, 1])
    nn = nearest(GEBCO_ELEV, pts[:, 0], pts[:, 1]).astype(float)
    tid = nearest(GEBCO_TID, pts[:, 0], pts[:, 1])
    tids, counts = np.unique(tid, return_counts=True)
    stats = {"region": region_id, "cap_m": cap, "depth_model": "GEBCO 2026 15 arc-sec, bilinear between cell centres (resampled to 1/"
             f"{UPSAMPLE} cell), contour at -cap, cut to OSM marine water; no widening",
             "source": GEBCO_ELEV.name, "shallow_km2": round(area_km2(shallow, crs), 1), "polygons": len(parts),
             "check_points": len(pts),
             "bilinear_deeper_than_cap": int((bl < -cap - 1e-6).sum()),
             "bilinear_deeper_than_cap_plus_1m": int((bl < -cap - 1).sum()),
             "bilinear_min_m": round(float(np.nanmin(bl)), 2),
             "nearest_cell_deeper_than_cap": int((nn < -cap).sum()),
             "tid_share": {int(t): round(c / len(pts), 4) for t, c in zip(tids, counts)}}
    with (mg.parent / "shallow-stats.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(stats, f, indent=1)
    log(json.dumps(stats))
    return stats
