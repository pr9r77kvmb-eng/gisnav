"""Decision 0047 cases: the owner's South Florida and Bahamas legs, before (main at BASE_REV, rasters without the
channel plane) and after (this checkout, depth-channels.pmtiles), measured in Python.

    python -m gisnav.channel_cases run           # out/waterroute/channels-cases.json, summary to stdout
    python -m gisnav.channel_cases screenshots   # docs/screenshots/waterroute-channels-marked/<case>-{before,after}.png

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
OUT = paths.REPO / "out" / "waterroute" / "channels-cases.json"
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


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    step, names = (a[0] if a else "run"), (a[1].split(",") if len(a) > 1 else None)
    (run if step == "run" else screenshots)(names, lambda *x: print(*x, flush=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
