"""Shapes for roads that stand in the printed tables but have no line in the Forest Service data (#1184): taken from the
drawing of the sheet, only where the number label is beside the line and the drawn length equals the printed miles.

Run from the repo root after landuse_b1b_drawing.py: PYTHONPATH=src python scripts/oneoff/landuse_b1b_shapes.py WORK_DIR
Writes WORK_DIR/shapes.geojson (candidates with label distance and both lengths). Roads that do not fit are listed and left out.
"""
import collections
import itertools
import math
import sys
from pathlib import Path

import geopandas as gpd
import shapely

from gisnav.land import landuse, printed

B = Path(sys.argv[1])
L, T, R = (gpd.read_file(B / "drawn.gpkg", layer=x) for x in ("lines", "labels", "records"))
box = gpd.GeoSeries([shapely.segmentize(shapely.box(-111.30, 42.70, -109.20, 45.20), 0.05)], crs=4326).to_crs(5070).iloc[0]
rows = printed.read(landuse.RULES_PATH.parent / "mvum_printed" / "custer-gallatin-2025.tsv")
have = {printed.number(n) for c, n in zip(R.code, R.num) if c == "pr"}
known = shapely.union_all(R[R.code == "pr"].geometry.buffer(20).values)
season = {s: shapely.union_all(g.geometry.buffer(20).values) for s, g in L[L.kind == "season"].groupby("sheet")}
MI = 1609.344


def features(sheet):
    """Drawn lines once each (road edges are drawn twice), without what a Forest Service record already covers."""
    out = []
    for g in L[(L.sheet == sheet) & (L.kind == "drawn") & L.intersects(box)].geometry:
        for q in shapely.get_parts(shapely.line_merge(g)) if g.geom_type != "LineString" else [g]:
            q = shapely.remove_repeated_points(q, 0.5)
            if q.length < 15 or q.intersection(known).length > 0.8 * q.length:
                continue
            if not any(q.hausdorff_distance(p) < 15 for p in out if abs(p.length - q.length) < 40):
                out.append(q)
    return out


want = collections.OrderedDict()
for r in rows:
    if printed.family(r) == "road":
        want.setdefault((r["sheet"], printed.number(r["number"]), r["from"], r["to"]), []).append(r)      # a road can be drawn in one line per row


def join(c):
    """Lines that touch end to end (within 25 m) as one line, else None."""
    c = [list(p.coords) for p in c]
    cur = c.pop(0)
    d = lambda a, b: math.dist(a[:2], b[:2])
    while c:
        for i, q in enumerate(c):
            if min(d(cur[-1], q[0]), d(cur[-1], q[-1]), d(cur[0], q[0]), d(cur[0], q[-1])) > 25:
                continue
            if min(d(cur[-1], q[0]), d(cur[-1], q[-1])) > 25:
                cur = cur[::-1]
            cur = cur + (q if d(cur[-1], q[0]) <= d(cur[-1], q[-1]) else q[::-1])
            c.pop(i)
            break
        else:
            return None
    return shapely.LineString(cur)


feats = {s: features(s) for s in ("GMF", "GMB", "ABW", "ABE")}
used, out, bad = {}, [], []
for (s, n, _, _), rs in want.items():
    t = T[(T.sheet == s) & (T.n == n) & T.within(box)]
    if n in have or t.empty:
        continue
    miles = max(float(r["to"]) for r in rs) - min(float(r["from"]) for r in rs)
    tol = max(0.02, (0.04 if miles < 0.6 else 0.1) * miles)
    pts = shapely.union_all(t.geometry.values)
    near = sorted((p for p in feats[s] if p.distance(pts) < 900), key=lambda p: p.distance(pts))
    best = None
    for k in (1, 2, 3, 4):                       # a road can be drawn in up to four pieces that touch end to end
        for c in itertools.combinations(near[:12], k):
            if abs(sum(p.length for p in c) / MI - miles) > tol:
                continue
            m = join(c)
            if m is None:
                continue
            score = m.distance(pts) + 100 * (k - 1) + 3000 * abs(m.length / MI / miles - 1)
            if best is None or score < best[0]:
                best = (score, m, k)
    if best is None:
        bad.append((s, n, rs[0]["name"], round(miles, 3), "label_m", [round(p.distance(pts)) for p in near[:6]], [round(p.length / MI, 3) for p in near[:6]]))
        continue
    g = best[1]
    out.append({"sheet": s, "num": n, "name": rs[0]["name"], "bmp": min(float(r["from"]) for r in rs), "print_mi": round(miles, 3), "drawn_mi": round(g.length / MI, 3),
                "label_m": round(g.distance(pts)), "pieces": best[2], "seasonal": any(r["section"].endswith("S") for r in rs),
                "band": round(g.intersection(season[s]).length / g.length, 2), "geometry": g})
o = gpd.GeoDataFrame(out, crs=5070)
over = [(a.num, b.num) for a, b in itertools.combinations(o.itertuples(), 2) if a.geometry.buffer(15).intersection(b.geometry).length > 0.3 * min(a.geometry.length, b.geometry.length)]
print(o.drop(columns="geometry").to_string())
print("one line taken for two numbers:", over)
print("no fit:", *bad, sep="\n  ")
o.to_file(B / "shapes.geojson", driver="GeoJSON")
