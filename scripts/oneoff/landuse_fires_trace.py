"""The outline of the Three Queens Fire closure (order 06-17-03-2026-47), read off the Forest Service's own map of the order (#1208).

The map (Exhibit A, InciWeb) is a georeferenced PDF that holds one picture of 1275 x 1650 points; a point is 17 m. The closure is a red
line with a red glow inside it. Steps: red points, close the gaps, fill from outside, drop the closed roads that stick out, take off half the
drawn line (26 m), simplify by 12 m. By hand: the line under the trailhead sign at Pete Lake (4 points) and the straight east side.
Check: where the closure shares its line with the Forest Service's data of the order before (-45; south side, Road 4930), the two lie
6 to 8 m apart in the middle, 22 m at the 90th percentile.

Run from the repo root: PYTHONPATH=src python scripts/oneoff/landuse_fires_trace.py MAP.pdf OLD_ORDERS.geojson OUT.geojson
"""
import io
import re
import sys

import geopandas as gpd
import numpy as np
import rasterio.features as rf
import shapely
from PIL import Image, ImageDraw
from pyproj import CRS, Transformer
from scipy import ndimage as nd

pdf, old, out = sys.argv[1:4]
R6 = CRS.from_proj4("+proj=aea +lat_1=43 +lat_2=48 +lat_0=34 +lon_0=-120 +x_0=600000 +y_0=0 +datum=NAD83 +units=m")
b = open(pdf, "rb").read()
m = re.search(rb"12 0 obj\s*(<<.*?>>)\s*stream\r?\n", b, re.S)
im = np.asarray(Image.open(io.BytesIO(b[m.end():m.end() + int(re.search(rb"/Length (\d+)", m[1])[1])])).convert("RGB")).astype(int)
# the map frame of the PDF: /BBox [21.6 198 590.4 770.4] on a page of 612 x 792, its corners as /GPTS (lat, lon)
corners = [(47.32992, -121.33397), (47.51363, -121.33847), (47.51636, -121.06881), (47.33264, -121.06521)]
at = np.array([Transformer.from_crs(4269, R6, always_xy=True).transform(x, y) for y, x in corners])
px = np.array([[45, 1237.5], [45, 45], [1230, 45], [1230, 1237.5]])
M = np.linalg.lstsq(np.c_[px, np.ones(4)], at, rcond=None)[0]
a = im[45:1237, 45:1230]
R, G, B = a[..., 0], a[..., 1], a[..., 2]
glow = R - (G + B) / 2 > 70
hand = Image.new("1", (a.shape[1], a.shape[0]))
ImageDraw.Draw(hand).line([(630, 506), (640, 515), (648, 532), (650, 546)], fill=1, width=3)
line = nd.binary_closing((glow & (R > 150)) | np.asarray(hand), structure=np.ones((3, 3)), iterations=2)
east = int(np.flatnonzero((glow & (R > 200))[840:980].sum(0) > 120).max())
line[700:985, east + 1:] = False
lab, _ = nd.label(~line)
fill = lab != lab[2, 600]


def disk(r):
    return np.hypot(*np.ogrid[-r:r + 1, -r:r + 1]) <= r


core = nd.binary_opening(fill, structure=disk(7))
spit = np.zeros_like(core)
spit[540:592, 630:672] = True          # the narrow end south of Cooper Lake
core |= nd.binary_opening(fill, structure=disk(1)) & spit
lab, n = nd.label(core)
core = nd.binary_fill_holes(lab == 1 + np.argmax(nd.sum(core, lab, range(1, n + 1))))
q = max((shapely.geometry.shape(g) for g, _ in rf.shapes(core.astype("uint8"), mask=core)), key=lambda p: p.area)
q = shapely.transform(q, lambda c: np.c_[c + 45, np.ones(len(c))] @ M)
q = max(shapely.get_parts(q.buffer(-26, join_style="mitre", mitre_limit=2)), key=lambda p: p.area).simplify(12)
print(f"{q.area / 4046.86:,.0f} acres, {shapely.get_num_coordinates(q)} points")
g = gpd.read_file(old).to_crs(R6)
ring45 = g[g.ClosureOrderNumber.str.endswith("-45")].geometry.iloc[0].exterior
xy = shapely.get_coordinates(shapely.segmentize(q.exterior, 17))
d = shapely.distance(shapely.points(xy), ring45)
for name, part in (("south side", xy[:, 1] < q.bounds[1] + 700), ("Road 4930", (xy[:, 0] < q.bounds[0] + 6000) & (xy[:, 1] > q.bounds[1] + 700))):
    v = d[part & (d < 150)]
    print(name, len(v), "points; metres apart, 50th and 90th percentile:", np.percentile(v, [50, 90]).round(1))
gpd.GeoSeries([q], crs=R6).to_crs(4326).to_file(out, driver="GeoJSON")
