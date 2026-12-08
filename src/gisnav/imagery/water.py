"""Water imagery (decision 0017): NAIP clipped to water, WebP with alpha, built block by block.

Masks:
- south-florida: the 0-20 ft shallow mask (shallow.build_mask over the whole region) plus inland water bodies;
- greater-yellowstone: inland water bodies (lakes, reservoirs, rivers mapped as areas).
Inland water bodies come from the inland-water `water` polygons (data/work/<region>/inland/inland-full.gpkg); bodies
smaller than MIN_WATER_KM2 are skipped.

A block is one z15 tile. For each block, NAIP is warped once at the region's max zoom (SF z19, GY z18; the source's
native detail), the water mask becomes the alpha channel, and the block is cut into tiles from max zoom down to z15.
z10-z14 are reduced from the stored z15 tiles at the end. Encoded tiles go to a resumable SQLite store, then into
PMTiles parts of at most PART_LIMIT bytes (split by zoom band, then by area within one zoom).

The pilot (`pilot`) runs the same block renderer on a stratified sample of blocks and reports bytes per km2 per zoom
and download bytes per km2, which the full-region estimate uses.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import io
import json
import random
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from PIL import Image
from shapely.geometry import shape
from shapely.ops import unary_union

from .. import fetch, paths
from . import gdalio, stac
from . import sizing as S
from . import tiles as T
from ..regions import setting

BLOCK_Z = 15
MINZOOM = 10
ZMAX = {"south-florida": 19, "greater-yellowstone": 18}
QUALITY = 90                  # owner 2026-11-29; q85 is the fallback (0017)
MIN_WATER_KM2 = 0.05          # provisional: set with the size estimate (0017)
PART_LIMIT = int(1.9 * 2 ** 30)
VRT_MAX_AGE_S = 20 * 60       # the anonymous SAS token expires (a 403 came after about 45 min); rebuild before
SNAP_TOL = 3.0                # decision 0024 d: opaque tiles with every channel's std under this become one flat colour


def workdir(region_id: str) -> Path:
    return S.workdir(region_id)


# ---------------------------------------------------------------- masks and footprints

def inland_water(region_id: str, min_km2: float = MIN_WATER_KM2, bbox: list[float] | None = None):
    f = paths.DATA / "work" / region_id / "inland" / "inland-full.gpkg"
    w = gpd.read_file(f, layer="water", bbox=tuple(bbox) if bbox else None, engine="pyogrio")
    w = w[w.geometry.notna()]
    km2 = w.to_crs(5070).area / 1e6
    w = w[km2 >= min_km2]
    return shapely.make_valid(unary_union(w.geometry.values)) if len(w) else shapely.Polygon()


def shallow_mask(region_id: str, bbox: list[float], depth_m: float | None = None, log=print, write: bool = False):
    """The ENC shallow-water mask (DRVAL1 < depth_m, default 20 ft) inside bbox, EPSG:4326: read from the region's
    full mask file (shallow-mask-<region>.gpkg) when it exists, else built for bbox (write=True: built for the whole
    region and saved, so the build and the packaging read the same polygons)."""
    from . import shallow as SH
    depth_m = SH.SHALLOW_M if depth_m is None else depth_m
    full = workdir(region_id) / f"shallow-mask-{region_id}.gpkg"
    if full.exists():
        sh = gpd.read_file(full, layer="shallow", bbox=tuple(bbox), engine="pyogrio").geometry
    elif write:
        from ..regions import get
        SH.build_mask(region_id, get(region_id).box.bbox, full, log, depth_m)
        sh = gpd.read_file(full, layer="shallow", bbox=tuple(bbox), engine="pyogrio").geometry
    else:
        sh = SH.build_mask(region_id, bbox, None, log, depth_m).geometry
    return shapely.make_valid(unary_union(sh.values))


def water_mask(region_id: str, bbox: list[float], min_km2: float = MIN_WATER_KM2, log=print, inland: bool = True,
               shallow_m: float | None = None):
    """Union of the region's water imagery masks inside bbox (EPSG:4326): inland water bodies (inland=True) and the
    ENC shallow mask below shallow_m metres. South Florida always adds its 20 ft mask (its own packaging, 0019);
    other regions add one only when the build asks (shallow_imagery mask enc, decision 0056)."""
    parts = [inland_water(region_id, min_km2, bbox)] if inland else []
    if shallow_m is None and region_id == "south-florida":
        shallow_m = 20 * 0.3048
    if shallow_m is not None:
        parts.append(shallow_mask(region_id, bbox, shallow_m, log))
    g = shapely.make_valid(unary_union(parts)).intersection(shapely.box(*bbox))
    return g


def naip_footprint(region_id: str, bbox: list[float]):
    """Union of the newest-year NAIP quad footprints (STAC metadata; cached per region, no token stored). Built from
    the region's NAIP item cache (cached_items), so the catalogue is crawled once for footprints and block sources."""
    cache = workdir(region_id) / f"naip-footprints-{region_id}.geojson"
    if cache.exists():
        fc = json.loads(cache.read_text(encoding="utf-8"))
        geoms = [shape(f["geometry"]) for f in fc["features"]]
    else:
        items = cached_items(region_id, paths_region_bbox(region_id), source="naip")
        if not all("year" in i and "gsd" in i for i in items):      # an item cache from before year/gsd were kept
            items = cached_items(region_id, paths_region_bbox(region_id), source="naip", refresh=True)
        fc = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"id": i["id"], "year": i["year"], "gsd": i["gsd"]},
             "geometry": i["geometry"]} for i in items]}
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(fc), encoding="utf-8")
        geoms = [shape(i["geometry"]) for i in items]
    return unary_union(geoms).intersection(shapely.box(*bbox))


def paths_region_bbox(region_id: str) -> list[float]:
    from ..regions import get
    return get(region_id).box.bbox


def to3857(g):
    return gpd.GeoSeries([g], crs=4326).to_crs(3857).iloc[0]


def blocks(geom4326, z: int = BLOCK_Z) -> list[tuple[int, int]]:
    """z-tiles whose square intersects the geometry (vectorised over the bbox's tile range)."""
    if geom4326.is_empty:
        return []
    x0, y0, x1, y1 = T.tile_range(list(geom4326.bounds), z)
    xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
    xs, ys = xs.ravel(), ys.ravel()
    boxes = shapely.box(*np.array([T.tile_lonlat_bbox(z, int(x), int(y)) for x, y in zip(xs, ys)]).T)
    shapely.prepare(geom4326)
    hit = shapely.intersects(geom4326, boxes)
    return [(int(x), int(y)) for x, y, h in zip(xs, ys, hit) if h]


# ---------------------------------------------------------------- block renderer

class Pieces:
    """The mask cut into z12 tiles (EPSG:3857), so a block clips a small piece, not the whole region's coastline."""
    Z = 12

    def __init__(self, geom3857):
        self.geom = geom3857
        self.cache: dict[tuple[int, int], object] = {}

    def at(self, x: int, y: int, z: int = BLOCK_Z):
        k = (x >> (z - self.Z), y >> (z - self.Z))
        if k not in self.cache:
            self.cache[k] = self.geom.intersection(shapely.box(*T.tile_bounds_3857(self.Z, *k)))
        return self.cache[k]


