"""Bahamas 0.1.24 route cases with the connector plane and the imagery-traced channel pieces on and off, and the owner's
slider checks (pg-run #311; owner, box chat 2026-12-06 ~21:15 and ~21:17 ET). Box paths; run with the gisnav env.

    python run.py route <out.jsonl> [--raster R] [--variants app,pilot_off,none] [--tier 1,2,3] [--procs 3]
    python run.py check <out.jsonl> <checks.json> [--raster R]

Variants (gisnav.routebench, headless Chromium, as the app loads them): app = the pack's routing/connectors.pmtiles
with the "Channels traced from imagery (pilot)" switch on (the app default); pilot_off = connectors plane 0 only;
none = no connector file (both off; also the 0.1.23 app).
Tiers: 1 owner cases, 2 the other test / bench cases, 3 #260's 40 random bank legs at 2, 3, 4 and 6 ft.

Checks (`check`), on every route, pieces drawn un-red only:
A (blocking: a router bug) cells the line crosses (routebench._crossed, corners included) that the pack's own routing
  raster as shipped puts under the slider or holds no data, and of those, cells with a published depth (code 1-6).
  The router's depth surface is that raster: #308's edge fill, owner lines (code 8) and GEBCO are in it, and the
  connector pieces (plane 0, plane 1) only join cells it already holds at the level (gisnav.connectors, channelnet).
B (reported, not blocking) the raw satellite estimate (sdb band 1, cm; depth10, else depth, else depth-route, the
  nearest 10 / 20 m pixel) sampled every 4 m along the line, shallower than the slider. Classified by the shipped
  cell's code: charted (1-6: published depths win), owner line (8), no raw value; the rest (satellite-only water) in
  runs of consecutive raw pixels along the line: isolated = 1-2 pixels and <= 100 m, run = 3+ pixels or > 100 m.
"""
from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src"))
from gisnav import paths  # noqa: E402

RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
FIX = REPO / "tests" / "fixtures"


