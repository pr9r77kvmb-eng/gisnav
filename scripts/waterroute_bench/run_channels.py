"""Decision 0039 pilot: routes under several search options, measured against the chart.

    python scripts/waterroute_bench/run_channels.py <region> [--depths 4,6,12] [--variants legacy,new]
        [--raster depth.pmtiles] [--gpkg marine-full.gpkg] [--set name='{"cost": {...}}'] [--only "Black Point"]

Runs bench.html (runVariants) in Playwright WebKit over every pair of the region's places, cold tile cache per leg,
then measures each route in Python:
- chan: share of route length inside FAIRWY or DRGARE polygons or within TRACK_M of a RECTRC / NAVLNE line
  (marine-full.gpkg); fd and trk give the two parts;
- clearance of the deep pieces to the nearest cell closed at the slider (charted shallower, land, no coverage), from
  the raster: per leg the minimum and the share of length within one cell (EDGE_M) of a closed cell;
- length against the legacy route of the same leg and depth, and time (ms per leg).
Writes out/waterroute/<region>-legs.json (one record per leg and variant, geometry included) and prints a summary per
variant. Places: built in (SF as run_legs.py; Bahamas below) or GISNAV_BENCH_PLACES.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import mimetypes
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from gisnav import paths  # noqa: E402
from gisnav import waterroute as W  # noqa: E402

TRACK_M = 50.0          # a route within 50 m of a recommended track or navigation line counts as on it
EDGE_M = 9.0            # one fine cell (8.7 m at lat 25)
END_M = 300.0           # the minimum clearance skips this much at each end (endpoints snap to the nearest deep cell)
PLACES = {
    "south-florida": {"Dinner Key": (-80.2310, 25.7255), "Crandon Marina": (-80.1560, 25.7180),
                      "Matheson Hammock": (-80.2530, 25.6790), "Stiltsville": (-80.1720, 25.6530),
                      "Black Point Marina": (-80.3290, 25.5370), "Homestead Bayfront": (-80.3320, 25.4620),
                      "Boca Chita": (-80.1790, 25.5240), "Elliott Key harbor": (-80.1860, 25.4530),
                      "Fowey Rocks": (-80.0960, 25.5900)},
    # places on charted channels (FAIRWY / DRGARE / RECTRC): Government Cut, Miami River, Dinner Key Channel,
    # Haulover Inlet, Turkey Point Channel and the Intracoastal Waterway track in Biscayne Bay and Card Sound
    "south-florida-channels": {"Government Cut sea buoy": (-80.0850, 25.7650), "Miami River mouth": (-80.1870, 25.7700),
                               "Dinner Key Channel": (-80.2260, 25.7220), "Haulover Inlet": (-80.1200, 25.9000),
                               "Turkey Point Channel": (-80.3100, 25.4550), "Card Sound ICW": (-80.3600, 25.2900)},
    # deepest cell within 500 m of each place on the bahamas 0.1.x raster (the bank around them is charted 0 ft)
    "bahamas": {"Bimini entrance": (-79.2954, 25.7585), "Gun Cay cut": (-79.3031, 25.5713),
                "Mackie Shoal": (-78.6461, 25.6981), "Chub Cay": (-77.9021, 25.4054),
                "Nassau harbour": (-77.3523, 25.0840), "Great Harbour Cay": (-77.8455, 25.7544)},
}
VARIANTS = {
    "legacy": {"legacy": True},
    "legacyfine": {"legacy": True, "window": False, "widenSteps": [3, 9, 27, 81]},   # 0027 without the window                                   # 0027 search as shipped
    "new": {},                                                    # module defaults (COST, REPAIRS, WIDEN_STEPS)
    "depth": {"cost": {"a": 1, "band": 20, "b": 0, "r": 4}},      # depth term only
    "clear": {"cost": {"a": 0, "band": 20, "b": 1, "r": 4}},      # clearance term only
    "plainpull": {"pull": "plain"},                               # new search, 0027 smoothing
    "norepair": {"repairs": 0},                                   # new search, widening only
    "strong": {"cost": {"a": 3, "band": 40, "b": 2, "r": 6}},
}


def run_browser(raster: Path, legs, depths, variants):
    from playwright.sync_api import sync_playwright
    files = {"bench.html": REPO / "scripts" / "waterroute_bench" / "bench.html",
             "waterrouting.js": REPO / "src" / "gisnav" / "viewer" / "waterrouting.js",
             "pmtiles.js": REPO / "src" / "gisnav" / "viewer" / "vendor" / "pmtiles" / "pmtiles.js",
             "sf-depth.pmtiles": raster}

    def handler(route):
        f = files.get(route.request.url.split("http://bench.local/", 1)[1].split("?")[0])
        if f is None or not f.exists():
            return route.fulfill(status=404)
        route.fulfill(status=200, body=f.read_bytes(),
                      content_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream")

    with sync_playwright() as pw:
        br = pw.webkit.launch()
        pg = br.new_page()
        pg.route("http://bench.local/**", handler)
        pg.on("pageerror", lambda e: print("pageerror:", e))
        pg.goto("http://bench.local/bench.html")
        pg.wait_for_function("window.ready === true", timeout=30000)
        res = pg.evaluate("([l, d, v]) => runVariants(l, d, v)", [legs, depths, variants])
        br.close()
    return res


class Clearance:
    """Distance (m) from a point to the nearest cell closed at need nd: EDT over a tile and a 64-cell margin."""

    def __init__(self, raster: W.Raster):
        self.r, self.c = raster, {}

    def _tile(self, tx, ty, nd):
        k = (tx, ty, nd)
        if k not in self.c:
            from scipy.ndimage import distance_transform_edt
            M = 64
            a = np.full((W.TILE + 2 * M, W.TILE + 2 * M), W.NODATA, dtype=np.uint8)
            for j in (-1, 0, 1):
                for i in (-1, 0, 1):
                    t = self.r.tile(W.Z_FINE, tx + i, ty + j)
                    if t is None:
                        continue
                    blk = t[0]
                    y0, x0 = M + j * W.TILE, M + i * W.TILE
                    ys, xs = max(y0, 0), max(x0, 0)
                    ye, xe = min(y0 + W.TILE, a.shape[0]), min(x0 + W.TILE, a.shape[1])
                    a[ys:ye, xs:xe] = blk[ys - y0:ye - y0, xs - x0:xe - x0]
            open_ = (a != W.NODATA) & (a >= nd)
            self.c[k] = distance_transform_edt(open_)[M:M + W.TILE, M:M + W.TILE]
            if len(self.c) > 400:
                self.c.pop(next(iter(self.c)))
        return self.c[k]

    def at(self, lon, lat, nd):
        gx, gy = W.global_cell(lon, lat, W.Z_FINE)
        cells = self._tile(gx // W.TILE, gy // W.TILE, nd)[gy % W.TILE, gx % W.TILE]
        cm = W.WORLD / (W.TILE * 2 ** W.Z_FINE) * math.cos(math.radians(lat))
        return max(0.0, (cells - 0.5) * cm)     # to the edge of the nearest closed cell


def measure(rec, chan, clr: Clearance, to_m):
    from shapely.geometry import LineString
    from shapely.ops import transform  # noqa: F401 (shapely 2 keeps it)
    if not rec["found"]:
        return {}
    coords = []
    for p in rec["pieces"]:
        for c in p["coords"]:
            if not coords or coords[-1] != c:
                coords.append(c)
    line = transform(to_m, LineString(coords)) if len(coords) > 1 else None
    out = {}
    if line is not None and line.length > 0:
        L = line.length
        out["fd"] = line.intersection(chan["fd"]).length / L if chan["fd"] is not None else 0.0
        out["trk"] = line.intersection(chan["trk"]).length / L if chan["trk"] is not None else 0.0
        out["chan"] = line.intersection(chan["all"]).length / L if chan["all"] is not None else 0.0
    nd = W.need(rec["d"])
    total = rec["km"] * 1000
    mins, near, tot, s0 = [], 0.0, 0.0, 0.0
    for p in rec["pieces"]:
        for (a, b) in zip(p["coords"], p["coords"][1:]):
            seg = math.hypot((b[0] - a[0]) * math.cos(math.radians(a[1])), b[1] - a[1]) * 111320
            n = max(1, int(seg / 3))
            for k in range(n if not p["shallow"] else 0):
                t = (k + 0.5) / n
                c = clr.at(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), nd)
                tot += seg / n
                if c < EDGE_M:
                    near += seg / n
                if END_M <= s0 + t * seg <= total - END_M:
                    mins.append(c)
            s0 += seg
    if tot:
        out["edge_share"] = round(near / tot, 4)
    if mins:
        out["min_clear_m"] = round(min(mins), 1)
        out["mean_clear_m"] = round(float(np.mean(mins)), 1)
    return out


def channels(gpkg: Path, crs):
    import geopandas as gpd
    import pyogrio
    from shapely.ops import unary_union
    have = {x[0] for x in pyogrio.list_layers(gpkg)}
    polys = [gpd.read_file(gpkg, layer=n).to_crs(crs).geometry for n in ("fairwy", "drgare") if n in have]
    lines = [gpd.read_file(gpkg, layer=n).to_crs(crs).geometry for n in ("rectrc", "navlne") if n in have]
    fd = unary_union([g for s in polys for g in s]) if polys else None
    trk = unary_union([g.buffer(TRACK_M) for s in lines for g in s]) if lines else None
    allg = unary_union([g for g in (fd, trk) if g is not None]) if (fd is not None or trk is not None) else None
    return {"fd": fd, "trk": trk, "all": allg}


def summarise(recs, variants):
    base = {(r["name"], r["d"]): r for r in recs if r["variant"] == "legacy" and r["found"]}
    rows = {}
    for v in variants:
        rs = [r for r in recs if r["variant"] == v]
        f = [r for r in rs if r["found"]]
        ms = sorted(r["ms"] for r in rs)
        L = sum(r["km"] for r in f) or 1
        ratio = [r["km"] / base[(r["name"], r["d"])]["km"] for r in f if (r["name"], r["d"]) in base
                 and base[(r["name"], r["d"])]["km"]]
        deep = [r for r in f if "edge_share" in r]
        mc = [r["min_clear_m"] for r in f if "min_clear_m" in r]
        rows[v] = {
            "legs": len(rs), "found": len(f), "fallback": sum(r["fallback"] for r in rs),
            "bad_segments": sum(r["bad"] for r in rs),
            "chan_share": round(sum(r.get("chan", 0) * r["km"] for r in f) / L, 4),
            "fd_share": round(sum(r.get("fd", 0) * r["km"] for r in f) / L, 4),
            "trk_share": round(sum(r.get("trk", 0) * r["km"] for r in f) / L, 4),
            "edge_share": round(sum(r.get("edge_share", 0) * r["km"] for r in deep) / (sum(r["km"] for r in deep) or 1), 4),
            "min_clear_p50_m": float(np.median(mc)) if mc else None,
            "legs_min_clear_lt_1cell": int(sum(m < EDGE_M for m in mc)),
            "len_ratio_p50": round(float(np.median(ratio)), 4) if ratio else None,
            "len_ratio_max": round(max(ratio), 4) if ratio else None,
            "p50_ms": ms[len(ms) // 2] if ms else None, "p95_ms": ms[min(len(ms) - 1, int(0.95 * len(ms)))] if ms else None,
            "max_ms": ms[-1] if ms else None, "over_2s": sum(m >= 2000 for m in ms), "over_3s": sum(m >= 3000 for m in ms),
            "km_total": round(sum(r["km"] for r in f), 2),
            # per leg against 0027: a deep route lost (red or none), and red length grown by more than 50 m
            "deep_lost": sum(1 for r in rs if (r["name"], r["d"]) in base and not base[(r["name"], r["d"])]["fallback"]
                             and (not r["found"] or r["fallback"])),
            "red_km_more": sum(1 for r in f if (r["name"], r["d"]) in base
                               and r["shallow_km"] > base[(r["name"], r["d"])]["shallow_km"] + 0.05),
            "red_km_total": round(sum(r["shallow_km"] for r in f), 2),
        }
    return rows


def main(argv=None):
    import warnings
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    ap = argparse.ArgumentParser()
    ap.add_argument("region")
    ap.add_argument("--depths", default="4,6,12")
    ap.add_argument("--variants", default="legacy,new")
    ap.add_argument("--set", action="append", default=[], help="name=JSON option set added to the variants")
    ap.add_argument("--raster")
    ap.add_argument("--gpkg")
    ap.add_argument("--places", help="place set name (default: the region)")
    ap.add_argument("--only", help="keep legs whose name contains this text")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    variants = {k: VARIANTS[k] for k in a.variants.split(",") if k in VARIANTS}
    for s in a.set:
        k, v = s.split("=", 1)
        variants[k] = json.loads(v)
    raster = Path(a.raster or paths.PACKS / a.region / "routing" / "depth.pmtiles")
    gpkg = Path(a.gpkg or paths.DATA / "work" / a.region / "marine" / "marine-full.gpkg")
    P = PLACES[a.places or a.region]
    if os.environ.get("GISNAV_BENCH_PLACES"):
        P = {k: tuple(v) for k, v in json.loads(Path(os.environ["GISNAV_BENCH_PLACES"]).read_text()).items()}
    legs = [(f"{x}->{y}", P[x], P[y]) for x, y in itertools.combinations(P, 2)]
    if a.only:
        legs = [lg for lg in legs if a.only in lg[0]]
    depths = [int(x) for x in a.depths.split(",")]
    recs = run_browser(raster, legs, depths, variants)
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 32617, always_xy=True)
    chan = channels(gpkg, 32617)
    r = W.Raster(raster)
    clr = Clearance(r)
    for rec in recs:
        rec.update(measure(rec, chan, clr, tr.transform))
    r.close()
    out = Path(a.out or REPO / "out" / "waterroute" / f"{a.places or a.region}-legs.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(recs, default=float), encoding="utf-8")
    summ = summarise(recs, list(variants))
    out.with_name(out.stem + "-summary.json").write_text(json.dumps({"variants": variants, "summary": summ}, indent=1, default=float),
                                                         encoding="utf-8")
    for v, row in summ.items():
        print(v, json.dumps(row, default=float))
    return recs, summ


if __name__ == "__main__":
    main()
