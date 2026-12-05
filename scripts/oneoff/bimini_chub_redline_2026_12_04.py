"""Bimini - Chub Cay dog leg (owner, 2026-12-04, docs/screenshots/owner/2026-12-04-bimini-chub-route-redline.png).

1. Georeference the owner's screenshot against the pack's ENC soundings: the white sounding figures are found in the
   image, matched to features/marine.gpkg soundg, and an affine pixel -> EPSG:3857 transform is fitted (outliers over
   200 m dropped). The red stroke is digitised with it -> tests/fixtures/bimini-chub-owner-redline.geojson (the
   reference line of tests/test_waterroute_owner_route_cases.py; residuals in its properties).
2. Rebuild rt-bimini-chub-bank (curated/bahamas-channels-owner.geojson) without the artifacts of the 2026-12-03
   router candidate (the channel_review via point at -78.55, 25.5 and the pre-0051 raster's ENC US3FL1CH band
   edges): the router's leg on the pack raster from Bimini to the red line's west end (channel plane off, so the
   old line does not pull it), then the red line (smoothed, 10 m), then the old line from the red line's east end
   to Chub Cay (Northwest Channel and the bank edge, no artifact there).

Usage: python scripts/oneoff/bimini_chub_redline_2026_12_04.py [screenshot.png] [--write]
"""
import json
import math
import subprocess
import sys
from datetime import datetime, timezone

import numpy as np
import pyogrio
from PIL import Image
from pyproj import Transformer
from scipy import ndimage as ndi
from shapely.geometry import LineString, Point
from shapely.ops import substring

from gisnav import paths
from gisnav import routebench as RB
from gisnav import waterroute as W

IMG = next((a for a in sys.argv[1:] if not a.startswith("--")),
           str(paths.REPO / "docs" / "screenshots" / "owner" / "2026-12-04-bimini-chub-route-redline.png"))
WRITE = "--write" in sys.argv
CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
REF = paths.REPO / "tests" / "fixtures" / "bimini-chub-owner-redline.geojson"
RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
OLD_REV = "55e4c16"                       # the curated file with the 2026-12-03 router line
LID = "rt-bimini-chub-bank"
MAP_ROWS = (780, 1735)                    # the chart between the status bar / buttons and the panel
TM = Transformer.from_crs(4326, 3857, always_xy=True)
UTM = Transformer.from_crs(4326, 32617, always_xy=True)
K = math.cos(math.radians(25.5))          # Web Mercator metres -> ground metres here

im = np.asarray(Image.open(IMG).convert("RGB")).astype(int)
r, g, b = im[..., 0], im[..., 1], im[..., 2]

# ---- 1a. sounding figures: white glyphs 22-28 px tall, digits grouped left to right
white = (r > 225) & (g > 225) & (b > 225)
white[:MAP_ROWS[0]] = False
white[MAP_ROWS[1]:] = False
lab, _ = ndi.label(white)
glyphs = sorted((s[1].start, s[0].start, s[1].stop, s[0].stop) for i, s in enumerate(ndi.find_objects(lab))
                if 22 <= s[0].stop - s[0].start <= 28 and 8 <= s[1].stop - s[1].start <= 40
                and (lab[s] == i + 1).sum() > 15)
groups = []
for x0, y0, x1, y1 in glyphs:
    for gp in groups:
        if abs(gp[1] - y0) < 6 and -4 <= x0 - gp[2] < 8:
            gp[2], gp[3], gp[1] = max(gp[2], x1), max(gp[3], y1), min(gp[1], y0)
            break
    else:
        groups.append([x0, y0, x1, y1])
lbl = np.array([((a + c) / 2, (bb + d) / 2) for a, bb, c, d in groups])
lbl = lbl[lbl[:, 0] < 1000]               # the island labels at the bottom right are not soundings

s = pyogrio.read_dataframe(paths.PACKS / "bahamas" / "features" / "marine.gpkg", layer="soundg",
                           bbox=(-78.75, 25.15, -77.9, 25.9))
