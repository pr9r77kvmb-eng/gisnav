"""SF shallow-water imagery gap-fill (decision 0019): where NAIP 2025 has no pixels, NAIP 2021, then the NOAA NGS 2019
Florida Keys mosaic, then (later) a Sentinel-2 composite. Each source fills only what every higher one leaves, so no
area is stored twice.

Masks (EPSG:4326, cached in data/work/south-florida/imagery/gapfill-masks.gpkg, one layer per source):
  gap0      = shallow mask - NAIP 2025 footprints           (the D4 gap)
  naip2021  = gap0 n NAIP 2021 footprints
  noaa2019  = (gap0 - NAIP 2021 footprints) n Keys pixels   (pixels measured on each tile's smallest overview)
  s2        = gap0 - NAIP 2021 footprints - Keys pixels     (what Sentinel-2 must fill)
"""
from __future__ import annotations

import concurrent.futures as cf
import sqlite3
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import shape
from shapely.ops import unary_union

from . import water as W

REGION = "south-florida"
# store tag, block source, NAIP/NOAA overview to read for z17 (about 1.2 m), layer id
FILLS = {
    "naip2021": {"tag": "-naip2021", "ovr": "0"},   # 0.6 m -> ovr 0 = 1.2 m
    "noaa2019": {"tag": "-noaa2019", "ovr": "1"},   # 0.3 m -> ovr 1 = 1.2 m
}
ZMAX = 17


def masks_path():
    return W.workdir(REGION) / "gapfill-masks.gpkg"


def footprint(source: str, bbox: list[float]):
    return unary_union([shape(i["geometry"]) for i in W.cached_items(REGION, bbox, source=source)])


def pixel_cover(items: list[dict], within, level: int | None = 4, workers: int = 8, log=print):
    """Union of the non-black pixels of the tiles that touch `within`, read from overview `level` (about 10 m for
    the 0.3 m Keys tiles: a few hundred kB per tile). Tiles have no declared nodata; black (0, 0, 0) is no data."""
    import rasterio
    from rasterio.features import shapes

    hit = [i for i in items if shape(i["geometry"]).intersects(within)]

    def one(it):
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
            src = ("/vsicurl/" + it["href"]) if it["href"].startswith("http") else it["href"]
            with rasterio.open(src, **({} if level is None else {"overview_level": level})) as ds:
                a = ds.read([1, 2, 3])
                valid = (a.max(axis=0) > 0).astype(np.uint8)
                polys = [shape(g) for g, v in shapes(valid, mask=valid.astype(bool), transform=ds.transform) if v]
                g = unary_union(polys) if polys else shapely.Polygon()
                return gpd.GeoSeries([g], crs=ds.crs).to_crs(4326).iloc[0]

    with cf.ThreadPoolExecutor(workers) as ex:
        parts = list(ex.map(one, hit))
    log(f"  pixel cover: {len(hit)} tiles read at overview {level}")
    return shapely.make_valid(unary_union(parts))