def piece(geom3857, x: int, y: int):
    return geom3857.at(x, y) if isinstance(geom3857, Pieces) else geom3857


def mask_alpha(geom3857, bounds: tuple, n: int, ss: int = 2) -> np.ndarray:
    """Anti-aliased coverage (0..255) of a polygon over an n x n pixel window (ss x supersampling)."""
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    g = geom3857.intersection(shapely.box(*bounds))
    if g.is_empty:
        return np.zeros((n, n), np.uint8)
    m = rasterize([(g, 1)], out_shape=(n * ss, n * ss), transform=from_bounds(*bounds, n * ss, n * ss), fill=0,
                  dtype="uint8", all_touched=False)
    return np.rint(m.reshape(n, ss, n, ss).mean(axis=(1, 3)) * 255).astype(np.uint8)


def warp_block(vrt: Path, x: int, y: int, z: int, out: Path, region_id: str, ovr: str | None = None,
               note: str = "", source: str = "naip") -> dict:
    """Read NAIP for z15 block (x, y) at zoom z resolution. Resampling: average when the target pixel is coarser
    than the source, bilinear otherwise. `ovr` is passed to gdalwarp -ovr (None = GDAL's AUTO choice)."""
    te = T.tile_bounds_3857(BLOCK_Z, x, y)
    r = T.res(z)
    t0 = time.time()
    extra = ["-ovr", ovr] if ovr is not None else []
    nbytes, nreq = gdalio.run("gdalwarp", [
        "-overwrite", "-q", *extra, "-t_srs", "EPSG:3857", "-te", *map(repr, te), "-tr", repr(r), repr(r),
        "-r", "bilinear" if z >= 19 else "average", "-dstalpha", "-multi", "-wo", "NUM_THREADS=4",
        "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=2", "-co", "BIGTIFF=IF_SAFER",
        str(vrt), str(out)])
    fetch.log_download(SOURCES[source]["log_id"], SOURCES[source]["label"], nbytes, "vsicurl-window", region_id,
                       note or f"water block z{BLOCK_Z}/{x}/{y} at z{z}" + (f" ovr {ovr}" if ovr else ""))
    return {"bytes": nbytes, "requests": nreq, "seconds": round(time.time() - t0, 1)}


def warp_retry(vrt, x: int, y: int, *args, **kw) -> dict:
    """warp_block; on HTTP 403 (expired SAS token) rebuild the VRT with a new token and try once more.
    `vrt` is a Vrt (one VRT for a sub-box: pilots) or a BlockSource (a small VRT per block: full builds)."""
    get = (lambda fresh: vrt.for_block(x, y, fresh)) if isinstance(vrt, BlockSource) else vrt.get
    try:
        return warp_block(get(False), x, y, *args, **kw)
    except RuntimeError as e:
        if "403" not in str(e):
            raise
        return warp_block(get(True), x, y, *args, **kw)


def render(arr: np.ndarray, x: int, y: int, zmax: int, geom3857, hi: tuple | None = None) -> dict[int, dict]:
    """RGBA block array at zmax -> {z: {(tx, ty): tile}} for z15..zmax, alpha = NAIP data x water coverage.
    hi = (zcut, narrower mask): zooms zcut..zmax are cut with the narrower mask instead (Bahamas high-res: z18-19 only
    in P1-P2, decision 0024 b); the lower zooms are still reduced from the full mask."""
    n = arr.shape[0]
    k = zmax - BLOCK_Z

    def cut(g):
        a = mask_alpha(piece(g, x, y), T.tile_bounds_3857(BLOCK_Z, x, y), n).astype(np.uint16)
        m = arr.copy()
        m[..., 3] = (m[..., 3].astype(np.uint16) * a // 255).astype(np.uint8)
        return T.cut_tiles(m, x << k, y << k)

    levels = {zmax: cut(geom3857)}
    for z in range(zmax - 1, BLOCK_Z - 1, -1):
        levels[z] = T.reduce_level(levels[z + 1])
    if hi is not None:
        zcut, g = hi
        levels[zmax] = cut(g)
        for z in range(zmax - 1, zcut - 1, -1):
            levels[z] = T.reduce_level(levels[z + 1])
    return levels


def encode(tile: np.ndarray, q: int, snap: bool = False) -> bytes:
    """WebP, alpha dropped when fully opaque. snap: a near-uniform opaque tile is stored as its quantised mean colour,
    so neighbouring flat tiles get identical bytes and PMTiles stores them once (decision 0024 d)."""
    if snap:
        from . import compact as K
        if K.is_near_uniform(tile, SNAP_TOL):
            tile = K.snap(tile)
    img = Image.fromarray(tile[..., :3] if bool((tile[..., 3] == 255).all()) else tile)
    b = io.BytesIO()
    img.save(b, "WEBP", quality=q, method=6)
    return b.getvalue()


def covered_km2(tiles: dict, z: int) -> float:
    """Water area actually carrying pixels: sum of alpha / 255 x pixel ground area."""
    return float(sum(t[..., 3].sum() / 255 / (T.TS * T.TS) * T.tile_area_km2(z, ty) for (tx, ty), t in tiles.items()))


class Vrt:
    """NAIP VRT over the newest quads of a bbox, rebuilt before the SAS token expires."""

    def __init__(self, region_id: str, bbox: list[float], name: str):
        self.region_id, self.bbox, self.name, self.made = region_id, bbox, name, 0.0
        self.path: Path | None = None
        self.meta: dict = {}
        self.lock = threading.Lock()      # build_full's worker threads share one VRT

    def get(self, fresh: bool = False) -> Path:
        with self.lock:
            if fresh or self.path is None or time.time() - self.made > VRT_MAX_AGE_S:
                self.path, self.meta = S.build_vrt(self.region_id, self.name, self.bbox, "")
                self.made = time.time()
            return self.path


def noaa_keys_items(bbox: list[float]) -> list[dict]:
    """NOAA NGS 2019 Florida Keys mosaic tiles (InPort 63292) from its tile index (data/raw/noaa-gapfill)."""
    ti = paths.DATA / "raw" / "noaa-gapfill" / "ti9213" / "tileindex_FLKeys_2019.shp"
    df = gpd.read_file(ti, engine="pyogrio").to_crs(4326)
    df = df[df.intersects(shapely.box(*bbox))]
    return [{"id": Path(u).stem, "href": u, "geometry": shapely.geometry.mapping(g)}
            for u, g in zip(df["url"], df.geometry)]


NOAA_DORIAN = "https://noaa-eri-pds.s3.amazonaws.com/"


def noaa_dorian_items(bbox: list[float]) -> list[dict]:
    """NOAA NGS Hurricane Dorian 2019 Bahamas COGs (public domain, ~25 cm, JPEG q75, EPSG:4326, 1.5' tiles named by
    their upper-left corner) from the key list cached by the Bahamas research (data/raw/noaa-ngs-storms)."""
    import re
    keys = json.loads((paths.DATA / "raw" / "noaa-ngs-storms" / "eri-dorian-bahamas-keys.json").read_text("utf-8"))
    out, w, s, e, n = [], *bbox
    for flight, ks in sorted(keys.items()):
        for k, _size in ks:
            m = re.search(r"C(\d{3})(\d{2})(\d{2})w(\d{2})(\d{2})(\d{2})n", k)
            lon = -(int(m[1]) + int(m[2]) / 60 + int(m[3]) / 3600)
            lat = int(m[4]) + int(m[5]) / 60 + int(m[6]) / 3600
            g = shapely.box(lon, lat - 0.025, lon + 0.025, lat)
            if g.intersects(shapely.box(w, s, e, n)):
                out.append({"id": Path(k).stem, "href": NOAA_DORIAN + k, "flight": flight,
                            "geometry": shapely.geometry.mapping(g)})
    return out


# Block sources (decision 0019): NAIP newest year (the main layers), NAIP 2021 and the NOAA 2019 Keys mosaic (gap-fill).
SOURCES = {
    "naip": {"fetch": lambda b: stac.latest_items(b), "token": True, "log_id": S.SOURCE,
             "label": "NAIP COG windows (Planetary Computer)", "cache": "naip-items"},
    "naip2021": {"fetch": lambda b: stac.items_year(b, 2021, "fl"), "token": True, "log_id": S.SOURCE,
                 "label": "NAIP 2021 COG windows (Planetary Computer)", "cache": "naip2021-items"},
    "noaa2019": {"fetch": noaa_keys_items, "token": False, "log_id": "noaa-ngs-2019-keys",
                 "label": "NOAA NGS 2019 Florida Keys COG windows (coastalimagery blob)", "cache": "noaa2019-items"},
    "noaa-dorian": {"fetch": noaa_dorian_items, "token": False, "log_id": "noaa-ngs-dorian-2019",
                    "label": "NOAA NGS Hurricane Dorian 2019 COG windows (noaa-eri-pds)", "cache": "noaa-dorian-items",
                    "bands": None},     # RGB + an Alpha band (unflown = 0): keep all four so warp uses the alpha
}


ITEM_KEYS = ("id", "href", "geometry", "year", "gsd")     # year and gsd (when the source gives them) feed the footprints


def cached_items(region_id: str, bbox: list[float], fetch_items=None, source: str = "naip",
                 refresh: bool = False) -> list[dict]:
    """A source's quads or tiles over bbox (id, href, geometry, year and gsd where known; no token), cached per region
    together with the bbox they were queried for. A cache from another bbox (a tiny test run) or in the old bare-list
    format is queried again."""
    cache = workdir(region_id) / f"{SOURCES[source]['cache']}-{region_id}.json"
    cur = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() and not refresh else None
    if isinstance(cur, dict) and cur.get("bbox") == list(bbox):
        return cur["items"]
    items = [{k: i[k] for k in ITEM_KEYS if k in i} for i in (fetch_items or SOURCES[source]["fetch"])(list(bbox))]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"bbox": list(bbox), "items": items}), encoding="utf-8")
    return items


