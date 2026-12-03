"""Hard bottom over the Bahamas banks (decision 0035): one vector layer from the Allen Coral Atlas benthic map.

  bottom-hard   z11-14 (overzoomed above)   Coral/Algae, Rock and Rubble polygons; CC BY 4.0

Every polygon of the three classes that touches the Bahamas imagery-water mask (0021; it leaves Florida and Cuba
out), whole, simplified SIMPLIFY_M. Sand and seagrass are not drawn (0035 decision 2). Display only: routing does not
read it (decision 4). The ENC check of 0035 found that what the atlas draws as hard bottom is real (charted rocks lie
next to it 12 times more often than chance) but that it misses most charted rocks and obstructions.

Source: data/work/allen-coral-atlas/benthic.gpkg, extracted from the atlas package "Northern Caribbean, Florida &
Bahamas" (0034). No network.

    python -m gisnav.bottom build      # packs/bahamas/tiles/bottom-hard.pmtiles + data/work/bahamas/bottom/
    python -m gisnav.bottom retile     # the PMTiles only, from the build's GeoPackage (compaction settings, 0041)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import paths

REGION = "bahamas"
LAYER = "bottom-hard"
SOURCE_LAYER = "bottom"
SOURCE_ID = "allen-coral-atlas-benthic"
ATLAS = paths.DATA / "work" / "allen-coral-atlas" / "benthic.gpkg"
ATLAS_LAYER = "Northern Caribbean, Florida & Bahamas"
HARD = ("Coral/Algae", "Rock", "Rubble")
SIMPLIFY_M = 3.0
ZMIN, ZMAX = 11, 14
TILE_CFG = {"minzoom": ZMIN, "maxzoom": ZMAX, "extent": 4096, "simplification": 4, "simplification_maxzoom": 2,
            "max_size": 5000000, "buffer": 8}
ATTRIBUTION = ("Bottom type: Allen Coral Atlas (2022), Benthic Map v2.0, (c) Allen Coral Atlas Partnership and "
               "Arizona State University, CC BY 4.0.")
GRID_DEG = 0.25          # the mask is cut into cells this size so the intersects test stays cheap
REACH_DEG = 0.01         # about 1 km: hard bottom just outside the 18 m mask (reef edges, shores) is kept; Cuba and
                         # Florida stay over 20 km from the mask (975 polygons, 1.8 km2, would otherwise be dropped)


def workdir() -> Path:
    p = paths.work(REGION, "bottom")
    p.mkdir(parents=True, exist_ok=True)
    return p


def select(atlas, mask4326):
    """Hard-bottom polygons of `atlas` (GeoDataFrame, EPSG:4326, column `class`) within REACH_DEG of the mask, whole,
    with the class in column `bottom` (one row per polygon)."""
    import geopandas as gpd
    import numpy as np
    import shapely
    hard = atlas[atlas["class"].isin(HARD)]
    if not len(hard):
        return hard.rename(columns={"class": "bottom"})
    x0, y0, x1, y1 = mask4326.bounds
    cells = [shapely.box(x, y, x + GRID_DEG, y + GRID_DEG)
             for x in np.arange(x0, x1, GRID_DEG) for y in np.arange(y0, y1, GRID_DEG)]
    pieces = [g.buffer(REACH_DEG, quad_segs=2) for g in (mask4326.intersection(c) for c in cells) if not g.is_empty]
    grid = gpd.GeoDataFrame(geometry=pieces, crs=4326)
    hit = gpd.sjoin(hard, grid, how="inner", predicate="intersects")
    keep = hard.loc[sorted(set(hit.index))]
    return keep.rename(columns={"class": "bottom"})[["bottom", "geometry"]]


def merge(g):
    """Join touching polygons of one class. The atlas cuts its polygons along its processing grid; drawn as outlines,
    those cuts show as long straight lines on the bank (Fresh Creek: 730 straight edges over 200 m, 38 after; the 38
    left are seams between classes, which the atlas itself made). Groups of touching polygons are found with a
    spatial index and unioned, so nothing is cut anew."""
    import geopandas as gpd
    import numpy as np
    import shapely
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    out = []
    for c in HARD:
        geoms = g.loc[g["bottom"] == c].geometry.values
        if not len(geoms):
            continue
        i, j = shapely.STRtree(geoms).query(geoms, predicate="intersects")
        n = len(geoms)
        _, lab = connected_components(coo_matrix((np.ones(len(i), bool), (i, j)), shape=(n, n)), directed=False)
        order = np.argsort(lab, kind="stable")
        cuts = np.flatnonzero(np.diff(lab[order])) + 1
        for grp in np.split(order, cuts):
            u = geoms[grp[0]] if len(grp) == 1 else shapely.union_all(geoms[grp])
            out += [(c, p) for p in shapely.get_parts(u) if p.geom_type == "Polygon"]
    return gpd.GeoDataFrame({"bottom": [c for c, _ in out]}, geometry=[p for _, p in out], crs=g.crs)


def simplify(g):
    """Simplify by SIMPLIFY_M in metres (Web Mercator, scaled to the ground at each polygon's latitude)."""
    import numpy as np
    m = g.to_crs(3857)
    lat = g.geometry.representative_point().y.to_numpy()
    tol = SIMPLIFY_M / np.cos(np.radians(lat))
    m["geometry"] = [geom.simplify(t, preserve_topology=True) for geom, t in zip(m.geometry, tol)]
    m = m[~m.geometry.is_empty]
    return m.to_crs(4326)


def source_entry() -> dict:
    return {"id": SOURCE_ID, "name": "Allen Coral Atlas, Benthic Map v2.0 (Northern Caribbean, Florida & Bahamas "
                                     "package)",
            "url": "https://allencoralatlas.org/", "licence": f"CC BY 4.0. Credit: {ATTRIBUTION}",
            "edition": "Benthic Map v2.0 (2022), classes from a 2018-2020 Planet mosaic", "edition_date": "2022",
            "retrieved": "2026-12-02"}


def layer_entry(rep: dict, bounds: list[float]) -> dict:
    km = rep["km2_by_class"]
    return {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": ZMIN,
            "maxzoom": ZMAX, "bounds": bounds, "sources": [SOURCE_ID], "vector_layers": [SOURCE_LAYER],
            "description": "Hard bottom on the banks (Allen Coral Atlas benthic map): coral/algae, rock and rubble "
                           f"polygons, every one, simplified {SIMPLIFY_M:g} m, z{ZMIN}-{ZMAX}. Display only.",
            "notes": f"{rep['polygons']:,} polygons (touching atlas polygons of one class joined): Coral/Algae {km['Coral/Algae']:,.0f} km2, Rock {km['Rock']:,.0f} "
                     f"km2, Rubble {km['Rubble']:,.0f} km2. Classes from a 2018-2020 mosaic. Against the ENC of "
                     "Bimini and Cay Sal (0035): charted rocks lie next to atlas hard bottom 12 times more often than "
                     "chance, but 85 % of charted rocks and obstructions have none within 100 m."}


def tile_cfg() -> dict:
    """TILE_CFG with the region's compaction settings (0041) applied."""
    from .imagery import compaction
    return compaction.tile_cfg(REGION, LAYER, TILE_CFG)


def write_tiles(gp: Path, log=print) -> Path:
    from .land import tiles as LT
    out = paths.pack(REGION) / "tiles" / f"{LAYER}.pmtiles"
    LT.gdal_pmtiles(gp, out, {SOURCE_LAYER: {"target_name": SOURCE_LAYER, "minzoom": ZMIN, "maxzoom": ZMAX}},
                    ATTRIBUTION, log=log, name=LAYER, tile_cfg=tile_cfg())
    return out


def retile(log=print) -> dict:
    """Rewrite the PMTiles from the last build's GeoPackage with the current tile config (compaction, 0041)."""
    gp = workdir() / "bottom-hard.gpkg"
    if not gp.exists():
        raise RuntimeError(f"{gp} missing: run python -m gisnav.bottom build")
    out = paths.pack(REGION) / "tiles" / f"{LAYER}.pmtiles"
    before = out.stat().st_size if out.exists() else None
    write_tiles(gp, log)
    rep = {"bytes_before": before, "bytes": out.stat().st_size, "tile_cfg": tile_cfg()}
    log(f"  {LAYER} retile: {json.dumps(rep)}")
    return rep


def build(log=print) -> dict:
    import pyogrio
    from .imagery import bahamas as B
    from .regions import get
    from .imagery import water as W
    t0 = time.time()
    mask = B.masks(cache_only=True)["s2"]
    where = "class IN ({})".format(", ".join(f"'{c}'" for c in HARD))
    atlas = pyogrio.read_dataframe(ATLAS, layer=ATLAS_LAYER, bbox=tuple(mask.bounds), where=where)
    log(f"  {LAYER}: {len(atlas):,} hard-bottom polygons in the mask's box, {time.time() - t0:.0f} s")
    g = select(atlas, mask)
    log(f"  {LAYER}: {len(g):,} touch the Bahamas water, {time.time() - t0:.0f} s")
    n_atlas = len(g)
    g = merge(g)
    log(f"  {LAYER}: {n_atlas:,} atlas polygons merged into {len(g):,}, {time.time() - t0:.0f} s")
    km2 = g.to_crs(6933).area / 1e6                      # equal-area
    rep = {"atlas_polygons": int(n_atlas), "polygons": int(len(g)),
           "km2_by_class": {c: round(float(km2[g["bottom"] == c].sum()), 1) for c in HARD}}
    g = simplify(g)
    gp = workdir() / "bottom-hard.gpkg"
    gp.unlink(missing_ok=True)
    pyogrio.write_dataframe(g, gp, layer=SOURCE_LAYER)
    out = write_tiles(gp, log)
    rep.update({"bytes": out.stat().st_size, "seconds": round(time.time() - t0, 1)})
    bounds = W.layer_bounds(get(REGION).box.bbox, mask)
    part = {"layers": [layer_entry(rep, bounds)], "sources": [source_entry()]}
    (workdir() / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    (workdir() / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  {LAYER}: {json.dumps(rep)}")
    return rep


def main(argv=None) -> int:
    step = (argv or sys.argv[1:] or ["build"])[0]
    if step == "build":
        build(lambda *a: print(*a, flush=True))
    elif step == "retile":
        retile(lambda *a: print(*a, flush=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