def build_masks(bbox: list[float] | None = None, log=print, force: bool = False, cache_only: bool = False) -> dict:
    """The four masks above (cached). Returns {name: geometry}. cache_only: raise instead of building (packaging
    must not rebuild masks, which reads the Keys overviews and would leave the stores built from the old ones)."""
    from ..regions import get
    bbox = bbox or get(REGION).box.bbox
    out = masks_path()
    names = ("gap0", "naip2021", "noaa2019", "s2")
    if out.exists() and not force:
        return {n: gpd.read_file(out, layer=n, engine="pyogrio").geometry.iloc[0] for n in names}
    if cache_only:
        raise RuntimeError(f"{out.name} missing: the fill stores were built from masks that are gone; rebuild "
                           "the masks and every fill store (decision 0019)")
    sh = gpd.read_file(W.workdir(REGION) / "shallow-mask-south-florida.gpkg", layer="shallow", engine="pyogrio")
    shallow = shapely.make_valid(unary_union(sh.geometry.values)).intersection(shapely.box(*bbox))
    gap0 = shallow.difference(W.naip_footprint(REGION, bbox))
    f21 = footprint("naip2021", bbox)
    m21 = gap0.intersection(f21)
    gap1 = gap0.difference(f21)
    keys = pixel_cover(W.cached_items(REGION, bbox, source="noaa2019"), gap1, log=log)
    mk = gap1.intersection(keys)
    res = {"gap0": gap0, "naip2021": m21, "noaa2019": mk, "s2": gap1.difference(keys)}
    tmp = out.with_suffix(".tmp.gpkg")
    tmp.unlink(missing_ok=True)
    for n in names:
        gpd.GeoDataFrame({"km2": [W._km2(res[n])]}, geometry=[res[n]], crs=4326).to_file(
            tmp, layer=n, engine="pyogrio")
        log(f"  mask {n}: {W._km2(res[n]):,.1f} km2")
    tmp.replace(out)        # only a complete file is ever read back as the cache
    return res


NOAA_KEYS_CITATION = ("National Geodetic Survey, 2019 NOAA NGS Ortho-rectified 4-band Mosaic of Florida Keys: "
                      "Miami to Key West, FL, InPort item 63292")


def noaa_keys_source(retrieved: str | None = None) -> dict:
    import datetime as dt
    return {"id": "noaa-ngs-2019-keys", "name": "NOAA NGS 2019 Ortho-rectified 4-band Mosaic of Florida Keys "
            "(NOAA Digital Coast COGs)", "url": "https://www.fisheries.noaa.gov/inport/item/63292",
            "licence": "US Government work, public domain (17 U.S.C. 105); access constraints: none. "
                       f"Cite as: {NOAA_KEYS_CITATION}",
            "edition": "2019, 0.3 m, flown January-May 2019", "edition_date": "2019",
            "retrieved": retrieved or dt.date.today().isoformat()}


def naip_with_2021(region_bbox: list[float], m21) -> dict:
    """The `naip` source entry covering both NAIP years in the SF pack: the newest quads (main layer) and the NAIP
    2021 quads that touch the naip2021 fill mask. Item ids carry GSD and date: fl_m_2408002_ne_17_060_20211207."""
    import json
    fc = json.loads((W.workdir(REGION) / f"naip-footprints-{REGION}.geojson").read_text(encoding="utf-8"))
    box = shapely.box(*region_bbox)
    feats = [f for f in fc["features"] if shape(f["geometry"]).intersects(box)]
    for i in W.cached_items(REGION, region_bbox, source="naip2021"):
        if shape(i["geometry"]).intersects(m21):
            t = i["id"].split("_")
            feats.append({"properties": {"id": i["id"], "year": 2021, "gsd": int(t[5]) / 100}})
    return W.naip_source(feats)


AERIAL_TAGS = ("", FILLS["naip2021"]["tag"], FILLS["noaa2019"]["tag"])    # priority order: NAIP 2025, 2021, NOAA 2019
AERIAL_LAYER = "imagery-shallow"
AERIAL_TAG = "-aerial"
OLD_LAYERS = ("imagery-shallow-naip2021", "imagery-shallow-noaa2019")      # one layer per source, before amendment 1


def combine(hi: np.ndarray, lo: np.ndarray) -> np.ndarray:
    """Two RGBA tiles of the same place, `hi` from the higher-priority source. `hi` keeps its coverage; `lo` fills
    only what is left (alpha capped at 1 - hi alpha). The fill masks are disjoint polygons, so along a mask edge the
    two anti-aliased coverages add up to an opaque pixel rather than leaving a half-transparent seam."""
    ah = hi[..., 3:4].astype(np.float32) / 255
    al = np.minimum(lo[..., 3:4].astype(np.float32) / 255, 1 - ah)
    a = ah + al
    rgb = (hi[..., :3] * ah + lo[..., :3] * al) / np.maximum(a, 1e-6)
    out = np.concatenate([np.rint(rgb), np.rint(a * 255)], axis=-1)
    return np.clip(out, 0, 255).astype(np.uint8)