class BlockSource:
    """Per-block NAIP VRTs for a whole region. A region-wide VRT (about 2,000 quads in GY) takes longer to build
    (one header read per quad) than the SAS token lives; a block needs only the 1-4 quads that touch it.
    The quad list is cached per region without a token; the token is shared and renewed every VRT_MAX_AGE_S."""

    def __init__(self, region_id: str, bbox: list[float], tmp: Path, source: str = "naip"):
        self.region_id, self.tmp, self.source = region_id, tmp, source
        self.items = cached_items(region_id, bbox, source=source)
        self.geoms = [shape(i["geometry"]) for i in self.items]
        self.tree = shapely.STRtree(self.geoms)
        self.token, self.made = None, 0.0
        self.lock = threading.Lock()

    def _token(self, fresh: bool) -> str:
        with self.lock:
            if fresh or self.token is None or time.time() - self.made > VRT_MAX_AGE_S:
                self.token, self.made = stac.sas_token(), time.time()
            return self.token

    def for_block(self, x: int, y: int, fresh: bool = False) -> Path:
        box = shapely.box(*T.tile_lonlat_bbox(BLOCK_Z, x, y))
        hit = [self.items[i] for i in self.tree.query(box, predicate="intersects")]
        if not hit:
            raise RuntimeError(f"no {self.source} tile touches block {x}/{y}")
        tok = self._token(fresh) if SOURCES[self.source]["token"] else None
        lst = self.tmp / f"{x}-{y}.txt"
        vrt = self.tmp / f"{x}-{y}.vrt"
        lst.write_text("\n".join(stac.vsi(i["href"], tok) if tok else f"/vsicurl/{i['href']}"
                                 for i in sorted(hit, key=lambda i: i["id"])), encoding="utf-8")
        try:
            bands = SOURCES[self.source].get("bands", (1, 2, 3))     # NAIP and the Keys mosaic: RGB of RGBN
            sel = [a for b in bands for a in ("-b", str(b))] if bands else []
            gdalio.run("gdalbuildvrt", ["-overwrite", "-q", *sel, "-input_file_list", str(lst), str(vrt)])
        finally:
            lst.unlink(missing_ok=True)    # holds the token
        return vrt


# ---------------------------------------------------------------- pilot

