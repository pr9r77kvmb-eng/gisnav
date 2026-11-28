"""Read S-57 cells with GDAL into per-class GeoDataFrames carrying cell / band / cscale.

GDAL S57 open options used (docs: https://gdal.org/drivers/vector/s57.html):
  RETURN_PRIMITIVES=OFF   feature objects only (the primitive layers some builds still list are skipped by name)
  SPLIT_MULTIPOINT=ON     one point per sounding
  ADD_SOUNDG_DEPTH=ON     DEPTH attribute (metres) on each sounding
  LNAM_REFS=ON            LNAM / LNAM_REFS kept so features can be traced across cells and bands
  UPDATES=APPLY           apply .001... update files
  RECODE_BY_DSSI=ON       recode attribute text to UTF-8 per DSSI
"""
from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

OPEN_OPTIONS = {"RETURN_PRIMITIVES": "OFF", "SPLIT_MULTIPOINT": "ON", "ADD_SOUNDG_DEPTH": "ON",
                "LNAM_REFS": "ON", "UPDATES": "APPLY", "RECODE_BY_DSSI": "ON", "RETURN_LINKAGES": "OFF"}

PRIMITIVE_LAYERS = {"DSID", "IsolatedNode", "ConnectedNode", "Edge", "Face", "C_AGGR", "C_ASSO"}

# Object classes the pipeline extracts (pack-format.md section 2 plus producer extras and mask inputs).
CHART_CLASSES = [
    "LNDARE", "COALNE", "DEPARE", "DRGARE", "DEPCNT", "SOUNDG",
    "BOYLAT", "BOYCAR", "BOYSAW", "BOYSPP", "BOYISD", "BCNLAT", "BCNCAR", "BCNSPP", "BCNISD",
    "LIGHTS", "WRECKS", "OBSTRN", "UWTROC", "RESARE", "FAIRWY", "DWRTCL", "NAVLNE", "RECTRC",
    "CBLSUB", "CBLOHD", "PIPSOL", "BRIDGE", "ACHARE", "M_QUAL", "M_COVR",
    # producer extras
    "SLCONS", "PILPNT", "MORFAC", "CTNARE", "SEAARE", "TOPMAR", "DAYMAR", "UNSARE",
]
MASK_CLASSES = ["LAKARE", "RIVERS", "CANALS", "VEGATN", "LNDRGN"]
ALL_CLASSES = CHART_CLASSES + MASK_CLASSES

# Attributes dropped from the tiles (kept in the GeoPackage): record bookkeeping only.
BOOKKEEPING = {"RCID", "PRIM", "GRUP", "OBJL", "RVER", "AGEN", "FIDN", "FIDS", "FFPT_RIND", "RECDAT", "RECIND",
               "SORDAT", "SORIND", "NTXTDS", "TXTDSC", "NINFOM", "NOBJNM"}


def cell_band(name: str) -> int:
    return int(name[2])


def cell_to_gpkg(base: Path, out: Path, classes: list[str] = ALL_CLASSES) -> Path:
    """One GPKG per cell (fast C path), only the requested classes that exist in the cell."""
    from osgeo import gdal
    gdal.UseExceptions()
    if out.exists() and out.stat().st_mtime >= base.stat().st_mtime:
        return out
    tmp = out.with_suffix(".tmp.gpkg")
    if tmp.exists():
        tmp.unlink()
    src = gdal.OpenEx(str(base), gdal.OF_VECTOR, open_options=[f"{k}={v}" for k, v in OPEN_OPTIONS.items()])
    names = [src.GetLayer(i).GetName() for i in range(src.GetLayerCount())]
    keep = [n for n in names if n in classes]
    gdal.VectorTranslate(str(tmp), src, format="GPKG", layers=keep, options=["-skipfailures", "-nlt", "GEOMETRY"])
    del src
    tmp.replace(out)
    return out


def read_class(gpkgs: dict[str, Path], cls: str, cscale: dict[str, int | None]) -> gpd.GeoDataFrame | None:
    """Concatenate one object class across all cells; add cell, band, cscale."""
    parts = []
    for cell, p in gpkgs.items():
        if cls not in {n for n, _ in pyogrio.list_layers(p)}:
            continue
        df = pyogrio.read_dataframe(p, layer=cls)
        if df.empty:
            continue
        df["cell"] = cell
        df["band"] = cell_band(cell)
        df["cscale"] = cscale.get(cell)
        parts.append(df)
    if not parts:
        return None
    gdf = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs="EPSG:4326")
    for col in gdf.columns:
        if col != "geometry" and gdf[col].dtype == object:
            gdf[col] = gdf[col].map(_flat)
    gdf = gdf[~gdf.geometry.isna() & ~gdf.geometry.is_empty] if gdf.geometry.notna().any() else gdf
    return gdf


def _flat(v):
    """S-57 list attributes as the conventional comma-joined string ("4,13"); empty lists -> None."""
    if isinstance(v, (list, tuple)):
        return ",".join(str(x) for x in v) if len(v) else None
    try:
        import numpy as np
        if isinstance(v, np.ndarray):
            return ",".join(str(x) for x in v.tolist()) if v.size else None
    except ImportError:
        pass
    return v


def merge(gpkgs: dict[str, Path], cscale: dict[str, int | None], out: Path, classes=ALL_CLASSES,
          log=print) -> Path:
    """All cells, all bands, one layer per object class (lower-case name). Full attributes."""
    tmp = out.with_suffix(".tmp.gpkg")
    if tmp.exists():
        tmp.unlink()
    for cls in classes:
        gdf = read_class(gpkgs, cls, cscale)
        if gdf is None or gdf.empty:
            continue
        pyogrio.write_dataframe(gdf, tmp, layer=cls.lower(), geometry_type="Unknown", promote_to_multi=False)
        log(f"  {cls.lower():8s} {len(gdf):7d}")
    tmp.replace(out)
    return out


def load(gpkg: Path, cls: str, **kw) -> gpd.GeoDataFrame:
    layers = {n for n, _ in pyogrio.list_layers(gpkg)}
    if cls.lower() not in layers:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    return pyogrio.read_dataframe(gpkg, layer=cls.lower(), **kw)
