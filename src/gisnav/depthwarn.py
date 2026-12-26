"""Places where our satellite depths are least to be trusted: a tint on the map and a caution for the router (decision 0061).

    python -m gisnav.depthwarn build --region bahamas    # data/work/<region>/depth-warnings/, copied in at assemble

  depth-warnings                z10-14   source-layer depth_warnings: polygons with kind, why (one plain sentence) and src
  routing/depth-warnings.json   the same water for the router: the extra cost and the yellow dashes of its thin-margin cells

No depth changes here, and nothing opens or closes. Two kinds of place:
  - listed ones (curated/<rules.sdb.depth_warnings>): old charts or a chart's laser survey contradict our depths there;
  - the 30 m set as a second opinion (rules.sdb.second_opinion, off): where the depth we draw is over OVER_M deeper than Thomas and
    others' grid moved to our low water. Off because it failed its own test: our model has learned from that grid since
    decision 0059, so it finds too few of the depths that are wrong (docs/research/2026-12-25-bahamas-batch-second-opinion.md).
Only water where we draw our own depth, and never within OWN_M of a line the owner has run or drawn (OWN_IDS).
No tint does not mean checked: the legend says so.
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import numpy as np

from . import paths

LAYER = "depth-warnings"
SOURCE_LAYER = "depth_warnings"
ROUTE_FILE = "depth-warnings.json"
FORMAT = "gisnav-depth-warnings-v1"
Z_BLOCK, Z_PX = 9, 13                 # worked per z9 block at z13 pixels (17 m at 25 N), as sdb.layers.BASE
Z_ROUTE = 12                          # the router's cells: 4 x 4 fine cells (35 m)
N = 256 << (Z_PX - Z_BLOCK)
OVER_M, UNDER_M = 1.0, 12.0           # second opinion: ours deeper by more than this, and ours under this depth
OWN_M = 100.0
OWN_IDS = ("own-", "obs-", "ais-")    # curated/<region>-channels-owner.geojson: the owner's own lines, observations and tracks
MIN_PX = 12                           # smaller specks (0.35 ha) are neither tinted nor routed on
SIMPLIFY_M = 12.0
ZOOMS = (10, 14)
KINDS = {                             # order = the kind's number in the routing file; short: the route panel's line
    "heads": "Coral heads, not all shown, go by eye",
    "shoals": "Charted shoals our depths miss",
    "second": "A second depth set reads over 3 ft shallower",
}
LABELS = {"heads": "coral heads not all shown", "shoals": "charted shoals missing", "second": "second depth set shallower"}   # on the map
SOURCES = {
    "ho-26b": {"id": "ho-26b", "name": "US Hydrographic Office chart 26b, Bahama Banks (surveys 1836-43, corrected to 1882), scan of the "
                                       "Leventhal Map Center, Boston Public Library",
               "url": "https://iiif.digitalcommonwealth.org/iiif/2/commonwealth:d791xv33b", "licence": "no known copyright restrictions",
               "edition": "1882", "edition_date": "1882", "retrieved": "2026-12-26"},
}
ATTRIBUTION = "Depth warnings: US chart 26b (1882), NOAA ENC laser soundings"


def listed(region_id: str) -> list[dict]:
    from .sdb import settings, use
    use(region_id)
    name = settings().depth_warnings
    return json.loads((paths.REPO / "curated" / name).read_text(encoding="utf-8"))["features"] if name else []


def own_lines(region_id: str):
    """The owner's own lines grown by OWN_M, EPSG:3857; None without any."""
    import shapely
    from pyproj import Transformer
    f = paths.REPO / "curated" / f"{region_id}-channels-owner.geojson"
    if not f.exists():
        return None
    t = Transformer.from_crs(4326, 3857, always_xy=True)
    g = [shapely.geometry.shape(x["geometry"]) for x in json.loads(f.read_text(encoding="utf-8"))["features"]
         if str(x.get("id", "")).startswith(OWN_IDS) and x["geometry"]["type"] != "Point"]
    if not g:
        return None
    k = 1 / np.cos(np.radians(np.mean([x.centroid.y for x in g])))       # ground metres -> 3857 metres
    return shapely.union_all([shapely.transform(x, lambda c: np.column_stack(t.transform(c[:, 0], c[:, 1]))).buffer(OWN_M * k) for x in g])


