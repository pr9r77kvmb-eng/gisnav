"""Route cases for the South Bight owner lines (owner, 2026-12-07: "check east-west routes across Andros at 3/4 ft"),
and the 0.1.25 cases that must not regress. The viewer's own router in headless Chromium (gisnav.routebench), with the
connectors the app loads with each raster, one leg per plan.

    python scripts/oneoff/south_bight_cases_2026_12_07.py <pack dir> <out.json>
    python scripts/oneoff/south_bight_cases_2026_12_07.py --table <0.1.25.json> <0.1.26.json>

Per case: km, points (taps), red km (shallow_km), yellow km (the router's thin_km: thin water under the keel plus
outside the checked range; thin_km here is the first alone),
km of the drawn line within 60 m of an own-andros-south-bight-* line, the found flag and the reason.
"""
import json
import math
import re
import sys
from pathlib import Path

from gisnav import paths

FIX = paths.REPO / "tests" / "fixtures"


def _gpx(name):
    t = (FIX / name).read_text(encoding="utf-8")
    return [(float(lo), float(la)) for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', t)]


def owner_lines():
    o = json.loads((paths.REPO / "curated" / "bahamas-channels-owner.geojson").read_text(encoding="utf-8"))
    return {f["id"]: f["geometry"]["coordinates"] for f in o["features"] if f["id"].startswith("own-andros-south-bight-")}


def cases():
    L = owner_lines()
    north = L["own-andros-south-bight-north-exit"][-1]
    south = L["own-andros-south-bight-south-exit"][-1]
    west_n = (round(north[0] - 0.02, 4), north[1])           # about 2 km out into the open water west of Andros
    west_s = (round(south[0] - 0.02, 4), south[1])
    DRIGGS = (-77.5997, 24.2093)                             # search: Driggs Hill Settlement
    LISBON = (-77.6377, 24.2145)                             # search: Lisbon Creek
    TIAMO = (-77.6270, 24.1840)                              # off the Tiamo Resort pin (sketch 2, georeferenced)
    mb = _gpx("owner-route-morgans-bluff-bimini-20261206.gpx")             # Morgan's Bluff first
    BIMINI, MORGANS, ANDROS_TOWN = (-79.2620039, 25.6264658), (-78.0312967, 25.1823015), (-77.7784259, 24.7279925)
    out = []
    for ft in (3, 4):
        out += [("Driggs Hill -> open water west (north exit)", [DRIGGS, west_n], ft),
                ("Driggs Hill -> open water west (south exit)", [DRIGGS, west_s], ft),
                ("Open water west (north exit) -> Driggs Hill", [west_n, DRIGGS], ft),
                ("Lisbon Creek -> Tiamo", [LISBON, TIAMO], ft),
                ("Tiamo -> Lisbon Creek", [TIAMO, LISBON], ft)]
    out += [("Bimini entrance -> Chub Cay", [(-79.2954, 25.7585), (-77.9021, 25.4054)], 4),
            ("Bimini (Sapona wreck) -> Chub Cay", [BIMINI, (-77.9021, 25.4054)], 4),
            ("Bimini -> Chub Cay (owner red line ends)", [(-79.230008, 25.689994), (-77.925038, 25.41502)], 4),
            ("Bimini (Sapona wreck) -> Morgan's Bluff", [BIMINI, MORGANS], 4),
            ("Bimini -> Morgan's Bluff (owner GPX ends)", [mb[-1], mb[0]], 4),
            ("Morgan's Bluff -> Andros Town", [MORGANS, ANDROS_TOWN], 4),
            ("Morgan's Bluff -> Andros Town", [MORGANS, ANDROS_TOWN], 3)]
    return [{"name": n, "pts": p, "ft": f} for n, p, f in out]


def near_owner_km(coords, lines, tol_m=60.0):
    """km of the line (sampled every 20 m) within tol_m of an owner line."""
    import numpy as np
    from scipy.spatial import cKDTree
    k = (101_000.0, 110_700.0)                                # m per degree here (24 N)
    pts = []
    for cs in lines.values():
        for a, b in zip(cs[:-1], cs[1:]):
            n = max(1, int(math.hypot((b[0] - a[0]) * k[0], (b[1] - a[1]) * k[1]) // 10))
            pts += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    t = cKDTree(np.array(pts) * k)
    near = 0.0
    for a, b in zip(coords[:-1], coords[1:]):
        d = math.hypot((b[0] - a[0]) * k[0], (b[1] - a[1]) * k[1])
        n = max(1, int(d // 20))
        mids = np.array([(a[0] + (b[0] - a[0]) * (i + 0.5) / n, a[1] + (b[1] - a[1]) * (i + 0.5) / n)
                         for i in range(n)]) * k
        near += float((t.query(mids)[0] <= tol_m).sum()) * d / n
    return round(near / 1000, 2)


def run(pack: Path, out: Path):
    from gisnav import routebench as RB
    raster = pack / "routing" / "depth.pmtiles"
    conn = pack / "routing" / "connectors.pmtiles"
    lines = owner_lines()
    res = []
    for c in cases():
        (r,) = RB.run_legs([tuple(c["pts"])], c["ft"], raster, {}, connectors=conn)
        row = {**c, "found": r["found"], "reason": r["reason"], "km": round(r["km"], 2),
               "red_km": round(r["shallow_km"] or 0, 2), "yellow_km": round(r["thin_km"] or 0, 2),
               "thin_km": round((r["thin_km"] or 0) - (r["loose_km"] or 0), 2),
               "loose_km": round(r["loose_km"] or 0, 2),
               "owner_km": near_owner_km(r["coords"], lines) if r["coords"] else 0, "coords": r["coords"]}
        res.append(row)
        print(f"{c['name']:52s} {c['ft']} ft  {row['km']:7.2f} km  red {row['red_km']:5.2f}  thin {row['thin_km']:5.2f}"
              f"  outside {row['loose_km']:5.2f}  on owner lines {row['owner_km']:5.2f}  {r['reason'] or ''}", flush=True)
    out.write_text(json.dumps({"pack": str(pack), "cases": res}) + "\n", encoding="utf-8")


def table(a: Path, b: Path):
    A, B = (json.loads(p.read_text(encoding="utf-8"))["cases"] for p in (a, b))
    print("| from -> to | draft | points | km 0.1.25 -> 0.1.26 | red km | yellow km (thin + outside) | km on owner lines |")
    print("|---|---|---|---|---|---|---|")
    for x, y in zip(A, B):
        assert (x["name"], x["ft"]) == (y["name"], y["ft"])
        yl = lambda r: r["yellow_km"]
        f = lambda r, k: f"{r[k]:.2f}" if r["found"] else "none"
        print(f"| {x['name']} | {x['ft']} ft | {len(x['pts'])} | {f(x, 'km')} -> {f(y, 'km')} | "
              f"{x['red_km']:.2f} -> {y['red_km']:.2f} | {yl(x)} -> {yl(y)} | {x['owner_km']} -> {y['owner_km']} |")


if __name__ == "__main__":
    if sys.argv[1] == "--table":
        table(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]))
