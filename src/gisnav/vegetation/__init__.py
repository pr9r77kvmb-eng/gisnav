"""Vegetation and wet ground (group "vegetation", pack layer `vegetation`), decision 0030.

Steps: vegetation.cover (Tree Canopy Cover + LANDFIRE EVC -> woodland, closed woodland, shrubland polygons),
vegetation.wetlands (NWI -> marsh, wooded marsh, mangrove), vegetation.tiles (PMTiles, size stats, manifest part).
Regions: those listed under `nwi_states` in config/vegetation.yaml (the US land packs). Regions listed under
`worldcover.tiles` take woodland from ESA WorldCover where the canopy raster has no data (Canada; 0040 D6). Schema:
docs/vegetation-schema.md. Tiny-bbox runs write under data/work/<region>/vegetation/tiny/ and never touch packs/.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import geopandas as gpd
import shapely
import pandas as pd

from .. import paths
from ..pipeline import Ctx, Step
from . import build

LAYER_ID = "vegetation"
SOURCE_LAYERS = ["cover", "wetland"]


def wdir(ctx: Ctx) -> Path:
    w = ctx.work("vegetation")
    if ctx.tiny_bbox:
        w = w / "tiny"
        w.mkdir(parents=True, exist_ok=True)
    return w


def out_dir(ctx: Ctx) -> Path:
    return wdir(ctx) / "pack" if ctx.tiny_bbox else paths.pack(ctx.region.id)


def states(region_id: str) -> list[str]:
    return build.cfg()["nwi_states"].get(region_id, [])


def _cover(ctx: Ctx) -> None:
    w = wdir(ctx)
    g = build.cover(ctx.bbox, w, ctx.region.id, ctx.log)
    out = w / "cover.gpkg"
    out.unlink(missing_ok=True)
    g.to_file(out, layer="cover", driver="GPKG")


def _wetlands(ctx: Ctx) -> None:
    w = wdir(ctx)
    g = build.wetlands(ctx.bbox, states(ctx.region.id), ctx.region.id, ctx.log)
    out = w / "wetlands.gpkg"
    out.unlink(missing_ok=True)
    g.to_file(out, layer="wetland", driver="GPKG")
    ctx.log(f"  wetlands: {g.groupby(['class', 'submerged']).size().to_dict()}")


def tile_input(cover: gpd.GeoDataFrame, wet: gpd.GeoDataFrame, path: Path, lat: float) -> dict:
    """One GeoPackage layer per (source-layer, minzoom); returns the GDAL CONF. Polygons first appear where they
    cover `area_px2` screen pixels (as OSM land cover in the land layer)."""
    from ..land.common import area_minzoom
    t = build.cfg()["tiles"]
    path.unlink(missing_ok=True)
    conf = {}
    for lyr, g, cols in (("cover", cover, ["class"]), ("wetland", wet, ["class", "submerged"])):
        if g is None or g.empty:
            continue
        # GDAL's MVT writer loses parts of polygons whose exterior ring is clockwise (found by the independent
        # verifier, 2026-12-01: woodland present at z10, missing in some z13 tiles). Orient as OGC: exterior
        # counter-clockwise, holes clockwise.
        g = g.copy()
        g["geometry"] = shapely.make_valid(g.geometry.values)
        g = build.single_polygons(g)       # every polygon part, also inside nested collections (#58 class)
        g["geometry"] = shapely.orient_polygons(g.geometry.values, exterior_cw=False)
        area = g.to_crs(build.CRS).area
        mz = area.map(lambda a: area_minzoom(a, lat, t["minzoom"], t["maxzoom"], t["area_px2"]))
        for z in sorted(mz.unique()):
            name = f"{lyr}__z{int(z):02d}"
            part = g.loc[mz == z, [*cols, "geometry"]]
            part.to_file(path, layer=name, driver="GPKG", promote_to_multi=True)
            conf[name] = {"target_name": lyr, "minzoom": int(z), "maxzoom": t["maxzoom"]}
    return conf


def sources(ctx: Ctx) -> list[dict]:
    today = dt.date.today().isoformat()
    s = build.cfg()["sources"]
    out = []
    x0, y1, w, h = build.grid(ctx.bbox, build.cfg()["smooth"]["margin_m"])
    evc = build.evc_path(x0, y1, w, h)
    got = {"usfs-tcc": _retrieved("usfs-tcc", s["usfs-tcc"]["url"]),
           "landfire-evc": dt.date.fromtimestamp(evc.stat().st_mtime).isoformat() if evc.exists() else None}
    for sid in ("usfs-tcc", "landfire-evc"):
        out.append({"id": sid, "name": s[sid]["name"], "url": s[sid]["url"], "licence": s[sid]["licence"],
                    "edition": s[sid]["edition"], "edition_date": s[sid]["edition_date"],
                    "retrieved": got[sid] or today})
    n = s["fws-nwi"]
    sts = states(ctx.region.id)
    dates = [_retrieved("fws-nwi", n["url"].format(state=st)) for st in sts]
    out.append({"id": "fws-nwi", "name": f"{n['name']} ({', '.join(sts)})", "url": n["url"].format(state="<ST>"),
                "licence": n["licence"], "edition": "state downloads, file dates " + ", ".join(
                    f"{st} {_edition('fws-nwi', n['url'].format(state=st))}" for st in sts),
                "edition_date": max((_edition("fws-nwi", n["url"].format(state=st)) for st in sts), default=None),
                "retrieved": min((d for d in dates if d), default=today)})
    tiles = (build.cfg().get("worldcover", {}).get("tiles") or {}).get(ctx.region.id) or []
    if tiles:                                   # TCC no-data fallback (decision 0040 D6)
        wc = s["esa-worldcover"]
        got = [_retrieved("esa-worldcover", wc["url"].format(tile=t)) for t in tiles]
        out.append({"id": "esa-worldcover", "name": f"{wc['name']} (tiles {', '.join(tiles)})",
                    "url": wc["url"].format(tile="<tile>"), "licence": wc["licence"], "edition": wc["edition"],
                    "edition_date": wc["edition_date"], "retrieved": min((d for d in got if d), default=today)})
    return out


def _local(source: str, url: str) -> Path:
    return paths.raw(source) / url.rsplit("/", 1)[-1]


def _retrieved(source: str, url: str) -> str | None:
    p = _local(source, url)
    return dt.date.fromtimestamp(p.stat().st_mtime).isoformat() if p.exists() else None


def _edition(source: str, url: str) -> str | None:
    """Server Last-Modified of the cached download (build.remember_edition); else the file date."""
    return build.edition_of(_local(source, url)) or _retrieved(source, url)


def _tiles(ctx: Ctx) -> None:
    from ..land import tiles
    w = wdir(ctx)
    cover = gpd.read_file(w / "cover.gpkg")
    wet = gpd.read_file(w / "wetlands.gpkg")
    lat = (ctx.bbox[1] + ctx.bbox[3]) / 2
    conf = tile_input(cover, wet, w / "vegetation-tiles-input.gpkg", lat)
    out = out_dir(ctx) / "tiles" / f"{LAYER_ID}.pmtiles"
    part_path = w / "manifest-part.json"
    if not conf:
        out.unlink(missing_ok=True)
        part_path.write_text(json.dumps({"layers": [], "sources": []}, indent=1), encoding="utf-8")
        ctx.log("  vegetation.tiles: nothing in the bbox; skipped")
        return
    t = build.cfg()["tiles"]
    secs = tiles.gdal_pmtiles(w / "vegetation-tiles-input.gpkg", out, conf,
                              f"gisnav vegetation {ctx.region.id}.", ctx.log, name=LAYER_ID, tile_cfg=t)
    st = tiles.stats(out)
    st["build_seconds"] = round(secs, 1)
    (w / "tile-stats.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
    srcs = sources(ctx)
    layer = {"id": LAYER_ID, "file": f"tiles/{LAYER_ID}.pmtiles", "kind": "vector", "encoding": "mvt",
             "minzoom": t["minzoom"], "maxzoom": t["maxzoom"], "bounds": tiles.bounds(out),
             "sources": [s["id"] for s in srcs], "vector_layers": tiles.vector_layer_names(out),
             "description": "Vegetation and wet ground: woodland (tree canopy >= 10 %, closed >= 50 %), dense brush, "
                            "marsh, wooded marsh, mangrove (docs/vegetation-schema.md).",
             "notes": f"Overzoom above z{t['maxzoom']}. Cover classes are nested: shrubland includes woodland."}
    part_path.write_text(json.dumps({"layers": [layer], "sources": srcs}, indent=1), encoding="utf-8")
    ctx.log(f"  vegetation.pmtiles {st['file_bytes'] / 1e6:.2f} MB; per layer (MB): " +
            ", ".join(f"{k} {v['stored_est'] / 1e6:.2f}" for k, v in st["per_layer"].items()))


REGIONS = set(build.cfg()["nwi_states"])
STEPS = [
    Step("vegetation.cover", _cover, regions=REGIONS, exact=True),
    Step("vegetation.wetlands", _wetlands, regions=REGIONS, exact=True),
    Step("vegetation.tiles", _tiles, regions=REGIONS, exact=True, requires=["vegetation.cover", "vegetation.wetlands"]),
]
__all__ = ["STEPS", "SOURCE_LAYERS", "LAYER_ID"]
_ = pd