def _gpx(name):
    t = (FIX / name).read_text(encoding="utf-8")
    return [(float(lo), float(la)) for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', t)]


def cases() -> list[dict]:
    mb = _gpx("owner-route-morgans-bluff-bimini-20261206.gpx")           # Morgan's Bluff first
    ac = _gpx("owner-route-bimini-andros-crossing-20261207.gpx")
    BIM, AT = (-79.300, 25.722), (-77.7816, 24.7268)
    P = {"BimEnt": (-79.2954, 25.7585), "GunCay": (-79.3031, 25.5713), "Mackie": (-78.6461, 25.6981),
         "Chub": (-77.9021, 25.4054), "Nassau": (-77.3523, 25.0840), "GHC": (-77.8455, 25.7544)}
    t1 = [("Bimini -> Morgan's Bluff", [mb[-1], mb[0]], 4), ("Morgan's Bluff -> Bimini", [mb[0], mb[-1]], 4),
          ("Bimini -> Andros Town channel entrance", [BIM, AT], 3),
          ("Bimini -> Andros Town channel entrance", [BIM, AT], 4),
          ("Owner crossing, ends W -> E", [ac[0], ac[-1]], 3), ("Owner crossing, ends W -> E", [ac[0], ac[-1]], 4),
          ("Owner crossing, ends E -> W", [ac[-1], ac[0]], 3), ("Owner crossing, ends E -> W", [ac[-1], ac[0]], 4),
          ("Owner crossing, as drawn (11 taps)", ac, 3), ("Owner crossing, as drawn (11 taps)", ac, 4),
          ("Bimini - Chub Cay (owner red line)", [(-79.230008, 25.689994), (-77.925038, 25.41502)], 4)]
    t2 = [("Bimini ent. -> Matthew Town (783 km)", [P["BimEnt"], (-73.69, 20.95)], 4),
          ("Bimini ent. -> Matthew Town (783 km)", [P["BimEnt"], (-73.69, 20.95)], 3),
          ("Bimini ent. -> George Town (436 km)", [P["BimEnt"], (-75.77, 23.50)], 4),
          ("Bimini ent. -> Gun Cay cut", [P["BimEnt"], P["GunCay"]], 4),
          ("Gun Cay cut -> Mackie Shoal", [P["GunCay"], P["Mackie"]], 4),
          ("Chub Cay -> Nassau", [P["Chub"], P["Nassau"]], 6), ("Great Harbour Cay -> Chub Cay", [P["GHC"], P["Chub"]], 4),
          ("Mackie Shoal -> Chub Cay", [P["Mackie"], P["Chub"]], 6),
          ("Andros Town -> Nicholls Town", [(-77.781615, 24.726758), (-78.002715, 25.146411)], 4),
          ("Bimini -> Joulter Cays anchorage", [BIM, (-78.105, 25.305)], 4),
          ("Calabash Cay (owner screenshots)", [(-77.9122, 24.9181), (-77.90174, 24.89973)], 4),
          ("Sweetings Cay -> Hard Bargain", [(-77.8515, 26.6334), (-77.58102, 26.31762)], 4),
          ("Cat Cay -> Bimini (2 via points)", [(-79.2833, 25.5607), (-79.23, 25.69), (-79.235, 25.775),
                                                (-79.30061, 25.72958)], 4)]
    out = [{"tier": 1, "name": n, "pts": p, "ft": f} for n, p, f in t1]
    out += [{"tier": 2, "name": n, "pts": p, "ft": f} for n, p, f in t2]
    rl = json.loads((REPO / "scripts" / "waterroute_bench" / "rand_legs_260.json").read_text(encoding="utf-8"))
    for i, (a, b, _) in enumerate(rl):
        for ft in (2, 3, 4, 6):
            out.append({"tier": 3, "name": f"random {i:02d}", "pts": [tuple(a[:2]), tuple(b[:2])], "ft": ft})
    for i, c in enumerate(out):
        c["id"] = i
    return out


VAR = {"app": ("auto", True), "pilot_off": ("auto", False), "none": (None, True)}


def _route(job):
    from gisnav import routebench as RB
    c, v, raster = job
    conn, pilot = VAR[v]
    t = time.time()
    try:
        rs = RB.run_legs(list(zip(c["pts"], c["pts"][1:])), c["ft"], Path(raster), {}, connectors=conn, pilot=pilot)
        err = None
    except Exception as e:                                    # noqa: BLE001
        rs, err = [], str(e)[-500:]
    return {"id": c["id"], "tier": c["tier"], "name": c["name"], "ft": c["ft"], "variant": v, "err": err,
            "found": bool(rs) and all(r["found"] for r in rs), "reason": [r["reason"] for r in rs],
            "km": round(sum(r["km"] for r in rs), 3), "red_km": round(sum(r["shallow_km"] or 0 for r in rs), 4),
            "ms": round(sum((r["stats"] or {}).get("total_ms", 0) or 0 for r in rs)),
            "conn": [(r["stats"] or {}).get("conn") for r in rs], "connectors": rs[0]["connectors"] if rs else None,
            "stats": [r["stats"] for r in rs], "wall_s": round(time.time() - t, 1),
            "pieces": [p for r in rs for p in r["pieces"]]}


def cmd_route(a):
    tiers = {int(t) for t in a.tier.split(",")}
    jobs = [(c, v, a.raster) for c in cases() if c["tier"] in tiers for v in a.variants.split(",")]
    done = set()
    if Path(a.out).exists():
        done = {(r["id"], r["variant"]) for r in map(json.loads, open(a.out)) if not r.get("err")}
    jobs = [j for j in jobs if (j[0]["id"], j[1]) not in done]
    print(f"{len(jobs)} routes", flush=True)
    with mp.get_context("spawn").Pool(a.procs) as pool, open(a.out, "a") as f:
        for r in pool.imap(_route, jobs):
            f.write(json.dumps(r) + "\n")
            f.flush()
            print(r["tier"], r["name"], r["ft"], r["variant"], r["found"], r["km"], r["red_km"], r["ms"], r["conn"],
                  r["err"] or "", flush=True)


# ------------------------------------------------------------------------------------------------------------- checks
class Raw:
    """The raw satellite estimate (sdb band 1, cm) at a lon/lat: depth10, else depth, else depth-route tiles."""

    def __init__(self, region="bahamas"):
        from osgeo import gdal, osr
        sdb = paths.work(region, "sdb")
        self.tiles = []
        for d in ("depth10", "depth", "depth-route"):
            for f in sorted((sdb / d).glob("*.tif")):
                ds = gdal.Open(str(f))
                srs = osr.SpatialReference(wkt=ds.GetProjection())
                srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
                ll = osr.SpatialReference()
                ll.ImportFromEPSG(4326)
                ll.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
                self.tiles.append({"f": f, "ds": ds, "b": ds.GetRasterBand(1), "gt": ds.GetGeoTransform(),
                                   "tr": osr.CoordinateTransformation(ll, srs), "W": ds.RasterXSize, "H": ds.RasterYSize,
                                   "blk": {}})

    def pix(self, lon, lat):
        """(value cm or None, pixel key) of the first tile whose pixel there holds a value."""
        import numpy as np
        first = None
        for i, t in enumerate(self.tiles):
            x, y, _ = t["tr"].TransformPoint(lon, lat)
            gt = t["gt"]
            c, r = int((x - gt[0]) // gt[1]), int((y - gt[3]) // gt[5])
            if not (0 <= c < t["W"] and 0 <= r < t["H"]):
                continue
            bk = (r >> 9, c >> 9)
            a = t["blk"].get(bk)
            if a is None:
                r0, c0 = bk[0] << 9, bk[1] << 9
                a = t["b"].ReadAsArray(c0, r0, min(512, t["W"] - c0), min(512, t["H"] - r0)).astype(np.int16)
                if len(t["blk"]) > 400:
                    t["blk"].pop(next(iter(t["blk"])))
                t["blk"][bk] = a
            v = int(a[r & 511, c & 511])
            key = (i, r, c)
            if first is None:
                first = key
            if v != -32768:
                return v, key
        return None, first

    def around(self, key, n=2):
        """Median and range (cm) of the raw values in the (2n+1)^2 window round a pixel, the pixel itself left out."""
        import numpy as np
        i, r, c = key
        t = self.tiles[i]
        r0, c0 = max(0, r - n), max(0, c - n)
        a = t["b"].ReadAsArray(c0, r0, min(2 * n + 1, t["W"] - c0), min(2 * n + 1, t["H"] - r0)).astype(np.int32)
        m = np.ones(a.shape, bool)
        m[r - r0, c - c0] = False
        v = a[m & (a != -32768)]
        return (None, None, None) if v.size == 0 else (int(np.median(v)), int(v.min()), int(v.max()))


def _sample(coords, step_m=4.0):
    for (x0, y0), (x1, y1) in zip(coords[:-1], coords[1:]):
        m = math.hypot((x1 - x0) * 111320 * math.cos(math.radians(y0)), (y1 - y0) * 110570)
        n = max(1, int(m // step_m))
        for k in range(n):
            yield x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, m / n
    if coords:
        yield coords[-1][0], coords[-1][1], 0.0


def check(r, fine, raw):
    from gisnav import routebench as RB
    nd = math.ceil(round(r["ft"] * 3.048, 6))
    A = {"cells": 0, "under": 0, "nodata": 0, "published_under": 0, "where": []}
    B = {"samples": 0, "charted": 0, "owner": 0, "no_raw": 0, "isolated": 0, "isolated_at": [], "runs": 0,
         "run_m": 0, "runs_at": []}
    red_on_deep = 0
    for p in r["pieces"]:
        cs = [RB._fine_cell(*c) for c in p["coords"]]
        thr, cor = set(), set()
        for a, b in zip(cs[:-1], cs[1:]):
            t, c = RB._crossed(a, b)
            thr |= t
            cor |= c
        cells = thr | (cor - thr)
        if p["shallow"]:
            if not any((fine.val(*c) < nd or fine.val(*c) == 255) for c in cells):
                red_on_deep += 1
            continue
        for c in cells:
            v = fine.val(*c)
            A["cells"] += 1
            if v == 255 or v < nd:
                A["nodata" if v == 255 else "under"] += 1
                code = fine.val(*c, 1)
                if v != 255 and 1 <= code <= 6:
                    A["published_under"] += 1
                if len(A["where"]) < 30:
                    A["where"].append({"at": RB._cell_ll(c), "dm": v, "code": code, "corner": c not in thr})
        run = {"px": [], "m": 0.0, "at": None}

        def close():
            if run["px"]:
                npx = len(run["px"])
                rec = {"at": run["at"], "pixels": npx, "m": round(run["m"]),
                       "raw_cm": min(v for _, v in run["px"])}
                if npx >= 3 or run["m"] > 100:
                    B["runs"] += 1
                    B["run_m"] += run["m"]
                    B["runs_at"].append(rec)
                else:
                    med, lo, hi = raw.around(run["px"][0][0])
                    rec.update(around_median_cm=med, around_min_cm=lo, around_max_cm=hi)
                    B["isolated"] += 1
                    B["isolated_at"].append(rec)
            run.update(px=[], m=0.0, at=None)

        last = None
        for lon, lat, dm in _sample(p["coords"]):
            B["samples"] += 1
            v, key = raw.pix(lon, lat)
            fc = RB._fine_cell(lon, lat)
            code = fine.val(*fc, 1)
            if v is None or v >= nd * 10:
                if v is None and key != last:
                    B["no_raw"] += 1               # pixels without a raw estimate (land mask, outside the tiles)
                close()
                last = key
                continue
            if key == last and run["px"]:
                run["m"] += dm
                continue
            last = key
            if 1 <= code <= 6:
                B["charted"] += 1
                close()
            elif code == 8:
                B["owner"] += 1
                close()
            else:
                if not run["px"]:
                    run["at"] = [round(lon, 5), round(lat, 5)]
                run["px"].append((key, v))
                run["m"] += dm
        close()
    B["run_m"] = round(B["run_m"])
    return {"need_dm": nd, "A": A, "B": B, "red_on_deep": red_on_deep}


def cmd_check(a):
    from gisnav import routebench as RB
    fine, raw = RB._Fine(Path(a.raster)), Raw()
    res = []
    for r in map(json.loads, open(a.routes)):
        if r.get("err"):
            res.append({k: r[k] for k in ("id", "tier", "name", "ft", "variant", "err")})
            continue
        c = check(r, fine, raw)
        row = {k: r[k] for k in ("id", "tier", "name", "ft", "variant", "found", "reason", "km", "red_km", "ms", "conn",
                                 "connectors")}
        row.update(c)
        res.append(row)
        A, B = c["A"], c["B"]
        print(r["tier"], r["name"], r["ft"], r["variant"], "A under", A["under"], "nodata", A["nodata"], "pub",
              A["published_under"], "| red_on_deep", c["red_on_deep"], "| B charted", B["charted"], "owner",
              B["owner"], "isolated", B["isolated"], "runs", B["runs"], B["run_m"], "m", flush=True)
    Path(a.out).write_text(json.dumps(res, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("route")
    r.add_argument("out")
    r.add_argument("--raster", default=str(RASTER))
    r.add_argument("--variants", default="app,pilot_off,none")
    r.add_argument("--tier", default="1,2")
    r.add_argument("--procs", type=int, default=3)
    c = sp.add_parser("check")
    c.add_argument("routes")
    c.add_argument("out")
    c.add_argument("--raster", default=str(RASTER))
    a = ap.parse_args()
    cmd_route(a) if a.cmd == "route" else cmd_check(a)


if __name__ == "__main__":
    main()