def burn(geoms, bounds, n: int) -> np.ndarray:
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    geoms = [(g, 1) for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return np.zeros((n, n), bool)
    return rasterize(geoms, out_shape=(n, n), transform=from_bounds(*bounds, n, n), fill=0, dtype="uint8").astype(bool)


def shown_cm(mos, rule, x: int, y: int) -> np.ndarray:
    """The depth the map draws in z9 block x, y, cm below low water at z13 pixels (of the 10 m layer the shallowest of 2 x 2)."""
    from .sdb import grid
    from .sdb import layers as L
    out = np.full((N, N), np.iinfo(np.int16).max, np.int16)
    r = mos.read(x, y, L.BASE)
    if r is not None:
        d = rule.apply(r[0], L.block_bounds(x, y), N)
        out = np.where(d != grid.NODATA, d, out)
    for j in (0, 1):
        for i in (0, 1):
            r = mos.read(2 * x + i, 2 * y + j, L.HD)
            if r is None:
                continue
            d = rule.apply(r[0], L.block_bounds(2 * x + i, 2 * y + j, L.HD.z_block), L.HD.n)
            d = np.where(d != grid.NODATA, d, np.iinfo(np.int16).max).reshape(N // 2, 2, N // 2, 2).min((1, 3))
            s = (slice(j * N // 2, (j + 1) * N // 2), slice(i * N // 2, (i + 1) * N // 2))
            out[s] = np.minimum(out[s], d)
    return np.where(out == np.iinfo(np.int16).max, grid.NODATA, out).astype(np.int16)


def tile_shifts(name: str = "thomas") -> dict[str, float]:
    """Per satellite tile the outside grid's middle difference to the laser at 1-10 m (m, positive = the grid reads deeper)."""
    import joblib

    from .sdb import extra
    h = joblib.load(extra.workdir() / "heldout-20m.joblib")
    h = h[(h.y >= 1) & (h.y < 10) & h[name].notna()]
    return (h[name] - h.y).groupby(h.tile).median().astype(float).to_dict()


def second_opinion(mos, d: np.ndarray, x: int, y: int, shifts: dict, z0: dict, name: str = "thomas") -> np.ndarray:
    """The outside grid in m below our low water on the block's pixels: each pixel uses the shift of the tile whose depth is drawn there."""
    from rasterio.transform import from_bounds

    from .sdb import extra, grid
    from .sdb import layers as L
    b, src, _ = mos._touch(x, y, L.BASE)
    t = extra.raster(name, from_bounds(*b, N, N), "EPSG:3857", (N, N))
    off, best = np.full((N, N), np.nan, np.float32), np.full((N, N), np.iinfo(np.int16).max, np.int16)
    for f in src[20]:
        a = mos._band(f, b, N, 1)
        k = (a != grid.NODATA) & (a < best)
        best[k], off[k] = a[k], shifts.get(f.stem, 0.0) + z0[f.stem]
    return t - off


def _block(arg):
    """One z9 block -> {kind: bool mask of N x N}, and the counts of drawn pixels."""
    import shapely

    from .sdb import grid, settings, use
    from .sdb import layers as L
    rid, x, y, areas, own = arg
    if _W.get("region") != rid:
        use(rid)
        _W.update(region=rid, mos=L.Mosaic(), rule=L.InferredRule())
        if settings().second_opinion:
            st = grid.station_z0()
            _W.update(shifts=tile_shifts(), z0={p.stem: float(np.mean(grid.tile_z0(p.stem, 20, st))) for p, _ in _W["mos"].tiles[20]})
    b = L.block_bounds(x, y)
    bb = shapely.box(*b)
    near = {k: [g for g in gs if g.intersects(bb)] for k, gs in areas.items()}
    if not settings().second_opinion and not any(near.values()):
        return x, y, {}, 0
    d = shown_cm(_W["mos"], _W["rule"], x, y)
    wet = d > 0
    if own is not None and own.intersects(bb):
        wet &= ~burn([own.intersection(bb)], b, N)
    out = {k: burn(gs, b, N) & wet for k, gs in near.items() if gs}
    if settings().second_opinion:
        t = second_opinion(_W["mos"], d, x, y, _W["shifts"], _W["z0"])
        with np.errstate(invalid="ignore"):
            out["second"] = wet & (d < UNDER_M * 100) & (d / 100.0 - t > OVER_M)
    return x, y, {k: s for k, m in out.items() if (s := sieve(m)).any()}, int((d > 0).sum())


_W: dict = {}


def sieve(m: np.ndarray, px: int = MIN_PX) -> np.ndarray:
    from scipy import ndimage as ndi
    lab, n = ndi.label(m, np.ones((3, 3)))
    size = np.bincount(lab.ravel(), minlength=n + 1)
    keep = size >= px
    keep[0] = False
    return keep[lab]


def runs(m: np.ndarray) -> list[int]:
    """Row-major runs of a boolean array as [start, length, ...]."""
    f = np.concatenate(([False], np.asarray(m, bool).ravel(), [False]))
    e = np.flatnonzero(f[1:] != f[:-1])
    return np.column_stack((e[::2], e[1::2] - e[::2])).ravel().astype(int).tolist()


def route_tiles(masks: dict) -> dict:
    """{(x, y): z9 mask at z13} -> {"x/y" of z12: runs of the 256 x 256 cells any of whose pixels is marked}."""
    out, q = {}, 256 * 2                                                   # z13 pixels across a z12 tile
    for (x, y), m in masks.items():
        for j in range(N // q):
            for i in range(N // q):
                s = m[j * q:(j + 1) * q, i * q:(i + 1) * q]
                if s.any():
                    out[f"{x * (N // q) + i}/{y * (N // q) + j}"] = runs(s.reshape(256, 2, 256, 2).any((1, 3)))
    return out


def polygons(m: np.ndarray, bounds) -> list:
    import shapely
    from rasterio.features import shapes
    from rasterio.transform import from_bounds
    g = [shapely.geometry.shape(s) for s, v in shapes(m.astype("uint8"), mask=m, connectivity=4, transform=from_bounds(*bounds, N, N)) if v]
    return [p for p in shapely.simplify(shapely.make_valid(np.array(g, object)), SIMPLIFY_M, preserve_topology=True) if not p.is_empty]


def km2(m: np.ndarray, bounds) -> float:
    r = 6378137.0
    y = np.linspace(bounds[3], bounds[1], m.shape[0] + 1)
    lat = np.arctan(np.sinh((y[1:] + y[:-1]) / 2 / r))
    px = (bounds[2] - bounds[0]) / m.shape[1]
    return float((m.sum(1) * (px * np.cos(lat)) ** 2).sum() / 1e6)


def build(region_id: str, workers: int = 2, log=print) -> dict:
    import geopandas as gpd
    import pyogrio
    import shapely
    from joblib import Parallel, delayed
    from pyproj import Transformer

    from .marine import tiles
    from .sdb import layers as L
    from .sdb import settings, use
    t0 = time.time()
    use(region_id)
    t = Transformer.from_crs(4326, 3857, always_xy=True)
    feats, areas, about = listed(region_id), {}, {}
    for f in feats:
        g = shapely.transform(shapely.geometry.shape(f["geometry"]), lambda c: np.column_stack(t.transform(c[:, 0], c[:, 1])))
        areas.setdefault(f["properties"]["kind"], []).append(g)
        about[f["properties"]["kind"]] = f["properties"]
    about["second"] = {"why": "a second satellite depth set reads over 3 ft shallower here", "src": "thomas-gbb-sdb"}
    own = own_lines(region_id)
    jobs = [(region_id, x, y, areas, own) for x, y in L.Mosaic().blocks(L.BASE)]
    masks: dict[str, dict] = {k: {} for k in KINDS}
    drawn = 0
    for x, y, m, n in Parallel(workers, return_as="generator_unordered")(delayed(_block)(j) for j in jobs):
        drawn += n
        for k, a in m.items():
            masks[k][(x, y)] = a
    masks = {k: dict(sorted(ms.items())) for k, ms in masks.items()}       # the workers answer in any order
    rows, area = [], {}
    for k, ms in masks.items():
        if not ms:
            continue
        area[k] = round(sum(km2(m, L.block_bounds(x, y)) for (x, y), m in ms.items()), 1)
        parts = [p for (x, y), m in ms.items() for p in polygons(m, L.block_bounds(x, y))]
        u = shapely.union_all(parts, grid_size=0.01)                       # joined across the blocks
        rows += [{"kind": k, "why": about[k]["why"], "src": about[k]["src"], "geometry": g} for g in getattr(u, "geoms", [u])]
    d = paths.work(region_id, LAYER)
    for old in d.glob("*"):
        old.unlink()
    if not rows:
        log(f"  {LAYER}: nothing to mark")
        return {"km2": {}}
    g = gpd.GeoDataFrame(rows, crs=3857).to_crs(4326)
    pyogrio.write_dataframe(g, d / "tiling.gpkg", layer="w")
    pm = d / f"{LAYER}.pmtiles"
    tiles.write_pmtiles(d / "tiling.gpkg", {"w": {"target_name": SOURCE_LAYER, "minzoom": ZOOMS[0], "maxzoom": ZOOMS[1]}}, pm, name=LAYER,
                        description=ATTRIBUTION, zooms=ZOOMS)
    route = {"format": FORMAT, "z": Z_ROUTE,
             "kinds": [{"id": k, "note": KINDS[k], "tiles": route_tiles(ms)} for k, ms in masks.items() if ms]}
    (d / ROUTE_FILE).write_text(json.dumps(route, separators=(",", ":")), encoding="utf-8")
    src = sorted({r["src"] for r in rows})
    from .sdb import extra
    entries = {**SOURCES, "thomas-gbb-sdb": extra.CREDITS["thomas"]}
    part = {"layers": [{"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": ZOOMS[0], "maxzoom": ZOOMS[1],
                        "bounds": [round(float(v), 6) for v in g.total_bounds], "sources": src, "vector_layers": [SOURCE_LAYER],
                        "description": "Water where another source contradicts our satellite depths (decision 0061). A place without the tint "
                                       "is not a checked place.",
                        "notes": "; ".join(f"{KINDS[k]}: {v:,.0f} km2" for k, v in area.items())}],
            "sources": [entries[s] for s in src if s in entries]}
    (d / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    rep = {"km2": area, "polygons": len(g), "drawn_px": drawn, "tiles_bytes": pm.stat().st_size,
           "route_bytes": (d / ROUTE_FILE).stat().st_size, "second_opinion": settings().second_opinion, "seconds": round(time.time() - t0, 1)}
    (d / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  {LAYER}: " + json.dumps(rep))
    return rep


def ship(region_id: str, pack_dir: Path) -> dict | None:
    """routing/depth-warnings.json beside the layer; the manifest entry routing.warnings, or None without the layer."""
    src, dst = paths.DATA / "work" / region_id / LAYER / ROUTE_FILE, pack_dir / "routing" / ROUTE_FILE
    if not src.exists():
        dst.unlink(missing_ok=True)
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    d = json.loads(src.read_text(encoding="utf-8"))
    return {"file": f"routing/{ROUTE_FILE}", "format": d["format"], "kinds": [k["id"] for k in d["kinds"]]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.depthwarn")
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--region", default="bahamas")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args(argv)
    build(a.region, a.workers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