S = np.array(TM.transform(s.geometry.x.values, s.geometry.y.values)).T
FT = s.depth_ft.values
# five correspondences read by eye (label centre -> ENC sounding) start the matching
seed = [((196.5, 910.5), (-78.537646, 25.614652)), ((834, 923), (-78.221006, 25.608455)),
        ((883.5, 830.5), (-78.197823, 25.649961)), ((173.5, 1302.5), (-78.549043, 25.439050)),
        ((894, 1296.5), (-78.192673, 25.441838))]


def fit(P, Q):
    M, *_ = np.linalg.lstsq(np.c_[P, np.ones(len(P))], Q, rcond=None)
    return M


M = fit(np.array([p for p, _ in seed]), np.array(TM.transform(*np.array([q for _, q in seed]).T)).T)
for it in range(6):
    pr = np.c_[lbl, np.ones(len(lbl))] @ M
    d = np.linalg.norm(pr[:, None, :] - S[None, :, :], axis=2)
    j, dm = d.argmin(1), d.min(1) * K
    keep = dm < (600 if it < 2 else 200)
    M = fit(lbl[keep], S[j[keep]])
res = np.linalg.norm(np.c_[lbl, np.ones(len(lbl))] @ M - S[j], axis=1) * K
keep = res < 200
idx = np.where(keep)[0]
loo = [np.linalg.norm(np.r_[lbl[i], 1] @ fit(lbl[[t for t in idx if t != i]], S[j[[t for t in idx if t != i]]])
                      - S[j[i]]) * K for i in idx]
rk = res[keep]
fitrep = {"control_points": int(keep.sum()), "rejected": int((~keep).sum()), "rms_m": round(float(np.sqrt((rk ** 2).mean())), 1),
          "max_m": round(float(rk.max()), 1), "median_m": round(float(np.median(rk)), 1),
          "loo_rms_m": round(float(np.sqrt(np.mean(np.square(loo)))), 1), "loo_max_m": round(float(max(loo)), 1)}
print("fit:", fitrep)

# ---- 1b. the red stroke: per image column, the mean row of the red pixels (largest red component)
red = (r > 160) & (g < 75) & (b < 60) & (r - g > 100)
red[:MAP_ROWS[0]] = False
red[MAP_ROWS[1]:] = False
lab, n = ndi.label(red)
big = int(np.argmax(ndi.sum(red, lab, range(1, n + 1)))) + 1
ys, xs = np.nonzero(lab == big)
px = np.array([(x + 0.5, ys[xs == x].mean() + 0.5) for x in np.unique(xs)[::3]])
wm = np.c_[px, np.ones(len(px))] @ M
ll = np.array(TM.transform(wm[:, 0], wm[:, 1], direction="INVERSE")).T


def to_m(cs):
    xs_, ys_ = UTM.transform([c[0] for c in cs], [c[1] for c in cs])
    return LineString(list(zip(xs_, ys_)))


def to_ll(line):
    xs_, ys_ = UTM.transform(*zip(*line.coords), direction="INVERSE")
    return [[round(x, 6), round(y, 6)] for x, y in zip(xs_, ys_)]


xy = np.array(to_m(ll).coords)
sm = xy.copy()
for i in range(1, len(xy) - 1):                     # moving average over 5 samples (about 750 m), ends fixed
    sm[i] = xy[max(0, i - 2):i + 3].mean(0)
redline = LineString(sm).simplify(10)
red_ll = to_ll(redline)
print(f"red line {redline.length / 1000:.2f} km, {len(red_ll)} points, {red_ll[0]} .. {red_ll[-1]}")
ref = {"type": "FeatureCollection", "name": "bimini-chub-owner-redline",
       "features": [{"type": "Feature", "properties": {
           "id": "owner-redline-bimini-chub", "name": "Bimini - Chub Cay, the owner's intended line (red, middle of the bank)",
           "source": "owner screenshot 2026-12-04, docs/screenshots/owner/2026-12-04-bimini-chub-route-redline.png",
           "method": "affine pixel -> EPSG:3857 fitted on the ENC sounding figures of the screenshot "
                     "(features/marine.gpkg soundg, US3FL1CH); red pixels per column, 5-sample average, 10 m simplify; "
                     "scripts/oneoff/bimini_chub_redline_2026_12_04.py",
           "residual_ground_m": fitrep, "km": round(redline.length / 1000, 2)},
           "geometry": {"type": "LineString", "coordinates": red_ll}}]}

