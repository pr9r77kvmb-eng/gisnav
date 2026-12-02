"""Known-flats check of the satellite depths (decision 0032): how much of the water drawn on known tidal flats reads
deeper than 1.5 m.

Flats, three sets:
- osm: OSM wetland=tidalflat and natural=mud (Geofabrik bahamas-261129.osm.pbf, multipolygons);
- aca-trf: Allen Coral Atlas geomorphic class "Terrestrial Reef Flat" ("broad, flat, shallow to semi-exposed area
  ... directly attached to land", Class-Descriptions-Geomorphic-Maps-v3.pdf), CC BY 4.0, 0034;
- andros-west: aca-trf inside ANDROS_WEST (the flats along the west side of Andros).
Each set is burnt onto every depth raster as drawn: the 10 m raster where a tile has one (sdb/depth10), else the
20 m raster (sdb/depth). Per set (areas in km2, summed over tiles): water (band 1 1..CAP), of not-water (0), of no depth (no raster pixel,
land or a tile that ships none); the share of the water deeper than 1.5 m and 3 m; the same for the routing band
on routed water. Tiles overlap and the product takes the shoaler side, so the deep shares here can only be higher
than what is drawn.

    python scripts/sdb_flats_check.py

Writes data/work/bahamas/sdb/flats-check.json. Pass mark set in the handoff before the run: a mask rule if more than
2 % of the drawn water on the flats reads deeper than 1.5 m. Result of 2026-12-02: decision 0032, "Known flats".
"""
from __future__ import annotations

import json
import time

import numpy as np

from gisnav import paths
from gisnav.sdb import REGION, grid

PBF = paths.DATA / "raw" / "osm-geofabrik" / "bahamas-261129.osm.pbf"
GEOM = paths.DATA / "work" / "allen-coral-atlas" / "geomorphic.gpkg"
ANDROS_WEST = (-78.6, 23.6, -78.0, 25.25)
DEEP_CM = (150, 300)


def flats():
    import geopandas as gpd
    import pyogrio
    from shapely.geometry import box
    osm = pyogrio.read_dataframe(PBF, layer="multipolygons", columns=["natural", "other_tags"])
    t = osm.other_tags.fillna("")
    osm = osm[t.str.contains('"wetland"=>"tidalflat"', regex=False) | (osm.natural == "mud")]
    bb = (-80.5, 20.8, -72.6, 27.5)
    trf = pyogrio.read_dataframe(GEOM, bbox=bb, where="class = 'Terrestrial Reef Flat'")
    aw = trf[trf.intersects(box(*ANDROS_WEST))]
    return {"osm": gpd.GeoDataFrame(geometry=osm.geometry.values, crs=4326),
            "aca-trf": gpd.GeoDataFrame(geometry=trf.geometry.values, crs=4326),
            "andros-west": gpd.GeoDataFrame(geometry=aw.geometry.values, crs=4326)}


def main() -> None:
    import rasterio
    from rasterio.features import rasterize
    from rasterio.warp import transform_bounds
    from shapely.geometry import box

    t0 = time.time()
    sets = flats()
    for k, g in sets.items():
        print(f"{k}: {len(g)} polygons, {g.to_crs(6933).area.sum() / 1e6:.1f} km2", flush=True)
    hd = {p.stem for p in grid.workdir(10).glob("*.tif")}
    tifs = [grid.workdir(10) / f"{c}.tif" for c in sorted(hd)]
    tifs += [p for p in sorted(grid.workdir(20).glob("*.tif")) if p.stem not in hd]
    acc = {k: {"water": 0, "dry": 0, "nodepth": 0, "deep": {c: 0 for c in DEEP_CM}, "routed": 0,
               "route_deep": {c: 0 for c in DEEP_CM}, "tiles": {}} for k in sets}
    for tif in tifs:
        with rasterio.open(tif) as s:
            bb = transform_bounds(s.crs, "EPSG:4326", *s.bounds)
            px_km2 = abs(s.res[0] * s.res[1]) / 1e6
            sel = {k: g[g.intersects(box(*bb))] for k, g in sets.items()}
            if not any(len(v) for v in sel.values()):
                continue
            d, rt = s.read(1), s.read(3)
            for k, g in sel.items():
                if not len(g):
                    continue
                m = rasterize(g.to_crs(s.crs).geometry, out_shape=d.shape, transform=s.transform, fill=0,
                              dtype=np.uint8).astype(bool)
                w = m & (d > 0)
                a = acc[k]
                a["water"] += float(w.sum()) * px_km2
                a["dry"] += float((m & (d == 0)).sum()) * px_km2
                a["nodepth"] += float((m & (d == grid.NODATA)).sum()) * px_km2
                for c in DEEP_CM:
                    a["deep"][c] += float((w & (d > c)).sum()) * px_km2
                r = m & (rt > 0)
                a["routed"] += float(r.sum()) * px_km2
                for c in DEEP_CM:
                    a["route_deep"][c] += float((r & (rt > c)).sum()) * px_km2
                if w.any():
                    a["tiles"][f"{tif.parent.name}/{tif.stem}"] = {
                        "water_km2": round(float(w.sum()) * px_km2, 2),
                        "deep_1_5m": round(float((w & (d > 150)).sum()) / float(w.sum()), 4),
                        "routed_deep_1_5m": round(float((r & (rt > 150)).sum()) / max(1, int(r.sum())), 4)}
        print(f"{tif.parent.name}/{tif.stem} {time.time() - t0:.0f} s", flush=True)
    rep = {}
    for k, a in acc.items():
        rep[k] = {"water_km2": round(a["water"], 1), "dry_km2": round(a["dry"], 1),
                  "nodepth_km2": round(a["nodepth"], 1),
                  "deep_share": {f">{c / 100:g} m": round(a["deep"][c] / max(1, a["water"]), 4) for c in DEEP_CM},
                  "routed_km2": round(a["routed"], 1),
                  "route_deep_share": {f">{c / 100:g} m": round(a["route_deep"][c] / max(1, a["routed"]), 4)
                                       for c in DEEP_CM},
                  "worst_tiles": dict(sorted(a["tiles"].items(), key=lambda kv: -kv[1]["deep_1_5m"])[:6])}
        print(k, json.dumps({x: rep[k][x] for x in rep[k] if x != "worst_tiles"}), flush=True)
        print("  worst:", rep[k]["worst_tiles"], flush=True)
    out = paths.work(REGION, "sdb") / "flats-check.json"
    out.write_text(json.dumps(rep, indent=1))
    print(out, f"({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
