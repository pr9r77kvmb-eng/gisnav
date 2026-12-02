"""Pilot of a bottom-type layer from the Allen Coral Atlas benthic map (CC BY 4.0, decision 0034), one MGRS tile.

Options measured on the tile (default 17RRH, the Andros east side with Fresh Creek):
- vector (MVT in PMTiles, z11-14, overzoomed above): Sand dropped (it is the banks' default bottom and 90 % of the
  mapped area), the other classes kept as polygons, simplified by SIMPLIFY_M, polygons under a minimum area dropped;
  one build per minimum area in MIN_AREAS_M2;
- raster (palette PNG, 256 px tiles, z11-14, Sand transparent): the same four classes burnt at z14 resolution, z11-13
  by taking the most common class of each 2 x 2 block (estimated from z14 tile counts, not built).
Sizes are given per km2 of the tile's mapped non-sand area, and scaled to the national non-sand area of the atlas's
"Bahamas gisnav" statistics (a rough scale-up: polygon density varies).

`--pack` also makes packs/pilot-benthic: hard links to every file of packs/bahamas, the chosen vector build as
tiles/benthic-pilot.pmtiles, and the pilot style layers added to its own copies of manifest.json and the styles,
for screenshots. packs/bahamas is not touched (its files are only linked; the copies that change are new files).

    python scripts/benthic_pilot.py [--tile 17RRH] [--pack 2000]

Writes data/work/bahamas/benthic-pilot/. Result of 2026-12-02: decision 0035.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import shutil
import time
from pathlib import Path

import numpy as np

from gisnav import paths
from gisnav.land import tiles as LT
from gisnav.sdb import REGION, grid

GPKG = paths.DATA / "work" / "allen-coral-atlas" / "benthic.gpkg"
OUT = paths.work(REGION, "benthic-pilot")
CLASSES = ["Seagrass", "Coral/Algae", "Rock", "Rubble"]          # Sand: not drawn
MIN_AREAS_M2 = [0, 500, 2000]
SIMPLIFY_M = 3.0
TILE_CFG = {"minzoom": 11, "maxzoom": 14, "extent": 4096, "simplification": 4, "simplification_maxzoom": 2,
            "max_size": 5000000, "buffer": 8}
NATIONAL_KM2 = 33952.8 + 1902.0 + 1334.0 + 758.0                # "Bahamas gisnav" statistics.csv, non-sand classes
ATTRIBUTION = ("Bottom type: Allen Coral Atlas (2022), Benthic Map v2.0, (c) Allen Coral Atlas Partnership and "
               "Arizona State University, CC BY 4.0.")
COLOURS = {"Seagrass": ("#2e7d32", 0.28), "Coral/Algae": ("#e8743b", 0.6), "Rock": ("#7b5e45", 0.55),
           "Rubble": ("#c9a96e", 0.5)}
PALETTE = {"Seagrass": (46, 125, 50), "Coral/Algae": (232, 116, 59), "Rock": (123, 94, 69), "Rubble": (201, 169, 110)}


def read(tile: str):
    import pyogrio
    import rasterio
    from rasterio.warp import transform_bounds
    with rasterio.open(grid.workdir(20) / f"{tile}.tif") as s:
        crs = s.crs
        bb = transform_bounds(crs, "EPSG:4326", *s.bounds)
    g = pyogrio.read_dataframe(GPKG, bbox=bb)
    g = g[g["class"].isin(CLASSES)].to_crs(crs)
    return g, bb


def vector(g, min_area: float, tag: str) -> dict:
    import pyogrio
    h = g[g.area >= min_area].copy()
    h["geometry"] = h.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    h = h[~h.geometry.is_empty].rename(columns={"class": "bottom"}).to_crs("EPSG:4326")
    gp = OUT / f"benthic-{tag}.gpkg"
    gp.unlink(missing_ok=True)
    pyogrio.write_dataframe(h, gp, layer="benthic")
    out = OUT / f"benthic-{tag}.pmtiles"
    LT.gdal_pmtiles(gp, out, {"benthic": {"target_name": "benthic", "minzoom": 11, "maxzoom": 14}},
                    ATTRIBUTION, log=lambda *a: None, name="benthic-pilot", tile_cfg=TILE_CFG)
    nv = int(sum(len(p.exterior.coords) + sum(len(i.coords) for i in p.interiors) for p in h.to_crs(g.crs).geometry))
    return {"polygons": len(h), "vertices": nv, "km2": round(float(h.to_crs(g.crs).area.sum()) / 1e6, 1),
            "bytes": out.stat().st_size}


def raster(g, bb) -> dict:
    """Palette PNG tiles at z14 over the tile's box; bytes of z14, z11-13 estimated as a third more."""
    from PIL import Image
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    z = 14
    n = 2 ** z

    def tx(lon):
        return int((lon + 180) / 360 * n)

    def ty(lat):
        return int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)

    x0, x1, y0, y1 = tx(bb[0]), tx(bb[2]), ty(bb[3]), ty(bb[1])
    m = g.to_crs("EPSG:3857")
    size = 2 * math.pi * 6378137 / n                       # metres (mercator) per tile
    code = m["class"].map({c: i + 1 for i, c in enumerate(CLASSES)}).astype(np.uint8)
    pal = [0, 0, 0] + [v for c in CLASSES for v in PALETTE[c]]
    total, tiles, nonempty = 0, 0, 0
    for ty_ in range(y0, y1 + 1, 8):                       # 8 x 8 tile chunks
        for tx_ in range(x0, x1 + 1, 8):
            ox = -math.pi * 6378137 + tx_ * size
            oy = math.pi * 6378137 - ty_ * size
            w = min(8, x1 + 1 - tx_)
            h = min(8, y1 + 1 - ty_)
            tr = from_origin(ox, oy, size / 256, size / 256)
            from shapely.geometry import box
            sel = m[m.intersects(box(ox, oy - h * size, ox + w * size, oy))]
            if not len(sel):
                tiles += w * h
                continue
            arr = rasterize(zip(sel.geometry, code[sel.index]), out_shape=(h * 256, w * 256), transform=tr, fill=0,
                            dtype=np.uint8)
            for j in range(h):
                for i in range(w):
                    t = arr[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256]
                    tiles += 1
                    if not t.any():
                        continue
                    im = Image.fromarray(t, "P")
                    im.putpalette(pal)
                    buf = io.BytesIO()
                    im.save(buf, "PNG", optimize=True, transparency=0)
                    total += buf.tell()
                    nonempty += 1
    return {"z14_tiles": tiles, "z14_nonempty": nonempty, "z14_bytes": total, "bytes_z11_14_est": int(total * 4 / 3)}


