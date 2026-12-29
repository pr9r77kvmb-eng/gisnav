"""Sentinel-2 L2A median composite for the SF shallow-water gap-fill (decision 0019 item 3): the last-resort source,
z10-z14, over the `s2` mask of gapfill.build_masks (what NAIP 2025, NAIP 2021 and the NOAA 2019 Keys mosaic leave).

Scenes: Earth Search STAC (AWS open data, no account), collection sentinel-2-l2a, since SINCE, scene cloud < MAX_CLOUD %.
Per MGRS tile, N_SCENES scenes (those whose data footprint covers the tile's share of the mask, clearest first), plus
a few more where the picks together leave part of the share without data.

Reads: only the 1024 px TCI blocks (10 m, uint8 RGB, nodata 0) and the matching 512 px SCL blocks (20 m) that touch the
tile's share of the mask. Adjacent MGRS tiles overlap; each mask area is owned by one tile (first in code order), which
chooses scenes for it (blocks near a tile edge still overlap the neighbour's on the ground). The read cost is known
before any pixel is read: the TIFF block table gives every block's compressed size (header reads only). `plan` writes that cost; the 17 GB near-miss rule (handoff 1f) is applied to it.

Composite: per pixel and band, the median of the scenes that see the pixel clear (SCL not in CLOUD_SCL); where every
scene with data is flagged, the median of all of them (SCL flags bright shallow sand and sun glint as cloud); no data
-> alpha 0. The median also damps glint and waves. Output per tile: s2/<code>-median.tif (UTM, RGBA, sparse).

Render: z12 blocks (4 x 4 z14 tiles). Each block warps all tile medians (local files) to EPSG:3857 at z14 (bilinear;
z14 is 8.7 m on the ground at 25 N, finer than the 10 m source), alpha = data x s2 mask, WebP q90; z10-z13 reduced
from the stored z14 tiles. Store water-south-florida-s2-q90.sqlite, same tables as water.build_full.

Licence: Copernicus legal notice (EU Regulation 1159/2013, arts. 7-8): free reproduction, distribution and
adaptation; modified data must carry "Contains modified Copernicus Sentinel data [Year]".
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import json
import sqlite3
import tempfile
import threading
import time
import urllib.request
import warnings
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import shape

from .. import fetch
from . import gdalio
from . import tiles as T
from . import water as W

REGION = "south-florida"
SEARCH = "https://earth-search.aws.element84.com/v1/search"
COLLECTION = "sentinel-2-l2a"
SINCE = "2024-01-01T00:00:00Z"
MAX_CLOUD = 3.0
N_SCENES = 5
FULL_COVER = 0.98             # a scene "covers" a tile's mask share when its data footprint holds this fraction of it
CLOUD_SCL = (0, 1, 3, 8, 9, 10)   # SCL: no data, saturated/defective, cloud shadow, cloud medium/high, thin cirrus
ZMAX = 14
RENDER_Z = 12
TAG = "-s2"
LAYER = "imagery-shallow-s2"
SOURCE_ID = "sentinel-2"
LIMIT_BYTES = int(7.5e9)      # owner near-miss rule: fills (9.4 GB) + Sentinel-2 must stay under 17 GB
UA = "offline-pipeline/0.1"
GDAL_ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
            "GDAL_HTTP_MAX_RETRY": "5", "GDAL_HTTP_RETRY_DELAY": "3"}


@dataclass(frozen=True)
class Job:
    """Where a composite is made. The default is the SF gap-fill (decision 0019); other regions (bahamas, decision
    0021 PROPOSED) pass their own mask to plan() and a `name` that keeps their caches apart."""
    region: str = REGION
    name: str = ""                  # cache suffix, e.g. "-exumas-pilot"
    since: str = SINCE
    max_cloud: float = MAX_CLOUD
    n_scenes: int = N_SCENES


SF = Job()


def wd(job: Job = SF) -> Path:
    return W.workdir(job.region)


def _km2(g) -> float:
    return W._km2(g)


# ---------------------------------------------------------------- scenes

def _post(body: dict) -> dict:
    req = urllib.request.Request(SEARCH, json.dumps(body).encode(), {"Content-Type": "application/json",
                                                                       "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def _get(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
        return json.load(r)


def grid_code(props: dict) -> str:
    g = props.get("grid:code")
    if g:
        return g.replace("MGRS-", "")
    return f"{props['mgrs:utm_zone']}{props['mgrs:latitude_band']}{props['mgrs:grid_square']}"


def slim(f: dict) -> dict:
    p = f["properties"]
    return {"id": f["id"], "grid": grid_code(p), "date": p["datetime"][:10], "cloud": float(p["eo:cloud_cover"]),
            "nodata_pct": float(p.get("s2:nodata_pixel_percentage", 0.0)), "baseline": p.get("s2:processing_baseline"),
            "epsg": int(p.get("proj:epsg") or f["assets"]["visual"].get("proj:epsg")),
            "tci": f["assets"]["visual"]["href"], "scl": f["assets"]["scl"]["href"], "geometry": f["geometry"]}


def dedup(items: list[dict]) -> list[dict]:
    """One item per tile and date: the newest processing (Earth Search keeps reprocessed copies, ..._0_L2A, _1_L2A)."""
    best: dict[tuple[str, str], dict] = {}
    for i in sorted(items, key=lambda i: (str(i.get("baseline") or ""), i["id"])):
        best[(i["grid"], i["date"])] = i
    return sorted(best.values(), key=lambda i: (i["grid"], i["date"]))


def search(bbox: list[float], until: str, job: Job = SF) -> list[dict]:
    body = {"collections": [COLLECTION], "bbox": bbox, "datetime": f"{job.since}/{until}", "limit": 100,
            "query": {"eo:cloud_cover": {"lt": job.max_cloud}}}
    out, d = [], _post(body)
    while True:
        out += [slim(f) for f in d["features"]]
        nxt = [l for l in d.get("links", []) if l.get("rel") == "next"]
        if not nxt or not d["features"]:
            return dedup(out)
        n = nxt[0]
        d = _post({**body, **n["body"]}) if n.get("body") else _get(n["href"])


def scenes(bbox: list[float], log=print, job: Job = SF) -> list[dict]:
    """Cached per bbox; the end date is fixed at the first search so reruns choose the same scenes."""
    cache = wd(job) / f"s2-scenes-{job.region}{job.name}.json"
    cur = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else None
    if isinstance(cur, dict) and cur.get("bbox") == list(bbox):
        return cur["items"]
    until = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
    items = search(list(bbox), until, job)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with cache.open("w", encoding="utf-8", newline="\n") as f:
        json.dump({"bbox": list(bbox), "until": until, "items": items}, f)
    log(f"  sentinel-2: {len(items)} scenes under {job.max_cloud} % cloud since {job.since[:10]}")
    return items


def choose(cands: list[dict], part, n: int = N_SCENES, extra: int = 4) -> list[dict]:
    """Scenes for one tile's mask share `part` (EPSG:4326): n picks, full-cover scenes clearest first, then the best
    partial ones (largest cover, then clearest). Then, while the picks together leave part of the share without
    data, up to `extra` more: each time the candidate that covers most of what is left (an orbit edge: 5 scenes of
    one orbit can all miss the strip only the other orbit sees)."""
    a = part.area
    for c in cands:
        c["cover"] = round(shape(c["geometry"]).intersection(part).area / a, 4) if a else 0.0
    full = sorted((c for c in cands if c["cover"] >= FULL_COVER), key=lambda c: (c["cloud"], c["date"]))
    rest = sorted((c for c in cands if 0 < c["cover"] < FULL_COVER), key=lambda c: (-c["cover"], c["cloud"]))
    out = (full + rest)[:n]
    left = part.difference(shapely.union_all([shape(c["geometry"]) for c in out])) if out else part
    pool = [c for c in cands if c not in out and c["cover"] > 0]
    for _ in range(extra):
        if left.is_empty or left.area <= 1e-9 * max(a, 1e-12) or not pool:
            break
        best = max(pool, key=lambda c: (round(shape(c["geometry"]).intersection(left).area / a, 6), -c["cloud"]))
        if shape(best["geometry"]).intersection(left).area <= 0:
            break
        out.append(best)
        pool.remove(best)
        left = left.difference(shape(best["geometry"]))
    return out


# ---------------------------------------------------------------- composite numerics

def median(stack: np.ndarray, scl: np.ndarray) -> tuple[np.ndarray, dict]:
    """stack (n, h, w, 3) uint8 TCI, scl (n, h, w) uint8 at the same grid -> (h, w, 4) RGBA uint8 and counts.

    Data: any band > 0 (TCI nodata is 0 in all bands). Clear: data and SCL not in CLOUD_SCL. Per pixel, the median
    over the clear scenes, or over the data scenes where none is clear."""
    data = stack.max(axis=3) > 0
    clear = data & ~np.isin(scl, CLOUD_SCL)
    any_clear = clear.any(axis=0)
    use = np.where(any_clear[None], clear, data)
    f = stack.astype(np.float32)
    f[~use] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)       # all-NaN pixels: no data
        med = np.nanmedian(f, axis=0)
    has = use.any(axis=0)
    out = np.zeros(stack.shape[1:3] + (4,), np.uint8)
    out[..., :3] = np.clip(np.rint(np.nan_to_num(med)), 1, 255).astype(np.uint8)
    out[..., :3][~has] = 0
    out[..., 3] = has * 255
    nuse = use.sum(axis=0)
    stats = {"data_px": int(has.sum()), "fallback_px": int((has & ~any_clear).sum()),
             "lt3_px": int((has & (nuse < 3)).sum())}
    return out, stats


# ---------------------------------------------------------------- plan (headers only)

def _open(href: str):
    import rasterio
    return rasterio.open("/vsicurl/" + href)


def tile_square(ds) -> shapely.Polygon:
    return shapely.box(*ds.bounds)


def owned_parts(mask4326, squares: dict[str, tuple[int, shapely.Polygon]]) -> dict[str, object]:
    """Each tile's share of the mask (EPSG:4326): its square minus the squares of tiles earlier in code order."""
    out, taken = {}, shapely.Polygon()
    for code in sorted(squares):
        epsg, sq = squares[code]
        sq4326 = gpd.GeoSeries([sq], crs=epsg).to_crs(4326).iloc[0]
        p = mask4326.intersection(sq4326).difference(taken)
        taken = taken.union(sq4326)
        if not p.is_empty:
            out[code] = shapely.make_valid(p)
    return out


