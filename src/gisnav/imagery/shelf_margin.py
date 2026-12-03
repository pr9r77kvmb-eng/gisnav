"""Decision 0045 pilot: the Bahamas shelf margin (imagery `imagery_shelf_margin_m` seaward past the 18 m line).

    python -m gisnav.imagery.shelf_margin areas [--margin 800]   # national band km2, per class and per layer footprint
    python -m gisnav.imagery.shelf_margin pilot                  # MB per km2 of added band per layer, two z13 blocks
    python -m gisnav.imagery.shelf_margin shots                  # before/after pictures at the owner's three places

`areas` builds the priority classes with the margin into data/work/bahamas/shelf-margin/classes.gpkg (the live
classes.gpkg is not touched) and writes areas.json and band.gpkg there. `pilot` renders each layer of one z13 block
twice from local inputs (Sentinel-2 medians, OrbView-3 scenes, the Planet mosaic), once with the shipped mask and once
with the mask plus the band, and reports bytes added per km2 of added imaged water (pilot.json). No network.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import shapely

from .. import paths
from . import tiles as T
from . import water as W

PLACES = {"east-andros": (-77.85, 24.20, -77.45, 24.95), "nassau-west": (-77.60, 24.95, -77.45, 25.12),
          "green-cay": (-77.30, 23.95, -77.10, 24.12)}
PILOT = ("east-andros", "nassau-west")
# compaction qualities of the shipped layers (regions.yaml compaction.webp_quality, decision 0041)
SHIP_Q = {"imagery-s2": 87, "imagery-composite": 87, "imagery-orbview3": 87, "imagery-noaa": 86}


def wd():
    return paths.work("bahamas", "shelf-margin")


# ---------------------------------------------------------------- areas

def areas(margin: float | None = None, log=print) -> dict:
    import geopandas as gpd
    from shapely import wkt
    from .. import priority as P
    from ..mask import area_km2
    from . import bahamas as B
    from . import orbview3 as O
    t0 = time.time()
    c = P.crs()
    margin = P.margin_m() if margin is None else margin
    old = {k: P.read(k) for k in ("P1", "P2", "P3", "P4")} | {"outside": P.outside()}
    old_water = shapely.union_all(list(old.values()))
    poi = gpd.read_file(paths.DATA / "work" / "bahamas" / "research" / "poi-verified.geojson")
    live_out, live_iw = P.out_path, P.imagery_water
    P.out_path = lambda: wd() / "classes.gpkg"                              # noqa: E731
    P.imagery_water = lambda shallow=None, margin_=margin: live_iw(shallow, margin_)   # noqa: E731
    try:
        stats = P.build(poi, log=log)
        new = {k: P.read(k) for k in ("P1", "P2", "P3", "P4", "outside")}
    finally:
        P.out_path, P.imagery_water = live_out, live_iw
    new_water = shapely.union_all(list(new.values()))
    band = shapely.make_valid(new_water.difference(old_water))
    gpd.GeoDataFrame({"k": ["band"]}, geometry=[band], crs=4326).to_file(wd() / "band.gpkg", layer="band")
    foot = B.noaa_footprint()
    tab = json.loads((paths.work("bahamas", "orbview3") / "scenes.json").read_text(encoding="utf-8"))
    ov = shapely.union_all([wkt.loads(r["footprint"]) for r in tab.values() if O.drawn(r)])
    hi3 = shapely.union_all([new[k] for k in ("P1", "P2", "P3")]).difference(old_water)
    hi2 = shapely.union_all([new[k] for k in ("P1", "P2")]).difference(old_water)
    res = {"margin_m": margin, "old_water_km2": round(area_km2(old_water, c), 1),
           "new_water_km2": round(area_km2(new_water, c), 1), "band_km2": round(area_km2(band, c), 1),
           "band_by_class_km2": {k: round(area_km2(new[k].difference(old_water), c), 1) for k in new},
           "band_noaa_p1_p3_km2": round(area_km2(hi3.intersection(foot), c), 1),
           "band_noaa_p1_p2_km2": round(area_km2(hi2.intersection(foot), c), 1),
           "band_orbview3_km2": round(area_km2(band.intersection(ov), c), 1),
           "band_places_km2": {k: round(area_km2(band.intersection(shapely.box(*b)), c), 1)
                               for k, b in PLACES.items()},
           "classes": stats, "seconds": round(time.time() - t0)}
    (wd() / "areas.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="\n")
    log(json.dumps({k: v for k, v in res.items() if k != "classes"}, indent=1))
    return res


def read_band():
    import pyogrio
    from ..mask import _union
    return _union(list(pyogrio.read_dataframe(wd() / "band.gpkg", layer="band").geometry))


# ---------------------------------------------------------------- pilot renders

def pick_block(band, bbox, z: int = 13) -> tuple[int, int]:
    """The z13 block of the place box with the most band area."""
    g = band.intersection(shapely.box(*bbox))
    best = max(W.blocks(g, z), key=lambda b: g.intersection(shapely.box(*T.tile_lonlat_bbox(z, *b))).area)
    return best


def _bytes(tiles: dict, q: int) -> int:
    return sum(len(W.encode(t, q, snap=True)) for t in tiles.values())


def _pyramid_bytes(top: dict, q: int, zmin_local: int) -> dict:
    """Bytes per zoom from `top` down to zmin_local (the block's own tiles only)."""
    out, lv = {}, top
    z = None
    for z in range(99):
        out[z] = _bytes(lv, q)
        if len(lv) <= 1 or z >= zmin_local:
            break
        lv = T.reduce_level(lv)
    return out


def s2_tiles(x: int, y: int, mask4326) -> dict:
    """imagery-s2 z14 tiles of z13 block (x, y) with this mask (the shipped render: warp of the medians, alpha =
    data x mask)."""
    import tempfile
    from pathlib import Path
    from . import orbview3 as O
    from . import s2
    from . import sizing as S
    X, Y = x >> 1, y >> 1                                    # the z12 render block
    bb = shapely.box(*T.tile_bounds_3857(s2.RENDER_Z, X, Y))
    meds = [f for f, e in O._medians() if e.intersects(bb)]
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "b.tif"
        s2.warp_block(meds, X, Y, f)
        arr = S.read_rgba(f)
    tt = s2.render_block(arr, X, Y, W.Pieces(W.to3857(mask4326)))
    k = s2.ZMAX - 13
    return {(tx, ty): t for (tx, ty), t in tt.items() if tx >> k == x and ty >> k == y}


def orbview3_tiles(x: int, y: int, mask4326) -> dict:
    from . import orbview3 as O
    O._REF["mask"] = W.Pieces(W.to3857(mask4326))
    arr = O.render_block(x, y, O.scene_table(log=lambda *a: None))
    O._REF.pop("mask")
    if arr is None:
        return {}
    return T.cut_tiles(arr, x << (O.ZMAX - O.BLOCK_Z), y << (O.ZMAX - O.BLOCK_Z))


def composite_tiles(x: int, y: int, mask4326) -> dict:
    from . import composite as C
    arr, _ = C.compose(x, y, W.Pieces(W.to3857(mask4326)).at(x, y, C.BLOCK_Z))
    if arr is None:
        return {}
    return T.cut_tiles(arr, x << (C.ZMAX - C.BLOCK_Z), y << (C.ZMAX - C.BLOCK_Z))


def _layer(name: str, fn, zmax: int, zlow: int, x: int, y: int, old, new) -> dict:
    """Bytes (q90 store and shipped quality, zmax down to zlow) and imaged km2 at zmax, old and new mask."""
    out = {}
    for tag, m in (("old", old), ("new", new)):
        tt = fn(x, y, m)
        r = {"km2": round(W.covered_km2(tt, zmax), 3), "tiles_zmax": len(tt)}
        for q in (90, SHIP_Q.get(name, 87)):
            r[f"bytes_q{q}"] = sum(_pyramid_bytes(tt, q, zmax - zlow).values()) if tt else 0
        out[tag] = r
        out[f"_{tag}_tiles"] = tt
    dk = out["new"]["km2"] - out["old"]["km2"]
    out["added_km2"] = round(dk, 3)
    for q in (90, SHIP_Q.get(name, 87)):
        db = out["new"][f"bytes_q{q}"] - out["old"][f"bytes_q{q}"]
        out[f"added_bytes_q{q}"] = db
        out[f"mb_per_km2_q{q}"] = round(db / 1e6 / dk, 4) if dk > 0.01 else None
    return out


def pilot(log=print) -> dict:
    from . import bahamas as B
    from . import orbview3 as O
    old = B.masks(cache_only=True)["s2"]
    band = read_band()
    new = old.union(band)
    foot = B.noaa_footprint()
    res = {}
    for place in PILOT:
        x, y = pick_block(band, PLACES[place])
        bb = shapely.box(*T.tile_lonlat_bbox(13, x, y))
        r = {"block_z13": [x, y], "lonlat": [round(v, 4) for v in T.tile_lonlat_bbox(13, x, y)],
             "noaa_footprint_hits": bool(foot.intersects(bb))}
        t0 = time.time()
        for name, fn, zmax, zlow in (("imagery-s2", s2_tiles, 14, 13),
                                     ("imagery-orbview3", orbview3_tiles, O.ZMAX, O.ZMIN),
                                     ("imagery-composite", composite_tiles, 15, 15)):
            L = _layer(name, fn, zmax, zlow, x, y, old, new)
            for tag in ("old", "new"):
                tt = L.pop(f"_{tag}_tiles")
                if tt and name != "imagery-orbview3":
                    k = zmax - 13
                    save_block(tt, wd() / f"pilot-{place}-{name}-{tag}.png", origin=(x << k, y << k), n=1 << k)
            r[name] = L
            log(f"{place} {name}: {json.dumps(L)}")
        r["seconds"] = round(time.time() - t0)
        res[place] = r
    (wd() / "pilot.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="\n")
    return res


def save_block(tiles: dict, out, origin: tuple[int, int], n: int, bg=(244, 246, 250)) -> None:
    """The n x n tiles of one block from tile `origin`, over the viewer's background colour, as a PNG."""
    from PIL import Image
    x0, y0 = origin
    s = T.TS
    img = Image.new("RGB", (n * s, n * s), bg)
    for (tx, ty), t in tiles.items():
        img.paste(Image.fromarray(t[..., :3]), ((tx - x0) * s, (ty - y0) * s), Image.fromarray(t[..., 3]))
    img.save(out)


# ---------------------------------------------------------------- before/after pictures

def shots(z: int = 13, log=print) -> dict:
    """imagery-s2 picture (z13 pixels, from the medians) of each place box with the shipped mask and with the band,
    side by side, into docs/screenshots/imagery-shelf/. Also the share of band pixels that are transparent (no data),
    near-black or cloud-bright, so the band is checked as imagery, not padding."""
    from PIL import Image
    from . import bahamas as B
    from . import orbview3 as O
    old = B.masks(cache_only=True)["s2"]
    band = read_band()
    new = old.union(band)
    outdir = paths.REPO / "docs" / "screenshots" / "imagery-shelf"
    outdir.mkdir(parents=True, exist_ok=True)
    res = {}
    for place, bbox in PLACES.items():
        x0, y0, x1, y1 = T.tile_range(list(bbox), z)
        b = (T.tile_bounds_3857(z, x0, y0)[0], T.tile_bounds_3857(z, x0, y1)[1],
             T.tile_bounds_3857(z, x1, y0)[2], T.tile_bounds_3857(z, x1, y1)[3])
        w, h = (x1 - x0 + 1) * T.TS, (y1 - y0 + 1) * T.TS
        ref = O.reference(b, w, h)
        imgs = []
        for m in (old, new):
            a = _alpha_rect(m, b, w, h)
            rgba = ref.copy()
            rgba[..., 3] = (ref[..., 3].astype(np.uint16) * a // 255).astype(np.uint8)
            im = Image.new("RGB", (w, h), (244, 246, 250))
            im.paste(Image.fromarray(rgba[..., :3]), (0, 0), Image.fromarray(rgba[..., 3]))
            imgs.append(im)
        ab = _alpha_rect(band, b, w, h) > 127
        px = ref[ab]
        lum = px[:, :3].astype(float).mean(axis=1)
        st = {"band_px": int(ab.sum()), "no_data": round(float((px[:, 3] < 255).mean()), 4) if len(px) else None,
              "near_black_lt20": round(float((lum < 20).mean()), 4) if len(px) else None,
              "bright_gt170": round(float((lum > 170).mean()), 4) if len(px) else None,
              "median_rgb": [int(v) for v in np.median(px[:, :3], axis=0)] if len(px) else None,
              "exact_zero_rgb": round(float((px[:, :3].max(axis=1) == 0).mean()), 4) if len(px) else None,
              "distinct_rgb": int(len(np.unique(px[:, :3], axis=0))) if len(px) else 0}
        both = Image.new("RGB", (2 * w + 16, h), (255, 255, 255))
        both.paste(imgs[0], (0, 0))
        both.paste(imgs[1], (w + 16, 0))
        scale = min(1.0, 2400 / both.width)
        if scale < 1:
            both = both.resize((int(both.width * scale), int(both.height * scale)), Image.LANCZOS)
        f = outdir / f"{place}-before-after-s2-z{z}.jpg"
        both.save(f, quality=85)
        res[place] = {"file": f.name, **st}
        log(f"{place}: {json.dumps(res[place])}")
    (wd() / "shots.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="\n")
    return res


def _ll_box(b):
    from pyproj import Transformer
    tr = Transformer.from_crs(3857, 4326, always_xy=True)
    x0, y0 = tr.transform(b[0], b[1])
    x1, y1 = tr.transform(b[2], b[3])
    return shapely.box(x0 - 0.01, y0 - 0.01, x1 + 0.01, y1 + 0.01)


def _alpha_rect(g4326, b, w, h) -> np.ndarray:
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    g = W.to3857(g4326.intersection(_ll_box(b))).intersection(shapely.box(*b))
    if g.is_empty:
        return np.zeros((h, w), np.uint8)
    return (rasterize([(g, 255)], out_shape=(h, w), transform=from_bounds(*b, w, h), fill=0, dtype="uint8"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.imagery.shelf_margin")
    ap.add_argument("cmd", choices=["areas", "pilot", "shots"])
    ap.add_argument("--margin", type=float, default=None)
    a = ap.parse_args(argv)
    if a.cmd == "areas":
        areas(a.margin)
    elif a.cmd == "pilot":
        pilot()
    else:
        shots()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
