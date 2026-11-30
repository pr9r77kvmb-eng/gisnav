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

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import shape
from shapely.ops import unary_union

from . import water as W

REGION = "south-florida"
# store tag, block source, NAIP/NOAA overview to read for z17 (about 1.2 m), layer id
FILLS = {
    "naip2021": {"tag": "-naip2021", "ovr": "0", "layer": "imagery-shallow-naip2021"},   # 0.6 m -> ovr 0 = 1.2 m
    "noaa2019": {"tag": "-noaa2019", "ovr": "1", "layer": "imagery-shallow-noaa2019"},   # 0.3 m -> ovr 1 = 1.2 m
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


def layer_specs(masks: dict) -> dict:
    """Per fill: store tag, render zoom of its blocks, the manifest layer spec and its source entry (decision 0019
    item 4). Sentinel-2's years and dates come from its plan."""
    from . import s2
    p = s2.plan(cache_only=True)
    yrs = p["years"]
    span = yrs[0] if len(yrs) == 1 else f"{yrs[0]}-{yrs[-1]}"
    return {
        "naip2021": {"tag": FILLS["naip2021"]["tag"], "block_z": W.BLOCK_Z, "layer": FILLS["naip2021"]["layer"],
                     "head": "NAIP 2021 imagery (0.6 m, read at 1.2 m; flown November 2021 - January 2022) over water "
                             "under 20 ft where NAIP 2025 has no pixels",
                     "attribution": W.ATTRIBUTION},
        "noaa2019": {"tag": FILLS["noaa2019"]["tag"], "block_z": W.BLOCK_Z, "layer": FILLS["noaa2019"]["layer"],
                     "head": "NOAA NGS 2019 Florida Keys mosaic (0.3 m, read at 1.2 m; flown January-May 2019) over "
                             "water under 20 ft where NAIP 2025 and NAIP 2021 have no pixels",
                     "attribution": "NOAA National Geodetic Survey", "source": noaa_keys_source()},
        "s2": {"tag": s2.TAG, "block_z": s2.RENDER_Z, "layer": s2.LAYER,
               "head": f"Sentinel-2 L2A median composite (10 m; per tile the median of the {s2.N_SCENES} clearest "
                       f"low-cloud scenes {span}, more where those miss part of a tile) over water under 20 ft where "
                       "no aerial imagery has pixels",
               "attribution": s2.attribution(p), "source": s2.source_entry(p)},
    }


def package_fills(bbox: list[float] | None = None, log=print, quality: int = W.QUALITY) -> dict:
    """The imagery.water step for the SF gap-fill layers: each finished fill store -> its own pack layer and source.
    Raises if a store is missing or incomplete. The `naip` source entry is always rewritten to cover NAIP 2021 too
    (water.package writes it for the newest year only)."""
    from .. import paths
    from . import sizing as S
    from ..regions import get
    bbox = bbox or get(REGION).box.bbox
    out_dir = paths.pack(REGION) / "tiles"
    part_json = paths.work(REGION, "imagery") / "manifest-part.json"
    masks = build_masks(bbox, log, cache_only=True)
    masks_t = masks_path().stat().st_mtime
    specs = layer_specs(masks)
    naip = naip_with_2021(bbox, masks["naip2021"])
    res = {}
    for key, sp in specs.items():
        db_path = W.store_path(REGION, quality, sp["tag"])
        if not db_path.exists():
            raise RuntimeError(f"{db_path.name} missing: build the {key} fill first (decision 0019)")
        if db_path.stat().st_mtime < masks_t:
            raise RuntimeError(f"{db_path.name} is older than {masks_path().name}: built from other masks; rebuild it")
        if W.parts_current(out_dir, part_json, sp["layer"], db_path):
            log(f"{sp['layer']}: parts newer than {db_path.name}; nothing to do")
            res[key] = None
            continue
        m = masks[key]
        todo = set(W.blocks(m, sp["block_z"]))
        missing, has_pyramid = W.store_state(db_path, todo)
        if missing or not has_pyramid:
            raise RuntimeError(f"{db_path.name}: {len(missing)} of {len(todo)} blocks not rendered"
                               f"{'' if has_pyramid else ', no z10 pyramid'}")
        db = sqlite3.connect(db_path)
        covered = round(db.execute("SELECT SUM(km2) FROM done").fetchone()[0] or 0.0, 1)
        db.close()
        spec = {**sp, "notes": f"{covered:g} km2 imaged of a {W._km2(m):g} km2 fill mask (water under 20 ft minus "
                               "the pixels of every higher-priority source: NAIP 2025 > NAIP 2021 > NOAA 2019 Keys > "
                               "Sentinel-2; decision 0019)"}
        res[key] = W.write_layer(REGION, db_path, out_dir, part_json, W.layer_bounds(bbox, m),
                                 sp.get("source", naip), covered, 0.0, log, spec=spec)
    cur = S.read_json(part_json, {"layers": [], "sources": []})
    W.set_source(cur, naip)
    S.write_json(part_json, cur)
    return res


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
