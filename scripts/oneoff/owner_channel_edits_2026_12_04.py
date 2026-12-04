"""Owner channel edits, 2026-12-04 (owner screenshots):
1. Bimini bank side: the red connector bypassing the shallows east of South Bimini replaces the shallow parts of
   rt-cat-cay-bimini-east and ais-cat-cay-bimini-east; rt-gun-cay-bimini-east joins the connector at its west end.
2. rt-bimini-chub-bank and ais-bimini-chub-bank collapse into one line: the average of the two, moved toward deeper
   water on the depth raster.
Usage: python edit_channels.py <curated.geojson> <red_ll.json> [--write]
"""
import json
import math
import sys
from datetime import datetime, timezone

import numpy as np
from pyproj import Transformer
from shapely.geometry import LineString, Point
from shapely.ops import substring

from gisnav import waterroute as WR
from gisnav.depthconf import _raster_reader

CUR, RED = sys.argv[1], sys.argv[2]
WRITE = "--write" in sys.argv
T = Transformer.from_crs(4326, 32617, always_xy=True)
NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def to_m(cs):
    xs, ys = T.transform([c[0] for c in cs], [c[1] for c in cs])
    return LineString(list(zip(xs, ys)))


def to_ll(line):
    xs, ys = T.transform(*zip(*line.coords), direction="INVERSE")
    return [[round(x, 6), round(y, 6)] for x, y in zip(xs, ys)]


def rev(line):
    return LineString(list(line.coords)[::-1])


def join(*parts):
    out = []
    for p in parts:
        for c in p.coords:
            if not out or math.dist(out[-1], c) > 1.0:
                out.append(c)
    return LineString(out)


d = json.load(open(CUR, encoding="utf-8"))
F = {f["id"]: f for f in d["features"]}
raw = json.load(open(RED))

# ---- 1. the red connector: light smoothing of the traced stroke, then simplified to 10 m
xy = np.array(to_m(raw).coords)
sm = xy.copy()
sm[1:-1] = (xy[:-2] + xy[1:-1] + xy[2:]) / 3
red = LineString(sm).simplify(10)
print(f"red connector {red.length / 1000:.2f} km, {len(red.coords)} points")


def crossing_along(line, other):
    x = line.intersection(other)
    pts = list(getattr(x, "geoms", [x]))
    assert len(pts) == 1, pts
    return line.project(pts[0]), other.project(pts[0])


def vertex_along(line, i):
    return line.project(Point(line.coords[i]))


new = {}
# rt-cat-cay-bimini-east: Cat Cay (v0) .. crossing with the connector near v2, the connector back to the junction,
# then v4 (junction) .. Bimini as charted
L = to_m(F["rt-cat-cay-bimini-east"]["geometry"]["coordinates"])
a_line, a_red = crossing_along(L, red)
j = vertex_along(L, 4)
new["rt-cat-cay-bimini-east"] = join(substring(L, 0, a_line), rev(substring(red, 0, a_red)), substring(L, j, L.length))
# ais-cat-cay-bimini-east: Cat Cay .. crossing on the AIS trunk, the connector back to the junction, v37 .. Bimini
L = to_m(F["ais-cat-cay-bimini-east"]["geometry"]["coordinates"])
a_line, a_red = crossing_along(L, red)
j = vertex_along(L, 37)
new["ais-cat-cay-bimini-east"] = join(substring(L, 0, a_line), rev(substring(red, 0, a_red)), substring(L, j, L.length))
# rt-gun-cay-bimini-east: Gun Cay .. v10 as charted, then the whole connector back to the junction (its stub v10-v11
# into the shallows' south end is dropped); the junction is rt-cat-cay v4, where the Bimini legs start
L = to_m(F["rt-gun-cay-bimini-east"]["geometry"]["coordinates"])
jct = Point(to_m(F["rt-cat-cay-bimini-east"]["geometry"]["coordinates"]).coords[4])
new["rt-gun-cay-bimini-east"] = join(substring(L, 0, vertex_along(L, 10)), rev(red), LineString([red.coords[0], jct.coords[0]]))