def touched_blocks(part4326, epsg: int, transform, width: int, height: int, bs: int) -> list[tuple[int, int]]:
    """(col, row) indexes of the bs x bs blocks of a raster that touch the polygon."""
    g = gpd.GeoSeries([part4326], crs=4326).to_crs(epsg).iloc[0]
    shapely.prepare(g)
    out = []
    for r in range((height + bs - 1) // bs):
        for c in range((width + bs - 1) // bs):
            x0, y0 = transform * (c * bs, r * bs)
            x1, y1 = transform * (min(width, (c + 1) * bs), min(height, (r + 1) * bs))
            if g.intersects(shapely.box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))):
                out.append((c, r))
    return out


def block_bytes(ds, blocks: list[tuple[int, int]]) -> int:
    """Compressed bytes of these blocks from the TIFF block table (pixel-interleaved: band 1 holds all bands;
    band-interleaved: one block per band)."""
    bands = [1] if ds.interleaving is None or ds.interleaving.name == "pixel" else list(range(1, ds.count + 1))
    return sum(int(ds.get_tag_item(f"BLOCK_SIZE_{c}_{r}", "TIFF", bidx=b) or 0) for c, r in blocks for b in bands)


def plan(log=print, force: bool = False, cache_only: bool = False, job: Job = SF, mask=None) -> dict:
    """Scenes, owned mask shares, blocks and exact read bytes per tile. Cached in s2-plan-<region><name>.json.
    cache_only: raise instead of planning (packaging must not search STAC or change the scenes).
    mask: EPSG:4326 area to composite; default (SF) the gap-fill `s2` mask."""
    import rasterio
    out = wd(job) / f"s2-plan-{job.region}{job.name}.json"
    if out.exists() and not force:
        return json.loads(out.read_text(encoding="utf-8"))
    if cache_only:
        raise RuntimeError(f"{out.name} missing: build the Sentinel-2 layer first (s2.build)")
    if mask is None:
        from ..regions import get
        from . import gapfill as G
        mask = G.build_masks(get(REGION).box.bbox, log)["s2"]
    items = scenes(list(mask.bounds), log, job)
    by_tile: dict[str, list[dict]] = {}
    for i in items:
        if shape(i["geometry"]).intersects(mask):
            by_tile.setdefault(i["grid"], []).append(i)
    squares = {}
    with rasterio.Env(**GDAL_ENV):
        for code, cands in by_tile.items():
            with _open(cands[0]["tci"]) as ds:
                squares[code] = (cands[0]["epsg"], tile_square(ds))
        parts = owned_parts(mask, squares)
        res = {"region": job.region, "name": job.name, "mask_km2": _km2(mask), "since": job.since,
               "max_cloud": job.max_cloud, "n_scenes": job.n_scenes,
               "tiles": {}, "made": W.stamp()}
        for code in sorted(parts):
            part = parts[code]
            chosen = choose(by_tile[code], part, job.n_scenes)
            row = {"epsg": squares[code][0], "owned_km2": _km2(part), "candidates": len(by_tile[code]), "scenes": []}
            with _open(chosen[0]["tci"]) as ds:
                bl = touched_blocks(part, row["epsg"], ds.transform, ds.width, ds.height, ds.block_shapes[0][0])
            row["blocks"] = bl
            for s in chosen:
                with _open(s["tci"]) as t, _open(s["scl"]) as c:
                    b = block_bytes(t, bl) + block_bytes(c, bl)
                row["scenes"].append({k: s[k] for k in ("id", "date", "cloud", "cover", "tci", "scl")} | {"bytes": b})
            row["bytes"] = sum(s["bytes"] for s in row["scenes"])
            res["tiles"][code] = row
            log(f"  {code}: {row['owned_km2']:,.0f} km2, {len(bl)} blocks, {len(chosen)} scenes "
                f"(covers {[s['cover'] for s in chosen]}), {row['bytes'] / 1e9:.2f} GB")
    res["bytes"] = sum(t["bytes"] for t in res["tiles"].values())
    res["years"] = sorted({s["date"][:4] for t in res["tiles"].values() for s in t["scenes"]})
    with out.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
    log(f"  sentinel-2 plan: {len(res['tiles'])} tiles, {res['bytes'] / 1e9:.2f} GB of block reads")
    return res


