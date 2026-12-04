"""Owner, 2026-12-04, chat: one line per long passage, and the Haulover Inlet crossings.

1. Line choice on the long owner lines that have both a router line and an AIS 2023 line (the Chub rule; owner: "If the
   router and AIS lines have similar unknowns on the bank pick the router", and "Apply this logic to all the passage
   lines drawn, not the tight cuts"). Measured 2026-12-04, 50 m samples, satellite estimate else charted value:
     Cat Cay - Bimini east   router 49.2 km, 10.4 km under 8 ft  | AIS 51.3 km, 11.9 km under 8 ft  -> router
     Gun Cay - Bimini east   router 23.0 km (common part), 5.2   | AIS 20.1 km, 6.2                -> router
     West End - Great Sale   router 88.2 km, 48.5 km under 8 ft, median 6.8 ft (it follows the Grand Bahama north
                             shore flats)  | AIS 104.5 km, 12.4 km under 8 ft, median 14.9 ft       -> AIS
   Unknown water is nil on all six lines, so depth decides: the router line wins where it is no shallower. The AIS
   West End line is kept and moved to the deepest point within 50 m where that is 1 ft or more deeper (owner, same
   day: "default to their route only improving it if a deeper point is available with 50M").
2. curated/passages.geojson: Bakers Haulover Inlet - Bimini and Bakers Haulover Inlet - West End, rhumb lines between
   the sea-side waypoints, with true and magnetic courses both ways. Magnetic variation: WMM2025 at mid-track, epoch
   2027.0 (pygeomag 1.1.0, coefficients WMM_2025.COF; computed 2026-12-04, kept here as constants).

Usage: python scripts/oneoff/passage_lines_2026_12_04.py [--write]
"""
import glob
import json
import math
import sys
from datetime import datetime, timezone

import numpy as np
import rasterio
from pyproj import Transformer
from shapely.geometry import LineString, Point

from gisnav import paths
from gisnav.depthconf import _raster_reader

WRITE = "--write" in sys.argv
CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
PASSAGES = paths.REPO / "curated" / "passages.geojson"
NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
T = Transformer.from_crs(4326, 32617, always_xy=True)

DROP = ("ais-cat-cay-bimini-east", "ais-gun-cay-bimini-east", "rt-west-end-great-sale")
IMPROVE = "ais-west-end-great-sale"

# sea-side waypoints (lat, lon): checked on the routing rasters 2026-12-04
WP = {
    "haulover": (25.8990, -80.1100, "1 km east of the Bakers Haulover Inlet jetty light (ENC), charted 18 ft band"),
    "bimini": (25.7290, -79.3160, "1.5 km west of North Bimini light (ENC), 60 ft; the entrance bar lies between"),
    "westend": (26.7050, -79.0050, "off Old Bahama Bay, West End; satellite depth 35 ft"),
}
DECL = {("haulover", "bimini"): -7.69, ("haulover", "westend"): -7.83}   # degrees, west negative (WMM2025, mid-track)


# ---------------------------------------------------------------- depth sampler (the Chub comparison's)
tifs = []
for d in ("depth10", "depth", "depth-route"):
    for f in sorted(glob.glob(str(paths.work("bahamas", "sdb") / d / "*.tif"))):
        r = rasterio.open(f)
        if str(r.crs).endswith("32617"):
            tifs.append([r, None])
rr = _raster_reader(paths.work("bahamas", "waterroute") / "depth-channels.pmtiles")


def depth(x, y):
    """ft at a UTM 17N point: satellite estimate (10 m, else 20 m), else charted routing value above the band floor,
    else None."""
    for e in tifs:
        r = e[0]
        if r.bounds.left < x < r.bounds.right and r.bounds.bottom < y < r.bounds.top:
            if e[1] is None:
                e[1] = r.read(1)
            row, col = r.index(x, y)
            v = int(e[1][row, col])
            if v != -32768:
                return max(v, 0) / 30.48
    lon, lat = T.transform(x, y, direction="INVERSE")
    v = rr(lon, lat)[0]
    if v == 251:
        return 82.0
    if v not in (0, 255) and v > 1:
        return v / 3.048
    return 0.0 if v == 0 else None


def to_m(cs):
    return LineString([T.transform(*c) for c in cs])


def to_ll(line):
    return [[round(a, 6), round(b, 6)] for a, b in (T.transform(x, y, direction="INVERSE") for x, y in line.coords)]


def stats(L, step=50.0):
    ds = [depth(*L.interpolate(s).coords[0]) for s in np.arange(0, L.length, step)]
    k = np.array([np.nan if d is None else d for d in ds])
    kn = k[~np.isnan(k)]
    return {"km": round(L.length / 1000, 1), "under8_km": round(float((kn < 8).sum()) * step / 1000, 1),
            "unknown_km": round(float(np.isnan(k).sum()) * step / 1000, 1), "median_ft": round(float(np.median(kn)), 1)}