# ---- 2. Bimini - Chub Cay: one line
rd_path, _ = WR.depth_source("bahamas")
at = _raster_reader(rd_path)
LAND, DEEP, NODATA = WR.LAND, WR.DEEP, WR.NODATA


import glob
import rasterio
from rasterio.windows import from_bounds
SDB = []
for f in sorted(glob.glob(str(rd_path.parents[1] / "sdb" / "depth" / "*.tif"))):
    r = rasterio.open(f)
    if str(r.crs).endswith("32617"):
        SDB.append([r, None])


def sdb_cm(x, y):
    """Satellite depth (band 1, cm below MLLW) at a UTM 17N point, or None."""
    for e in SDB:
        r = e[0]
        if r.bounds.left < x < r.bounds.right and r.bounds.bottom < y < r.bounds.top:
            if e[1] is None:
                e[1] = r.read(1)
            row, col = r.index(x, y)
            v = int(e[1][row, col])
            if v != -32768:
                return v
    return None


def depth_ft(x, y):
    """Median depth (ft) of a 3 x 3 lattice, 100 m apart: a charted figure (routing raster cell above the 0 ft band
    minimum) wins, else the satellite depth, else 0 (unknown counts as shallow)."""
    vals = []
    for dx in (-100, 0, 100):
        for dy in (-100, 0, 100):
            lon, lat = T.transform(x + dx, y + dy, direction="INVERSE")
            v = at(lon, lat)[0]
            if v == DEEP:
                vals.append(30.0)
            elif v not in (LAND, NODATA) and v > 1:
                vals.append(v / 3.048)
            elif v == LAND:
                vals.append(0.0)
            else:
                c = sdb_cm(x + dx, y + dy)
                vals.append(0.0 if c is None else max(c, 0) / 30.48)
    return float(np.median(vals))


A = to_m(F["rt-bimini-chub-bank"]["geometry"]["coordinates"])
B = to_m(F["ais-bimini-chub-bank"]["geometry"]["coordinates"])
STEP = 500.0
pa = [A.interpolate(s) for s in np.arange(0, A.length, STEP)] + [Point(A.coords[-1])]
pb = [B.interpolate(s) for s in np.arange(0, B.length, STEP)] + [Point(B.coords[-1])]
# monotone matching (dynamic time warping) of the two lines' stations
na, nb = len(pa), len(pb)
PA = np.array([[p.x, p.y] for p in pa])
PB = np.array([[p.x, p.y] for p in pb])
D = np.sqrt(((PA[:, None, :] - PB[None, :, :]) ** 2).sum(-1))
C = np.full((na, nb), np.inf)
C[0, 0] = D[0, 0]
for i in range(na):
    for k in range(nb):
        if i == k == 0:
            continue
        C[i, k] = D[i, k] + min(C[i - 1, k] if i else np.inf, C[i, k - 1] if k else np.inf,
                                C[i - 1, k - 1] if i and k else np.inf)
i, k, pairs = na - 1, nb - 1, []
while i or k:
    pairs.append((i, k))
    opts = [(C[i - 1, k - 1], i - 1, k - 1) if i and k else (np.inf, 0, 0),
            (C[i - 1, k], i - 1, k) if i else (np.inf, 0, 0), (C[i, k - 1], i, k - 1) if k else (np.inf, 0, 0)]
    _, i, k = min(opts)
pairs.append((0, 0))
pairs = pairs[::-1]
TS = np.linspace(-0.1, 1.1, 25)              # across the gap, a little past each line
MID_PEN = 4.0                                # ft: what moving from the middle to a line costs
CAP = 20.0                                   # ft: deeper than this is all the same
choice = []
for i, k in pairs:
    a, b = PA[i], PB[k]
    sep = np.linalg.norm(b - a)
    if sep < 100:
        choice.append((a + b) / 2)
        continue
    best = None
    for t in TS:
        p = a + t * (b - a)
        s = min(depth_ft(*p), CAP) - MID_PEN * (2 * abs(t - 0.5)) ** 2
        if best is None or s > best[0]:
            best = (s, p)
    choice.append(best[1])
