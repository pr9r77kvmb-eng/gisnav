"""0027 pilot option B: least-shallow fallback legs (cells below the slider cost K x length). Usage as run_bench.py."""
import json, mimetypes, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
B = Path(sys.argv[1])
P = {"Dinner Key": (-80.2310, 25.7255), "Crandon Marina": (-80.1560, 25.7180), "Stiltsville": (-80.1720, 25.6530),
     "Black Point Marina": (-80.3290, 25.5370), "Homestead Bayfront": (-80.3320, 25.4620), "Boca Chita": (-80.1790, 25.5240),
     "Elliott Key harbor": (-80.1860, 25.4530)}
legs = [(f"{a}->{b}", P[a], P[b]) for a, b in [("Dinner Key", "Black Point Marina"), ("Black Point Marina", "Boca Chita"),
        ("Crandon Marina", "Homestead Bayfront"), ("Homestead Bayfront", "Elliott Key harbor"), ("Stiltsville", "Elliott Key harbor")]]
def handler(route):
    f = B / route.request.url.split("http://bench.local/", 1)[1]
    route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream") if f.exists() else route.fulfill(status=404)
with sync_playwright() as pw:
    br = pw.webkit.launch(); pg = br.new_page(); pg.route("http://bench.local/**", handler)
    pg.goto("http://bench.local/bench.html"); pg.wait_for_function("window.ready === true", timeout=30000)
    for r in pg.evaluate("([l, d, k]) => runShallow(l, d, k)", [legs, [4, 6], 20]): print(json.dumps(r))
    br.close()
