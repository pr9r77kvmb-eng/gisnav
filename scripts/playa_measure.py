"""Owner item 5: what does dropping intermittent/playa NHD lakes save in the canyon-country lake imagery?

Reads data/work/<region>/inland/inland-full.gpkg and the finished imagery store (read only). Writes out/playa/measure.json.
Tiles are counted as saved when they touch an excluded lake and no kept lake (shared edge tiles stay).
"""
import json
import sqlite3
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from shapely.ops import unary_union

from gisnav import paths

MIN_KM2 = 0.5
# NHD FCODEs: 36100 playa, 39001 / 39005 / 39011 lake-pond intermittent (39011 and 39005 from memory of the NHD catalogue)
DRY = {36100, 39001, 39005, 39011}


def imagery_excluded(g):
    return g.fcode.isin(DRY) & g["class"].isin(["lake", "pond"])
ROOT = Path(__file__).resolve().parents[1]


def water(region):
    g = gpd.read_file(paths.DATA / "work" / region / "inland" / "inland-full.gpkg", layer="water", engine="pyogrio")
    g = g[g.geometry.notna()].copy()
    g["km2"] = g.to_crs(5070).area / 1e6
    return g


def tile_boxes(z, x, y):
    n = 2.0 ** z
    lon = lambda t: t / n * 360 - 180  # noqa: E731
    lat = lambda t: np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * t / n))))  # noqa: E731
    return shapely.box(lon(x), lat(y + 1), lon(x + 1), lat(y))


def main():
    out = {"min_km2": MIN_KM2, "regions": {}}
    for region in ("canyon-country", "greater-yellowstone"):
        g = water(region)
        big = g[g.km2 >= MIN_KM2]
        ex = imagery_excluded(big)
        d = {"imaged_lakes": len(big), "imaged_km2": round(float(big.km2.sum()), 1), "excluded_lakes": int(ex.sum()),
             "excluded_km2": round(float(big[ex].km2.sum()), 1),
             "excluded": big[ex][["name", "fcode", "km2"]].round(2).to_dict("records"),
             "excluded_all_sizes": int(imagery_excluded(g).sum())}
        out["regions"][region] = d
        if region == "canyon-country" and ex.any():
            drop = shapely.make_valid(unary_union(big[ex].geometry.values))
            keep = shapely.make_valid(unary_union(big[~ex].geometry.values))
            db = sqlite3.connect(f"file:{paths.DATA / 'work' / region / 'imagery' / 'water-canyon-country-q90.sqlite'}?mode=ro", uri=True)
            tot = db.execute("select count(*), sum(length(data)) from tiles").fetchone()
            d["store_tiles"], d["store_mb"] = tot[0], round(tot[1] / 2 ** 20, 1)
            saved, per_z = 0, {}
            shapely.prepare(drop)
            shapely.prepare(keep)
            for z in range(10, 19):
                x0, y0, x1, y1 = drop.bounds
                n = 2.0 ** z
                tx = lambda lon: int((lon + 180) / 360 * n)  # noqa: E731
                ty = lambda lat: int((1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n)  # noqa: E731
                rows = np.array(db.execute("select x,y,length(data) from tiles where z=? and x between ? and ? and y between ? and ?",
                                           (z, tx(x0), tx(x1), ty(y1), ty(y0))).fetchall(), dtype=np.int64).reshape(-1, 3)
                if not len(rows):
                    continue
                b = tile_boxes(z, rows[:, 0], rows[:, 1])
                m = shapely.intersects(b, drop) & ~shapely.intersects(b, keep)
                per_z[z] = {"tiles": int(m.sum()), "mb": round(float(rows[m, 2].sum()) / 2 ** 20, 1)}
                saved += int(rows[m, 2].sum())
            d["saved_by_zoom"], d["saved_mb"] = per_z, round(saved / 2 ** 20, 1)
    (ROOT / "out" / "playa").mkdir(parents=True, exist_ok=True)
    (ROOT / "out" / "playa" / "measure.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    sys.exit(main())