P = np.array(choice)
# smooth: moving average over +-2 km, ends fixed
W = 4
S = P.copy()
for n in range(1, len(P) - 1):
    lo, hi = max(0, n - W), min(len(P), n + W + 1)
    S[n] = P[lo:hi].mean(0)
S[0], S[-1] = (PA[0] + PB[0]) / 2, (PA[-1] + PB[-1]) / 2
merged = LineString(S).simplify(40)
new["rt-bimini-chub-bank"] = merged


def profile(line, step=100.0):
    ds = [depth_ft(*line.interpolate(s).coords[0]) for s in np.arange(0, line.length, step)]
    return min(ds), float(np.percentile(ds, 5)), float(np.median(ds)), sum(1 for x in ds if x < 6) * step / 1000


for name, line in (("rt-chub (old)", A), ("ais-chub (old)", B), ("merged", merged)):
    mn, p5, med, sh = profile(line)
    print(f"{name:15} {line.length / 1000:6.1f} km  shoalest {mn:4.1f} ft  5th pct {p5:4.1f}  median {med:4.1f}  "
          f"under 6 ft {sh:4.1f} km")
for fid in ("rt-cat-cay-bimini-east", "ais-cat-cay-bimini-east", "rt-gun-cay-bimini-east"):
    old = to_m(F[fid]["geometry"]["coordinates"])
    for name, line in (("old", old), ("new", new[fid])):
        mn, p5, med, sh = profile(line)
        print(f"{fid:26} {name} {line.length / 1000:6.1f} km  shoalest {mn:4.1f}  5th {p5:4.1f}  median {med:4.1f}  "
              f"under 6 ft {sh:4.1f} km")

json.dump({k: to_ll(v) for k, v in new.items()}, open(RED.replace("red_ll.json", "new_lines.json"), "w"))

if WRITE:
    notes = {
        "rt-cat-cay-bimini-east": "Owner, 2026-12-04 (screenshot): bypasses the shallows east of South Bimini on the "
                                  "owner's red connector, then continues as charted.",
        "ais-cat-cay-bimini-east": "Owner, 2026-12-04 (screenshot): bypasses the shallows east of South Bimini on the "
                                   "owner's red connector, then continues as charted.",
        "rt-gun-cay-bimini-east": "Owner, 2026-12-04 (screenshot): from the bend south of South Bimini, the owner's red "
                                  "connector around the shallows to the Bimini junction.",
        "rt-bimini-chub-bank": "Owner, 2026-12-04: the router and AIS 2023 Bimini - Chub Cay lines collapsed into one, "
                               "their average moved toward deeper water (depth raster, 500 m stations).",
    }
    for fid, line in new.items():
        p = F[fid]["properties"]
        F[fid]["geometry"] = {"type": "LineString", "coordinates": to_ll(line)}
        p.update({"edited": True, "updated": NOW, "note": notes[fid]})
    F["rt-bimini-chub-bank"]["properties"]["name"] = "Bimini - Chub Cay across the Great Bahama Bank"
    d["features"] = [f for f in d["features"] if f["id"] != "ais-bimini-chub-bank"]
    d["deleted"] = sorted(d["deleted"] + [{"review_id": "ais-bimini-chub-bank", "updated": NOW}],
                          key=lambda g: g["review_id"])
    d["imports"].append({"file": "owner screenshots 2026-12-04 (traced; merged)", "exported": None,
                         "candidates_build": None, "imported": NOW[:10], "accepted": 0, "rejected": 0,
                         "drawn": 0, "deleted": 1, "notes": 0, "withdrawn": 0, "older_skipped": 0,
                         "stale_skipped": 0, "edited": sorted(new)})
    with open(CUR, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("written", CUR)