def style_layers(src: str = "benthic-pilot") -> list[dict]:
    meta = {"gisnav:order": 120, "gisnav:group": "Bottom type", "gisnav:display": "base"}
    out = []
    for c in CLASSES:
        col, op = COLOURS[c]
        out.append({"id": f"benthic-{c.lower().replace('/', '-')}", "type": "fill", "source": src,
                    "source-layer": "benthic", "minzoom": 11, "filter": ["==", ["get", "bottom"], c],
                    "metadata": meta, "paint": {"fill-color": col, "fill-opacity": op,
                                                "fill-outline-color": col if c != "Seagrass" else "rgba(0,0,0,0)"}})
    return out


def make_pack(build: Path, bbox) -> Path:
    import hashlib
    src, dst = paths.pack(REGION), paths.DATA.parent / "packs" / "pilot-benthic"
    if dst.exists():
        shutil.rmtree(dst)
    for root, _, files in os.walk(src):
        r = Path(root)
        (dst / r.relative_to(src)).mkdir(parents=True, exist_ok=True)
        for f in files:
            os.link(r / f, dst / r.relative_to(src) / f)
    tgt = dst / "tiles" / "benthic-pilot.pmtiles"
    shutil.copyfile(build, tgt)
    man = json.loads((src / "manifest.json").read_text())
    man["pack_id"] = "pilot-benthic"
    man["layers"].append({"id": "benthic-pilot", "file": "tiles/benthic-pilot.pmtiles", "kind": "vector",
                          "encoding": "mvt", "minzoom": 11, "maxzoom": 14, "bounds": [round(v, 7) for v in bbox],
                          "sources": ["allen-coral-atlas"], "vector_layers": ["benthic"],
                          "description": "Pilot: bottom type from the Allen Coral Atlas benthic map.",
                          "size_bytes": tgt.stat().st_size,
                          "sha256": hashlib.sha256(tgt.read_bytes()).hexdigest()})
    changed = [tgt]
    for sp in (dst / "styles").glob("*.json"):
        changed.append(sp)
        s = json.loads(sp.read_text())
        s["sources"]["benthic-pilot"] = {"type": "vector", "url": "pmtiles://{PACK}/tiles/benthic-pilot.pmtiles",
                                         "attribution": ATTRIBUTION}
        ids = [l["id"] for l in s["layers"]]
        at = next((i for i, x in enumerate(ids) if x.startswith("sdb-contour")), len(ids))   # above bands, under lines
        s["layers"][at:at] = style_layers()
        sp.unlink()
        sp.write_text(json.dumps(s))
    files = {f["path"]: f for f in man["files"]}
    for p in changed:                                 # the server serves only listed files with their size and hash
        rel = p.relative_to(dst).as_posix()
        b = p.read_bytes()
        files[rel] = {"path": rel, "size_bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    man["files"] = sorted(files.values(), key=lambda f: f["path"])
    man["total_bytes"] = sum(f["size_bytes"] for f in man["files"])
    (dst / "manifest.json").unlink()
    (dst / "manifest.json").write_text(json.dumps(man, indent=1))
    return dst


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", default="17RRH")
    ap.add_argument("--pack", type=int, help="make packs/pilot-benthic with the vector build of this minimum area")
    ap.add_argument("--pack-only", default=None, help="skip the measurements; build tag for the pack, e.g. min500")
    a = ap.parse_args()
    t0 = time.time()
    if a.pack_only:
        _, bb = read(a.tile)
        print("pack:", make_pack(OUT / f"benthic-{a.tile}-{a.pack_only}.pmtiles", bb))
        return
    g, bb = read(a.tile)
    rep = {"tile": a.tile, "bbox": [round(v, 4) for v in bb], "simplify_m": SIMPLIFY_M,
           "non_sand_km2": round(float(g.area.sum()) / 1e6, 1),
           "by_class_km2": {c: round(float(g[g["class"] == c].area.sum()) / 1e6, 1) for c in CLASSES},
           "polygons": len(g), "vector": {}, "national_non_sand_km2": NATIONAL_KM2}
    print(f"{a.tile}: {len(g)} non-sand polygons, {rep['non_sand_km2']} km2 {rep['by_class_km2']}", flush=True)
    for ma in MIN_AREAS_M2:
        v = vector(g, ma, f"{a.tile}-min{ma}")
        v["kb_per_km2"] = round(v["bytes"] / 1e3 / rep["non_sand_km2"], 1)
        v["national_mb_est"] = round(v["kb_per_km2"] * NATIONAL_KM2 / 1e3, 0)
        v["area_kept"] = round(v["km2"] / rep["non_sand_km2"], 4)
        rep["vector"][ma] = v
        print(f"  vector min {ma} m2: {v}  ({time.time() - t0:.0f} s)", flush=True)
    r = raster(g, bb)
    r["kb_per_km2"] = round(r["bytes_z11_14_est"] / 1e3 / rep["non_sand_km2"], 1)
    r["national_mb_est"] = round(r["kb_per_km2"] * NATIONAL_KM2 / 1e3, 0)
    rep["raster_png"] = r
    print(f"  raster: {r}  ({time.time() - t0:.0f} s)", flush=True)
    (OUT / f"report-{a.tile}.json").write_text(json.dumps(rep, indent=1))
    if a.pack is not None:
        print("pack:", make_pack(OUT / f"benthic-{a.tile}-min{a.pack}.pmtiles", bb))


if __name__ == "__main__":
    main()