def pilot_pool(region_id: str, master: Path, tile_range: list[int], geom3857) -> dict[tuple[int, int], int]:
    """z15 tiles of a z15 master raster that carry masked pixels -> z15 WebP q90 size (texture proxy for strata)."""
    arr = S.read_rgba(master)
    x0, y0 = tile_range[:2]
    out = {}
    for (x, y), t in T.cut_tiles(arr, x0, y0).items():
        a = mask_alpha(geom3857, T.tile_bounds_3857(BLOCK_Z, x, y), T.TS).astype(np.uint16)
        t = t.copy()
        t[..., 3] = (t[..., 3].astype(np.uint16) * a // 255).astype(np.uint8)
        if t[..., 3].max():
            out[(x, y)] = len(encode(t, QUALITY))
    return out


def stratified(pool: dict, per_stratum: int, nstrata: int = 8, seed: int = 29) -> list[dict]:
    order = sorted(pool, key=lambda k: (pool[k], k))
    n = len(order)
    rng = random.Random(seed)
    out = []
    for h in range(nstrata):
        grp = order[h * n // nstrata:(h + 1) * n // nstrata]
        for k in rng.sample(grp, min(per_stratum, len(grp))):
            out.append({"x": k[0], "y": k[1], "stratum": h, "N_h": len(grp)})
    return out


def measure_block(arr: np.ndarray, x: int, y: int, zmax: int, geom3857, qs=(90, 85)) -> dict:
    lv = render(arr, x, y, zmax, geom3857)
    row = {"covered_km2": covered_km2(lv[zmax], zmax), "tiles": {z: len(t) for z, t in lv.items()}, "bytes": {}}
    for q in qs:
        row["bytes"][q] = {z: sum(len(encode(t, q)) for t in lv[z].values()) for z in lv}
    return row, lv


def pilot(region_id: str, subbox: str, per_stratum: int = 3, log=print, ovr_compare: bool = True) -> dict:
    """Stratified sample of water blocks in a sub-box: bytes/km2 per zoom at q90 and q85, download bytes/km2.

    SF also warps each block at z18 from the first NAIP overview (-ovr 0) to price the cheaper read."""
    from ..regions import get
    wd = workdir(region_id)
    reg = get(region_id)
    bbox = reg.sub_boxes[subbox].bbox
    zmax = setting(ZMAX, region_id)
    out_json = wd / f"water-pilot-{subbox}.json"
    res = S.read_json(out_json, {})
    mask = water_mask(region_id, bbox, log=log)
    foot = naip_footprint(region_id, bbox)
    g4326 = mask.intersection(foot)
    g3857 = to3857(g4326)
    shapely.prepare(g3857)
    st = S.read_json(wd / f"stageA-{subbox}.json")
    if "samples" not in res:
        pool = pilot_pool(region_id, wd / f"master-z{S.BASE_Z}-{subbox}.tif", st["tile_range_z15"], g3857)
        res = {"region": region_id, "subbox": subbox, "bbox": bbox, "zmax": zmax, "pool_blocks": len(pool),
               "mask_km2": round(float(gpd.GeoSeries([mask], crs=4326).to_crs(5070).area.iloc[0] / 1e6), 1),
               "mask_in_naip_km2": round(float(gpd.GeoSeries([g4326], crs=4326).to_crs(5070).area.iloc[0] / 1e6), 1),
               "min_water_km2": MIN_WATER_KM2, "samples": stratified(pool, per_stratum)}
        S.write_json(out_json, res)
    vrt = Vrt(region_id, bbox, f"water-{subbox}")
    tmp = wd / "water-pilot-tmp"
    tmp.mkdir(exist_ok=True)
    for i, s in enumerate(res["samples"]):
        if "read" in s.get("full", {}):
            continue
        x, y = s["x"], s["y"]
        f = tmp / f"{x}-{y}-z{zmax}.tif"
        w = warp_retry(vrt, x, y, zmax, f, region_id, note=f"water pilot {subbox} {x}/{y} z{zmax}")
        t1 = time.time()
        row, lv = measure_block(S.read_rgba(f), x, y, zmax, g3857)
        s["full"] = {"read": w, **row, "render_encode_s": round(time.time() - t1, 1)}
        if ovr_compare and zmax >= 19:
            f2 = tmp / f"{x}-{y}-z18-ovr0.tif"
            w2 = warp_retry(vrt, x, y, 18, f2, region_id, ovr="0",
                            note=f"water pilot {subbox} {x}/{y} z18 ovr0")
            row2, lv2 = measure_block(S.read_rgba(f2), x, y, 18, g3857)
            f2.unlink(missing_ok=True)
            opaque = [k for k, t in lv[18].items() if (t[..., 3] == 255).mean() > 0.9 and k in lv2[18]]
            sims = [T.ssim(lv[18][k][..., :3], lv2[18][k][..., :3]) for k in opaque[:16]]
            s["ovr0_z18"] = {"read": w2, **row2, "ssim_vs_full_mean": round(float(np.mean(sims)), 4) if sims else None,
                             "ssim_n": len(sims)}
            if i == 0 and opaque:
                k = opaque[0]
                Image.fromarray(np.concatenate([lv[18][k][..., :3], lv2[18][k][..., :3]], 1)).save(
                    wd / f"water-pilot-{subbox}-z18-full-vs-ovr0.png")
        if i == 0:
            k = max(lv[zmax], key=lambda kk: lv[zmax][kk][..., 3].mean())
            t = lv[zmax][k]
            Image.open(io.BytesIO(encode(t, 90))).save(wd / f"water-pilot-{subbox}-z{zmax}-q90.png")
            Image.open(io.BytesIO(encode(t, 85))).save(wd / f"water-pilot-{subbox}-z{zmax}-q85.png")
        S.write_json(out_json, res)
        log(f"pilot {subbox} {i + 1}/{len(res['samples'])}: block {x}/{y} {w['bytes'] / 1e6:.1f} MB read in "
            f"{w['seconds']} s, render+encode {s['full']['render_encode_s']} s, "
            f"{row['covered_km2']:.2f} km2 water, z{zmax} q90 {row['bytes'][90][zmax] / 1e6:.2f} MB")
        f.unlink(missing_ok=True)
    res["estimate"] = summarise(res)
    S.write_json(out_json, res)
    return res


def _ratio(samples: list[dict], num, den) -> tuple[float, float]:
    """Stratified ratio estimate sum_h N_h mean(num) / sum_h N_h mean(den), plus the spread of per-block ratios."""
    by: dict[int, list[dict]] = {}
    for s in samples:
        by.setdefault(s["stratum"], []).append(s)
    tn = td = 0.0
    for h, ss in by.items():
        N = ss[0]["N_h"]
        tn += N * float(np.mean([num(s) for s in ss]))
        td += N * float(np.mean([den(s) for s in ss]))
    return tn, td


def summarise(res: dict) -> dict:
    res = json.loads(json.dumps(res))     # same key types (str) for blocks measured now and blocks read back
    done = [s for s in res["samples"] if "read" in s.get("full", {})]
    if not done:
        return {}
    zmax = res["zmax"]
    est = {"blocks_measured": len(done), "per_km2": {}, "per_km2_spread": {}}
    area = lambda s: s["full"]["covered_km2"]
    for q in ("90", "85"):
        dens = {}
        for z in map(str, range(BLOCK_Z, zmax + 1)):
            tn, td = _ratio(done, lambda s: s["full"]["bytes"][q][z], area)
            dens[z] = tn / td
        est["per_km2"][f"q{q}"] = dens
        r = [s["full"]["bytes"][q][str(zmax)] / area(s) for s in done if area(s) > 0.05]
        est["per_km2_spread"][f"q{q}_z{zmax}"] = {"p10": float(np.percentile(r, 10)), "p50": float(np.median(r)),
                                                 "p90": float(np.percentile(r, 90))}
    tn, td = _ratio(done, lambda s: s["full"]["read"]["bytes"], area)
    est["download_per_km2_full"] = tn / td
    tn, td = _ratio(done, lambda s: s["full"]["read"]["seconds"], area)
    est["read_seconds_per_km2_full"] = tn / td
    tn, td = _ratio(done, lambda s: s["full"]["render_encode_s"], area)
    est["render_encode_seconds_per_km2_pilot"] = tn / td   # two qualities encoded: about 2x a one-quality build
    ov = [s for s in done if "ovr0_z18" in s]
    if ov:
        tn, td = _ratio(ov, lambda s: s["ovr0_z18"]["read"]["bytes"], area)
        est["download_per_km2_ovr0_z18"] = tn / td
        tn, td = _ratio(ov, lambda s: s["ovr0_z18"]["read"]["seconds"], area)
        est["seconds_per_km2_ovr0_z18"] = tn / td
        sims = [s["ovr0_z18"]["ssim_vs_full_mean"] for s in ov if s["ovr0_z18"]["ssim_vs_full_mean"] is not None]
        est["ovr0_z18_ssim_vs_full"] = float(np.mean(sims)) if sims else None
        for q in ("90",):
            tn, td = _ratio(ov, lambda s: s["ovr0_z18"]["bytes"][q]["18"], area)
            est["per_km2"][f"q{q}_z18_from_ovr0"] = tn / td
    # z10-z14: each level is about a quarter of the next; add the geometric tail of z15
    for k, d in est["per_km2"].items():
        if isinstance(d, dict):
            d["10-14"] = d["15"] * sum(0.25 ** i for i in range(1, 6))
    return est


# ---------------------------------------------------------------- full build

def _store(path: Path) -> sqlite3.Connection:
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE IF NOT EXISTS tiles (z INT, x INT, y INT, data BLOB, PRIMARY KEY (z, x, y))")
    c.execute("CREATE TABLE IF NOT EXISTS base (x INT, y INT, png BLOB, PRIMARY KEY (x, y))")
    c.execute("CREATE TABLE IF NOT EXISTS done (x INT, y INT, bytes INT, seconds REAL, km2 REAL, PRIMARY KEY (x, y))")
    return c


def _png(t: np.ndarray) -> bytes:
    b = io.BytesIO()
    Image.fromarray(t).save(b, "PNG", compress_level=1)
    return b.getvalue()


def _unpng(b: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(b)).convert("RGBA"))


def build_full(region_id: str, bbox: list[float], quality: int = QUALITY, zmax: int | None = None,
               min_km2: float = MIN_WATER_KM2, workers: int = 3, tag: str = "", log=print,
               max_blocks: int | None = None, ovr: str | None = None, inland: bool = True,
               sample_seed: int | None = None, source: str = "naip", geom4326=None, hi: tuple | None = None,
               snap: bool = False, pyramid_to: int | None = MINZOOM) -> dict:
    """Render every water block in bbox into the SQLite store (resumable), then pyramid and PMTiles parts.

    ovr: NAIP overview level to read ("1" = 1.2 m for a z17 cap, decision 0017 amendment); None = GDAL's choice.
    sample_seed: render the blocks in a seeded random order, so a max_blocks run is a sample of the whole region
    (budget-guard rate check) rather than its northern strip.
    source / geom4326: another block source and its own mask (gap-fill, decision 0019; the store is named by `tag`).
    hi = (zcut, mask EPSG:4326): zooms from zcut up drawn only inside that narrower mask (render); a block that does
    not touch it is read and rendered only up to zcut-1 (from the source's overviews: a z17 read is 1/16 of a z19 one).
    snap: encode with the 0024 d snap; pyramid_to: lowest zoom reduced from the z15 tiles, None for none (Bahamas
    high-res: z15-19). A block that fails (HTTP error, bad COG) is logged and skipped; a rerun retries it."""
    zmax = zmax or setting(ZMAX, region_id)
    wd = workdir(region_id)
    name = f"water-{region_id}{tag}-q{quality}"
    db = _store(wd / f"{name}.sqlite")
    if geom4326 is None:
        g4326, todo_all = plan(region_id, bbox, min_km2, inland, log)
    else:
        g4326, todo_all = geom4326, blocks(geom4326)
    g3857 = Pieces(to3857(g4326))
    hi3857 = (hi[0], Pieces(to3857(hi[1]))) if hi is not None else None
    hi_blocks = set(blocks(hi[1])) if hi is not None else set()
    done = {(x, y) for x, y in db.execute("SELECT x, y FROM done")}
    todo = [b for b in todo_all if b not in done]
    if sample_seed is not None:
        random.Random(sample_seed).shuffle(todo)
    todo = todo[:max_blocks]
    log(f"{name}: {len(todo_all)} blocks, {len(done)} done, {len(todo)} to render")
    tmp = Path(tempfile.mkdtemp(prefix="gisnav-water-", dir=wd))
    vrt = BlockSource(region_id, bbox, tmp, source)

    def one(b):
        x, y = b
        f = tmp / f"{x}-{y}.tif"
        try:
            z, h = block_zmax(b, zmax, hi3857, hi_blocks)
            w = warp_retry(vrt, x, y, z, f, region_id, ovr=ovr, source=source)
            lv = render(S.read_rgba(f), x, y, z, g3857, h)
        except Exception as e:          # noqa: BLE001 - one bad block must not stop a multi-hour build
            return b, e, None, None, None
        finally:
            f.unlink(missing_ok=True)
            (tmp / f"{x}-{y}.vrt").unlink(missing_ok=True)
        enc = {(z, tx, ty): encode(t, quality, snap) for z, tt in lv.items() for (tx, ty), t in tt.items()}
        base = {k: _png(t) for k, t in lv[BLOCK_Z].items()}
        zc = min(z, hi[0] - 1) if hi is not None else z          # water drawn with the full mask
        return b, w, enc, base, covered_km2(lv[zc], zc)

    t0 = time.time()
    failed = []
    with cf.ThreadPoolExecutor(workers) as ex:
        for i, (b, w, enc, base, km2) in enumerate(ex.map(one, todo)):
            if isinstance(w, Exception):
                failed.append(b)
                log(f"  block {b[0]}/{b[1]} failed, skipped: {str(w)[:300]}")
                continue
            db.executemany("INSERT OR REPLACE INTO tiles VALUES (?, ?, ?, ?)",
                           [(z, x, y, d) for (z, x, y), d in enc.items()])
            db.executemany("INSERT OR REPLACE INTO base VALUES (?, ?, ?)", [(x, y, p) for (x, y), p in base.items()])
            db.execute("INSERT OR REPLACE INTO done VALUES (?, ?, ?, ?, ?)", (*b, w["bytes"], w["seconds"], km2))
            db.commit()
            if i % 25 == 0:
                el = time.time() - t0
                log(f"  {i + 1}/{len(todo)} blocks, {el / 60:.1f} min, ETA {el / (i + 1) * (len(todo) - i - 1) / 3600:.1f} h")
    for leftover in tmp.iterdir():
        leftover.unlink()
    tmp.rmdir()
    remaining = len(todo_all) - db.execute("SELECT COUNT(*) FROM done").fetchone()[0]
    if remaining:
        return {"name": name, "remaining_blocks": remaining, "failed": failed}
    if pyramid_to is not None and (
            todo or not db.execute("SELECT 1 FROM tiles WHERE z = ? LIMIT 1", (BLOCK_Z - 1,)).fetchone()):
        pyramid(db, quality, log, zmin=pyramid_to, snap=snap)   # a resumed build that rendered nothing new keeps it
    return {"name": name, "remaining_blocks": 0, "db": str(wd / f"{name}.sqlite")}


def plan(region_id: str, bbox: list[float], min_km2: float = MIN_WATER_KM2, inland: bool = True, log=print):
    """(mask inside the newest NAIP footprints, EPSG:4326; the z15 blocks it touches)."""
    mask = water_mask(region_id, bbox, min_km2, log, inland=inland)
    g4326 = mask.intersection(naip_footprint(region_id, bbox))
    return g4326, blocks(g4326)


def block_zmax(b: tuple[int, int], zmax: int, hi3857, hi_blocks: set) -> tuple[int, tuple | None]:
    """(zoom to read and render block b at, the `hi` to render with): blocks outside the narrower mask stop below it."""
    if hi3857 is None:
        return zmax, None
    return (zmax, hi3857) if b in hi_blocks else (hi3857[0] - 1, None)


def pyramid(db: sqlite3.Connection, quality: int, log=print, top: int = BLOCK_Z, zmin: int = MINZOOM,
            snap: bool = False) -> None:
    """Reduce the `base` tiles (zoom `top`) to top-1 .. zmin."""
    lv = {(x, y): _unpng(p) for x, y, p in db.execute("SELECT x, y, png FROM base")}
    for z in range(top - 1, zmin - 1, -1):
        lv = T.reduce_level(lv)
        db.executemany("INSERT OR REPLACE INTO tiles VALUES (?, ?, ?, ?)",
                       [(z, x, y, encode(t, quality, snap)) for (x, y), t in lv.items()])
        db.commit()
        log(f"  pyramid z{z}: {len(lv)} tiles")


def partition(sizes: dict[int, int], counts_by_zoom_x: dict[int, dict[int, int]], limit: int = PART_LIMIT) -> list[dict]:
    """Split zoom levels into parts of at most `limit` bytes: consecutive zoom bands first; a single zoom that is
    over the limit is split into column ranges (x0..x1 at that zoom). `counts_by_zoom_x[z][x]` = bytes per column."""
    parts, cur, cur_b = [], [], 0
    for z in sorted(sizes):
        if sizes[z] > limit:
            if cur:
                parts.append({"zooms": cur, "bytes": cur_b})
                cur, cur_b = [], 0
            cols = sorted(counts_by_zoom_x[z])
            run, run_b, start = [], 0, cols[0]
            for x in cols:
                b = counts_by_zoom_x[z][x]
                if run and run_b + b > limit:
                    parts.append({"zooms": [z], "x_range": [start, run[-1]], "bytes": run_b})
                    run, run_b, start = [], 0, x
                run.append(x)
                run_b += b
            parts.append({"zooms": [z], "x_range": [start, run[-1]], "bytes": run_b})
        elif cur_b + sizes[z] > limit:
            parts.append({"zooms": cur, "bytes": cur_b})
            cur, cur_b = [z], sizes[z]
        else:
            cur.append(z)
            cur_b += sizes[z]
    if cur:
        parts.append({"zooms": cur, "bytes": cur_b})
    return parts


def write_parts(db_path: Path, layer_id: str, out_dir: Path, bbox: list[float], meta: dict,
                limit: int = PART_LIMIT, log=print, zooms: tuple[int, int] | None = None) -> list[dict]:
    """PMTiles parts from the SQLite store. One part -> `<layer_id>.pmtiles`; more -> `<layer_id>-<n>.pmtiles`.
    zooms = (lo, hi): only those zooms of the store (Bahamas NOAA: z15-17 and z18-19 as two layers)."""
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer

    db = sqlite3.connect(db_path)
    lo, hi = zooms or (0, 99)
    sizes = {z: b for z, b in db.execute("SELECT z, SUM(LENGTH(data)) FROM tiles GROUP BY z") if lo <= z <= hi}
    cols: dict[int, dict[int, int]] = {}
    for z, x, b in db.execute("SELECT z, x, SUM(LENGTH(data)) FROM tiles GROUP BY z, x"):
        if lo <= z <= hi:
            cols.setdefault(z, {})[x] = b
    parts = partition(sizes, cols, limit)
    out = []
    for n, p in enumerate(parts):
        pid = layer_id if len(parts) == 1 else f"{layer_id}-{n + 1}"
        path = out_dir / f"{pid}.pmtiles"
        zs = p["zooms"]
        q = f"SELECT z, x, y, data FROM tiles WHERE z BETWEEN {min(zs)} AND {max(zs)}"
        if "x_range" in p:
            q += f" AND x BETWEEN {p['x_range'][0]} AND {p['x_range'][1]}"
        rows = sorted(((zxy_to_tileid(z, x, y), z, x, y) for z, x, y, _ in
                       db.execute(q.replace("data", "0"))), key=lambda r: r[0])
        pb = bbox
        if "x_range" in p:
            z = zs[0]
            w = T.tile_lonlat_bbox(z, p["x_range"][0], 0)[0]
            e = T.tile_lonlat_bbox(z, p["x_range"][1], 0)[2]
            pb = [max(bbox[0], w), bbox[1], min(bbox[2], e), bbox[3]]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as f:
            wr = Writer(f)
            for tid, z, x, y in rows:
                wr.write_tile(tid, db.execute("SELECT data FROM tiles WHERE z=? AND x=? AND y=?", (z, x, y)).fetchone()[0])
            wr.finalize({
                "tile_type": TileType.WEBP, "tile_compression": Compression.NONE, "min_zoom": min(zs),
                "max_zoom": max(zs), "min_lon_e7": int(pb[0] * 1e7), "min_lat_e7": int(pb[1] * 1e7),
                "max_lon_e7": int(pb[2] * 1e7), "max_lat_e7": int(pb[3] * 1e7), "center_zoom": min(max(zs), 12),
                "center_lon_e7": int((pb[0] + pb[2]) / 2 * 1e7), "center_lat_e7": int((pb[1] + pb[3]) / 2 * 1e7),
            }, {**meta, "name": pid})
        out.append({"id": pid, "file": f"tiles/{pid}.pmtiles", "minzoom": min(zs), "maxzoom": max(zs), "bounds": pb,
                    "bytes": path.stat().st_size, "tiles": len(rows)})
        log(f"wrote {path.name}: {path.stat().st_size / 1e6:.1f} MB, {len(rows)} tiles, z{min(zs)}-{max(zs)}")
    return out


def stamp() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- packaging (pipeline step imagery.water)

# Per-region settings (decision 0017 and its owner amendment) are the parameters of the region's imagery steps,
# lake_imagery and shallow_imagery (regions.yaml pipelines, decision 0056). build_full fills the store as a detached
# job (hours, GB of NAIP reads under the budget guard); the pipeline step only packages a finished store and never
# reads NAIP. Bahamas (0021/0022/0024): two layers with their own specs, built and packaged by imagery/bahamas.py;
# write_layer reads only the mask sources from here.
STEP_ONLY = ("packager", "mask", "depth_m", "tag", "step")      # pipeline parameters that are not store settings


def builds(region_id: str) -> list[dict]:
    """The region's imagery steps, land first (lake_imagery, then shallow_imagery): parameters plus "step"."""
    from ..pipelines import has, params
    return [{**params(region_id, s), "step": s} for s in ("lake_imagery", "shallow_imagery") if has(region_id, s)]


def _builds_table() -> dict:
    from ..regions import load
    out = {}
    for rid in load():
        b = builds(rid)
        if b:
            out[rid] = {k: v for k, v in b[0].items() if k not in STEP_ONLY}
    return out


BUILDS = _builds_table()          # {region: settings of its first imagery step}: what setting(BUILDS, ...) read before


def build_settings(build: dict) -> dict:
    return {k: v for k, v in build.items() if k not in STEP_ONLY}


def build_shallow_m(build: dict) -> float | None:
    """The ENC shallow-mask depth of a build (mask enc, not inland), else None."""
    return float(build["depth_m"]) if build.get("mask") == "enc" and not build.get("inland", True) else None
ATTRIBUTION = "NAIP (USDA FSA)"


def store_path(region_id: str, quality: int = QUALITY, tag: str = "") -> Path:
    return workdir(region_id) / f"water-{region_id}{tag}-q{quality}.sqlite"


def part_file_re(layer: str):
    import re
    return re.compile(rf"^{re.escape(layer)}(-\d+)?\.pmtiles$")


def _acq_date(item_id: str) -> str | None:
    """NAIP item ids end in the acquisition date: fl_m_2408002_ne_17_030_20251115 -> 2025-11-15."""
    d = [t for t in item_id.split("_") if len(t) == 8 and t.isdigit()]
    return f"{d[0][:4]}-{d[0][4:6]}-{d[0][6:]}" if d else None


def naip_source(features: list[dict], retrieved: str | None = None) -> dict:
    """Manifest source entry for the newest NAIP quads used (footprint-cache features: properties id, year, gsd)."""
    groups: dict[tuple[str, int], set[float]] = {}
    dates = []
    for f in features:
        p = f["properties"]
        groups.setdefault((p["id"][:2].upper(), int(p["year"])), set()).add(float(p["gsd"]))
        dates.append(_acq_date(p["id"]))
    ed = ", ".join(f"{st} {yr} ({'/'.join(f'{g:g}' for g in sorted(gs))} m)" for (st, yr), gs in
                   sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0])))
    return {"id": "naip", "name": "USDA FSA NAIP imagery (via Microsoft Planetary Computer COGs)",
            "url": "https://planetarycomputer.microsoft.com/dataset/naip",
            "licence": "Public domain (USDA FSA); no account; anonymous SAS token",
            "edition": f"NAIP {ed}", "edition_date": max(filter(None, dates), default=None),
            "retrieved": retrieved or dt.date.today().isoformat()}