COG_BLOCK = 1024              # internal tile of the earth-search Sentinel-2 L2A TCI and SCL COGs (10 m grid)


def pending_bytes(p: dict, job: Job) -> int:
    """Bytes composite_tile will read for this plan: 0 for a tile whose median matches its row, the added blocks'
    share for a tile it can extend in place (same scenes, a superset of blocks), else the whole row."""
    out = 0
    for code, row in p["tiles"].items():
        f = median_path(code, job).with_suffix(".json")
        old = json.loads(f.read_text(encoding="utf-8")) if median_path(code, job).exists() and f.exists() else {}
        have = {tuple(b) for b in old.get("blocks", [])}
        want = {tuple(b) for b in row["blocks"]}
        if old.get("scenes") != [s["id"] for s in row["scenes"]] or not have or not have <= want:
            out += row["bytes"]
        elif want - have:
            out += int(row["bytes"] * len(want - have) / len(want))
    return out


def median_square(code: str, job: Job) -> tuple[int, shapely.Polygon, object, int, int]:
    """(epsg, square, transform, width, height) of a tile from its local median (same grid as the scene's TCI)."""
    import rasterio
    with rasterio.open(median_path(code, job)) as ds:
        return ds.crs.to_epsg(), shapely.box(*ds.bounds), ds.transform, ds.width, ds.height


