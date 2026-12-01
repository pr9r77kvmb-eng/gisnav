"""Screenshot of the water route planner (decision 0027 step 6) on the real south-florida pack, for the owner.

Usage: python scripts/screenshot_water_route.py [depth_ft] [zoom]
Serves packs/ on 127.0.0.1 (desktop check only), opens the Route panel in Water mode and plans Dinner Key -> Stiltsville
-> Black Point Marina (Black Point needs the red least-shallow fallback at 4 ft). Writes
docs/screenshots/sf-water-route-<d>ft[-z<zoom>].png and prints the summary text.
"""
from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from gisnav.serve import create_app

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
PTS = [(-80.2310, 25.7255), (-80.1720, 25.6530), (-80.3290, 25.5370)]


def main() -> int:
    d = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    zoom = float(sys.argv[2]) if len(sys.argv) > 2 else None    # optional: zoom in on the Black Point end
    suffix = f"-z{zoom:g}" if zoom else ""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    errors = []
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = br.new_page(viewport={"width": 1280, "height": 860})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(f"http://127.0.0.1:{port}/?sw=0&pack=south-florida&level=standard#map=11.3/25.63/-80.25")
        page.wait_for_function("document.body.dataset.ready === '1'", timeout=60000)
        page.click("#route")
        page.click("#pl-water")
        page.evaluate(f"""() => {{ const s = document.querySelector('#pl-depth'); s.value = '{d}';
                                   s.dispatchEvent(new Event('change')); }}""")
        page.wait_for_function(f"window.gisnav.plan._state.dft === {d}")
        for lon, lat in PTS:
            page.evaluate("([x, y]) => window.gisnav.plan.add(x, y)", [lon, lat])
        page.wait_for_function("window.gisnav.plan._state.legs.length === 2 && !window.gisnav.plan._state.busy")
        page.evaluate("""() => { const c = window.gisnav.plan.coords(), xs = c.map((p) => p[0]), ys = c.map((p) => p[1]);
            window.gisnav.map.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]],
              { padding: { top: 30, bottom: 30, left: 320, right: 400 }, animate: false }); }""")
        page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=60000)
        if zoom:
            page.evaluate(f"window.gisnav.map.jumpTo({{center: [-80.30, 25.545], zoom: {zoom}}})")
        page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=60000)
        time.sleep(1.0)
        out = OUT / f"sf-water-route-{d}ft{suffix}.png"
        page.screenshot(path=str(out))
        print(out.name, "|", page.locator("#pl-stats").inner_text(), "|", page.locator("#pl-note").inner_text())
        print("legs ms:", page.evaluate("window.gisnav.plan._state.legs.map((l) => l.ms)"))
        br.close()
    print("console errors:", [e for e in errors if "404" not in e])
    return 0


if __name__ == "__main__":
    sys.exit(main())
