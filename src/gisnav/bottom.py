"""Hard bottom over the Bahamas banks (decision 0035): one vector layer from the Allen Coral Atlas benthic map.

  bottom-hard   z11-14 (overzoomed above)   Coral/Algae, Rock and Rubble polygons; CC BY 4.0

Every polygon of the three classes that touches the Bahamas imagery-water mask (0021; it leaves Florida and Cuba
out), whole, simplified SIMPLIFY_M. Sand and seagrass are not drawn (0035 decision 2). The water router reads the
same polygons from a third plane of the routing raster (decision 0044; `routing` below). The ENC check of 0035
found that what the atlas draws as hard bottom is real (charted rocks lie next to it 12 times more often than
chance) but that it misses most charted rocks and obstructions.

Source: data/work/allen-coral-atlas/benthic.gpkg, extracted from the atlas package "Northern Caribbean, Florida &
Bahamas" (0034). No network.

    python -m gisnav.bottom build      # packs/bahamas/tiles/bottom-hard.pmtiles + data/work/bahamas/bottom/
    python -m gisnav.bottom retile     # the PMTiles only, from the build's GeoPackage (compaction settings, 0041)
    python -m gisnav.bottom routing    # data/work/bahamas/waterroute/depth-bottom.pmtiles (0044): the routing raster
                                       # with the hard-bottom planes; waterroute.ship() then ships it. Single coral
                                       # heads of gisnav.coralheads count as Coral/Algae where there are any (0064)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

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


OWNER_KINDS = ("coral-heads",)                # owner observations that are hard bottom (decision 0049)


def gpd_concat(a, b):
    import geopandas as gpd
    import pandas as pd
    return gpd.GeoDataFrame(pd.concat([a, b], ignore_index=True), geometry="geometry", crs=a.crs)


def owner_hard(atlas_hard, path=None):
    """The owner's coral-head areas (curated/bahamas-owner-observations.geojson, kind coral-heads) as Coral/Algae
    polygons with source owner, less what the atlas already draws as hard bottom there (the atlas's polygons stay as
    they are; the owner fills where it has none). EPSG:4326, columns bottom, source."""
    import geopandas as gpd
    import shapely
    from .depthconf import OBS
    path = OBS if path is None else path
    feats = json.loads(path.read_text(encoding="utf-8"))["features"] if path.exists() else []
    geoms = [shapely.geometry.shape(f["geometry"]) for f in feats
             if f.get("geometry") and f["properties"].get("kind") in OWNER_KINDS]
    if not geoms:
        return gpd.GeoDataFrame({"bottom": [], "source": []}, geometry=[], crs=4326)
    out = []
    for q in geoms:
        near = atlas_hard.geometry.values[atlas_hard.sindex.query(q, predicate="intersects")] if len(atlas_hard) else []
        rest = q.difference(shapely.union_all(near)) if len(near) else q
        out += [p for p in shapely.get_parts(rest) if p.geom_type == "Polygon" and not p.is_empty]
    return gpd.GeoDataFrame({"bottom": ["Coral/Algae"] * len(out), "source": ["owner"] * len(out)}, geometry=out,
                            crs=4326)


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


OWNER_SOURCE = {"id": "owner-observations", "name": "The owner's own observations (coral-head areas), decision 0049",
                "url": "curated/bahamas-owner-observations.geojson", "licence": "the owner's own work",
                "edition": "owner observations of 2026-12-03", "edition_date": "2026-12-03", "retrieved": "2026-12-03"}


def layer_entry(rep: dict, bounds: list[float]) -> dict:
    km = rep["km2_by_class"]
    own = rep.get("owner_polygons", 0)
    return {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": ZMIN,
            "maxzoom": ZMAX, "bounds": bounds, "sources": [SOURCE_ID] + (["owner-observations"] if own else []),
            "vector_layers": [SOURCE_LAYER],
            "description": "Hard bottom on the banks (Allen Coral Atlas benthic map): coral/algae, rock and rubble "
                           f"polygons, every one, simplified {SIMPLIFY_M:g} m, z{ZMIN}-{ZMAX}. Display only.",
            "notes": f"{rep['polygons']:,} polygons (touching atlas polygons of one class joined): Coral/Algae {km['Coral/Algae']:,.0f} km2, Rock {km['Rock']:,.0f} "
                     f"km2, Rubble {km['Rubble']:,.0f} km2. Classes from a 2018-2020 mosaic. Against the ENC of "
                     "Bimini and Cay Sal (0035): charted rocks lie next to atlas hard bottom 12 times more often than "
                     "chance, but 85 % of charted rocks and obstructions have none within 100 m."
                     + (f" The owner's coral-head areas (source owner, {rep.get('owner_km2', 0):g} km2) fill where the "
                        "atlas has no hard bottom (decision 0049)." if own else "")}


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
    g["source"] = "atlas"
    own = owner_hard(g)
    if len(own):
        g = gpd_concat(g, own)
        log(f"  {LAYER}: {len(own)} owner coral-head polygons added (decision 0049)")
    km2 = g.to_crs(6933).area / 1e6                      # equal-area
    rep = {"atlas_polygons": int(n_atlas), "polygons": int(len(g)), "owner_polygons": int(len(own)),
           "owner_km2": round(float(km2[g["source"] == "owner"].sum()), 2),
           "km2_by_class": {c: round(float(km2[g["bottom"] == c].sum()), 1) for c in HARD}}
    g = simplify(g)
    gp = workdir() / "bottom-hard.gpkg"
    gp.unlink(missing_ok=True)
    pyogrio.write_dataframe(g, gp, layer=SOURCE_LAYER)
    out = write_tiles(gp, log)
    rep.update({"bytes": out.stat().st_size, "seconds": round(time.time() - t0, 1)})
    bounds = W.layer_bounds(get(REGION).box.bbox, mask)
    part = {"layers": [layer_entry(rep, bounds)],
            "sources": [source_entry()] + ([OWNER_SOURCE] if rep["owner_polygons"] else [])}
    (workdir() / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    (workdir() / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  {LAYER}: {json.dumps(rep)}")
    return rep


# ---------------------------------------------------------------- routing plane (decision 0044)
# The water router reads hard bottom from extra planes of the routing raster (routing/depth.pmtiles, gisnav-depth-v1,
# waterroute.py), on the same z14 / z11 grid; a tile with no hard bottom within NEAR cells keeps its two planes.
#   z14 plane 2, one byte per cell: bits 0-2 = cells to the nearest Coral/Algae or Rock cell (0 = in one, 7 = 7 or
#        more), bit 3 = Rubble, bit 4 = Rock (with distance 0; Coral/Algae wins where both touch a cell); bits 5-7 =
#        1 + cells to the nearest marked coral head (gisnav.coralheads), 0 = none within NEAR cells. Heads are in bits
#        0-2 as well; the router asks more water at them (0064: HEAD_EXTRA_FT in viewer/waterrouting.js).
#   z11 planes 2 and 3: per 8 x 8 block, the number of fine cells in Coral/Algae or Rock (0-64), and of Rubble cells
#        not in either (0-64).
# Coral/Algae and Rock are burnt all-touched (a head smaller than a cell still marks it), Rubble by cell centre.
NEAR = 7
NONE = NEAR                                  # plane-2 value of a cell with nothing within NEAR cells
RUBBLE_BIT, ROCK_BIT = 8, 16
HEAD_SHIFT = 5
ROUTING_RASTER = "depth-bottom.pmtiles"      # data/work/bahamas/waterroute/: depth-merged.pmtiles + these planes


def _cells_to(m: np.ndarray) -> np.ndarray:
    """Cells to the nearest true cell, rounded down, at most NEAR."""
    from scipy.ndimage import distance_transform_edt
    if not m.any():
        return np.full(m.shape, NEAR, np.uint8)
    return np.minimum(np.floor(distance_transform_edt(~m) + 1e-9), NEAR).astype(np.uint8)


def fine_plane(hard: np.ndarray, rock: np.ndarray, rubble: np.ndarray, pad: int, head: np.ndarray | None = None) -> np.ndarray:
    """Plane-2 codes of the inner (n - 2 pad)^2 cells from boolean rasters padded by `pad` cells (pad >= NEAR);
    `rock` (Coral/Algae taken out) and `head` (marked coral heads) are subsets of `hard`."""
    d = _cells_to(hard)
    v = d | np.where(rubble & (d > 0), RUBBLE_BIT, 0).astype(np.uint8) \
        | np.where(rock, ROCK_BIT, 0).astype(np.uint8)
    if head is not None and head.any():
        h = _cells_to(head)
        v |= np.where(h < NEAR, (h + 1) << HEAD_SHIFT, 0).astype(np.uint8)
    s = slice(pad, hard.shape[0] - pad)
    return v[s, s]


def coarse_planes(fine: dict[tuple[int, int], np.ndarray], cx: int, cy: int) -> np.ndarray | None:
    """(2, 256, 256) uint8 for z11 tile (cx, cy) from the plane-2 arrays of its z14 tiles; None when all zero."""
    f = 2 ** (14 - 11)
    big = np.full((256 * f, 256 * f), NONE, np.uint8)
    hit = False
    for dx in range(f):
        for dy in range(f):
            t = fine.get((cx * f + dx, cy * f + dy))
            if t is not None:
                big[dy * 256:(dy + 1) * 256, dx * 256:(dx + 1) * 256] = t
                hit = True
    if not hit:
        return None
    blk = big.reshape(256, f, 256, f).transpose(0, 2, 1, 3).reshape(256, 256, f * f)
    hard = ((blk & 7) == 0).sum(axis=2)
    rub = (((blk & RUBBLE_BIT) > 0) & ((blk & 7) > 0)).sum(axis=2)
    if not hard.any() and not rub.any():
        return None
    return np.stack([hard, rub]).astype(np.uint8)


def _tile_bounds(z, x, y):
    from .waterroute import tile_bounds_m
    return tile_bounds_m(z, x, y)


def _chunk(gps: list[str], cx: int, cy: int, tiles: list[tuple[int, int]]) -> dict:
    """Plane 2 for the z14 tiles of one z11 tile (worker; reads only that tile's polygons). gps: the atlas's hard
    bottom, then the marked coral heads if there are any."""
    import pyogrio
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    import shapely
    from pyproj import Transformer
    x0, y0, x1, y1 = _tile_bounds(11, cx, cy)
    c = (x1 - x0) / 2048
    pad = NEAR + 1
    tr = Transformer.from_crs(3857, 4326, always_xy=True)
    lo = tr.transform(x0 - pad * c, y0 - pad * c)
    hi = tr.transform(x1 + pad * c, y1 + pad * c)
    g = pyogrio.read_dataframe(gps[0], bbox=(lo[0], lo[1], hi[0], hi[1]))
    n_atlas = len(g)
    for q in gps[1:]:
        g = gpd_concat(g, pyogrio.read_dataframe(q, bbox=(lo[0], lo[1], hi[0], hi[1])))
    out = {}
    if not len(g):
        return out
    g = g.to_crs(3857)
    geoms = g.geometry.values
    cls = g["bottom"].to_numpy()
    tree = shapely.STRtree(geoms)
    n = 256 + 2 * pad
    for x, y in tiles:
        bx0, by0, bx1, by1 = _tile_bounds(14, x, y)
        b = (bx0 - pad * c, by0 - pad * c, bx1 + pad * c, by1 + pad * c)
        idx = tree.query(shapely.box(*b), predicate="intersects")
        if not len(idx):
            continue
        t = from_bounds(*b, n, n)

        def burn(sel, touched):
            gg = [geoms[i] for i in idx if sel(i)]
            if not gg:
                return np.zeros((n, n), bool)
            return rasterize([(q, 1) for q in gg], out_shape=(n, n), transform=t, fill=0, all_touched=touched,
                             dtype="uint8").astype(bool)
        coral = burn(lambda i: cls[i] == "Coral/Algae", True)
        rock = burn(lambda i: cls[i] == "Rock", True) & ~coral
        rubble = burn(lambda i: cls[i] == "Rubble", False)
        p = fine_plane(coral | rock, rock, rubble, pad, burn(lambda i: i >= n_atlas, True))
        if (p != NONE).any():
            out[(x, y)] = p
    return out


def routing_build(log=print, jobs: int = -1) -> dict:
    """data/work/bahamas/waterroute/depth-bottom.pmtiles: the routing raster that would ship
    (waterroute.depth_source: depth-merged.pmtiles, or depth.pmtiles when it is newer or there is no SDB) with the
    hard-bottom planes added where there is hard bottom or rubble (decision 0044)."""
    import gzip
    from joblib import Parallel, delayed
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from pmtiles.tile import zxy_to_tileid
    from pmtiles.writer import Writer
    t0 = time.time()
    from .waterroute import depth_source
    wd = paths.work(REGION, "waterroute")
    src, _ = depth_source(REGION)
    gp = workdir() / "bottom-hard.gpkg"
    if not gp.exists() or not src.exists():
        raise RuntimeError(f"needs {gp} and {src}")
    with src.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        header, meta = rd.header(), rd.metadata()
        tiles = {k: v for k, v in all_tiles(MmapSource(fh))}
    fine_keys = [(x, y) for (z, x, y) in tiles if z == 14]
    from . import coralheads
    heads = coralheads.heads(REGION)                     # single heads seen in Sentinel-2 pictures: Coral/Algae here (0064)
    gps = [str(gp)]
    if heads is not None:
        import pyogrio
        hp = coralheads.workdir(REGION) / "heads.gpkg"
        hp.unlink(missing_ok=True)
        pyogrio.write_dataframe(heads, hp, layer=SOURCE_LAYER)
        gps.append(str(hp))
        log(f"  routing planes: {len(heads):,} single coral heads added (decision 0064)")
    chunks: dict = {}
    for x, y in fine_keys:
        chunks.setdefault((x >> 3, y >> 3), []).append((x, y))
    log(f"  routing planes: {len(fine_keys):,} z14 tiles in {len(chunks)} z11 chunks from {src.name}")
    res = Parallel(n_jobs=jobs, batch_size=1)(delayed(_chunk)(gps, cx, cy, ts) for (cx, cy), ts in chunks.items())
    planes = {k: v for r in res for k, v in r.items()}
    log(f"  routing planes: {len(planes):,} z14 tiles carry hard bottom, {time.time() - t0:.0f} s")
    blobs = {}
    for (z, x, y), data in tiles.items():
        extra = None
        if z == 14 and (x, y) in planes:
            extra = planes[(x, y)].tobytes()
        elif z == 11:
            cp = coarse_planes(planes, x, y)
            extra = cp.tobytes() if cp is not None else None
        if extra is None:
            blobs[(z, x, y)] = data
        else:
            raw = gzip.decompress(data)[:2 * 65536]
            blobs[(z, x, y)] = gzip.compress(raw + extra, compresslevel=9, mtime=0)
    out = wd / ROUTING_RASTER
    tmp = out.with_suffix(".tmp")
    meta = dict(meta)
    meta["planes"] = ["depth", "catzoc", "bottom (decision 0044, tiles with hard bottom only)"]
    meta["bottom"] = ("z14 plane 2: bits 0-2 cells to the nearest Allen Coral Atlas Coral/Algae or Rock cell (0 in "
                      "one, 7 = 7 or more), bit 3 Rubble, bit 4 Rock; z11 planes 2, 3: Coral/Algae-or-Rock and Rubble "
                      "cell counts per 8 x 8 block. " + ATTRIBUTION)
    if heads is not None:
        meta["bottom"] += (f" With {len(heads):,} single coral heads as Coral/Algae, z14 bits 5-7: 1 + cells to the nearest one, 0 none "
                           f"within {NEAR} (decision 0064). {coralheads.ATTRIBUTION}.")
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for k, data in sorted(blobs.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(*k), data)
        hd = {k: header[k] for k in ("tile_type", "tile_compression", "min_zoom", "max_zoom", "min_lon_e7",
                                     "min_lat_e7", "max_lon_e7", "max_lat_e7", "center_zoom", "center_lon_e7",
                                     "center_lat_e7")}
        w.finalize(hd, meta)
    tmp.replace(out)
    n_hard = sum(int(((p & 7) == 0).sum()) for p in planes.values())
    rep = {"source": src.name, "fine_tiles": len(fine_keys), "fine_tiles_with_bottom": len(planes),
           "coarse_tiles_with_bottom": sum(1 for (z, x, y) in blobs if z == 11 and blobs[(z, x, y)] is not tiles[(z, x, y)]),
           "hard_cells": n_hard, "coral_heads": 0 if heads is None else len(heads), "bytes_before": src.stat().st_size, "bytes": out.stat().st_size,
           "seconds": round(time.time() - t0, 1)}
    (wd / "depth-bottom-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  routing planes: {json.dumps(rep)}")
    return rep


def main(argv=None) -> int:
    step = (argv or sys.argv[1:] or ["build"])[0]
    if step == "build":
        build(lambda *a: print(*a, flush=True))
    elif step == "retile":
        retile(lambda *a: print(*a, flush=True))
    elif step == "routing":
        routing_build(lambda *a: print(*a, flush=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