def deeper_within_50m(A):
    """Every 100 m station moves to the deepest point within 50 m (10 m lattice) if 1 ft or more deeper; then a
    5-station moving average. Ends stay."""
    st = [A.interpolate(s) for s in np.arange(0, A.length, 100.0)] + [Point(A.coords[-1])]
    offs = [(dx, dy) for dx in range(-50, 51, 10) for dy in range(-50, 51, 10) if dx * dx + dy * dy <= 2500]
    P = []
    for i, p in enumerate(st):
        d0 = depth(p.x, p.y)
        best = (d0 if d0 is not None else -1, p.x, p.y)
        if 0 < i < len(st) - 1:
            for dx, dy in offs:
                d = depth(p.x + dx, p.y + dy)
                if d is not None and d >= best[0] + 1.0:
                    best = (d, p.x + dx, p.y + dy)
        P.append(best[1:])
    P = np.array(P)
    S = P.copy()
    for n in range(1, len(P) - 1):
        S[n] = P[max(0, n - 2):n + 3].mean(0)
    return LineString(S).simplify(5)


# ---------------------------------------------------------------- passages

def rhumb(la1, lo1, la2, lo2):
    p1, p2 = math.radians(la1), math.radians(la2)
    dpsi = math.log(math.tan(math.pi / 4 + p2 / 2) / math.tan(math.pi / 4 + p1 / 2))
    dlo = math.radians(lo2 - lo1)
    q = (p2 - p1) / dpsi if abs(dpsi) > 1e-12 else math.cos(p1)
    return (math.degrees(math.atan2(dlo, dpsi)) + 360) % 360, math.hypot(p2 - p1, q * dlo) * 6371008.8


def passage(a, b, name):
    la1, lo1, n1 = WP[a]
    la2, lo2, n2 = WP[b]
    brg, d = rhumb(la1, lo1, la2, lo2)
    dec = DECL[(a, b)]
    out_t, back_t = round(brg) % 360, round(brg + 180) % 360
    out_m, back_m = round(brg - dec) % 360, round(brg + 180 - dec) % 360
    nm = round(d / 1852, 1)
    east = 0 < brg < 180
    eb, wb = ((out_t, out_m), (back_t, back_m)) if east else ((back_t, back_m), (out_t, out_m))
    label = f"{name}: E {eb[1]:03d}°M · W {wb[1]:03d}°M · {nm:g} nm"
    coords = [[lo1 + t * (lo2 - lo1), la1 + t * (la2 - la1)] for t in np.linspace(0, 1, 41)]   # rhumb: straight in
    # lon / lat to within a few metres over 80 nm at this latitude
    return {"type": "Feature", "id": f"passage-{a}-{b}", "geometry": {"type": "LineString", "coordinates":
            [[round(x, 6), round(y, 6)] for x, y in coords]},
            "properties": {"id": f"passage-{a}-{b}", "kind": "passage", "name": name, "label": label,
                           "course_east_true": eb[0], "course_east_mag": eb[1], "course_west_true": wb[0],
                           "course_west_mag": wb[1], "distance_nm": nm, "variation_deg": dec,
                           "variation_model": "WMM2025 at mid-track, epoch 2027.0",
                           "from_wp": n1, "to_wp": n2, "source": "owner", "confidence": "owner",
                           "note": "Rhumb line between the sea-side waypoints. The courses are over the ground: the "
                                   "Gulf Stream sets north, so the heading to steer is south of the course both ways.",
                           "updated": NOW}}


def main():
    d = json.load(open(CUR, encoding="utf-8"))
    F = {f["id"]: f for f in d["features"]}
    A = to_m(F[IMPROVE]["geometry"]["coordinates"])
    Ai = deeper_within_50m(A)
    off = max(A.distance(Point(c)) for c in Ai.coords)
    print(f"{IMPROVE} before {stats(A)}\n{' ' * len(IMPROVE)} after  {stats(Ai)}  farthest from the AIS line {off:.0f} m")
    feats = [passage("haulover", "bimini", "Bakers Haulover Inlet - Bimini"),
             passage("haulover", "westend", "Bakers Haulover Inlet - West End")]
    for f in feats:
        print(f["properties"]["label"], {k: f["properties"][k] for k in
                                         ("course_east_true", "course_west_true", "variation_deg")})
    if not WRITE:
        return
    p = F[IMPROVE]["properties"]
    F[IMPROVE]["geometry"] = {"type": "LineString", "coordinates": to_ll(Ai)}
    p.update({"edited": True, "updated": NOW, "name": "West End - Great Sale Cay (Little Bahama Bank)",
              "note": "Owner, 2026-12-04: the AIS 2023 line is the one West End - Great Sale line (the router line "
                      "crossed 48 km under 8 ft); moved to the deepest point within 50 m where 1 ft or more deeper."})
    d["features"] = [f for f in d["features"] if f["id"] not in DROP]
    d["deleted"] = sorted(d["deleted"] + [{"review_id": k, "updated": NOW} for k in DROP], key=lambda g: g["review_id"])
    d["imports"].append({"file": "owner chat 2026-12-04 (one line per long passage)", "exported": None,
                         "candidates_build": None, "imported": NOW[:10], "accepted": 0, "rejected": 0, "drawn": 0,
                         "deleted": len(DROP), "notes": 0, "withdrawn": 0, "older_skipped": 0, "stale_skipped": 0,
                         "edited": [IMPROVE]})
    with open(CUR, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    out = {"type": "FeatureCollection", "name": "passages", "format": "gisnav-passages-v1",
           "description": "Offshore passages drawn for both packs (owner, 2026-12-04): rhumb lines between sea-side "
                          "waypoints with true and magnetic courses both ways (gisnav.channels, kind passage).",
           "features": feats}
    with open(PASSAGES, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("written", CUR, PASSAGES)


if __name__ == "__main__":
    main()
