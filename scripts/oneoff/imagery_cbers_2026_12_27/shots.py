"""The layer at phone size (393 x 852, scale 3), Imagery on, with and without it: shots.py <packs dir> <out dir> <places.json> [zooms]

places.json: [{"id", "lat", "lon"}]. Two pictures per place and zoom: <id>-z<zoom>-with.jpg and -without.jpg, and both side by side.
The only thing switched is the layer's visibility, so all else is as in the app."""
import json
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(R / "src"), str(R / "tests")]
from PIL import Image                                                      # noqa: E402
from playwright.sync_api import sync_playwright                             # noqa: E402
from test_viewer import Server                                              # noqa: E402

from gisnav import serve                                                    # noqa: E402

packs, out = Path(sys.argv[1]), Path(sys.argv[2])
P = json.loads(Path(sys.argv[3]).read_text())
zooms = [float(z) for z in (sys.argv[4] if len(sys.argv) > 4 else "15,16.5").split(",")]
out.mkdir(parents=True, exist_ok=True)
with Server(serve.create_app(packs_dir=packs, viewer_dir=R / "src/gisnav/viewer")) as srv, sync_playwright() as pw:
    br = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    c = br.new_context(viewport={"width": 393, "height": 852}, device_scale_factor=3, is_mobile=True, has_touch=True)
    p = c.new_page()
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(f"{srv.url}/?pack=bahamas&sw=0#map=12/{P[0]['lat']}/{P[0]['lon']}")
    p.wait_for_function("document.body.dataset.ready === '1'", timeout=60000)
    p.evaluate("() => { const c = document.querySelector('#imagery'); if (c && !c.checked) c.click(); }")
    for q in P:
        for z in zooms:
            pair = []
            for v in ("without", "with"):
                p.evaluate("([x,y,z,v]) => { const m = window.gisnav.map; m.setLayoutProperty('imagery-cbers', 'visibility', v); m.jumpTo({center:[x,y],zoom:z}); }",
                           [q["lon"], q["lat"], z, "visible" if v == "with" else "none"])
                time.sleep(.5)
                p.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=60000)
                time.sleep(.9)
                f = out / f"{q['id']}-z{z:g}-{v}.jpg"
                p.screenshot(path=str(f), type="jpeg", quality=88)
                pair.append(Image.open(f))
            s = Image.new("RGB", (pair[0].width * 2 + 20, pair[0].height), "white")
            s.paste(pair[0], (0, 0))
            s.paste(pair[1], (pair[0].width + 20, 0))
            s.save(out / f"{q['id']}-z{z:g}-pair.jpg", quality=85)
            print(q["id"], z, "drawn" if pair[0].tobytes() != pair[1].tobytes() else "NO DIFFERENCE", flush=True)
    print("page errors", errs)
    br.close()