def _km2(g) -> float:
    return 0.0 if g.is_empty else round(float(gpd.GeoSeries([g], crs=4326).to_crs(5070).area.iloc[0] / 1e6), 1)


def write_layer(region_id: str, db_path: Path, out_dir: Path, part_json: Path, bounds: list[float], source: dict,
                covered_km2: float, gap_km2: float, log=print, limit: int = PART_LIMIT,
                spec: dict | None = None, build: dict | None = None) -> list[dict]:
    """PMTiles parts of a finished store -> out_dir, and their layers + their source -> the imagery manifest part.
    Replaces earlier parts of the same layer (and the SF Biscayne demo `imagery-shallow`); sizing layers are kept.

    spec (SF layers, decision 0019): {layer, head, attribution, notes, sources?, zooms?}; the layer cites source["id"], the
    ids of spec["sources"] (more source entries, also written) and the region's mask sources. Without spec: the
    region's NAIP layer from BUILDS, or from `build` (one of builds(region_id)) when given."""
    cfg = build_settings(build) if build else setting(BUILDS, region_id)
    if spec is None:
        spec = {"layer": cfg["layer"], "head": f"NAIP imagery over {cfg['what']}", "attribution": ATTRIBUTION,
                "notes": f"{covered_km2:g} km2 of water imaged; {gap_km2:g} km2 of the water mask lies outside the "
                         f"newest NAIP quads and has no imagery" + (f"; {cfg['note']}" if cfg.get("note") else "")}
    lid, rx = spec["layer"], part_file_re(spec["layer"])
    for f in out_dir.glob(f"{lid}*.pmtiles"):
        if rx.match(f.name):
            f.unlink()
    meta = {"attribution": spec["attribution"], "description": spec["head"]}
    extra = spec.get("sources", [])
    parts = write_parts(db_path, lid, out_dir, bounds, meta, limit=limit, log=log, zooms=spec.get("zooms"))
    layers = []
    for n, p in enumerate(parts, 1):
        desc = (f"{spec['head']}, WebP q{QUALITY} with alpha outside the water, "
                f"z{p['minzoom']}-{p['maxzoom']}" + (f" (part {n} of {len(parts)})" if len(parts) > 1 else "") + ".")
        layers.append({"id": p["id"], "file": p["file"], "kind": "raster", "encoding": "webp",
                       "minzoom": p["minzoom"], "maxzoom": p["maxzoom"], "bounds": p["bounds"],
                       "sources": [source["id"], *(s["id"] for s in extra), *cfg["mask_sources"]],
                       "optional": True, "description": desc,
                       "notes": spec["notes"]})
    cur = S.read_json(part_json, {"layers": [], "sources": []})
    cur["layers"] = [l for l in cur["layers"] if not rx.match(f"{l['id']}.pmtiles")] + layers
    for s in (source, *extra):
        set_source(cur, s)
    S.write_json(part_json, cur)
    return layers


