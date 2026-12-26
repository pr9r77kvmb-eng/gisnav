"""The roads, forest tracks and trails of a pack's name search, each with the tiles its line runs through (0062).

A row of the index (docs/pack-format.md, search/names.json):
  [name, kind, lon, lat, w, s, e, n, [tiles], town]   tiles: positions in the index's "tiles" list, delta coded;
                                                      town: position in its "towns" list, the nearest one, or -1
The viewer reads those z13 tiles of the pack's own land.pmtiles, keeps the pieces with the row's key (gisnav.linenames,
the same rules in linenames.js) and draws them: no geometry is stored here, so nothing can differ from the map.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from . import linenames, paths

ZOOM = 13                    # the land layer's deepest zoom (land.yaml): full geometry, every class present
STEP_DEG = 0.0003            # lines are sampled every 30 m or so to list the tiles they cross
TOWN_M = 60000.0             # a road further from any town than this names none
KINDS = [("highway", "Highway"), ("road", "Road"), ("track", "Forest or dirt track"), ("trail", "Trail")]
# How a route number is written when the map gives several spellings for it.
_WRITE = {"us": "US", "i": "I", "cr": "CR", "fs": "FS", "blm": "BLM", "bia": "BIA", "tch": "TCH", "bc": "BC", "tr": "Trail",
          "nav": "Navajo Route"}


def _read(region_id: str):
    import pandas as pd
    import pyogrio
    import shapely
    path = paths.DATA / "work" / region_id / "land" / "land-full.gpkg"
    if not path.exists():
        return None
    have = {n for n, _ in pyogrio.list_layers(path)}
    out = []
    for layer in ("transportation", "trails"):
        if layer not in have:
            continue
        fields = set(pyogrio.read_info(path, layer=layer)["fields"])
        g = pyogrio.read_dataframe(path, layer=layer, columns=[c for c in ("class", "subclass", "name", "ref") if c in fields])
        for c in ("class", "subclass", "name", "ref"):
            if c not in g.columns:
                g[c] = None
            g[c] = g[c].astype(object).where(g[c].notna(), None)
        g["layer"] = layer
        out.append(g[(g["name"].notna() | g["ref"].notna()) & g.geometry.notna() & (shapely.length(g.geometry.values) > 0)])
    return pd.concat(out, ignore_index=True) if out else None


def _towns(region_id: str) -> tuple[list[str], np.ndarray]:
    """Cities, towns and villages (OSM place), to tell roads of one name apart; hamlets where a region has no others."""
    import pyogrio
    path = paths.DATA / "work" / region_id / "land" / "land-full.gpkg"
    if "places" not in {n for n, _ in pyogrio.list_layers(path)}:
        return [], np.zeros((0, 2))
    g = pyogrio.read_dataframe(path, layer="places")
    g = g[g["name"].notna() & g.geometry.notna()]
    if "subclass" in g.columns:
        big = g[g["subclass"].isin(["city", "town", "village"])]
        g = big if len(big) else g[g["subclass"] == "hamlet"]
    return [" ".join(str(n).split()) for n in g["name"]], np.c_[g.geometry.x, g.geometry.y].reshape(-1, 2)


def _clusters(geoms: np.ndarray, trail: np.ndarray, key: str) -> np.ndarray:
    """Labels of the separate lines among one key's pieces (metres): single link within linenames.gap_m."""
    import shapely
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = len(geoms)
    small = linenames.gap_m(key, False, False)
    big = linenames.gap_m(key, True, True)
    if n == 1 or math.isinf(small):
        return np.zeros(n, dtype=int)
    tree = shapely.STRtree(geoms)
    i, j = tree.query(geoms, predicate="dwithin", distance=small)
    if big > small and trail.any():
        a, b = tree.query(geoms, predicate="dwithin", distance=big)
        keep = trail[a] & trail[b]
        i, j = np.r_[i, a[keep]], np.r_[j, b[keep]]
    lab = connected_components(coo_matrix((np.ones(len(i)), (i, j)), shape=(n, n)), directed=False)[1]
    k = lab.max() + 1
    if k == 1 or not key.startswith("="):
        return lab
    # long lines: a longer gap is still a gap (GAP_LONG_SHARE of the shorter part)
    length = np.bincount(lab, weights=shapely.length(geoms), minlength=k)
    parts = {c: shapely.multilinestrings(shapely.get_parts(geoms[lab == c])) for c in range(k)
             if length[c] * linenames.GAP_LONG_SHARE > small}
    merged = True
    while merged and len(parts) > 1:
        merged = False
        ids = sorted(parts, key=lambda c: -length[c])
        for x, a in enumerate(ids):
            for b in ids[x + 1:]:
                lim = min(linenames.GAP_LONG_MAX_M, linenames.GAP_LONG_SHARE * min(length[a], length[b]))
                if shapely.dwithin(parts[a], parts[b], lim):
                    parts[a] = shapely.multilinestrings(np.r_[shapely.get_parts(parts[a]), shapely.get_parts(parts.pop(b))])
                    length[a] += length[b]
                    lab[lab == b] = a
                    merged = True
                    break
            if merged:
                break
    return np.unique(lab, return_inverse=True)[1]


