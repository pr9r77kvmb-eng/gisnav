"""0027 step 3 timing budget: routeLeg (with the least-shallow fallback) over every pair of SF places at 4, 6, 12 ft.

    python scripts/waterroute_bench/run_legs.py <depth.pmtiles> [webkit|chromium]
    GISNAV_BENCH_PLACES=places.json ... (other places, e.g. Bimini on the Bahamas raster)

Serves bench.html, waterrouting.js and the vendored pmtiles.js straight from the repo and the raster from the given
path (page.route; no server). Cold tile cache per leg. Prints one JSON line per leg and a summary line.
"""
import itertools
import json
import os
import mimetypes
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
FILES = {"bench.html": REPO / "scripts" / "waterroute_bench" / "bench.html",
         "waterrouting.js": REPO / "src" / "gisnav" / "viewer" / "waterrouting.js",
         "pmtiles.js": REPO / "src" / "gisnav" / "viewer" / "vendor" / "pmtiles" / "pmtiles.js",
         "sf-depth.pmtiles": Path(sys.argv[1])}
P = {"Dinner Key": (-80.2310, 25.7255), "Crandon Marina": (-80.1560, 25.7180), "Matheson Hammock": (-80.2530, 25.6790),
     "Stiltsville": (-80.1720, 25.6530), "Black Point Marina": (-80.3290, 25.5370),
     "Homestead Bayfront": (-80.3320, 25.4620), "Boca Chita": (-80.1790, 25.5240),
     "Elliott Key harbor": (-80.1860, 25.4530), "Fowey Rocks": (-80.0960, 25.5900)}
if os.environ.get("GISNAV_BENCH_PLACES"):             # optional: other places, a JSON file {name: [lon, lat]}
    P = {k: tuple(v) for k, v in json.loads(Path(os.environ["GISNAV_BENCH_PLACES"]).read_text()).items()}
DUMP = os.environ.get("GISNAV_BENCH_DUMP")              # optional: write every leg with its pieces to this JSON file
legs = [(f"{a}->{b}", P[a], P[b]) for a, b in itertools.combinations(P, 2)]
if len(sys.argv) > 3:                                  # optional name filter, e.g. "Black Point"
    legs = [lg for lg in legs if sys.argv[3] in lg[0]]


def handler(route):
    f = FILES.get(route.request.url.split("http://bench.local/", 1)[1].split("?")[0])
    if f is None or not f.exists():
        return route.fulfill(status=404)
    route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream")


with sync_playwright() as pw:
    br = getattr(pw, sys.argv[2] if len(sys.argv) > 2 else "webkit").launch()
    pg = br.new_page()
    pg.route("http://bench.local/**", handler)
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://bench.local/bench.html")
    pg.wait_for_function("window.ready === true", timeout=30000)
    res = pg.evaluate("([l, d, x]) => runLegs(l, d, x)", [legs, [int(x) for x in (sys.argv[4] if len(sys.argv) > 4 else "4,6,12").split(",")],
                                                          bool(DUMP)])
    ua = pg.evaluate("navigator.userAgent")
    br.close()
if DUMP:
    Path(DUMP).write_text(json.dumps(res), encoding="utf-8")
for r in res:
    print(json.dumps({k: v for k, v in r.items() if k not in ("a", "b", "geometry")}))
ms = sorted(r["ms"] for r in res)
p95 = ms[min(len(ms) - 1, int(0.95 * len(ms)))]
print(json.dumps({"legs": len(res), "p50_ms": ms[len(ms) // 2], "p95_ms": p95, "max_ms": ms[-1],
                  "under_3s": sum(m < 3000 for m in ms), "found": sum(r["found"] for r in res),
                  "fallback": sum(r["fallback"] for r in res), "bad_segments": sum(r["bad"] for r in res),
                  "browser": ua}))
