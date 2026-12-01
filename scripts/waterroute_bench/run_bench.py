"""0027 step 1 pilot: time waterrouting.js (and PathFinding.js for comparison) in Playwright browsers.

    python scripts/waterroute_bench/run_bench.py <stage-dir> webkit [chromium]

<stage-dir> holds bench.html (this folder), waterrouting.js and pmtiles.js (src/gisnav/viewer and its vendor/pmtiles),
sf-depth.pmtiles (data/work/south-florida/waterroute, built with gisnav.waterroute.build over the SF box) and
pathfinding-browser.min.js (npm pathfinding 0.4.18 tarball, visual/lib). Files are served through page.route, so
no server is started. Each leg runs cold (fresh tile cache) then warm; results print as JSON lines.
"""
import json, mimetypes, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
B = Path(sys.argv[1])
P = {"Dinner Key": (-80.2310, 25.7255), "Crandon Marina": (-80.1560, 25.7180), "Matheson Hammock": (-80.2530, 25.6790),
     "Stiltsville": (-80.1720, 25.6530), "Elliott Key harbor": (-80.1860, 25.4530),
     "Fowey Rocks": (-80.0960, 25.5900), "Rodriguez Key": (-80.4400, 25.0500)}
legs = [("Dinner Key->Crandon", P["Dinner Key"], P["Crandon Marina"]),
        ("Matheson->Stiltsville", P["Matheson Hammock"], P["Stiltsville"]),
        ("Stiltsville->Elliott Key", P["Stiltsville"], P["Elliott Key harbor"]),
        ("Crandon->Elliott Key", P["Crandon Marina"], P["Elliott Key harbor"]),
        ("Fowey Rocks->Rodriguez Key", P["Fowey Rocks"], P["Rodriguez Key"])]
def handler(route):
    f = B / route.request.url.split("http://bench.local/", 1)[1].split("?")[0]
    route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream") if f.exists() else route.fulfill(status=404)
with sync_playwright() as pw:
    for name in sys.argv[2:]:
        br = getattr(pw, name).launch()
        pg = br.new_page(); pg.route("http://bench.local/**", handler)
        pg.on("console", lambda m: print("console:", m.text))
        pg.goto("http://bench.local/bench.html"); pg.wait_for_function("window.ready === true", timeout=30000)
        res = pg.evaluate("([l, d]) => runBench(l, d, true)", [legs, [4, 6, 12]])
        print(name, pg.evaluate("navigator.userAgent"))
        for r in res: print(json.dumps(r))
        br.close()
