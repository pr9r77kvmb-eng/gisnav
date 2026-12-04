"""Decision 0047 cases: the owner's South Florida and Bahamas legs, before (main at BASE_REV, rasters without the
channel plane) and after (this checkout, depth-channels.pmtiles), measured in Python.

    python -m gisnav.channel_cases run           # out/waterroute/channels-cases.json, summary to stdout
    python -m gisnav.channel_cases screenshots   # docs/screenshots/waterroute-channels-marked/<case>-{before,after}.png
    python -m gisnav.channel_cases owner         # out/waterroute/owner-depth-cases.json (OWNER_CASES, 3 / 4 / 5 ft)
    python -m gisnav.channel_cases bench-0050    # out/waterroute/bench-0050.json (before / after decision 0050)

End points (lon, lat), all at the owner's 4 ft slider:
- sf-owner-key-largo: owner screenshot 2026-12-03-sf-route-misses-channel.png. Its end point (the "5" marker) is
  placed from the two lights in the picture (Fl R 4s 16ft 4M at -80.43828, 25.12785 and Fl R 4s 16ft 5M at -80.44864,
  25.11812, ENC LIGHTS, unique labels in the area): -80.4583, 25.1022, in Buttonwood Sound off the Grouper Creek
  channel. The leg before it entered from the east (Tarpon Basin / Blackwater Sound side; its start is off the
  picture), so the case starts in Blackwater Sound, -80.405, 25.175, where the ICW leaves for Dusenbury Creek.
- sf-owner-miami-florida-bay: owner screenshot 2026-12-03-sf-route-no-passage-miami-keylargo.png, markers 1 and 2
  placed by the screen scale between Hollywood and Homestead and the 109.7 km the app printed (straight line from
  these points: 109 km): -80.139, 25.869 (north Biscayne Bay, by the Indian Creek tide station the app named) and
  -80.652, 25.000 (Florida Bay north-west of Tavernier).
- sf-miami-biscayne: Miamarina (Bayside) -80.1855, 25.7785 to the ICW (NCF "IWW Miami to Crossbank") in mid
  Biscayne Bay, -80.2161, 25.6073.
- sf-jewfish-creek: Blackwater Sound -80.405, 25.175 to Barnes Sound -80.375, 25.225 (Jewfish Creek, -80.389, 25.185).
- sf-card-sound: ICW in south Biscayne Bay -80.25, 25.4361 to Card Sound -80.3599, 25.2969 (NCF quarter centroids).
- sf-keys-ocean: Hawk Channel off Rodriguez Key -80.43, 25.04 to off Islamorada -80.60, 24.92.
- Bahamas (a), (b), (c): end points of task waterroute-bottom-type (decision 0044), located there with the pack's
  name search and the imagery; (b) keeps its two via points on the bank (east) side of Bimini.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

from . import paths

BASE_REV = "e847255"     # main when this task started: decisions 0039 / 0044 as merged
DFT = 4
SF = "south-florida"
BH = "bahamas"
CASES = {
    "sf-owner-key-largo": (SF, [(-80.405, 25.175), (-80.4583, 25.1022)]),
    "sf-owner-miami-florida-bay": (SF, [(-80.139, 25.869), (-80.652, 25.0)]),
    "sf-miami-biscayne": (SF, [(-80.1855, 25.7785), (-80.2161, 25.6073)]),
    "sf-jewfish-creek": (SF, [(-80.405, 25.175), (-80.375, 25.225)]),
    "sf-card-sound": (SF, [(-80.25, 25.4361), (-80.3599, 25.2969)]),
    "sf-keys-ocean": (SF, [(-80.43, 25.04), (-80.60, 24.92)]),
    "bh-sweetings-moores": (BH, [(-77.8515, 26.6334), (-77.58102, 26.31762)]),
    "bh-cat-cay-bimini-east": (BH, [(-79.2833, 25.5607), (-79.23, 25.69), (-79.235, 25.775), (-79.30061, 25.72958)]),
    "bh-andros-nicholls": (BH, [(-77.7825, 24.7275), (-78.00274, 25.14644)]),
}
# Owner depths over satellite-only water (task owner-depth-over-satellite, decisions 0049 / 0050). Owner, 2026-12-03
# (docs/screenshots/owner/2026-12-03-east-andros-route-outside-reef.jpg), Staniard Creek to Fresh Creek: "There is a
# channel and navigable water for a motor boat draught 3-4 feet clears this not sweat, inside the reef line." End
# points measured by the conductor (commit 7ebb0cd); the owner's line: observation east-andros-inside-reef (4 ft).
# Expected: at 3 and 4 ft the route stays inside the reef along the owner line with no red; at 5 ft it may go outside
# or show red. Inside = no vertex more than INSIDE_EAST_M east of the owner line at the same latitude (side_east_m;
# the reef crest lies about 370-610 m east of it, the outer route the conductor measured 1.2-2.3 km). The conductor's
# start (Staniard Creek) lies 1.2 km west of the owner line, off it, in water the estimate less 1 ft reads 3.6-4 ft:
# at 4 ft that approach is red by the 0050 rule (the owner's depth covers only his line), so the case counts red along
# the owner line (red_on_line_km); "-line" runs between the owner line's own ends, where no red at all is expected.
OWNER_CASES = {
    "bh-east-andros-inside-reef": {"region": BH, "points": [(-77.880, 24.835), (-77.778, 24.731)],
                                   "line": "east-andros-inside-reef", "inside_ft": (3, 4), "free_ft": (5,)},
    "bh-east-andros-inside-reef-line": {"region": BH, "points": [(-77.874419, 24.845), (-77.781615, 24.726758)],
                                        "line": "east-andros-inside-reef", "inside_ft": (3, 4), "free_ft": (5,)},
}
INSIDE_EAST_M = 300.0
OUT = paths.REPO / "out" / "waterroute" / "channels-cases.json"
OWNER_OUT = paths.REPO / "out" / "waterroute" / "owner-depth-cases.json"
SHOTS = paths.REPO / "docs" / "screenshots" / "waterroute-channels-marked"


def rasters(region_id: str) -> tuple[Path, Path]:
    """(before, after) routing rasters in data/work. SF before: the ENC raster as built before 0047's dredged-area
    rule (saved as depth-before-0047.pmtiles when it was rebuilt); Bahamas before: the 0044 raster."""
    w = paths.work(region_id, "waterroute")
    before = w / ("depth-before-0047.pmtiles" if region_id == SF else "depth-bottom.pmtiles")
    return before, w / "depth-channels.pmtiles"


def base_module() -> bytes:
    return subprocess.run(["git", "show", f"{BASE_REV}:src/gisnav/viewer/waterrouting.js"], cwd=paths.REPO,
                          check=True, capture_output=True).stdout


def channel_union(region_id: str):
    """Routed channel geometry (channels.routed_geoms) as one EPSG:3857 geometry."""
    import pyogrio
    import shapely
    from . import channels as CH
    gp = paths.work(region_id, "channels") / "channels.gpkg"
    return shapely.union_all(CH.routed_geoms(pyogrio.read_dataframe(gp)))


def channel_km(coords, union) -> float:
    """Route length (km on the ground) inside the routed channel geometry."""
    import geopandas as gpd
    import shapely
    if not coords or len(coords) < 2:
        return 0.0
    ln = gpd.GeoSeries([shapely.LineString(coords)], crs=4326).to_crs(3857).iloc[0]
    k = math.cos(math.radians(sum(c[1] for c in coords) / len(coords)))
    return ln.intersection(union).length * k / 1000


def run(names=None, log=print, write: bool = True) -> dict:
    """Every case before and after; write=True merges the records into OUT."""
    from . import routebench as RB
    names = names or list(CASES)
    old = base_module()
    unions = {}
    res = {}
    for name in names:
        region, pts = CASES[name]
        if region not in unions:
            unions[region] = channel_union(region)
        before_r, after_r = rasters(region)
        legs = list(zip(pts, pts[1:]))
        rec = {"region": region, "points": pts, "dft": DFT}
        for tag, ras, mod in (("before", before_r, old), ("after", after_r, None)):
            out = RB.run_legs(legs, DFT, ras, {}, module=mod)
            rec[tag] = {"found": all(r["found"] for r in out), "reasons": [r["reason"] for r in out],
                        "km": round(sum(r["km"] for r in out), 3),
                        "shallow_km": round(sum(r["shallow_km"] for r in out), 3),
                        "hard_km": round(sum(r["hard_km"] or 0 for r in out), 3),
                        "thin_km": round(sum(r.get("thin_km") or 0 for r in out), 3),
                        "channel_km": round(sum(channel_km(r["coords"], unions[region]) for r in out), 3),
                        "ms": [round(r["stats"].get("total_ms", 0)) for r in out],
                        "legs": [{"km": round(r["km"], 3), "shallow_km": round(r["shallow_km"], 3),
                                  "stats": {k: v for k, v in r["stats"].items() if not isinstance(v, list)}}
                                 for r in out],
                        "pieces": [r["pieces"] for r in out]}
        res[name] = rec
        b, a = rec["before"], rec["after"]
        log(f"{name}: before {'found' if b['found'] else 'NOT found'} {b['km']} km (red {b['shallow_km']}, chan "
            f"{b['channel_km']}, hard {b['hard_km']}, {b['ms']} ms) -> after {'found' if a['found'] else 'NOT found'} "
            f"{a['km']} km (red {a['shallow_km']}, chan {a['channel_km']}, hard {a['hard_km']}, {a['ms']} ms)")
    if not write:
        return res
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prev = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    prev.update(res)
    OUT.write_text(json.dumps(prev, indent=1), encoding="utf-8", newline="\n")
    return res


def screenshots(names=None, log=print) -> dict:
    """Before: main's router on the old raster; after: this router on depth-channels.pmtiles with the Channels layer
    added in flight (Boating preset in South Florida, Imagery in the Bahamas as in 0044's screenshots)."""
    from . import routebench as RB
    from .waterroute import BOTTOM_NOTE, CHANNEL_NOTE
    names = names or list(CASES)
    old = base_module()
    out = {}
    for region in (SF, BH):
        sel = {n: [list(p) for p in CASES[n][1]] for n in names if CASES[n][0] == region}
        if not sel:
            continue
        before_r, after_r = rasters(region)
        wd = paths.work(region, "channels")
        part = json.loads((wd / "manifest-part.json").read_text(encoding="utf-8"))
        from .channels import ATTRIBUTION
        layer = {"entry": part["layers"][0], "files": {"tiles/channels.pmtiles": (wd / "channels.pmtiles").read_bytes()},
                 "attribution": ATTRIBUTION[region]}
        preset = "boating" if region == SF else "imagery"
        notes_b = {"bottom": BOTTOM_NOTE} if region == BH else {}
        log(f"{region}: before")
        out.update({f"{k}-before": v for k, v in RB.screenshots(sel, SHOTS, "-before", before_r, DFT, pack=region,
                                                                 module=old, preset=preset, depth_notes=notes_b).items()})
        log(f"{region}: after")
        out.update({f"{k}-after": v for k, v in RB.screenshots(sel, SHOTS, "-after", after_r, DFT, pack=region,
                                                                layer=layer, preset=preset,
                                                                depth_notes={**notes_b, "channels": CHANNEL_NOTE}).items()})
    (SHOTS / "notes.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    return out


def owner_case_raster(region_id: str = BH) -> Path | None:
    """The raster an owner-depth case runs on: the 0050 evaluation raster (gisnav.depthconf.evaluate) when built,
    else the shipping depth-channels.pmtiles when the band fill it stands on carries the owner lift; None (cases
    skipped) otherwise."""
    ev = paths.work(region_id, "depthconf") / "depth-channels-0050-eval.pmtiles"
    if ev.exists():
        return ev
    w = paths.work(region_id, "waterroute")
    rep, ch = w / "depth-filled-report.json", w / "depth-channels.pmtiles"
    if rep.exists() and ch.exists() and ch.stat().st_mtime >= rep.stat().st_mtime:
        if json.loads(rep.read_text(encoding="utf-8")).get("cells_lift", 0) > 0:
            return ch
    return None


def side_east_m(coords, line) -> list[float]:
    """Metres (ground) each (lon, lat) lies east of the owner line at the same latitude (its easternmost crossing;
    negative = west of it); points at latitudes the line does not reach are left out. The east Andros line runs
    north-south inside a reef crest about 370-610 m east of it (0050 evaluation raster: 1-3 ft over hard bottom)."""
    import shapely
    out = []
    for lon, lat in coords:
        h = shapely.LineString([(lon - 1.0, lat), (lon + 1.0, lat)]).intersection(line)
        if h.is_empty:
            continue
        xs = [g.x for g in getattr(h, "geoms", [h]) if g.geom_type == "Point"]
        if xs:
            out.append((lon - max(xs)) * 111320 * math.cos(math.radians(lat)))
    return out


def red_on_line_km(pieces, line, near_m: float = 100.0) -> float:
    """km of the red (shallow) pieces within near_m of the owner line (the rest is the approach to the end points)."""
    import geopandas as gpd
    import shapely
    ln = gpd.GeoSeries([line], crs=4326).to_crs(32617).iloc[0].buffer(near_m)
    km = 0.0
    for leg in pieces:
        for p in leg:
            if p["shallow"] and len(p["coords"]) > 1:
                g = gpd.GeoSeries([shapely.LineString(p["coords"])], crs=4326).to_crs(32617).iloc[0]
                km += g.intersection(ln).length / 1000
    return km


def owner_cases(names=None, raster: Path | None = None, log=print, write: bool = True) -> dict:
    """Each owner-depth case at its drafts on `raster` (default owner_case_raster()) with this checkout's router."""
    import shapely
    from . import depthconf as D
    from . import routebench as RB
    feats = {f["properties"]["id"]: f for f in D.load_observations()}
    res = {}
    for name in names or list(OWNER_CASES):
        c = OWNER_CASES[name]
        ras = raster or owner_case_raster(c["region"])
        line = shapely.geometry.shape(feats[c["line"]]["geometry"])
        rec = {"raster": ras.name, "points": c["points"], "drafts": {}}
        for ft in tuple(c["inside_ft"]) + tuple(c["free_ft"]):
            r = RB.run_legs(list(zip(c["points"], c["points"][1:])), ft, ras, {})
            coords = [p for x in r for p in (x["coords"] or [])]
            east = side_east_m(coords, line) if coords else []
            rec["drafts"][str(ft)] = {"found": all(x["found"] for x in r), "km": round(sum(x["km"] for x in r), 2),
                                      "shallow_km": round(sum(x["shallow_km"] for x in r), 2),
                                      "red_on_line_km": round(red_on_line_km([x["pieces"] for x in r], line), 2),
                                      "thin_km": round(sum(x.get("thin_km") or 0 for x in r), 2),
                                      "max_east_m": round(max(east), 0) if east else None,
                                      "inside": bool(east) and max(east) <= INSIDE_EAST_M,
                                      "coords": coords}
            d = rec["drafts"][str(ft)]
            log(f"{name} {ft} ft: found {d['found']}, {d['km']} km, red {d['shallow_km']} km ({d['red_on_line_km']} km "
                f"along the owner line), thin {d['thin_km']} km, "
                f"max east of the owner line {d['max_east_m']} m -> {'inside' if d['inside'] else 'OUTSIDE'}")
        res[name] = rec
    if write:
        OWNER_OUT.parent.mkdir(parents=True, exist_ok=True)
        prev = json.loads(OWNER_OUT.read_text(encoding="utf-8")) if OWNER_OUT.exists() else {}
        prev.update(res)
        OWNER_OUT.write_text(json.dumps(prev, indent=1), encoding="utf-8", newline="\n")
    return res


BENCH_0050 = paths.REPO / "out" / "waterroute" / "bench-0050.json"


def bench_0050(names=None, log=print, before_rev: str = "HEAD") -> dict:
    """Decision 0050 bench: every CASES leg at 4 ft, before = the router at before_rev on the shipping
    depth-channels.pmtiles, after = this checkout's router on the 0050 evaluation raster (Bahamas; South Florida has
    no satellite depth, so its after raster is the shipping one)."""
    from . import routebench as RB
    old = subprocess.run(["git", "show", f"{before_rev}:src/gisnav/viewer/waterrouting.js"], cwd=paths.REPO,
                         check=True, capture_output=True).stdout
    res = {}
    for name in names or list(CASES):
        region, pts = CASES[name]
        ship = paths.work(region, "waterroute") / "depth-channels.pmtiles"
        ev = paths.work(region, "depthconf") / "depth-channels-0050-eval.pmtiles"
        after_r = ev if region == BH else ship
        legs = list(zip(pts, pts[1:]))
        rec = {}
        for tag, ras, mod in (("before", ship, old), ("after", after_r, None)):
            out = RB.run_legs(legs, DFT, ras, {}, module=mod)
            rec[tag] = {"raster": ras.name, "found": all(r["found"] for r in out),
                        "km": round(sum(r["km"] for r in out), 2),
                        "shallow_km": round(sum(r["shallow_km"] for r in out), 2),
                        "thin_km": round(sum(r.get("thin_km") or 0 for r in out), 2),
                        "hard_km": round(sum(r["hard_km"] or 0 for r in out), 2)}
        res[name] = rec
        log(f"{name}: before {rec['before']} -> after {rec['after']}")
    BENCH_0050.parent.mkdir(parents=True, exist_ok=True)
    BENCH_0050.write_text(json.dumps(res, indent=1), encoding="utf-8", newline="\n")
    return res


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    step, names = (a[0] if a else "run"), (a[1].split(",") if len(a) > 1 else None)
    fn = {"run": run, "screenshots": screenshots, "owner": owner_cases, "bench-0050": bench_0050}[step]
    fn(names, log=lambda *x: print(*x, flush=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