def merge_stores(inputs: list[Path], out: Path, quality: int = W.QUALITY, log=print, workers: int = 8) -> dict:
    """One tile store from several, in priority order: a tile only one store has is copied as stored; a tile several
    have is decoded, combined (`combine`) and encoded again. Rebuilt only when an input is newer than `out`."""
    if out.exists() and out.stat().st_mtime > max(p.stat().st_mtime for p in inputs):
        return {"db": str(out), "rebuilt": False}
    tmp = out.with_name(out.stem + ".tmp.sqlite")
    tmp.unlink(missing_ok=True)
    dst = sqlite3.connect(tmp)
    dst.execute("CREATE TABLE tiles (z INT, x INT, y INT, data BLOB, PRIMARY KEY (z, x, y))")
    srcs = [sqlite3.connect(f"file:{p}?mode=ro", uri=True) for p in inputs]
    keys = [set(c.execute("SELECT z, x, y FROM tiles")) for c in srcs]

    def get(i, k):
        return srcs[i].execute("SELECT data FROM tiles WHERE z=? AND x=? AND y=?", k).fetchone()[0]

    def mix(blobs):
        acc = W._unpng(blobs[0])
        for b in blobs[1:]:
            acc = combine(acc, W._unpng(b))
        return W.encode(acc, quality)        # WebP method 6: about 0.2 s a tile, so threads (Pillow drops the GIL)

    allk = sorted(set().union(*keys))
    have = {k: [i for i in range(len(srcs)) if k in keys[i]] for k in allk}
    single = [k for k in allk if len(have[k]) == 1]
    shared = [k for k in allk if len(have[k]) > 1]
    for n in range(0, len(single), 2000):
        dst.executemany("INSERT INTO tiles VALUES (?, ?, ?, ?)", [(*k, get(have[k][0], k)) for k in single[n:n + 2000]])
        dst.commit()
    t0 = time.time()
    with cf.ThreadPoolExecutor(workers) as ex:
        for n in range(0, len(shared), 1000):
            chunk = shared[n:n + 1000]
            blobs = [[get(i, k) for i in have[k]] for k in chunk]
            dst.executemany("INSERT INTO tiles VALUES (?, ?, ?, ?)",
                            [(*k, d) for k, d in zip(chunk, ex.map(mix, blobs))])
            dst.commit()
            log(f"  merge: {n + len(chunk)}/{len(shared)} shared tiles, {(time.time() - t0) / 60:.1f} min")
    copied, combined = len(single), len(shared)
    dst.close()
    for c in srcs:
        c.close()
    tmp.replace(out)
    log(f"  merged {len(inputs)} stores -> {out.name}: {copied} tiles copied, {combined} combined")
    return {"db": str(out), "rebuilt": True, "copied": copied, "combined": combined}


def drop_layers(out_dir: Path, part_json: Path, ids) -> None:
    """Remove layers (and their part files) from the pack and the imagery manifest part."""
    from . import sizing as S
    rxs = [W.part_file_re(i) for i in ids]
    for f in out_dir.glob("*.pmtiles"):
        if any(r.match(f.name) for r in rxs):
            f.unlink()
    cur = S.read_json(part_json, {"layers": [], "sources": []})
    cur["layers"] = [l for l in cur["layers"] if not any(r.match(f"{l['id']}.pmtiles") for r in rxs)]
    S.write_json(part_json, cur)


def _done_km2(db_path: Path) -> float:
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    v = db.execute("SELECT SUM(km2) FROM done").fetchone()[0] or 0.0
    db.close()
    return round(v, 1)


