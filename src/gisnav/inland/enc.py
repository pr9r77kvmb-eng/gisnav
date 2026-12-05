"""ENC inputs for inland classification (south-florida): depth coverage (DEPARE + DRGARE) and bridges with
vertical clearance. Reads the S-57 cells cached by the marine workstream (data/raw/noaa-enc/), never downloads.

"Charted" for the inland layer means: the ENC has a depth area or dredged area there (bands 3-6; bands 1-2
overview cells are too generalised to vouch for a canal). ENC LAKARE/CANALS/RIVERS without DEPARE are shape only.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
import shapely

from .. import paths

MIN_BAND = 3
COVER_CLASSES = ("DEPARE", "DRGARE")
S57_OPEN = {"SPLIT_MULTIPOINT": "ON", "ADD_SOUNDG_DEPTH": "OFF", "RETURN_PRIMITIVES": "OFF", "UPDATES": "APPLY",
            "LNAM_REFS": "OFF", "RECODE_BY_DSSI": "ON"}


def cell_list(region: str = "south-florida") -> list[dict]:
    # Written by the marine.cells step (gisnav.marine.steps.cells_json). The older raw/noaa-enc/cells-<region>.json
    # only existed in a development cache, which is why a clean-cache build failed here.
    p = paths.DATA / "work" / region / "marine" / "cells.json"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing: run the marine group first (marine.cells)")
    from ..marine.catalog import base_path
    cells = [{**c, "path": str(base_path(c))} for c in json.loads(p.read_text(encoding="utf-8"))]
    return [c for c in cells if Path(c["path"]).exists()]


def _read(path: str, layer: str, cols: list[str]) -> gpd.GeoDataFrame | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            layers = {l[0] for l in pyogrio.list_layers(path)}
            if layer not in layers:
                return None
            g = pyogrio.read_dataframe(path, layer=layer, **S57_OPEN)
    except Exception:
        return None
    if g is None or not len(g):
        return None
    g = g[[c for c in cols if c in g.columns] + ["geometry"]]
    return g.set_crs("EPSG:4326", allow_override=True)


def build(work: Path, bbox: list[float], force: bool = False) -> Path:
    out = work / "enc-inputs.gpkg"
    if out.exists() and not force:
        return out
    cov, bridges = [], []
    box = shapely.box(*bbox)
    for c in cell_list():
        if c["band"] < MIN_BAND:
            continue
        for cls in COVER_CLASSES:
            g = _read(c["path"], cls, ["DRVAL1", "DRVAL2"])
            if g is not None:
                g = g[g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
                g["cell"], g["band"], g["objl"] = c["name"], c["band"], cls.lower()
                cov.append(g)
        g = _read(c["path"], "BRIDGE", ["OBJNAM", "CATBRG", "VERCLR", "VERCCL", "VERCOP", "HORCLR"])
        if g is not None:
            g["cell"], g["band"], g["cscale"] = c["name"], c["band"], c.get("cscale")
            g["edition"], g["update"], g["issue_date"] = c.get("edition"), c.get("update"), c.get("issue_date")
            bridges.append(g)
    tmp = out.with_suffix(".part.gpkg")
    tmp.unlink(missing_ok=True)
    if cov:
        cg = gpd.GeoDataFrame(pd.concat(cov, ignore_index=True), crs="EPSG:4326")
        cg = cg[cg.intersects(box)]
        cg["geometry"] = shapely.make_valid(cg.geometry.values)
        cg.to_file(tmp, layer="depth_cover", driver="GPKG", engine="pyogrio")
    if bridges:
        bg = gpd.GeoDataFrame(pd.concat(bridges, ignore_index=True), crs="EPSG:4326")
        bg = bg[bg.intersects(box)]
        bg.to_file(tmp, layer="bridges", driver="GPKG", engine="pyogrio")
    out.unlink(missing_ok=True)
    tmp.replace(out)
    return out


def depth_cover(gpkg: Path) -> gpd.GeoDataFrame:
    return gpd.read_file(gpkg, layer="depth_cover", engine="pyogrio")


def bridges(gpkg: Path) -> gpd.GeoDataFrame:
    if "bridges" not in {l[0] for l in pyogrio.list_layers(gpkg)}:
        return gpd.GeoDataFrame({"geometry": []}, geometry="geometry", crs="EPSG:4326")
    return gpd.read_file(gpkg, layer="bridges", engine="pyogrio")


def edition_summary() -> dict:
    cells = [c for c in cell_list() if c["band"] >= MIN_BAND]
    dates = sorted(d for d in (c.get("issue_date") for c in cells) if d)
    return {"cells": len(cells), "latest_issue": dates[-1] if dates else None}
