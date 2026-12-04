"""Dissolve restricted areas across ENC cell edges (owner item 6, 2026-12-02).

A regulated area charted in several adjacent cells (Lake Tahoe's 40 CFR 140 no-discharge zone is four RESARE
polygons in four cells) is drawn as one outline per polygon, so a seam line runs along every cell edge. Features of the
same class with identical attributes that touch or overlap are merged into one polygon; a feature that touches
nothing is returned untouched, so a region with no such seam gets byte-identical tile input.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

# Classes whose same-attribute neighbours are merged in the tiles (the inspect GeoPackages keep one record per
# charted feature). The attribute columns that must match are the lower-cased build.KEEP attributes of the class.
# Opt-in per region: the region rule `marine_dissolve: [RESARE]`, else DEFAULTS. A region not listed keeps one
# feature per charted polygon, so its tiles are unchanged (owner acceptance: SF and Bahamas stay as built).
DEFAULTS = {"sierra-tahoe": ("RESARE",)}


def classes_for(region) -> tuple[str, ...]:
    rule = region.rules.get("marine_dissolve")
    return tuple(rule) if rule is not None else DEFAULTS.get(region.id, ())
AREAL = ("Polygon", "MultiPolygon")


def _components(geoms: np.ndarray) -> list[list[int]]:
    """Connected components of geometries that touch or overlap (shapely intersects)."""
    tree = shapely.STRtree(geoms)
    left, right = tree.query(geoms, predicate="intersects")
    parent = list(range(len(geoms)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b in zip(left, right):
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    comps: dict[int, list[int]] = {}
    for i in range(len(geoms)):
        comps.setdefault(find(i), []).append(i)
    return list(comps.values())


def dissolve_seams(gdf: gpd.GeoDataFrame, attrs: list[str]) -> gpd.GeoDataFrame:
    """Merge touching areal features whose `attrs` columns are all equal (missing equals missing).

    The merged feature takes the attributes of its finest-band member (then the lowest cell name). Features that
    touch no same-attribute neighbour, and non-areal features, are returned unchanged and in their original order
    position relative to each other; merged features follow them."""
    if gdf is None or len(gdf) < 2:
        return gdf
    areal = gdf.geometry.geom_type.isin(AREAL).to_numpy()
    if areal.sum() < 2:
        return gdf
    cols = [a for a in attrs if a in gdf.columns]
    key = pd.Series(["".join("" if pd.isna(v) else str(v) for v in row)
                     for row in gdf[cols].itertuples(index=False)], index=gdf.index)
    keep = np.ones(len(gdf), dtype=bool)
    merged_rows, merged_geoms = [], []
    pos_by_key: dict[str, list[int]] = {}
    for pos in np.flatnonzero(areal):
        pos_by_key.setdefault(key.iloc[pos], []).append(int(pos))
    for positions in pos_by_key.values():
        if len(positions) < 2:
            continue
        geoms = shapely.make_valid(gdf.geometry.iloc[positions].to_numpy(dtype=object))
        for comp in _components(geoms):
            if len(comp) < 2:
                continue
            members = [positions[i] for i in comp]
            u = shapely.union_all(geoms[comp])
            rows = gdf.iloc[members]
            order = sorted(range(len(members)), key=lambda i: (-int(rows["band"].iloc[i]) if "band" in rows else 0,
                                                              str(rows["cell"].iloc[i]) if "cell" in rows else ""))
            merged_rows.append(rows.iloc[order[0]].drop(labels="geometry"))
            merged_geoms.append(u)
            keep[members] = False
    if not merged_rows:
        return gdf
    out = gdf[keep]
    add = gpd.GeoDataFrame(pd.DataFrame(merged_rows).reset_index(drop=True), geometry=merged_geoms, crs=gdf.crs)
    return pd.concat([out, add], ignore_index=True).set_geometry("geometry", crs=gdf.crs)