def _display(key: str, names: list[str], weights: np.ndarray, kind: str = "road") -> str:
    """The spelling most of the line carries, mixed case before the agencies' capitals; a trail that has both reads
    Teton Crest Trail rather than Teton Crest."""
    if kind == "trail" and key.startswith("="):
        full = [linenames.normalize(n) == key[2:] + " trail" for n in names]
        if any(full):
            names, weights = [n for n, f in zip(names, full) if f], weights[np.array(full)]
    count: Counter = Counter()
    for n, w in zip(names, weights):
        count[n] += float(w)
    fam, _, rest = key.partition(" ")
    if fam == "st":        # WY 22, SR 9: a short spelling if the map has one
        short = {n: w for n, w in count.items() if len(n) <= 8}
        count = Counter(short) if short else count
    elif fam in ("fs", "blm", "cr") and any(len(n) <= 14 and linenames.ref_key(n) == key for n in count):
        count = Counter({n: w for n, w in count.items() if len(n) <= 14 and linenames.ref_key(n) == key})
        return max(count.items(), key=lambda kv: (kv[1], kv[0]))[0]           # FR 082, FS 446.1B: as the map labels it
    elif fam in _WRITE and fam != "nav":
        num, *tail = rest.split(" ")
        return " ".join([_WRITE[fam], num.upper()] + [t.capitalize() for t in tail])
    mixed = {n: w for n, w in count.items() if n != n.upper() or len(n) <= 5}
    best = max((mixed or count).items(), key=lambda kv: (kv[1], kv[0]))[0]
    if fam == "=" and best == best.upper() and len(best) > 5:
        best = " ".join(w.capitalize() for w in best.split(" "))
    return best


def _kind(key: str, layers: np.ndarray, classes: np.ndarray, length: np.ndarray) -> str:
    fam = key.split(" ")[0]
    if fam in ("i", "us", "st", "bc", "tch"):
        return "highway"
    trail = length[layers == "trails"].sum()
    if trail * 2 > length.sum():
        return "trail"
    track = length[(layers != "trails") & (classes == "track")].sum()
    return "track" if track * 2 > length.sum() - trail else "road"