# ---- 2. the new rt-bimini-chub-bank
old_fc = json.loads(subprocess.run(["git", "show", f"{OLD_REV}:curated/bahamas-channels-owner.geojson"], cwd=paths.REPO,
                                   capture_output=True, check=True).stdout)
old = next(f for f in old_fc["features"] if f["id"] == LID)["geometry"]["coordinates"]
start = tuple(old[0])                                 # Bimini, bank side (the line's own end points)
west = RB.run_legs([(start, tuple(red_ll[0]))], 4, RASTER, {"channels": False})[0]
assert west["found"], west["reason"]
print(f"west leg (router, channel plane off): {west['km']:.2f} km, {west['shallow_km']:.2f} km under 4 ft")
oldm = to_m(old)
tail = substring(oldm, oldm.project(Point(redline.coords[-1])), oldm.length)
parts = [to_m(west["coords"]), redline, tail]
out = []
for p in parts:
    for c in p.coords:
        if not out or math.dist(out[-1], c) > 1.0:
            out.append(c)
new = LineString(out).simplify(10)
new_ll = to_ll(new)
new_ll[0], new_ll[-1] = list(old[0]), list(old[-1])


def depth_profile(cs, step=100.0):
    rr = W.Raster(RASTER)
    ln = to_m(cs)
    ds = []
    for t in np.arange(0, ln.length, step):
        x, y = ln.interpolate(t).coords[0]
        lon, lat = UTM.transform(x, y, direction="INVERSE")
        v = rr.cell(lon, lat)[0]
        ds.append(np.nan if v == W.NODATA else v / 3.048 if v <= 250 else 82.0)
    rr.close()
    ds = np.array(ds)
    return {"km": round(ln.length / 1000, 2), "min_ft": round(float(np.nanmin(ds)), 1),
            "median_ft": round(float(np.nanmedian(ds)), 1), "km_under_4ft": round(float((ds < 4).sum() * step / 1000), 2),
            "km_nodata": round(float(np.isnan(ds).sum() * step / 1000), 2)}


po, pn = depth_profile(old), depth_profile(new_ll)
print("old line:", po)
print("new line:", pn)
print("red line:", depth_profile(red_ll))

if WRITE:
    REF.parent.mkdir(parents=True, exist_ok=True)
    REF.write_text(json.dumps(ref, indent=1) + "\n", encoding="utf-8", newline="\n")
    d = json.loads(CUR.read_text(encoding="utf-8"))
    f = next(f for f in d["features"] if f["id"] == LID)
    f["geometry"]["coordinates"] = new_ll
    p = f["properties"]
    p["note"] = ("Owner, 2026-12-04: the one Bimini - Chub Cay line. Redrawn 2026-12-04 from the owner's red line "
                 "(screenshot 2026-12-04-bimini-chub-route-redline.png, georeferenced on the ENC soundings) across "
                 "the middle of the bank; the router's leg from Bimini to it on the 0051 raster; the earlier router "
                 "line from the Northwest Channel to Chub Cay. The 2026-12-03 router line ran along the ENC US3FL1CH "
                 "band and cell edges and through a fixed via point (-78.55, 25.5): a dog leg. The AIS line stays "
                 f"deleted. {pn['km']} km, median {pn['median_ft']} ft on the routing raster.")
    p["edited"] = True
    p["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    d["imports"].append({"file": "owner screenshot 2026-12-04 (Bimini - Chub Cay red line; georeferenced)",
                         "exported": None, "candidates_build": None, "imported": "2026-12-04", "accepted": 0,
                         "rejected": 0, "drawn": 0, "deleted": 0, "notes": 0, "withdrawn": 0, "older_skipped": 0,
                         "stale_skipped": 0, "edited": [LID]})
    CUR.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("written", REF, CUR)
