"""Phone-size screenshots (WebKit, 390 x 844) of the Salish pack's Imagery and Inferred features switches at the San
Juan Islands (owner, 2026-12-07: "Salish sea has no imagery viewable and inferred features are not toggle able").

Run from the repo (worktree) root, conda env on PATH:
  PYTHONPATH=src python scripts/oneoff/salish_switch_shots_2026_12_07.py [out_dir]
Serves the viewer of this checkout and the packs under GISNAV_PACKS (default packs/) on 127.0.0.1, sets the two
switches through the page (the Menu's checkboxes), and writes salish-<view>-img<0|1>-inf<0|1>.png plus one with the
Menu open per view. Prints, per shot, the visibility of the layers the switches drive and the page errors.
"""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from gisnav.serve import create_app

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    "C:/Users/Pierre/Desktop/Claude/_handover/ramswap-20261207/run/gisnav-b2p1/screenshots")
VIEWS = {   # name: (zoom, lat, lon)
    "owner-view-z8.6": (8.6, 48.45, -122.85),     # the owner's 11:30 screenshots (iPhone, about z8.6)
    "san-juans-z11": (11, 48.55, -122.95),
    "orcas-lakes-z12": (12, 48.66, -122.85),      # Cascade Lake and Mountain Lake: the only imagery in the view
    "orcas-lakes-z14": (14, 48.668, -122.82),       # Mountain Lake (NAIP); Twin Lakes, under 0.5 km2, have none
}
WATCH = ["slope", "marine-overscale", "coast-nochart-hatch", "imagery-lakes"]


def settle(page):
    page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=180_000)
    time.sleep(1.5)
    page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=180_000)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    bad = 0
    with sync_playwright() as p:
        br = p.webkit.launch()
        for name, (z, lat, lon) in VIEWS.items():
            page = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            errs = []
            page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
            page.on("console", lambda m, errs=errs: m.type == "error" and "404" not in m.text and errs.append(m.text))
            page.goto(f"http://127.0.0.1:{port}/?pack=salish-cascades&sw=0#map={z}/{lat}/{lon}")
            page.wait_for_selector("body[data-ready='1']", timeout=180_000)
            settle(page)
            page.add_style_tag(content=".maplibregl-ctrl-attrib { display: none !important; }")   # the open credits box
            for img in (0, 1):
                for inf in (0, 1):
                    page.evaluate("([i, f]) => { window.gisnav.setImagery(!!i); }", [img, inf])
                    page.evaluate("""(f) => { const c = document.getElementById('inferred');
                        if (c.checked !== !!f) c.click(); }""", inf)
                    settle(page)
                    vis = page.evaluate("""(ids) => Object.fromEntries(ids.map((i) => [i,
                        window.gisnav.map.getLayer(i) ? window.gisnav.map.getLayoutProperty(i, 'visibility') : 'absent']))""",
                                        WATCH)
                    out = OUT / f"salish-{name}-img{img}-inf{inf}.png"
                    page.screenshot(path=str(out))
                    print(out.name, json.dumps(vis))
            # the Menu open, both switches on: the labels and the callout
            page.click("#panel-toggle")
            time.sleep(0.8)
            out = OUT / f"salish-{name}-menu.png"
            page.screenshot(path=str(out))
            note = page.locator("#inferred-note").inner_text() if page.locator("#inferred-note").is_visible() else ""
            label = page.locator("#imagery-row").inner_text()
            print(out.name, "imagery label:", repr(label.strip()), "callout:", repr(note), "page errors:", errs[:2])
            bad += bool(errs)
            page.close()
        br.close()
    server.should_exit = True
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
