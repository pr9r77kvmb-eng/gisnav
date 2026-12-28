"""The new viewer with every pack as published (#1176): page errors, broken layers, and that nothing of the land rules shows where a pack has none.

Run from the repo root: PYTHONPATH=src GISNAV_PACKS=<packs> nice python scripts/oneoff/landuse_b2_packs.py OUT_DIR
"""
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from gisnav.serve import create_app

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
packs = sorted(p.parent.name for p in Path(os.environ["GISNAV_PACKS"]).glob("*/manifest.json"))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.1)
with sync_playwright() as p:
    br = p.webkit.launch()
    for k in packs:
        m = json.loads((Path(os.environ["GISNAV_PACKS"]) / k / "manifest.json").read_text())
        page = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        err = []
        page.on("pageerror", lambda e, err=err: err.append(str(e)))
        page.on("console", lambda c, err=err: err.append(c.text) if c.type == "error" else None)
        page.goto(f"http://127.0.0.1:{port}/?pack={k}&sw=0&today=2026-12-27")
        page.wait_for_selector("body[data-ready='1']", timeout=90_000)
        page.wait_for_function("window.gisnav.map.loaded()", timeout=90_000)
        time.sleep(1)
        layers = page.evaluate("window.gisnav.map.getStyle().layers.filter((l) => l.id.startsWith('land-rules')).length")
        page.mouse.click(195, 420)
        time.sleep(1.2)
        text = page.evaluate("(document.querySelector('#inspect-body') || {innerText: ''}).innerText")
        page.screenshot(path=str(OUT / f"pack-{k}.png"))
        page.evaluate("[...document.querySelectorAll('button')].find((b) => b.textContent.trim() === 'Menu').click()")
        time.sleep(0.8)
        menu = page.evaluate("document.body.innerText")
        print(f"{k} {m['pack_version']}: errors {err}, land rule layers {layers}, switch in menu {'wildlife closures' in menu.lower()}, first words of the card {text[:90]!r}")
        page.close()
    br.close()
server.should_exit = True
