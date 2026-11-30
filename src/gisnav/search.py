"""Offline name index per pack (owner item O2): packs/<id>/search/names.json, built by the assemble step.

Reads the named features the workstreams already wrote to data/work/<region>/ (land, inland, marine GeoPackages)
and keeps one entry per name, kind and place:
- points of the same name and kind within POINT_MERGE_M (places: PLACE_MERGE_M) are one entry;
- lines and areas of the same name and kind (river reaches, trail segments, island pieces from several chart bands)
  whose shapes come within SHAPE_MERGE_M of each other are one entry with the bbox of all of them.
Format (docs/pack-format.md section 6):
  {"version": 1, "kinds": [[id, label], ...],
   "names": [[name, kind index, lon, lat], or [name, kind index, lon, lat, w, s, e, n] for lines and areas]}
Only named features in the pack are searchable: no addresses, no businesses beyond the OSM points kept below.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from . import paths

POINT_MERGE_M = 300.0
PLACE_MERGE_M = 3000.0     # OSM often has several "Key Largo" place nodes (town, CDP, locality) close together
SHAPE_MERGE_M = 5000.0
PATH = "search/names.json"

# (id, label) in display priority order: earlier kinds rank first when matches are equally good.
KINDS = [
    ("place", "Place"), ("peak", "Peak"), ("lake", "Lake"), ("sea", "Bay, sound, channel"), ("island", "Island, key"),
    ("river", "River, creek, canal"), ("protected", "Park, refuge, forest"), ("trail", "Trail"),
    ("trailhead", "Trailhead"), ("campsite", "Campsite"), ("access", "Ramp, marina, launch"),
    ("feature", "Natural feature"), ("aid", "Marker, light"), ("wreck", "Wreck"), ("structure", "Dam, lock"),
    ("bridge", "Bridge"), ("poi", "Point of interest"),
]
KIND_INDEX = {k: i for i, (k, _) in enumerate(KINDS)}

POI_SKIP = {"toilets", "parking", "picnic", "information", "fuel", "showers", "drinking_water", "waste_basket",
            "bench", "telephone", "atm", "vending_machine"}
POI_KIND = {"peak": "peak", "volcano": "peak", "pass": "feature", "saddle": "feature", "geyser": "feature",
            "hot_spring": "feature", "spring": "feature", "waterfall": "feature", "cave_entrance": "feature",
            "arch": "feature", "glacier": "feature", "cliff": "feature", "trailhead": "trailhead"}
STRUCTURE_KEEP = {"dam", "lowhead_dam", "spillway", "lock", "weir", "gate"}

# (workstream file, layer, name column, kind: fixed str or function of the class value; None = skip the row)
SOURCES = [
    ("land/land-full.gpkg", "places", "name", "place"),
    ("land/land-full.gpkg", "poi", "name", lambda c: None if c in POI_SKIP else POI_KIND.get(c, "poi")),
    ("land/land-full.gpkg", "campsites", "name", "campsite"),
    ("land/land-full.gpkg", "protected_label", "name", "protected"),
    ("land/land-full.gpkg", "trails", "name", "trail"),
    ("inland/inland-full.gpkg", "water", "name", lambda c: "river" if c in ("canal", "river") else "lake"),
    ("inland/inland-full.gpkg", "waterway", "name", lambda c: None if c in ("ditch", "drain") else "river"),
    ("inland/inland-full.gpkg", "access", "name", "access"),
    ("inland/inland-full.gpkg", "structures", "name", lambda c: "structure" if c in STRUCTURE_KEEP else None),
    ("marine/marine-full.gpkg", "seaare", "objnam", "sea"),
    ("marine/marine-full.gpkg", "fairwy", "objnam", "sea"),
    ("marine/marine-full.gpkg", "drgare", "objnam", "sea"),
    ("marine/marine-full.gpkg", "lndare", "objnam", "island"),
    ("marine/marine-full.gpkg", "boylat", "objnam", "aid"),
    ("marine/marine-full.gpkg", "boyspp", "objnam", "aid"),
    ("marine/marine-full.gpkg", "boysaw", "objnam", "aid"),
    ("marine/marine-full.gpkg", "boycar", "objnam", "aid"),
    ("marine/marine-full.gpkg", "bcnlat", "objnam", "aid"),
    ("marine/marine-full.gpkg", "bcnspp", "objnam", "aid"),
    ("marine/marine-full.gpkg", "bcncar", "objnam", "aid"),
    ("marine/marine-full.gpkg", "lights", "objnam", "aid"),
    ("marine/marine-full.gpkg", "wrecks", "objnam", "wreck"),
    ("marine/marine-full.gpkg", "bridge", "objnam", "bridge"),
]


def _read(path: Path, layer: str, name_col: str):
    import pyogrio
    if not path.exists() or layer not in {n for n, _ in pyogrio.list_layers(path)}:
        return None
    cols = pyogrio.read_info(path, layer=layer)["fields"]
    if name_col not in cols:
        return None
    want = [name_col] + (["class"] if "class" in cols else [])
    g = pyogrio.read_dataframe(path, layer=layer, columns=want)
    if g.crs is not None and g.crs.to_epsg() != 4326:
        g = g.to_crs(4326)
    g = g[g[name_col].notna() & g.geometry.notna()]
    return g[g[name_col].astype(str).str.strip() != ""]


def _rows(region_id: str):
    """(name, kind, geometry) for every named feature the pack's workstreams produced."""
    work = paths.DATA / "work" / region_id
    for rel, layer, col, kind in SOURCES:
        g = _read(work / rel, layer, col)
        if g is None or g.empty:
            continue
        classes = g["class"].astype(str).to_numpy() if "class" in g.columns else [None] * len(g)
        for name, cls, geom in zip(g[col].astype(str).str.strip(), classes, g.geometry.values):
            k = kind(cls) if callable(kind) else kind
            if k is not None and not geom.is_empty:
                yield " ".join(name.split()), k, geom