def _tile_xy(lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    n = 2 ** ZOOM
    r = np.radians(np.clip(lat, -85, 85))
    return (np.floor((lon + 180) / 360 * n).astype(np.int64),
            np.floor((1 - np.arcsinh(np.tan(r)) / math.pi) / 2 * n).astype(np.int64))


def _spelled(key: str, trail: bool, name, ref) -> str:
    """The text of this piece that gave it the key; a trail known by its letters (PCT) reads as its name."""
    for t in linenames._names(name, trail) + str(ref or "").split(";"):
        t = " ".join(t.split())
        if t and linenames.any_key(t, trail) == key \
                and linenames.normalize(t) not in linenames.TRAIL_ALIAS:
            return re.sub(r"\s*\([^)]*\)$", "", t) if trail else t
    rest = key.partition(" ")[2]
    return rest.title() if key.startswith("=") else rest.upper()


def build(region_id: str, bbox=None) -> dict | None:
    """{"tiles": [[x, y], ...], "towns": [name, ...], "rows": [[name, kind id, lon, lat, w, s, e, n, [tile positions],
    town], ...], "drawn_m": [length of all its pieces, ...]}; None without a land layer. bbox [W, S, E, N]: keep the lines whose label point lies inside (the pack's region)."""
    import shapely
    g = _read(region_id)
    if g is None or g.empty:
        return None
    layer, cls, sub = (g[c].to_numpy(dtype=object) for c in ("layer", "class", "subclass"))
    name, ref = g["name"].to_numpy(dtype=object), g["ref"].to_numpy(dtype=object)
    seen: dict = {}
    groups: dict[str, list[int]] = defaultdict(list)
    for i, t in enumerate(zip(layer, cls, sub, name, ref)):
        keys = seen.get(t)
        if keys is None:
            keys = seen[t] = linenames.line_keys(*t)
        for k in keys:
            groups[k].append(i)
    deg = np.asarray(g.geometry.values)
    lat0 = float(np.mean(shapely.bounds(deg)[:, [1, 3]]))
    scale = np.array([111320.0 * math.cos(math.radians(lat0)), 110574.0])
    met = shapely.transform(deg, lambda c: c * scale)
    length = shapely.length(met)
    bounds = shapely.bounds(deg)
    # tiles crossed by each piece
    part, of_piece = shapely.get_parts(deg, return_index=True)
    ok = shapely.length(part) > 0
    part, of_piece = part[ok], of_piece[ok]
    xy, of = shapely.get_coordinates(shapely.segmentize(part, STEP_DEG), return_index=True)
    of = of_piece[of]
    tx, ty = _tile_xy(xy[:, 0], xy[:, 1])
    code = np.unique(np.c_[of, tx * 2 ** ZOOM + ty], axis=0)
    first = np.searchsorted(code[:, 0], np.arange(len(g) + 1))
    trail = layer == "trails"
    rows, drawn = [], []
    for key, ix in groups.items():
        ix = np.asarray(ix)
        lab = _clusters(met[ix], trail[ix], key)
        for c in range(lab.max() + 1):
            q = ix[lab == c]
            big = q[int(np.argmax(length[q]))]
            bits = shapely.get_parts(deg[big])
            p = shapely.line_interpolate_point(bits[int(np.argmax(shapely.length(bits)))], 0.5, normalized=True)
            lon, lat = float(p.x), float(p.y)
            if bbox is not None and not (bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]):
                continue
            b = bounds[q]
            tiles = np.unique(np.concatenate([code[first[i]:first[i + 1], 1] for i in q]))
            kind = _kind(key, layer[q], cls[q], length[q])
            show = _display(key, [_spelled(key, bool(trail[i]), name[i], ref[i]) for i in q], length[q], kind)
            if linenames.row_key(show, kind) != key:      # the viewer finds the pieces from the name the row shows
                fam, _, rest = key.partition(" ")
                show = rest.title() if fam == "=" else f"{_WRITE.get(fam, 'SR')} {rest.upper()}"
                kind = kind if linenames.row_key(show, kind) == key else "trail" if kind != "trail" else "road"
                if linenames.row_key(show, kind) != key:
                    continue
            rows.append([show, kind, round(lon, 4), round(lat, 4),
                         round(float(b[:, 0].min()), 4), round(float(b[:, 1].min()), 4),
                         round(float(b[:, 2].max()), 4), round(float(b[:, 3].max()), 4), tiles])
            drawn.append(float(length[q].sum()))
    table = np.unique(np.concatenate([r[8] for r in rows])) if rows else np.zeros(0, dtype=np.int64)
    for r in rows:
        pos = np.searchsorted(table, r[8])
        r[8] = [int(pos[0]), *(int(d) for d in np.diff(pos))]
    names, at = _towns(region_id)
    near = np.full(len(rows), -1)
    if rows and names:
        from scipy.spatial import cKDTree
        d, k = cKDTree(at * scale).query(np.array([r[2:4] for r in rows]) * scale)
        near = np.where(d <= TOWN_M, k, -1)
    used = sorted({names[k] for k in near if k >= 0})
    pos = {n: i for i, n in enumerate(used)}
    for r, k in zip(rows, near):
        r.append(pos[names[k]] if k >= 0 else -1)
    return {"towns": used, "tiles": [[int(t // 2 ** ZOOM), int(t % 2 ** ZOOM)] for t in table], "rows": rows,
            "drawn_m": drawn}
