"""Bahamas compaction bench (docs/bahamas-compaction-bench.md, decision 0024 PROPOSED). Outputs stay in
data/work/bahamas/bench/ and never go into packs/.

    python -m gisnav.bench_bahamas vector      # option g
    python -m gisnav.bench_bahamas raster      # options a-e on the pilot stores (needs classes.gpkg)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd

from . import paths
from .coastmask import extract_pbf
from .regions import get

BENCH = paths.DATA / "work" / "bahamas" / "bench"

# ---------------------------------------------------------------- g: vector


VECTOR_LAYERS = {
    # name: (osmium tags-filter expressions, geometry types, class keys in priority order)
    "transportation": (["w/highway"], "linestring", ["highway"]),
    "landcover": (["wr/landuse", "wr/natural=wood,scrub,grassland,heath,wetland,beach,sand,bare_rock",
                   "wr/leisure=park,nature_reserve"], "polygon", ["landuse", "natural", "leisure"]),
    "places": (["n/place"], "point", ["place"]),
    "poi": (["n/amenity", "n/tourism", "n/leisure", "n/shop", "n/man_made=lighthouse",
             "n/seamark:type"], "point", ["amenity", "tourism", "leisure", "shop", "man_made", "seamark:type"]),
}


def vector_input(log=print) -> Path:
    """OSM layers of the bahamas extract in two attribute variants: `trim` (name + class + subclass, as the land
    layer ships) and `all` (every OSM tag as its own column)."""
    out = BENCH / "vector-input.gpkg"
    pbf = extract_pbf(get("bahamas").rules)
    if out.exists() and out.stat().st_mtime > pbf.stat().st_mtime:
        return out
    BENCH.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.gpkg")
    tmp.unlink(missing_ok=True)
    for name, (flt, gt, keys) in VECTOR_LAYERS.items():
        f = BENCH / f"v-{name}.osm.pbf"
        seq = BENCH / f"v-{name}.geojsonseq"
        subprocess.run(["osmium", "tags-filter", "-O", "-o", str(f), str(pbf), *flt], check=True)
        subprocess.run(["osmium", "export", "-O", "-f", "geojsonseq", "-o", str(seq), str(f),
                        f"--geometry-types={gt}"], check=True)
        rows = [json.loads(r.lstrip("\x1e")) for r in seq.read_text(encoding="utf-8").splitlines() if r.strip()]
        props = pd.DataFrame([r["properties"] for r in rows])
        g = gpd.GeoDataFrame.from_features(rows, crs=4326)
        cls = pd.Series([None] * len(g), dtype=object)
        sub = pd.Series([None] * len(g), dtype=object)
        for k in keys:
            if k in props:
                m = cls.isna() & props[k].notna()
                cls[m] = k.replace("seamark:type", "seamark")
                sub[m] = props.loc[m, k]
        trim = gpd.GeoDataFrame({"name": props.get("name"), "class": cls, "subclass": sub}, geometry=g.geometry,
                                crs=4326)
        seen, keep = set(), []
        for c in g.columns:                         # GeoPackage field names are case-insensitive (fixme / FIXME)
            if c == "geometry" or c.lower() not in seen:
                seen.add(c.lower())
                keep.append(c)
        allc = g[keep].copy()
        allc.columns = [c.replace(":", "_") for c in allc.columns]
        trim.to_file(tmp, layer=f"trim_{name}", driver="GPKG")
        allc.to_file(tmp, layer=f"all_{name}", driver="GPKG")
        log(f"  {name}: {len(g)} features, {len(props.columns)} tag columns")
    tmp.replace(out)
    return out


VECTOR_RUNS = {
    # run: (attribute variant, simplification, simplification_maxzoom, maxzoom, landcover presimplify m)
    "g0-production": ("trim", 4, 1, 13, 2.0),
    "g1-all-tags": ("all", 4, 1, 13, 2.0),
    "g2-simplify-8": ("trim", 8, 1, 13, 2.0),
    "g3-simplify-16": ("trim", 16, 2, 13, 2.0),
    "g4-maxzoom-12": ("trim", 4, 1, 12, 2.0),
    "g5-landcover-5m": ("trim", 4, 1, 13, 5.0),
    "g6-maxzoom-14": ("trim", 4, 1, 14, 2.0),
}


def vector_run(name: str, src: Path, log=print) -> dict:
    variant, simp, simp_mz, mz, pre = VECTOR_RUNS[name]
    from .land.tiles import presimplify
    stage = BENCH / f"{name}.gpkg"
    if stage.exists():
        stage.unlink()
    for lyr in VECTOR_LAYERS:
        g = gpd.read_file(src, layer=f"{variant}_{lyr}")
        if lyr == "landcover" and pre:
            g = presimplify(g, pre)
        g.to_file(stage, layer=lyr, driver="GPKG")
    out = BENCH / f"{name}.pmtiles"
    out.unlink(missing_ok=True)
    t0 = time.time()
    subprocess.run(["ogr2ogr", "-f", "PMTiles", str(out), str(stage), "-dsco", "MINZOOM=4", "-dsco", f"MAXZOOM={mz}",
                    "-dsco", "EXTENT=4096", "-dsco", f"SIMPLIFICATION={simp}",
                    "-dsco", f"SIMPLIFICATION_MAX_ZOOM={simp_mz}", "-dsco", "MAX_SIZE=500000",
                    "-dsco", "MAX_FEATURES=200000", "-dsco", "NAME=bench", "-dsco", "TYPE=overlay"], check=True)
    r = {"bytes": out.stat().st_size, "seconds": round(time.time() - t0, 1), "variant": variant,
         "simplification": simp, "simplification_maxzoom": simp_mz, "maxzoom": mz, "landcover_presimplify_m": pre}
    log(f"  {name}: {r['bytes'] / 1e6:.2f} MB")
    return r


def vector(log=print) -> dict:
    src = vector_input(log)
    res = {n: vector_run(n, src, log) for n in VECTOR_RUNS}
    base = res["g0-production"]["bytes"]
    for r in res.values():
        r["change_pct"] = round(100 * (r["bytes"] - base) / base, 1)
    with (BENCH / "vector.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
    return res


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "vector"
    if what == "vector":
        print(json.dumps(vector(), indent=1))


# ---------------------------------------------------------------- raster pilots: source blocks (network, cached)

HIGHRES_Z = 19


def hopetown_blocks(workers: int = 4, log=print) -> list[Path]:
    """NOAA Dorian z15 blocks over the Hope Town pilot water, warped to z19 (EPSG:3857 RGBA GeoTIFF), cached."""
    import concurrent.futures as cf

    import shapely
    from shapely.geometry import shape

    from . import mask as M
    from .imagery import gdalio
    from .imagery import water as W
    box = get("bahamas").sub_boxes["hope-town-pilot"].bbox
    items = W.noaa_dorian_items(box)
    d = BENCH / "hopetown-noaa"
    d.mkdir(parents=True, exist_ok=True)
    vrt = d / "noaa.vrt"
    if not vrt.exists():
        lst = d / "noaa-files.txt"
        lst.write_text("\n".join("/vsicurl/" + i["href"] for i in items) + "\n", encoding="utf-8")
        gdalio.run("gdalbuildvrt", ["-q", "-input_file_list", str(lst), str(vrt)])
    foot = shapely.union_all([shape(i["geometry"]) for i in items])
    water = M.read_layer("bahamas", "marine").intersection(shapely.box(*box)).intersection(foot)
    todo = W.blocks(water)
    log(f"hope town: {len(items)} NOAA COGs, {len(todo)} z15 blocks")

    def one(b):
        out = d / f"{b[0]}-{b[1]}.tif"
        if not out.exists():
            tmp = out.with_suffix(".tmp.tif")
            W.warp_block(vrt, b[0], b[1], HIGHRES_Z, tmp, "bahamas", source="noaa-dorian",
                         note=f"bahamas bench hope town z15/{b[0]}/{b[1]} at z19")
            tmp.replace(out)
        return out

    with cf.ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, todo))


# ---------------------------------------------------------------- held-out NOAA blocks (0024 consequence)

HELDOUT_N = 10
HELDOUT_SEED = 2026
HELDOUT_AWAY_M = 5000.0     # at least this far from the Hope Town pilot box


def heldout_pick(n: int = HELDOUT_N, seed: int = HELDOUT_SEED) -> list[dict]:
    """z15 blocks under area-weighted random points in P2 or P3 inside the NOAA Dorian footprint, away from the
    Hope Town pilot. A point in an already drawn block is skipped."""
    import numpy as np
    import shapely

    from . import priority as P
    from .estimate_bahamas import noaa_footprint
    from .imagery import tiles as T
    from .mask import buffer_m
    ht = shapely.box(*get("bahamas").sub_boxes["hope-town-pilot"].bbox)
    target = shapely.union_all([P.read("P2"), P.read("P3")]).intersection(noaa_footprint()).difference(
        buffer_m(ht, HELDOUT_AWAY_M, crs=P.crs()))
    shapely.prepare(target)
    rng = np.random.default_rng(seed)
    w, s, e, nn = target.bounds
    out, seen = [], set()
    while len(out) < n:
        for lon, lat in zip(rng.uniform(w, e, 4096), rng.uniform(s, nn, 4096)):
            if not target.contains(shapely.Point(lon, lat)):
                continue
            x, y = T.tile_range([lon, lat, lon, lat], 15)[:2]
            if (x, y) not in seen:
                seen.add((x, y))
                out.append({"x": int(x), "y": int(y), "lon": round(float(lon), 5), "lat": round(float(lat), 5)})
            if len(out) == n:
                break
    return out


def heldout_blocks(workers: int = 4, log=print) -> list[tuple[Path, list[float]]]:
    """The held-out blocks at z19 (EPSG:3857 RGBA GeoTIFF, cached): [(path, block lon/lat bbox)]."""
    import concurrent.futures as cf

    from .imagery import gdalio
    from .imagery import tiles as T
    from .imagery import water as W
    d = BENCH / "heldout-noaa"
    d.mkdir(parents=True, exist_ok=True)
    sel = d / "blocks.json"
    if not sel.exists():
        sel.write_text(json.dumps(heldout_pick(), indent=1), encoding="utf-8")
    picks = json.loads(sel.read_text(encoding="utf-8"))
    log(f"held-out: {len(picks)} z15 blocks")

    def one(p):
        x, y = p["x"], p["y"]
        bb = T.tile_lonlat_bbox(15, x, y)
        out = d / f"{x}-{y}.tif"
        if not out.exists():
            items = W.noaa_dorian_items(bb)
            lst = d / f"{x}-{y}-files.txt"
            lst.write_text("\n".join("/vsicurl/" + i["href"] for i in items) + "\n", encoding="utf-8")
            vrt = d / f"{x}-{y}.vrt"
            gdalio.run("gdalbuildvrt", ["-q", "-input_file_list", str(lst), str(vrt)])
            tmp = out.with_suffix(".tmp.tif")
            r = W.warp_block(vrt, x, y, HIGHRES_Z, tmp, "bahamas", source="noaa-dorian",
                             note=f"bahamas held-out bench z15/{x}/{y} at z19")
            tmp.replace(out)
            log(f"  {x}-{y}: {len(items)} COGs, {r['bytes'] / 1e6:.1f} MB read, {r['seconds']} s")
        return out, list(bb)

    with cf.ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, picks))
