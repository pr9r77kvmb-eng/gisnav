"""The eight places of the discovery note (section 2) and more, tapped again at iPhone size (WebKit, 390 x 844) on the
work build of #1175. ?today= sets the day. Prints each card; pictures and texts go to OUT_DIR.

Run from the repo root: PYTHONPATH=src GISNAV_PACKS=<work packs> [PACK=region] nice python scripts/oneoff/landuse_b1_shots.py OUT_DIR [prefix ... | views.json]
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
ONLY = tuple(sys.argv[2:])
PACK = os.environ.get("PACK", "greater-yellowstone")
W, S, J, O = "2026-12-27", "2027-05-15", "2027-07-01", "2027-10-15"
VIEWS = {   # name: (zoom, lat, lon, {tap: (lat, lon)}, days)
    "1-trailhead-elkhart": (14.2, 43.0060, -109.7500, {"trailhead": (43.00418, -109.75169), "trail": (43.0101, -109.7466)}, [J]),
    "2-road-shadow-mountain": (13.3, 43.7120, -110.5950, {"road": (43.71827, -110.58266), "roadside": (43.7060, -110.5890)}, [W, S, J, O]),
    "3-checkerboard-daniel": (12.2, 42.9900, -110.1850, {"white": (42.9990, -110.2000), "state": (42.9907, -110.1870), "blm": (42.9760, -110.1880)}, [J]),
    "4-trail-cascade-canyon": (13.6, 43.7640, -110.8100, {"trail": (43.76452, -110.81315)}, [J]),
    "5-trail-slough-creek": (13.0, 44.9500, -110.3050, {"trail": "Slough"}, [J, S]),
    "6-wilderness-edge-pole-creek": (14.0, 43.0075, -109.7203, {"line": (43.00746, -109.7203), "trail": "Pole Creek", "inside": (43.0120, -109.7120)}, [J]),
    "7-wind-river-reservation": (10.2, 43.2000, -109.3500, {"inside": (43.1300, -109.3000)}, [J]),
    "8-hebgen-horse-butte": (13.0, 44.7587, -111.2150, {"road": (44.7587, -111.2208)}, [J]),
    "9-gardiner": (12.5, 45.06, -110.66, {}, [J]),
    "10-bozeman-hyalite": (12.5, 45.10, -110.98, {}, [J]),
    "11-highway": (12.5, 43.40, -110.75, {"highway": "US "}, [J]),
    "12-teton-park-road": (12.5, 43.74, -110.70, {"road": "Teton Park Road"}, [W, J]),
    "13-pelican-valley": (12.8, 44.59, -110.29, {"trail": "Pelican"}, [S, J]),
}
if ONLY and ONLY[0].endswith(".json"):       # other places: {name: [zoom, lat, lon, {tap: [lat, lon]}, [days]]}
    VIEWS = {k: (z, a, o, {t: c if isinstance(c, str) else tuple(c) for t, c in taps.items()}, days) for k, (z, a, o, taps, days) in json.loads(Path(ONLY[0]).read_text()).items()}
    ONLY = ()
FIND = """(q) => { const m = window.gisnav.map; const out = [];
  for (const f of m.queryRenderedFeatures()) { if (!['trails', 'transportation'].includes(f.sourceLayer)) continue;
    if (!((f.properties.name || '') + ' ' + (f.properties.ref || '')).includes(q)) continue;
    const cs = f.geometry.type === 'LineString' ? [f.geometry.coordinates] : f.geometry.coordinates;
    for (const c of cs) for (const x of c) { const r = m.project(x); if (r.x > 25 && r.x < 365 && r.y > 170 && r.y < 700) out.push([x[1], x[0]]); } }
  return out.length ? out[Math.floor(out.length / 2)] : null; }"""


def settle(page):
    for _ in range(2):
        page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=120_000)
        time.sleep(0.7)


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
    for name, (z, lat, lon, taps, days) in VIEWS.items():
        if ONLY and not name.startswith(ONLY):
            continue
        for day in days:
            page = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            page.on("pageerror", lambda e: print("PAGE ERROR", e))
            page.goto(f"http://127.0.0.1:{port}/?pack={PACK}&sw=0&today={day}#map={z}/{lat}/{lon}")
            page.wait_for_selector("body[data-ready='1']", timeout=120_000)
            settle(page)
            time.sleep(4.5)                                        # the credit line fades
            tag = f"{name}-{day[5:]}"
            page.screenshot(path=str(OUT / f"{tag}.png"))
            for t, at in taps.items():
                page.evaluate('([z, la, lo]) => window.gisnav.map.jumpTo({zoom: z, center: [lo, la]})', [z, lat, lon])   # a card moves the map
                settle(page)
                la, lo = at if isinstance(at, tuple) else (page.evaluate(FIND, at) or (None, None))
                if la is None:
                    print(f"--- {tag} / {t}: not drawn in this view")
                    continue
                x, y = page.evaluate("([lo, la]) => { const q = window.gisnav.map.project([lo, la]); return [q.x, q.y]; }", [lo, la])
                page.mouse.click(x, y)
                time.sleep(1.2)
                seen = page.locator("#inspect").is_visible()
                txt = page.locator("#inspect-body").inner_text() if seen else "(nothing happens)"
                page.screenshot(path=str(OUT / f"{tag}-tap-{t}.png"))
                rec[f"{tag}/{t}"] = {"at": [la, lo], "text": txt}
                print(f"--- {tag} / {t}\n{txt}")
                if seen:
                    page.click("#inspect-close")
                time.sleep(0.4)
            page.close()
    br.close()
(OUT / f"cards-{'-'.join(ONLY) or 'all'}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
server.should_exit = True