def set_source(part: dict, source: dict) -> None:
    """Put `source` into a manifest part, keeping the old `retrieved` date when nothing else changed (a rewrite on a
    later day would otherwise change the sources and bump the pack version with no data change)."""
    old = next((s for s in part.get("sources", []) if s["id"] == source["id"]), None)
    strip = lambda s: {k: v for k, v in s.items() if k != "retrieved"}      # noqa: E731
    if old and old.get("retrieved") and strip(old) == strip(source):
        source = {**source, "retrieved": old["retrieved"]}
    part["sources"] = [s for s in part.get("sources", []) if s["id"] != source["id"]] + [source]


def package(region_id: str, bbox: list[float], log=print, quality: int = QUALITY,
            build: dict | None = None) -> list[dict] | None:
    """The imagery.water step: check the store is complete, then write_layer into the pack. Returns None when the
    pack's parts are already newer than the store. build: one of builds(region_id) (its store is named by its tag);
    None = the region's first imagery step (BUILDS)."""
    cfg = build_settings(build) if build else setting(BUILDS, region_id)
    db_path = store_path(region_id, quality, (build or {}).get("tag", ""))
    out_dir = paths.pack(region_id) / "tiles"
    part_json = paths.work(region_id, "imagery") / "manifest-part.json"
    if not db_path.exists():
        raise RuntimeError(f"{db_path} missing: run build_full for {region_id} first (detached job, budget guard)")
    if parts_current(out_dir, part_json, cfg["layer"], db_path):
        log(f"{cfg['layer']}: parts newer than {db_path.name}; nothing to do")
        return None
    mask = water_mask(region_id, bbox, cfg["min_km2"], log, inland=cfg["inland"],
                      shallow_m=build_shallow_m(build) if build else None)
    foot = naip_footprint(region_id, bbox)
    covered = mask.intersection(foot)
    todo = set(blocks(covered))
    missing, has_pyramid = store_state(db_path, todo)
    if missing or not has_pyramid:
        raise RuntimeError(f"{db_path.name}: {len(missing)} of {len(todo)} blocks not rendered"
                           f"{'' if has_pyramid else ', no z10 pyramid'}; finish build_full first")
    fc = json.loads((workdir(region_id) / f"naip-footprints-{region_id}.geojson").read_text(encoding="utf-8"))
    box = shapely.box(*bbox)
    used = [f for f in fc["features"] if shape(f["geometry"]).intersects(box)]
    return write_layer(region_id, db_path, out_dir, part_json, layer_bounds(bbox, covered), naip_source(used),
                       _km2(covered), _km2(mask.difference(foot)), log, build=build)


