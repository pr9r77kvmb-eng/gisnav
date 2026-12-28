"""The fine hatching of land not recorded as public, in two strengths, at iPhone size (#1176). Same place, same pack, only the opacity differs.

Run from the repo root: PYTHONPATH=src GISNAV_PACKS=<work packs> nice python scripts/oneoff/landuse_b2_hatch.py OUT_DIR
"""
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from gisnav.serve import create_app

OUT = Path(sys.argv[1])
VIEWS = {"daniel": (12.2, 42.99, -110.185), "jackson": (12.0, 43.47, -110.78), "overview": (9.7, 43.1, -110.1)}
STRENGTH = {"light": [9.5, 0.2, 11, 0.35], "strong": [9.5, 0.35, 11, 0.65]}
OUT.mkdir(parents=True, exist_ok=True)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.1)
with sync_playwright() as p:
    br = p.webkit.launch()
    for name, (z, lat, lon) in VIEWS.items():
        page = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page.goto(f"http://127.0.0.1:{port}/?pack=greater-yellowstone&sw=0&today=2027-07-01#map={z}/{lat}/{lon}")
        page.wait_for_selector("body[data-ready='1']", timeout=60_000)
        time.sleep(4.5)
        for k, st in STRENGTH.items():
            page.evaluate("(st) => window.gisnav.map.setPaintProperty('land-rules-private', 'fill-opacity', ['interpolate', ['linear'], ['zoom'], ...st])", st)
            page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=60_000)
            time.sleep(0.7)
            page.screenshot(path=str(OUT / f"hatch-{name}-{k}.png"))
        page.close()
    br.close()
server.should_exit = True
