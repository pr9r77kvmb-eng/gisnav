"""iPhone-size screenshots (WebKit, 390 x 844) of what the released greater-yellowstone pack says about land use
(pg-run #1174, discovery only). One view without and one per tap with the pop-up open; prints the pop-up text.

Run from the repo root: PYTHONPATH=src GISNAV_PACKS=<packs> nice python scripts/oneoff/landuse_shots_2026_12_27.py OUT_DIR
"""
import json
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from gisnav.serve import create_app

OUT = Path(sys.argv[1])
ONLY = set(sys.argv[2:])
VIEWS = {   # name: (zoom, lat, lon, {tap: (lat, lon)})
    "1-trailhead-elkhart": (14.2, 43.0060, -109.7500, {"trailhead": (43.00418, -109.75169), "trail": (43.0101, -109.7466)}),
    "2-road-shadow-mountain": (13.3, 43.7120, -110.5950, {"road": (43.71827, -110.58266), "roadside": (43.7060, -110.5890)}),
    "3-checkerboard-daniel": (12.2, 42.9900, -110.1850, {"white": (42.9990, -110.2150), "state": (42.9907, -110.1870),
                                                         "blm": (42.9760, -110.1880)}),
    "4-trail-cascade-canyon": (13.6, 43.7640, -110.8100, {"trail": (43.76452, -110.81315)}),
    "5-trail-slough-creek": (13.0, 44.9500, -110.3050, {}),
    "6-wilderness-edge-pole-creek": (14.0, 43.0075, -109.7203, {"line": (43.00746, -109.7203), "inside": (43.0120, -109.7120)}),
    "7-wind-river-reservation": (10.2, 43.2000, -109.3500, {"inside": (43.1300, -109.3000)}),
    "8-hebgen-horse-butte": (13.0, 44.7587, -111.2150, {"road": (44.7587, -111.2208)}),
    "0-overview-z8": (8.0, 43.6, -110.3, {}),
}


def settle(page):
    for _ in range(2):
        page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=120_000)
        time.sleep(1.0)


OUT.mkdir(parents=True, exist_ok=True)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.1)
rec = {}
with sync_playwright() as p:
    br = p.webkit.launch()
    for name, (z, lat, lon, taps) in VIEWS.items():
        if ONLY and name[0] not in ONLY:
            continue
        page = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page.goto(f"http://127.0.0.1:{port}/?pack=greater-yellowstone&sw=0#map={z}/{lat}/{lon}")
        page.wait_for_selector("body[data-ready='1']", timeout=120_000)
        settle(page)
        time.sleep(4.5)                                        # the credit line fades
        page.screenshot(path=str(OUT / f"{name}.png"))
        if name.startswith("5"):                               # tap the trail where it is drawn
            pt = page.evaluate("""() => { const m = window.gisnav.map;
                const f = m.queryRenderedFeatures({layers: ['land-trail']}).find((f) => /Slough/.test(f.properties.name || ''));
                if (!f) return null; const c = f.geometry.type === 'LineString' ? f.geometry.coordinates : f.geometry.coordinates[0];
                const q = c.map((x) => [x, m.project(x)]).find(([, r]) => r.x > 40 && r.x < 350 && r.y > 200 && r.y < 700);
                return q && [q[0][1], q[0][0]]; }""")
            taps = {"trail": pt} if pt else {}
        for t, (la, lo) in taps.items():
            x, y = page.evaluate("([lo, la]) => { const q = window.gisnav.map.project([lo, la]); return [q.x, q.y]; }", [lo, la])
            page.mouse.click(x, y)
            time.sleep(1.5)
            pop = page.locator("#inspect-body")
            seen = page.locator("#inspect").is_visible()
            txt = pop.inner_text() if seen else "(nothing happens)"
            page.screenshot(path=str(OUT / f"{name}-tap-{t}.png"))
            full = pop.evaluate("(e) => [...e.querySelectorAll('li')].map((l) => l.querySelector('.line').textContent + ' :: '"
                                " + [...l.querySelectorAll('tr')].map((r) => [...r.children].map((c) => c.textContent)"
                                ".join('=')).join('; ')).join(' || ')") if seen else ""
            rec[f"{name}/{t}"] = {"at": [la, lo], "text": txt, "with_details": full}
            print(f"--- {name} / {t}\n{txt}\n    [details] {full[:1500]}")
            if seen:
                page.click("#inspect-close")
            time.sleep(0.4)
        page.close()
    br.close()
(OUT / f"popup-text-{''.join(sorted(ONLY)) or 'all'}.json").write_text(json.dumps(rec, indent=1))
server.should_exit = True