def build_coast(region_id: str, workers: int = 6, max_blocks: int | None = None, log=print) -> dict:
    """The shallow_imagery step's store for a NAIP region (packager naip-store, mask enc; decision 0056): the ENC
    shallow mask (saved as shallow-mask-<region>.gpkg) inside the newest NAIP quads, rendered by build_full at the
    step's zmax from its NAIP overview. Detached job; resumable."""
    from ..regions import get
    b = next((b for b in builds(region_id) if b["step"] == "shallow_imagery"), None)
    if b is None or b.get("packager", "naip-store") != "naip-store" or b.get("mask") != "enc":
        raise ValueError(f"{region_id}: no shallow_imagery step with packager naip-store and mask enc")
    bbox = get(region_id).box.bbox
    mask = water_mask(region_id, bbox, b["min_km2"], log, inland=b["inland"], shallow_m=build_shallow_m(b))
    if not (workdir(region_id) / f"shallow-mask-{region_id}.gpkg").exists():
        shallow_mask(region_id, bbox, build_shallow_m(b), log, write=True)
        mask = water_mask(region_id, bbox, b["min_km2"], log, inland=b["inland"], shallow_m=build_shallow_m(b))
    g = mask.intersection(naip_footprint(region_id, bbox))
    log(f"{region_id} {b['layer']}: {_km2(g)} km2 of {b['what']} inside the NAIP quads, {len(blocks(g))} blocks")
    return build_full(region_id, bbox, zmax=b["zmax"], ovr=b.get("ovr"), geom4326=g, tag=b.get("tag", ""),
                      workers=workers, max_blocks=max_blocks, log=log)


