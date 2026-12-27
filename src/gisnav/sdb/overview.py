"""Inferred spot depths for the zooms under depth-sdb and depth-sdb-hd (owner, 2026-12-27: "I'd like the inferred depths to appear
sooner"): tiles/depth-sdb-overview.pmtiles, z6-9, source-layer sdb_spot. A file of its own, so that a phone does not fetch the two
large depth files again.

    python -m gisnav.sdb overview     # also the last step of `layers`; data/work/<region>/depth-sdb-overview/, copied in at assemble

Same pixels and rule as the closer zooms (sdb.layers: the drawn estimate, only where the chart has no reading within 250 m): the figure of a
cell is its shoalest water pixel, both products together, so it is never deeper than any drawn depth of the cell. A cell of the z10 lattice needs
half its area in drawn water, as there; the wider cells a quarter, or the small out islands' banks would stay empty at z6 and z7.
Cells are 16 screen pixels wide at z6 to z8 and 32 at z9 (the lattice the depth layers start with at z10); the style's padding thins them on
screen, shoalest first, to about the chart figures' spacing. Small cells matter: the shoalest pixel of a wide cell is nearly always a beach (0 ft in
47 % of cells 18 km wide, 16 % of 4 km ones). A figure drawn at one zoom stays in the closer ones.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from .. import paths
from . import grid, layers as L, refuse_if_held, region, use

LAYER = L.LAYER + "-overview"
ZOOMS = (6, 9)
SUB = 128                                                      # z13 pixels of the cells read from the rasters
LATTICE = [(1024, 6, 0.25), (512, 7, 0.25), (256, 8, 0.5)]     # (cell px at z13, minzoom, least share of drawn water)


def workdir() -> Path:
    return paths.work(region(), LAYER)


def shoalest_cells(d: np.ndarray, cell: int) -> list[tuple[int, int, int, int, int, int]]:
    """(i, j, depth cm, row, column, water pixels) of every cell x cell square with water; the first pixel wins a tie."""
    n = d.shape[0] // cell
    a = np.where(d > 0, d, 32767).astype(np.int32).reshape(n, cell, n, cell).transpose(0, 2, 1, 3).reshape(n, n, -1)
    k, wat = a.argmin(axis=2), (a < 32767).sum(axis=2)
    return [(int(i), int(j), int(a[i, j, k[i, j]]), int(i * cell + k[i, j] // cell), int(j * cell + k[i, j] % cell), int(wat[i, j]))
            for i, j in zip(*np.nonzero(wat))]


def _job(arg) -> list[tuple]:
    """One block: (row, column of the SUB cell over the world, depth cm, x, y in EPSG:3857, water in z13 pixels)."""
    rid, name, x, y = arg
    prod = next(p for p in L.PRODUCTS if p.layer == name)
    if L._W.get("region") != rid:
        use(rid)
        L._W.update(region=rid, mos=L.Mosaic(), rule=L.InferredRule())
    r = L._W["mos"].read(x, y, prod)
    if r is None:
        return []
    b = L.block_bounds(x, y, prod.z_block)
    d = L._W["rule"].apply(r[0], b, prod.n)
    f = 1 << (prod.z_res - L.Z_RES)                             # HD pixels per z13 pixel, a side
    res, per = (b[2] - b[0]) / prod.n, prod.n // (SUB * f)
    return [(y * per + i, x * per + j, v, b[0] + (c + 0.5) * res, b[3] - (r_ + 0.5) * res, w / f ** 2)
            for i, j, v, r_, c, w in shoalest_cells(d, SUB * f)]


def thin(cells: list[tuple], lattice=None) -> list[tuple[float, float, int, int]]:
    """(x, y, depth cm, minzoom): per lattice cell its shoalest pixel, in cells with enough drawn water; coarsest first."""
    seen, out = set(), []
    for cell, mz, share in lattice or LATTICE:
        k, best, wat = cell // SUB, {}, {}
        for i, j, v, x, y, w in cells:
            c = (i // k, j // k)
            wat[c] = wat.get(c, 0) + w
            best[c] = min(best.get(c, (1 << 30,)), (v, -y, x))
        for c in sorted(best):
            v, my, x = best[c]
            if wat[c] >= share * cell ** 2 and (x, my) not in seen:
                seen.add((x, my))
                out.append((x, -my, v, mz))
    return out


def read_cells(log=print, workers: int = 4) -> list[tuple]:
    import concurrent.futures as cf
    mos = L.Mosaic()
    jobs = [(region(), p.layer, x, y) for p in L.PRODUCTS if mos.tiles[p.res] for x, y in mos.blocks(p)]
    log(f"{LAYER}: {len(jobs)} blocks")
    with cf.ProcessPoolExecutor(max(1, workers)) as ex:
        return [c for part in ex.map(_job, jobs) for c in part]


def build(log=print, workers: int = 4, cells: list[tuple] | None = None) -> dict:
    refuse_if_held()                                 # pack files: not for a held region (rules.sdb.ship)
    import geopandas as gpd
    import pyogrio
    import shapely
    from ..land import tiles as LT
    t0 = time.time()
    s = np.array(thin(cells if cells is not None else read_cells(log, workers)), float)
    g = gpd.GeoDataFrame({"depth_ft": np.floor(s[:, 2] / 30.48).astype(int), "depth_m": (s[:, 2] / 100).round(1), "mz": s[:, 3].astype(int)},
                         geometry=L._to_lonlat(shapely.points(s[:, 0], s[:, 1])), crs=4326)
    d = workdir()
    gp, out = d / f"{LAYER}.gpkg", d / f"{LAYER}.pmtiles"
    gp.unlink(missing_ok=True)
    conf = {}
    for mz in sorted(g.mz.unique()):
        name = f"sdb_spot__z{mz}"
        pyogrio.write_dataframe(g[g.mz == mz].drop(columns="mz"), gp, layer=name)
        conf[name] = {"target_name": "sdb_spot", "minzoom": int(mz), "maxzoom": ZOOMS[1]}
    LT.gdal_pmtiles(gp, out, conf, "Satellite-derived spot depths for the overview zooms", log, name=LAYER,
                    tile_cfg={**L.TILE_CFG, "minzoom": ZOOMS[0], "maxzoom": ZOOMS[1]})
    base = json.loads((L.workdir() / "manifest-part.json").read_text(encoding="utf-8"))
    src = next(x for x in base["layers"] if x["id"] == L.LAYER)["sources"]
    part = {"layers": [{"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": ZOOMS[0],
                        "maxzoom": ZOOMS[1], "bounds": LT.bounds(out), "sources": src, "vector_layers": LT.vector_layer_names(out),
                        "description": f"Satellite-derived spot depths at z{ZOOMS[0]}-{ZOOMS[1]}, feet below MLLW: the shoalest drawn "
                                       f"pixel of {L.LAYER} and {L.HD.layer} in each cell of a lattice. Decision 0032.",
                        "notes": f"{len(g)} figures. Display only; from z{ZOOMS[1] + 1} the two depth layers carry their own."}],
            "sources": [x for x in base["sources"] if x["id"] in src]}
    (d / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    rep = {"figures": {int(z): int((g.mz <= z).sum()) for z in range(ZOOMS[0], ZOOMS[1] + 1)}, "pmtiles_bytes": out.stat().st_size,
           "seconds": round(time.time() - t0, 1)}
    log(f"{LAYER}: {json.dumps(rep)}")
    return rep