def extend_plan(p: dict, mask4326, job: Job, log=print, save: bool = True, bs: int = COG_BLOCK,
                square=median_square) -> dict:
    """Grow a cached plan to a larger mask (decision 0045 shelf margin) without changing any tile's scenes, so the
    medians stay the same pixels and newly rendered blocks match their neighbours. Each planned tile's owned share is
    recomputed on the new mask; blocks it newly touches are added (`added_blocks`); their bytes are estimated as the
    tile's mean bytes per block (`added_bytes_est`; no header reads). Mask outside every planned tile's square is
    reported as `unplanned_km2`, not planned (new MGRS tiles need a fresh plan). No-op when nothing is added."""
    sq = {c: square(c, job) for c in sorted(p["tiles"])}
    parts = owned_parts(mask4326, {c: (v[0], v[1]) for c, v in sq.items()})
    covered = shapely.union_all([gpd.GeoSeries([v[1]], crs=v[0]).to_crs(4326).iloc[0] for v in sq.values()])
    unplanned = _km2(mask4326.difference(covered))
    added_total, bytes_total = 0, 0
    for code, row in p["tiles"].items():
        part = parts.get(code)
        if part is None:
            continue
        epsg, _, tr, w, h = sq[code]
        have = {tuple(b) for b in row["blocks"]}
        add = [b for b in touched_blocks(part, epsg, tr, w, h, bs) if b not in have]
        if not add:
            continue
        per = row["bytes"] / max(1, len(have))
        row["blocks"] = sorted([list(b) for b in have] + [list(b) for b in add])
        row["added_blocks"] = sorted(list(b) for b in add)            # this extension's blocks only
        row["added_bytes_est"] = int(per * len(add))
        row["bytes"] = int(row["bytes"] + per * len(add))
        row["owned_km2"] = _km2(part)
        added_total += len(add)
        bytes_total += int(per * len(add))
    p["unplanned_km2"] = round(unplanned, 2)
    if added_total:
        p["mask_km2"] = _km2(mask4326)
        p["bytes"] = sum(t["bytes"] for t in p["tiles"].values())
        p["extended"] = W.stamp()
        if save:
            out = wd(job) / f"s2-plan-{job.region}{job.name}.json"
            with out.open("w", encoding="utf-8", newline="\n") as f:
                json.dump(p, f, indent=1)
    log(f"  sentinel-2 plan extended: {added_total} blocks added, about {bytes_total / 1e9:.2f} GB to read; "
        f"{unplanned:.2f} km2 of the mask outside every planned tile")
    return p