def check_store(db_path: Path, todo: set, masks_t: float | None = None) -> None:
    if not db_path.exists():
        raise RuntimeError(f"{db_path.name} missing (decision 0019)")
    if masks_t is not None and db_path.stat().st_mtime < masks_t:
        raise RuntimeError(f"{db_path.name} is older than {masks_path().name}: built from other masks; rebuild it")
    missing, has_pyramid = W.store_state(db_path, todo)
    if missing or not has_pyramid:
        raise RuntimeError(f"{db_path.name}: {len(missing)} of {len(todo)} blocks not rendered"
                           f"{'' if has_pyramid else ', no z10 pyramid'}")


def package_sf(bbox: list[float] | None = None, log=print, quality: int = W.QUALITY) -> dict:
    """The imagery.water step for SF (decision 0019, amendment 1): two layers.
    imagery-shallow: NAIP 2025, NAIP 2021 and the NOAA 2019 Keys mosaic merged in that priority order, z10-17;
    imagery-shallow-s2: the Sentinel-2 composite, z10-14 (MapLibre overzooms it; merged into a z17 layer it would
    need upsampled z15-17 tiles). Which source covers which area: docs/imagery-coverage-sf.md and the masks in
    gapfill-masks.gpkg. Raises if a store is missing, incomplete or older than the masks; never reads the network."""
    from .. import paths
    from . import s2
    from . import sizing as S
    from ..regions import get
    bbox = bbox or get(REGION).box.bbox
    out_dir = paths.pack(REGION) / "tiles"
    part_json = paths.work(REGION, "imagery") / "manifest-part.json"
    masks = build_masks(bbox, log, cache_only=True)
    masks_t = masks_path().stat().st_mtime
    cfg = W.BUILDS[REGION]
    main = W.store_path(REGION, quality)
    shallow = W.water_mask(REGION, bbox, cfg["min_km2"], log, inland=cfg["inland"])
    in25 = shallow.intersection(W.naip_footprint(REGION, bbox))
    check_store(main, set(W.blocks(in25)))
    fills = {k: W.store_path(REGION, quality, FILLS[k]["tag"]) for k in FILLS}
    for k, db_path in fills.items():
        check_store(db_path, set(W.blocks(masks[k])), masks_t)
    s2_db = s2.store_path(quality)
    check_store(s2_db, set(W.blocks(masks["s2"], s2.RENDER_Z)), masks_t)
    p = s2.plan(cache_only=True)

    drop_layers(out_dir, part_json, OLD_LAYERS)
    naip = naip_with_2021(bbox, masks["naip2021"])
    noaa = noaa_keys_source()
    merged = W.store_path(REGION, quality, AERIAL_TAG)
    res = {"merge": merge_stores([main, fills["naip2021"], fills["noaa2019"]], merged, quality, log)}
    km = {"NAIP 2025": _done_km2(main), "NAIP 2021": _done_km2(fills["naip2021"]),
          "NOAA 2019 Keys": _done_km2(fills["noaa2019"])}
    aerial_mask = in25.union(masks["naip2021"]).union(masks["noaa2019"])
    if W.parts_current(out_dir, part_json, AERIAL_LAYER, merged):
        log(f"{AERIAL_LAYER}: parts newer than {merged.name}; nothing to do")
        res["aerial"] = None
    else:
        spec = {"layer": AERIAL_LAYER,
                "head": "Aerial imagery over water under 20 ft: NAIP 2025 (0.3 m, read at 1.2 m), filled where it has "
                        "no pixels by NAIP 2021 (0.6 m, read at 1.2 m) and then by the NOAA NGS 2019 Florida Keys "
                        "mosaic (0.3 m, read at 1.2 m)",
                "attribution": f"{W.ATTRIBUTION}; NOAA National Geodetic Survey",
                "notes": "km2 imaged by source: " + ", ".join(f"{k} {v:,.1f}" for k, v in km.items())
                         + f"; the rest of the water under 20 ft ({W._km2(masks['s2']):,.1f} km2) is in "
                         "imagery-shallow-s2. Areas per source: docs/imagery-coverage-sf.md (decision 0019)",
                "sources": [noaa]}
        res["aerial"] = W.write_layer(REGION, merged, out_dir, part_json, W.layer_bounds(bbox, aerial_mask), naip,
                                      sum(km.values()), 0.0, log, spec=spec)
    if W.parts_current(out_dir, part_json, s2.LAYER, s2_db):
        log(f"{s2.LAYER}: parts newer than {s2_db.name}; nothing to do")
        res["s2"] = None
    else:
        yrs = p["years"]
        span = yrs[0] if len(yrs) == 1 else f"{yrs[0]}-{yrs[-1]}"
        spec = {"layer": s2.LAYER,
                "head": f"Satellite imagery over water under 20 ft where no aerial imagery has pixels: Sentinel-2 L2A "
                        f"median composite (10 m; per tile the median of the {s2.N_SCENES} clearest low-cloud scenes "
                        f"{span}, more where those miss part of a tile)",
                "attribution": s2.attribution(p),
                "notes": f"{_done_km2(s2_db):,.1f} km2 imaged (alpha sum, good to about 0.5 %) of a "
                         f"{W._km2(masks['s2']):,.1f} km2 mask (decision 0019)"}
        res["s2"] = W.write_layer(REGION, s2_db, out_dir, part_json, W.layer_bounds(bbox, masks["s2"]),
                                  s2.source_entry(p), 0.0, 0.0, log, spec=spec)
    cur = S.read_json(part_json, {"layers": [], "sources": []})
    W.set_source(cur, naip)      # both NAIP years, whichever write ran
    W.set_source(cur, noaa)
    S.write_json(part_json, cur)
    return res