def _components(n: int, pairs: np.ndarray) -> np.ndarray:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    if n == 1:
        return np.zeros(1, dtype=int)
    m = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n)) if len(pairs) else coo_matrix((n, n))
    return connected_components(m, directed=False)[1]


def _point_clusters(xy: np.ndarray, limit_m: float) -> np.ndarray:
    """Single-link clusters of points closer than limit_m. xy in lon/lat degrees."""
    from scipy.spatial import cKDTree
    if len(xy) == 1:
        return np.zeros(1, dtype=int)
    k = 111320.0 * math.cos(math.radians(float(np.mean(xy[:, 1]))))
    pairs = cKDTree(np.c_[xy[:, 0] * k, xy[:, 1] * 110574.0]).query_pairs(limit_m, output_type="ndarray")
    return _components(len(xy), pairs.reshape(-1, 2))


def _shape_clusters(geoms: np.ndarray, limit_m: float) -> np.ndarray:
    """Single-link clusters of lines/areas whose shapes come within limit_m (degrees scaled at the mean latitude,
    using the longitude scale, which overestimates the gap north-south: merges a little more, never less)."""
    import shapely
    if len(geoms) == 1:
        return np.zeros(1, dtype=int)
    lat = float(np.mean(shapely.get_coordinates(shapely.point_on_surface(geoms))[:, 1]))
    deg = limit_m / (111320.0 * math.cos(math.radians(lat)))
    tree = shapely.STRtree(geoms)
    i, j = tree.query(geoms, predicate="dwithin", distance=deg)
    keep = i < j
    return _components(len(geoms), np.c_[i[keep], j[keep]])


def build(region_id: str, bbox=None) -> dict:
    """The index as a dict. bbox [W, S, E, N]: keep entries whose label point lies inside (the pack's region)."""
    import shapely
    from collections import defaultdict
    groups: dict = defaultdict(list)
    for name, kind, geom in _rows(region_id):
        groups[(name, kind)].append(geom)
    out = []
    for (name, kind), geoms in groups.items():
        arr = np.asarray(geoms, dtype=object)
        is_pt = np.array([g.geom_type in ("Point", "MultiPoint") for g in arr])
        for pts_only in (True, False):
            sel = arr[is_pt == pts_only]
            if not len(sel):
                continue
            xy = shapely.get_coordinates(shapely.point_on_surface(sel))
            labels = (_point_clusters(xy, PLACE_MERGE_M if kind == "place" else POINT_MERGE_M) if pts_only
                      else _shape_clusters(sel, SHAPE_MERGE_M))
            for c in np.unique(labels):
                idx = np.flatnonzero(labels == c)
                if pts_only:
                    lon, lat = xy[idx].mean(axis=0)
                    out.append([name, KIND_INDEX[kind], round(float(lon), 5), round(float(lat), 5)])
                    continue
                b = shapely.bounds(sel[idx])
                w, s, e, n = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
                size = shapely.length(sel[idx]) + shapely.area(sel[idx]) * 1e3   # largest piece holds the label
                lon, lat = xy[idx[int(np.argmax(size))]]
                out.append([name, KIND_INDEX[kind], round(float(lon), 5), round(float(lat), 5),
                            round(float(w), 5), round(float(s), 5), round(float(e), 5), round(float(n), 5)])
    if bbox is not None:
        w, s, e, n = bbox
        out = [r for r in out if w <= r[2] <= e and s <= r[3] <= n]
    out.sort(key=lambda r: (r[0].lower(), r[1], r[2], r[3]))
    return {"version": 1, "kinds": [list(k) for k in KINDS], "names": out}


def write(region_id: str, pack_dir: Path, bbox=None) -> tuple[Path, int]:
    idx = build(region_id, bbox)
    p = pack_dir / PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(idx, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(p)
    return p, len(idx["names"])
