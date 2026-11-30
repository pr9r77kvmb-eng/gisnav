"""Bahamas imagery layers (decisions 0021, 0022, 0024; docs/bahamas-imagery-hierarchy.md).

- imagery-s2: Sentinel-2 L2A median composite (s2.py, a Bahamas Job), z8-14, on all imagery water (priority.s2_area:
  P1-P4 plus the water outside coverage, owner ruling 2026-11-30).
- imagery-noaa (z15-17, P1-P3) and imagery-noaa-detail (z18-19, P1-P2 only, 0024 b): NOAA NGS Hurricane Dorian 2019
  (about 25 cm) inside its COG footprint, one store. Two sources so MapLibre overzooms z17 in P3 above z17 instead of
  showing Sentinel-2 there. A z15 block touching P1-P2 is read once at z19; the others at z17 (water.build_full, `hi`).
Both: WebP q90 with alpha, near-uniform opaque tiles snapped to one flat colour so PMTiles stores them once (0024 d).
One PMTiles file per source, each with its own source entry and attribution (0022); optional layers.

The stores are built as detached jobs that read the network (build_s2, build_noaa; budget guard: ask the owner before
any read over 20 GB); the pipeline step imagery.water only packages finished stores (package) and never reads.
Masks are computed once and cached (masks.gpkg) so packaging checks the stores against the masks they were built from.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import geopandas as gpd
import pyogrio
import shapely
from shapely.geometry import shape

from .. import paths
from ..regions import get
from . import s2
from . import water as W

REGION = "bahamas"
S2_JOB = s2.Job(region=REGION, name="-national")
S2_LAYER, S2_TAG, S2_ZMIN = "imagery-s2", "-s2", 8
NOAA_LAYER, NOAA_TAG, NOAA_ZMAX, NOAA_HI_Z = "imagery-noaa", "-noaa", 19, 18
NOAA_DETAIL_LAYER = "imagery-noaa-detail"
NOAA_SOURCE_ID = "noaa-ngs-dorian-2019"
NOAA_ATTRIBUTION = "Imagery: NOAA National Geodetic Survey, Hurricane Dorian Emergency Response Imagery (2019)"
GUARD_BYTES = int(20e9)            # CLAUDE.md budget guard: ask before any single download over 20 GB
MASK_KEYS = ("s2", "noaa", "noaa_hi")


def masks_path() -> Path:
    return W.workdir(REGION) / "masks.gpkg"


def noaa_footprint() -> shapely.Geometry:
    """Union of the NOAA Dorian COG boxes (1.5' tiles; the flight strips fill them only in part)."""
    items = W.cached_items(REGION, get(REGION).box.bbox, source="noaa-dorian")
    return shapely.union_all([shape(i["geometry"]) for i in items])


def masks(log=print, force: bool = False, cache_only: bool = False) -> dict:
    """{"s2": all imagery water, "noaa": P1-P3 in the NOAA footprint, "noaa_hi": P1-P2 in it}, EPSG:4326, cached."""
    from .. import priority as P
    from ..mask import _union
    p = masks_path()
    if p.exists() and not force:
        return {k: _union(list(pyogrio.read_dataframe(p, layer=k).geometry)) for k in MASK_KEYS}
    if cache_only:
        raise RuntimeError(f"{p.name} missing: build the Bahamas imagery stores first (build_s2 / build_noaa)")
    foot = noaa_footprint()
    out = {"s2": P.s2_area(),
           "noaa": _union([P.read(k) for k in ("P1", "P2", "P3")]).intersection(foot),
           "noaa_hi": _union([P.read(k) for k in ("P1", "P2")]).intersection(foot)}
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp.gpkg")
    tmp.unlink(missing_ok=True)
    for k in MASK_KEYS:
        gdf = gpd.GeoDataFrame({"key": [k]}, geometry=[shapely.make_valid(out[k])], crs=4326)
        pyogrio.write_dataframe(gdf, tmp, layer=k, geometry_type="MultiPolygon", promote_to_multi=True)
    tmp.replace(p)
    for k in MASK_KEYS:
        log(f"  mask {k}: {W._km2(out[k]):,.1f} km2")
    return out


def s2_store(quality: int = W.QUALITY) -> Path:
    return W.store_path(REGION, quality, S2_TAG)


def noaa_store(quality: int = W.QUALITY) -> Path:
    return W.store_path(REGION, quality, NOAA_TAG)


def noaa_source(retrieved: str | None = None) -> dict:
    return {"id": NOAA_SOURCE_ID,
            "name": "NOAA NGS Emergency Response Imagery, Hurricane Dorian 2019, Bahamas (NODD COGs on AWS)",
            "url": "https://noaa-eri-pds.s3.amazonaws.com/index.html#2019_Hurricane_Dorian/",
            "licence": "Public domain (US Government work, 17 U.S.C. 105); NOAA Open Data Dissemination terms. "
                       f"Credit: {NOAA_ATTRIBUTION}",
            "edition": "Six flights, 2019-09-17 to 2019-09-20, about 25 cm RGB, post-storm (Abaco and Grand Bahama "
                       "shores)",
            "edition_date": "2019-09-20", "retrieved": retrieved or W.stamp()[:10]}


# ---------------------------------------------------------------- builds (network; detached jobs, budget guard)

def build_s2(workers: int = 6, allow_over: bool = False, log=print) -> dict:
    """plan (header reads only) -> guard -> per-MGRS-tile medians -> render z14 + pyramid to z8."""
    m = masks(log)
    p = s2.plan(log, job=S2_JOB, mask=m["s2"])
    if p["bytes"] > GUARD_BYTES and not allow_over:
        raise RuntimeError(f"Sentinel-2 plan reads {p['bytes'] / 1e9:.2f} GB, over the 20 GB guard: ask the owner")
    stats = {c: s2.composite_tile(c, p["tiles"][c], workers, log, job=S2_JOB) for c in sorted(p["tiles"])}
    # reverse code order: gdalwarp draws later sources on top, so the owner tile of an overlap wins (as in SF)
    med = [s2.median_path(c, S2_JOB) for c in sorted(p["tiles"], reverse=True)]
    r = s2.render(m["s2"], med, s2_store(), log=log, zmin=S2_ZMIN, snap=True)
    return {"plan_bytes": p["bytes"], "tiles": stats, "render": r}


def build_noaa(workers: int = 3, max_blocks: int | None = None, sample_seed: int | None = None, log=print) -> dict:
    """Every z15 block of P1-P3 in the NOAA footprint, read once at z19; z18-19 kept in P1-P2 only; no pyramid
    (imagery-s2 draws z8-14)."""
    m = masks(log)
    return W.build_full(REGION, get(REGION).box.bbox, zmax=NOAA_ZMAX, tag=NOAA_TAG, source="noaa-dorian",
                        geom4326=m["noaa"], hi=(NOAA_HI_Z, m["noaa_hi"]), snap=True, pyramid_to=None,
                        workers=workers, max_blocks=max_blocks, sample_seed=sample_seed, log=log)


# ---------------------------------------------------------------- packaging (pipeline step imagery.water)

def _check(db_path: Path, todo: set, zmin: int | None) -> None:
    if not db_path.exists():
        raise RuntimeError(f"{db_path.name} missing: build it first (gisnav.imagery.bahamas, budget guard)")
    missing, ok = W.store_state(db_path, todo, zmin)
    if missing or not ok:
        raise RuntimeError(f"{db_path.name}: {len(missing)} of {len(todo)} blocks not rendered"
                           f"{'' if ok else f', no z{zmin} pyramid'}")


def _done_km2(db_path: Path) -> float:
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    v = db.execute("SELECT SUM(km2) FROM done").fetchone()[0] or 0.0
    db.close()
    return round(v, 1)


def package(log=print, quality: int = W.QUALITY) -> dict:
    """Both layers into packs/bahamas/tiles and the imagery manifest part. Raises if a store is missing or
    incomplete; a layer whose parts are newer than its store is left alone (None)."""
    bbox = get(REGION).box.bbox
    out_dir = paths.pack(REGION) / "tiles"
    part_json = paths.work(REGION, "imagery") / "manifest-part.json"
    m = masks(log, cache_only=True)
    sdb, ndb = s2_store(quality), noaa_store(quality)
    _check(sdb, set(W.blocks(m["s2"], s2.RENDER_Z)), S2_ZMIN)
    _check(ndb, set(W.blocks(m["noaa"])), None)
    res = {}
    if W.parts_current(out_dir, part_json, S2_LAYER, sdb):
        log(f"{S2_LAYER}: parts newer than {sdb.name}; nothing to do")
        res["s2"] = None
    else:
        p = s2.plan(cache_only=True, job=S2_JOB)
        yrs = p["years"]
        span = yrs[0] if len(yrs) == 1 else f"{yrs[0]}-{yrs[-1]}"
        spec = {"layer": S2_LAYER,
                "head": f"Satellite imagery over water to 18 m (GEBCO 2026): Sentinel-2 L2A median composite (10 m; "
                        f"per tile the median of the {S2_JOB.n_scenes} clearest low-cloud scenes {span}, more where "
                        "those miss part of a tile)",
                "attribution": s2.attribution(p),
                "notes": f"{_done_km2(sdb):,.1f} km2 imaged (alpha sum) of a {W._km2(m['s2']):,.1f} km2 mask: every "
                         "priority class and the water outside coverage (decisions 0020, 0021)"}
        res["s2"] = W.write_layer(REGION, sdb, out_dir, part_json, W.layer_bounds(bbox, m["s2"]), s2.source_entry(p),
                                  0.0, 0.0, log, spec=spec)
    head = "Aerial imagery over water to 18 m, Abaco and Grand Bahama: NOAA NGS Hurricane Dorian 2019 (about 25 cm, "            "post-storm)"
    for key, lid, zs, mk, what in (
            ("noaa", NOAA_LAYER, (15, NOAA_HI_Z - 1), "noaa", "priority classes P1-P3"),
            ("noaa_detail", NOAA_DETAIL_LAYER, (NOAA_HI_Z, NOAA_ZMAX), "noaa_hi", "P1-P2 only (decision 0024 b)")):
        if W.parts_current(out_dir, part_json, lid, ndb):
            log(f"{lid}: parts newer than {ndb.name}; nothing to do")
            res[key] = None
            continue
        spec = {"layer": lid, "zooms": zs, "head": f"{head}, {what}", "attribution": NOAA_ATTRIBUTION,
                "notes": f"{W._km2(m[mk]):,.1f} km2 mask (inside the COG footprint, which the flights fill only in "
                         f"part; {_done_km2(ndb):,.1f} km2 of P1-P3 water imaged); near-uniform tiles stored as one "
                         "flat colour (decision 0024)"}
        res[key] = W.write_layer(REGION, ndb, out_dir, part_json, W.layer_bounds(bbox, m[mk]), noaa_source(),
                                 0.0, 0.0, log, spec=spec)
    return res