# ---------------------------------------------------------------- composite (reads)

def median_path(code: str, job: Job = SF) -> Path:
    return wd(job) / f"s2{job.name}" / f"{code}-median.tif"


def composite_tile(code: str, row: dict, workers: int = 6, log=print, job: Job = SF) -> dict:
    """Read the planned blocks of every chosen scene, write the per-pixel median (resumable per tile)."""
    import rasterio
    from rasterio.enums import ColorInterp
    from rasterio.windows import Window

    dst = median_path(code, job)
    stats_f = dst.with_suffix(".json")
    key = {"scenes": [s["id"] for s in row["scenes"]], "blocks": [list(b) for b in row["blocks"]]}
    old = None
    if dst.exists() and stats_f.exists():
        old = json.loads(stats_f.read_text(encoding="utf-8"))
        if all(old.get(k) == v for k, v in key.items()):
            return old              # built from this plan row; a changed plan rebuilds the tile
        if old.get("mended"):       # the file no longer holds this row's scenes: added blocks would bring the old seam back
            raise RuntimeError(f"{code}: drawn again on {old['mended']} from other scenes (scripts/oneoff/"
                               "imagery_mayaguana_2026_12_28); read the changed blocks there, or delete the median to start afresh")
    # same scenes, more blocks (extend_plan): read only the new blocks into a copy of the median
    add = None
    if old is not None and old.get("scenes") == key["scenes"]:
        have = {tuple(b) for b in old.get("blocks", [])}
        if have and have <= {tuple(b) for b in row["blocks"]}:
            add = [tuple(b) for b in row["blocks"] if tuple(b) not in have]
    todo = add if add is not None else [tuple(b) for b in row["blocks"]]
    read_bytes = row["bytes"] if add is None else int(row["bytes"] * len(todo) / max(1, len(row["blocks"])))
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp.tif")
    local = threading.local()
    t0 = time.time()

    def ds(href):
        d = local.__dict__.setdefault("open", {})
        if href not in d:
            d[href] = _open(href)
        return d[href]

    with rasterio.Env(**GDAL_ENV):
        with _open(row["scenes"][0]["tci"]) as ref:
            prof = {"driver": "GTiff", "width": ref.width, "height": ref.height, "count": 4, "dtype": "uint8",
                    "crs": ref.crs, "transform": ref.transform, "tiled": True, "blockxsize": 512, "blockysize": 512,
                    "compress": "deflate", "predictor": 2, "photometric": "RGB", "alpha": "YES", "sparse_ok": True}
            bs, W_, H_ = ref.block_shapes[0][0], ref.width, ref.height

        def one(cr):
            c, r = cr
            win = Window(c * bs, r * bs, min(bs, W_ - c * bs), min(bs, H_ - r * bs))
            swin = Window(win.col_off // 2, win.row_off // 2, (win.width + 1) // 2, (win.height + 1) // 2)
            with rasterio.Env(**GDAL_ENV):
                tci = np.stack([np.moveaxis(ds(s["tci"]).read(window=win), 0, -1) for s in row["scenes"]])
                scl = np.stack([ds(s["scl"]).read(1, window=swin) for s in row["scenes"]])
            scl = scl.repeat(2, axis=1).repeat(2, axis=2)[:, :win.height, :win.width]
            out, st = median(tci, scl)
            return win, out, st

        tot = {"data_px": 0, "fallback_px": 0, "lt3_px": 0}
        if add is not None:
            import shutil
            shutil.copy2(dst, tmp)
            tot = {k: int(old.get(k, 0)) for k in tot}
        with (rasterio.open(tmp, "r+") if add is not None else rasterio.open(tmp, "w", **prof)) as o:
            if add is None:
                o.colorinterp = [ColorInterp.red, ColorInterp.green, ColorInterp.blue, ColorInterp.alpha]
            with cf.ThreadPoolExecutor(workers) as ex:
                for win, out, st in ex.map(one, todo):
                    o.write(np.moveaxis(out, -1, 0), window=win)
                    for k in tot:
                        tot[k] += st[k]
    for s in row["scenes"]:
        b = s["bytes"] if add is None else int(s["bytes"] * len(todo) / max(1, len(row["blocks"])))
        fetch.log_download(SOURCE_ID, s["tci"].rsplit("/", 1)[0], b, "vsicurl-window", job.region,
                           f"s2 composite {code} {s['id']}: {len(todo)} TCI+SCL blocks "
                           f"({'added, estimated' if add is not None else 'block table'})")
    tmp.replace(dst)
    res = {"code": code, **tot, "bytes": row["bytes"], "seconds": round(time.time() - t0, 1), **key}
    if add is not None:
        res["added_blocks"] = [list(b) for b in todo]
    with stats_f.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f)
    log(f"  {code}: median of {len(row['scenes'])} scenes, {len(todo)} blocks read, "
        f"{read_bytes / 1e9:.2f} GB in {res['seconds'] / 60:.1f} min; fallback {tot['fallback_px'] / max(1, tot['data_px']):.1%}, "
        f"<3 scenes {tot['lt3_px'] / max(1, tot['data_px']):.1%}")
    return res


