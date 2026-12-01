"""Land polygons from OSM `natural=coastline` ways (regions without ENC, e.g. bahamas; decision 0023 PROPOSED).

Why not the ENC path of mask.py: there is no free S-57 for the Bahamas. Why not osmdata.openstreetmap.de land
polygons: a ~900 MB global download for one region (decision 0008 rejected it for the same reason); for an island
nation every coastline in the Geofabrik extract is a closed island ring, so the rings can be built locally.

OSM convention: land lies to the LEFT of a coastline way, so a land ring is counter-clockwise (lon/lat axes) and a
ring enclosing water inside land (a lagoon mapped with coastline) is clockwise. Rings are applied largest first:
CCW adds land, CW removes it, so an island inside a lagoon inside an island comes out right.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import shape


def export_coastline(pbf: Path, work: Path) -> Path:
    """osmium: coastline ways of an extract -> GeoJSON sequence (cached)."""
    out = work / "coast.geojsonseq"
    if out.exists() and out.stat().st_mtime >= pbf.stat().st_mtime:
        return out
    work.mkdir(parents=True, exist_ok=True)
    flt = work / "coast.osm.pbf"
    subprocess.run(["osmium", "tags-filter", "-O", "-o", str(flt), str(pbf), "w/natural=coastline"], check=True)
    subprocess.run(["osmium", "export", "-O", "-f", "geojsonseq", "-o", str(out), str(flt),
                    "--geometry-types=linestring,polygon"], check=True)
    return out


def read_lines(seq: Path) -> list[shapely.LineString]:
    lines = []
    with seq.open(encoding="utf-8") as f:
        for row in f:
            row = row.strip().lstrip("\x1e")
            if not row:
                continue
            g = shape(json.loads(row)["geometry"])
            if g.geom_type == "LineString":
                lines.append(g)
            elif g.geom_type == "Polygon":
                lines.append(shapely.LineString(g.exterior.coords))
            elif g.geom_type == "MultiPolygon":
                lines.extend(shapely.LineString(p.exterior.coords) for p in g.geoms)
    return lines


def _signed_area(coords: np.ndarray) -> float:
    x, y = coords[:, 0], coords[:, 1]
    return 0.5 * float(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1]))


def land_polygons(lines: list[shapely.LineString], close_gap_deg: float = 0.0) -> tuple[shapely.Geometry, dict]:
    """Merge coastline ways into rings and build land; returns (land, stats). Rings that neither contain nor sit
    inside another ring are unioned in one go; nested rings are applied largest first (CCW adds, CW removes).
    Unclosed chains (broken OSM coastline, or a ring cut by the extract edge) are reported in stats and not used;
    close_gap_deg > 0 closes a chain whose ends are that close."""
    merged = shapely.line_merge(shapely.MultiLineString(lines))
    chains = list(shapely.get_parts(merged))
    rings, open_chains = [], []
    for c in chains:
        cs = np.asarray(c.coords)
        if len(cs) >= 4 and np.allclose(cs[0], cs[-1]):
            rings.append(cs)
        elif close_gap_deg and len(cs) >= 3 and np.hypot(*(cs[0] - cs[-1])) <= close_gap_deg:
            rings.append(np.vstack([cs, cs[:1]]))
        else:
            open_chains.append(c)
    areas = np.array([_signed_area(r) for r in rings])
    polys = np.array([shapely.make_valid(shapely.Polygon(r)) for r in rings], dtype=object)
    tree = shapely.STRtree(polys)
    reps = np.array([shapely.Point(r[0]) for r in rings], dtype=object)    # a vertex of each ring
    # ring i contains ring j if j's first vertex lies inside i (rings do not cross in a valid coastline)
    pi, pj = tree.query(reps, predicate="within")                           # pi: index into reps (j), pj: tree (i)
    contains = {}
    for j, i in zip(pi, pj):
        if i != j:
            contains.setdefault(int(i), []).append(int(j))
    nested = set(contains) | {j for js in contains.values() for j in js}
    simple = [i for i in range(len(rings)) if i not in nested and areas[i] > 0]
    land = shapely.union_all(polys[simple]) if simple else shapely.Polygon()
    complex_ = sorted((i for i in nested), key=lambda i: -abs(areas[i]))
    for i in complex_:
        if areas[i] > 0:
            land = land.union(polys[i])
        else:
            land = land.difference(polys[i])
    stats = {"ways": len(lines), "rings": len(rings), "land_rings": int((areas > 0).sum()),
             "water_rings": int((areas < 0).sum()), "nested_rings": len(nested), "open_chains": len(open_chains),
             "open_chain_ends": [[[round(v, 5) for v in c.coords[0]], [round(v, 5) for v in c.coords[-1]]]
                                 for c in open_chains[:50]]}
    return land, stats
