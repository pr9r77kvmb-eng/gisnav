"""Phone-size screenshots of the inferred features (Imagery and Inferred features on) at the owner's views of
2026-12-07 (Douglas Channel, north Andros reef) and two more reef banks, z11-z15.

Run from the repo (worktree) root: PYTHONPATH=src python scripts/oneoff/declutter_shots_2026_12_07.py <suffix> [names]
Serves the viewer of this checkout and the packs under GISNAV_PACKS (default the main checkout's packs/) on 127.0.0.1;
writes /data/runner/reports/gisnav-declutter/<name>-<suffix>.png.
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

OUT = Path("/data/runner/reports/gisnav-declutter")
VIEWS = {   # name: (zoom, lat, lon)
    "douglas-z11": (11, 25.13, -77.06),
    "douglas-z12": (12, 25.13, -77.06),
    "douglas-z13": (13, 25.135, -77.08),
    "douglas-z14": (14, 25.135, -77.08),
    "north-andros-z12": (12, 25.19, -78.06),
    "north-andros-z13": (13, 25.19, -78.06),
    "berry-z12": (12, 25.55, -77.75),
    "berry-z14": (14, 25.55, -77.75),
    "fresh-creek-z15": (15, 24.728, -77.783),
}


def main() -> int:
    suffix = sys.argv[1] if len(sys.argv) > 1 else "after"
    only = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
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
        br = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for name, (z, lat, lon) in VIEWS.items():
            if only and name not in only:
                continue
            page = br.new_page(viewport={"width": 440, "height": 956}, device_scale_factor=2)
            page.add_init_script("localStorage.setItem('gisnav:imagery:bahamas', 'true');"
                                 "localStorage.setItem('gisnav:inferred:bahamas', 'true');")
            errs = []
            page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
            page.on("console", lambda m, errs=errs: m.type == "error" and "404" not in m.text and errs.append(m.text))
            page.goto(f"http://127.0.0.1:{port}/?pack=bahamas&sw=0#map={z}/{lat}/{lon}")
            page.wait_for_selector("body[data-ready='1']", timeout=180_000)
            page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=180_000)
            time.sleep(2.0)
            page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=180_000)
            page.add_style_tag(content=".maplibregl-ctrl-attrib { display: none !important; }")   # the open credits box
            out = OUT / f"{name}-{suffix}.png"
            page.screenshot(path=str(out))
            print(out.name, "page errors:", errs[:2])
            bad += bool(errs)
            page.close()
        br.close()
    server.should_exit = True
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