# ---------------------------------------------------------------- render (local)

def warp_block(medians: list[Path], x: int, y: int, out: Path) -> None:
    te = T.tile_bounds_3857(RENDER_Z, x, y)
    r = T.res(ZMAX)
    gdalio.run("gdalwarp", ["-overwrite", "-q", "-t_srs", "EPSG:3857", "-te", *map(repr, te), "-tr", repr(r), repr(r),
                            "-r", "bilinear", "-srcalpha", "-dstalpha", "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE",
                            *map(str, medians), str(out)], http=False)


def render_block(arr: np.ndarray, x: int, y: int, pieces) -> dict[tuple[int, int], np.ndarray]:
    """RGBA z12 block at z14 resolution -> z14 tiles, alpha = data x mask coverage."""
    a = W.mask_alpha(pieces.at(x, y, RENDER_Z), T.tile_bounds_3857(RENDER_Z, x, y), arr.shape[0]).astype(np.uint16)
    arr = arr.copy()
    arr[..., 3] = (arr[..., 3].astype(np.uint16) * a // 255).astype(np.uint8)
    k = ZMAX - RENDER_Z
    return T.cut_tiles(arr, x << k, y << k)


def median_bounds(medians: list[Path]) -> list[shapely.Polygon]:
    """Each median's data extent in EPSG:3857 (corner transform; a little larger than the tile, never smaller)."""
    import rasterio
    from rasterio.warp import transform_bounds
    out = []
    for m in medians:
        with rasterio.open(m) as ds:
            out.append(shapely.box(*transform_bounds(ds.crs, "EPSG:3857", *ds.bounds, densify_pts=21)))
    return out


def render(mask4326, medians: list[Path], db_path: Path, quality: int = W.QUALITY, workers: int = 3,
           log=print, zmin: int = W.MINZOOM, snap: bool = False) -> dict:
    """Warp the medians (later ones drawn on top) into z12 blocks at z14, store, pyramid down to zmin. Each block
    reads only the medians whose extent touches it (the Bahamas has about 60 MGRS tiles; SF a few)."""
    from . import sizing as S
    db = W._store(db_path)
    todo_all = W.blocks(mask4326, RENDER_Z)
    done = {(x, y) for x, y in db.execute("SELECT x, y FROM done")}
    todo = [b for b in todo_all if b not in done]
    log(f"{db_path.stem}: {len(todo_all)} z{RENDER_Z} blocks, {len(done)} done, {len(todo)} to render")
    pieces = W.Pieces(W.to3857(mask4326))
    ext = median_bounds(medians)
    lock = threading.Lock()
    tmp = Path(tempfile.mkdtemp(prefix="gisnav-s2-", dir=db_path.parent))

    def one(b):
        x, y = b
        f = tmp / f"{x}-{y}.tif"
        t0 = time.time()
        bb = shapely.box(*T.tile_bounds_3857(RENDER_Z, x, y))
        warp_block([m for m, e in zip(medians, ext) if e.intersects(bb)] or medians[:1], x, y, f)
        arr = S.read_rgba(f)
        f.unlink(missing_ok=True)
        with lock:                      # Pieces caches shapely intersections in a dict
            pieces.at(x, y, RENDER_Z)
        tt = render_block(arr, x, y, pieces)
        enc = {(ZMAX, tx, ty): W.encode(t, quality, snap) for (tx, ty), t in tt.items()}
        base = {k: W._png(t) for k, t in tt.items()}
        return b, enc, base, W.covered_km2(tt, ZMAX), time.time() - t0

    with cf.ThreadPoolExecutor(workers) as ex:
        for i, (b, enc, base, km2, sec) in enumerate(ex.map(one, todo)):
            db.executemany("INSERT OR REPLACE INTO tiles VALUES (?, ?, ?, ?)",
                           [(z, x, y, d) for (z, x, y), d in enc.items()])
            db.executemany("INSERT OR REPLACE INTO base VALUES (?, ?, ?)", [(x, y, p) for (x, y), p in base.items()])
            db.execute("INSERT OR REPLACE INTO done VALUES (?, ?, ?, ?, ?)", (*b, 0, round(sec, 1), km2))
            db.commit()
            if i % 25 == 0:
                log(f"  {i + 1}/{len(todo)} blocks")
    tmp.rmdir()
    if todo or not db.execute("SELECT 1 FROM tiles WHERE z = ? LIMIT 1", (zmin,)).fetchone():
        W.pyramid(db, quality, log, top=ZMAX, zmin=zmin, snap=snap)
    km2 = db.execute("SELECT SUM(km2) FROM done").fetchone()[0] or 0.0
    db.close()
    return {"name": db_path.stem, "blocks": len(todo_all), "covered_km2": round(km2, 1), "db": str(db_path)}


def attribution(p: dict) -> str:
    """The notice the Copernicus legal notice requires for modified Sentinel data, with the scenes' years."""
    y = p["years"]
    return f"Contains modified Copernicus Sentinel data {y[0] if len(y) == 1 else f'{y[0]}-{y[-1]}'}"


def source_entry(p: dict, retrieved: str | None = None) -> dict:
    mended = p.get("mended")           # areas drawn again from other scenes: {"where", "made", "dates"} (Bahamas, 2026-12-28)
    dates = sorted([s["date"] for t in p["tiles"].values() for s in t["scenes"]] + (mended["dates"] if mended else []))
    n = sum(len(t["scenes"]) for t in p["tiles"].values())
    return {"id": SOURCE_ID, "name": "Copernicus Sentinel-2 L2A (Earth Search COGs, AWS Open Data)",
            "url": "https://registry.opendata.aws/sentinel-2-l2a-cogs/",
            "licence": "Copernicus Sentinel data legal notice (EU Regulation 1159/2013): free, full and open; "
                       f"reproduction, distribution and adaptation allowed. Notice: {attribution(p)}",
            "edition": f"Median composite of {n} L2A scenes on {len(p['tiles'])} MGRS tiles, scene cloud under "
                       f"{MAX_CLOUD:g} %, acquired {dates[0]} to {dates[-1]}"
                       + (f"; {mended['where']} drawn again on {mended['made']} from {len(mended['dates'])} scenes without "
                          "sun glint" if mended else ""),
            "edition_date": dates[-1], "retrieved": retrieved or p["made"][:10]}


def store_path(quality: int = W.QUALITY) -> Path:
    return W.store_path(REGION, quality, TAG)


def build(tiles: list[str] | None = None, workers: int = 6, render_now: bool = True, allow_over: bool = False,
          log=print) -> dict:
    """plan -> budget check -> per-tile composites -> render into the store. `tiles`: a subset (sample run; render
    is skipped unless every planned tile has its median)."""
    p = plan(log)
    if p["bytes"] > LIMIT_BYTES and not allow_over:
        raise RuntimeError(f"Sentinel-2 plan reads {p['bytes'] / 1e9:.2f} GB, over the {LIMIT_BYTES / 1e9:.1f} GB "
                           "left under the 17 GB rule: ask the owner")
    codes = tiles or sorted(p["tiles"])
    stats = {c: composite_tile(c, p["tiles"][c], workers, log) for c in codes}
    out = {"plan_bytes": p["bytes"], "tiles": stats}
    if render_now and all(median_path(c).exists() for c in p["tiles"]):
        from . import gapfill as G
        from ..regions import get
        mask = G.build_masks(get(REGION).box.bbox, log)["s2"]
        # reverse code order: gdalwarp draws later sources on top, so the owner of an overlap strip (first in code
        # order) wins where it has data and its neighbour shows only where it has none
        out["render"] = render(mask, [median_path(c) for c in sorted(p["tiles"], reverse=True)], store_path(), log=log)
    return out