COVERAGE = [  # (mask key, label, colour); drawn in this order
    ("naip2025", "NAIP 2025 (aerial layer)", "#2b8cbe"),
    ("naip2021", "NAIP 2021 (aerial layer)", "#7bccc4"),
    ("noaa2019", "NOAA 2019 Keys (aerial layer)", "#fdae61"),
    ("s2", "Sentinel-2 2024-2026 (satellite layer)", "#d7191c"),
]


def coverage(bbox: list[float] | None = None, log=print) -> dict:
    """Which source covers which part of the SF 0-20 ft water: {key: geometry} for COVERAGE (NAIP 2025 = the shallow
    mask inside its quad footprints; the others are the fill masks)."""
    from ..regions import get
    bbox = bbox or get(REGION).box.bbox
    cfg = W.BUILDS[REGION]
    masks = build_masks(bbox, log, cache_only=True)
    shallow = W.water_mask(REGION, bbox, cfg["min_km2"], log, inland=cfg["inland"])
    return {"naip2025": shallow.intersection(W.naip_footprint(REGION, bbox)),
            **{k: masks[k] for k in ("naip2021", "noaa2019", "s2")}}


def coverage_map(out_png: Path, log=print) -> dict:
    """PNG map of `coverage` for docs/imagery-coverage-sf.md; returns km2 per source."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    cov = coverage(log=log)
    km2 = {k: W._km2(g) for k, g in cov.items()}
    fig, ax = plt.subplots(figsize=(9, 9), dpi=110)
    for k, label, colour in COVERAGE:
        gpd.GeoSeries([cov[k]], crs=4326).plot(ax=ax, color=colour, linewidth=0)
    ax.set_aspect(1 / np.cos(np.radians(25.3)))
    ax.legend(handles=[Patch(color=c, label=f"{lb}: {km2[k]:,.0f} km2") for k, lb, c in COVERAGE], loc="upper right",
              fontsize=9)
    ax.set_title("South Florida imagery over water under 20 ft: source by area (decision 0019)")
    ax.grid(color="#dddddd", linewidth=0.5)
    fig.tight_layout()
    fig.savefig(out_png)
    plt.close(fig)
    return km2


def holes(z: int = 14, bbox: list[float] | None = None, quality: int = W.QUALITY, log=print) -> dict:
    """Pixels of the 0-20 ft mask that no SF imagery layer covers, counted on the stores' zoom-z tiles: mask
    coverage >= 50 % (anti-aliased, as rendered) and alpha 0 in all four stores. The masks subtract NAIP quad
    footprints, not pixels, so no-data inside a footprint would show here (red-team finding, 2026-11-30).
    Returns km2 and the worst tiles; writes holes-z<z>.png (one pixel per hole-carrying tile) beside the stores."""
    from PIL import Image
    from ..regions import get
    from . import s2
    from . import tiles as T
    rb = get(REGION).box.bbox
    bbox = bbox or rb
    sh = gpd.read_file(W.workdir(REGION) / "shallow-mask-south-florida.gpkg", layer="shallow", engine="pyogrio")
    shallow = shapely.make_valid(unary_union(sh.geometry.values)).intersection(shapely.box(*bbox))
    tags = {"naip2025": "", **{k: v["tag"] for k, v in FILLS.items()}, "s2": s2.TAG}
    dbs = {k: sqlite3.connect(f"file:{W.store_path(REGION, quality, t)}?mode=ro", uri=True) for k, t in tags.items()}
    pieces = W.Pieces(W.to3857(shallow))
    todo = W.blocks(shallow, z)
    rows, tot_mask = [], 0.0
    for i, (x, y) in enumerate(todo):
        m = W.mask_alpha(pieces.at(x, y, z), T.tile_bounds_3857(z, x, y), T.TS) >= 128
        if not m.any():
            continue
        cov = np.zeros((T.TS, T.TS), bool)
        for db in dbs.values():
            r = db.execute("SELECT data FROM tiles WHERE z=? AND x=? AND y=?", (z, x, y)).fetchone()
            if r:
                cov |= W._unpng(r[0])[..., 3] > 0          # any format -> RGBA (an RGB WebP is fully opaque)
        px = T.tile_area_km2(z, y) / (T.TS * T.TS)
        tot_mask += m.sum() * px
        h = int((m & ~cov).sum())
        if h:
            rows.append((x, y, h * px))
        if i % 1000 == 0:
            log(f"  holes z{z}: {i}/{len(todo)} tiles")
    for db in dbs.values():
        db.close()
    km2 = sum(r[2] for r in rows)
    worst = sorted(rows, key=lambda r: -r[2])[:15]
    res = {"z": z, "mask_km2_rendered": round(tot_mask, 1), "hole_km2": round(km2, 2), "hole_tiles": len(rows),
           "worst": [{"x": x, "y": y, "km2": round(k, 3), "lonlat": [round(v, 4) for v in T.tile_lonlat_bbox(z, x, y)[:2]]}
                     for x, y, k in worst]}
    if rows:
        x0, y0 = min(r[0] for r in rows), min(r[1] for r in rows)
        im = Image.new("L", (max(r[0] for r in rows) - x0 + 1, max(r[1] for r in rows) - y0 + 1), 0)
        for x, y, k in rows:
            im.putpixel((x - x0, y - y0), 255)
        im.save(W.workdir(REGION) / f"holes-z{z}.png")
    log(f"  holes z{z}: {res['hole_km2']} km2 in {len(rows)} tiles (mask {res['mask_km2_rendered']} km2 as rendered)")
    return res


def build(source: str, workers: int = 3, max_blocks: int | None = None, sample_seed: int | None = None,
          log=print) -> dict:
    """Render one gap-fill source into its own store (resumable), z17, WebP q90 with alpha."""
    from ..regions import get
    bbox = get(REGION).box.bbox
    m = build_masks(bbox, log)[source]
    f = FILLS[source]
    return W.build_full(REGION, bbox, zmax=ZMAX, ovr=f["ovr"], inland=False, workers=workers, tag=f["tag"],
                        max_blocks=max_blocks, sample_seed=sample_seed, source=source, geom4326=m, log=log)
