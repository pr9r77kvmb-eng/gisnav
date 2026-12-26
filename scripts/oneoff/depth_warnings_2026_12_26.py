"""Writes curated/bahamas-depth-warnings.geojson from the outputs of the old-chart check (task #1084; decision 0061).

    python scripts/oneoff/depth_warnings_2026_12_26.py [data/work/bahamas/oldcharts-1084]

heads: the uncertain cells (score 2 or more) inside the box of an area whose verdict is "contradicted", and the search circle of each
       contradicted place (contradicted-places.geojson).
shoals: ROUND_M round each charted laser sounding under 3 m of tile 17QNG that our layer shows over 5 m deep (qng-soundings.csv)."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import shapes
from rasterio.transform import Affine
from scipy import ndimage as ndi

from gisnav import paths, regions

ROUND_M, SMALL_CELLS, SIMPLIFY_M = 1000.0, 10, 60.0
S = Path(sys.argv[1]) if len(sys.argv) > 1 else paths.DATA / "work/bahamas/oldcharts-1084"
crs = regions.get("bahamas").rules["metric_crs"]
fwd, inv = Transformer.from_crs(4326, crs, always_xy=True), Transformer.from_crs(crs, 4326, always_xy=True)
to = lambda g, t: shapely.transform(g, lambda c: np.column_stack(t.transform(c[:, 0], c[:, 1])))

v = [f for f in json.loads((S / "out/certainty-verdicts.geojson").read_text())["features"]
     if f["properties"]["verdict"] == "contradicted" and f["geometry"]]
z, g = np.load(S / "work/score.npz"), np.load(S / "work/grid.npz")
low, T = z["low"] & g["mask"] & np.isfinite(g["new"]), Affine(*g["tr"])
parts = []
for f in v:
    x0, y0, x1, y1 = shapely.geometry.shape(f["geometry"]).bounds
    lon, lat = T.c + (np.arange(low.shape[1]) + .5) * T.a, T.f + (np.arange(low.shape[0]) + .5) * T.e
    m = low & ((lat > y0) & (lat < y1))[:, None] & ((lon > x0) & (lon < x1))[None]
    print(f["properties"]["name"], "cells", int(m.sum()))
    m = ndi.binary_closing(m, np.ones((3, 3)))                 # one-cell gaps of the 100 m grid
    lab, n = ndi.label(m)
    size = np.bincount(lab.ravel())
    size[0] = 0
    m = (size >= SMALL_CELLS)[lab]
    parts += [to(shapely.geometry.shape(s), fwd) for s, k in shapes(m.astype("uint8"), mask=m, transform=T) if k]
pl = json.loads((S / "out/contradicted-places.geojson").read_text())["features"]
parts += [to(shapely.geometry.shape(f["geometry"]), fwd).buffer(f["properties"]["circle_m"], 12) for f in pl]
heads = shapely.simplify(shapely.union_all(shapely.make_valid(np.array(parts, object))), SIMPLIFY_M)
q = [r for r in csv.DictReader(open(S / "out/qng-soundings.csv")) if r["tile"] == "17QNG" and r["med0"] and float(r["depth_m"]) < 3]
bad = [r for r in q if float(r["med0"]) > 5]
print("17QNG: charted shoals under 3 m", len(q), "shown over 5 m", len(bad))
shoals = shapely.simplify(shapely.union_all([to(shapely.Point(float(r["lon"]), float(r["lat"])), fwd).buffer(ROUND_M, 12) for r in bad]), 20)


def feature(kind, geom, **p):
    print(kind, round(geom.area / 1e6, 1), "km2")
    return {"type": "Feature", "properties": {"kind": kind, **p, "km2": round(geom.area / 1e6, 1)},
            "geometry": json.loads(shapely.to_geojson(shapely.set_precision(to(geom, inv), 1e-5)))}


out = {"type": "FeatureCollection", "name": "bahamas-depth-warnings",
       "description": "Water where an old chart or a chart's laser survey contradicts our satellite depths (decision 0061, owner 2026-12-25), read "
                      "by gisnav.depthwarn: a tint on the map and a caution for the router. No depth is changed. Water outside is not thereby checked.",
       "features": [
           feature("heads", heads, why="coral heads, not all shown here: go by eye (US chart of 1882 marks heads our depths miss)", src="ho-26b",
                   area="North Exuma bank", evidence="7 of 69 charted shoals and rocks missing, 4 clear in pictures (#1084)"),
           feature("shoals", shoals, why="charted shoals under 10 ft are missing from our depths near here", src="noaa-enc", area="West of Cay Sal Bank",
                   evidence=f"{len(bad)} of {len(q)} charted laser soundings under 3 m read over 5 m in our layer (#1084)")]}
(paths.REPO / "curated/bahamas-depth-warnings.geojson").write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