def layer_bounds(bbox: list[float], g) -> list[float]:
    """The geometry's bounds padded by 1e-4 degrees, inside the region bbox, rounded to 5 places."""
    b = g.bounds
    return [round(max(bbox[0], b[0] - 1e-4), 5), round(max(bbox[1], b[1] - 1e-4), 5),
            round(min(bbox[2], b[2] + 1e-4), 5), round(min(bbox[3], b[3] + 1e-4), 5)]


def store_state(db_path: Path, todo: set, zmin: int | None = MINZOOM) -> tuple[set, bool]:
    """(blocks of `todo` not rendered, whether the pyramid down to zmin exists; always True for zmin None) for a store."""
    db = sqlite3.connect(db_path)
    done = {(x, y) for x, y in db.execute("SELECT x, y FROM done")}
    has_pyramid = zmin is None or bool(db.execute("SELECT 1 FROM tiles WHERE z = ? LIMIT 1", (zmin,)).fetchone())
    db.close()
    return todo - done, has_pyramid


def parts_current(out_dir: Path, part_json: Path, layer: str, db_path: Path) -> bool:
    """True when the pack holds this layer's parts, the manifest part lists them all, and they are newer than the store."""
    rx = part_file_re(layer)
    have = [f for f in out_dir.glob(f"{layer}*.pmtiles") if rx.match(f.name)]
    listed = [l for l in S.read_json(part_json, {"layers": []})["layers"] if rx.match(f"{l['id']}.pmtiles")]
    return bool(have) and len(have) == len(listed) and min(f.stat().st_mtime for f in have) > db_path.stat().st_mtime


# ---------------------------------------------------------------- full-region estimate (budget-guard checkpoint)

def mask_areas(region_id: str, thresholds=(0.01, 0.05, 0.1, 0.5, 1.0), log=print) -> dict:
    """km2 of water imagery mask inside the newest NAIP footprints: shallow (SF) and inland water per threshold."""
    from ..regions import get
    bbox = get(region_id).box.bbox
    foot = naip_footprint(region_id, bbox)
    km2 = lambda g: round(float(gpd.GeoSeries([g], crs=4326).to_crs(5070).area.iloc[0] / 1e6), 1)  # noqa: E731
    out = {"naip_items": None, "inland": {}}
    shallow = shapely.Polygon()
    if region_id == "south-florida":
        sh = gpd.read_file(workdir(region_id) / "shallow-mask-south-florida.gpkg", layer="shallow", engine="pyogrio")
        shallow = shapely.make_valid(unary_union(sh.geometry.values))
        out["shallow_km2"] = km2(shallow)
        out["shallow_in_naip_km2"] = km2(shallow.intersection(foot))
    for t in thresholds:
        lk = inland_water(region_id, t, bbox)
        lk_only = lk.difference(shallow) if not shallow.is_empty else lk      # no double count with the shallow mask
        out["inland"][str(t)] = {"km2": km2(lk_only), "in_naip_km2": km2(lk_only.intersection(foot))}
        log(f"  {region_id} inland >= {t} km2: {out['inland'][str(t)]}")
    return out


def estimate(region_id: str, subbox: str, thresholds=(0.01, 0.05, 0.1, 0.5, 1.0), log=print) -> dict:
    """Pack size, download and build time for the whole region from the pilot densities and the mask areas."""
    wd = workdir(region_id)
    pil = S.read_json(wd / f"water-pilot-{subbox}.json")
    est = pil["estimate"]
    areas = mask_areas(region_id, thresholds, log)
    zmax = pil["zmax"]
    rows = {}
    for t in map(str, thresholds):
        a = areas.get("shallow_in_naip_km2", 0.0) + areas["inland"][t]["in_naip_km2"]
        r = {"area_km2": round(a, 1)}
        for q in ("q90", "q85"):
            d = est["per_km2"][q]
            per_z = {z: d[z] * a for z in d if z != "10-14"}
            r[f"pack_bytes_{q}"] = int(sum(per_z.values()) + d["10-14"] * a)
            r[f"pack_bytes_{q}_by_zoom"] = {z: int(v) for z, v in per_z.items()}
        r["download_bytes_full_res"] = int(est["download_per_km2_full"] * a)
        r["read_hours_full_res"] = round(est["read_seconds_per_km2_full"] * a / 3600, 1)
        r["render_hours_pilot_rate_1_thread"] = round(est["render_encode_seconds_per_km2_pilot"] * a / 2 / 3600, 1)
        if "download_per_km2_ovr0_z18" in est:
            r["z18_cap_from_overview"] = {
                "download_bytes": int(est["download_per_km2_ovr0_z18"] * a),
                "pack_bytes_q90": int((sum(v for z, v in est["per_km2"]["q90"].items() if z not in ("19", "18", "10-14"))
                                       + est["per_km2"]["q90_z18_from_ovr0"] + est["per_km2"]["q90"]["10-14"]) * a)}
        rows[t] = r
    out = {"region": region_id, "zmax": zmax, "pilot": f"water-pilot-{subbox}.json", "areas": areas,
           "by_min_water_km2": rows, "made": stamp()}
    S.write_json(wd / f"water-estimate-{region_id}.json", out)
    return out
