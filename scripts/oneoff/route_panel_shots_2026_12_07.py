"""iPhone-size screenshots of the route panel (owner, 2026-12-07: "clean up the text so it's much shorter") on the
Bahamas pack: a Bimini -> Nicholl's Town leg in water mode at 3 ft, the panel open, then with Details expanded.

Run from the repo (worktree) root, with the gisnav env and PYTHONPATH=src:
    python scripts/oneoff/route_panel_shots_2026_12_07.py <out_dir> <name> [viewer_dir]
viewer_dir defaults to this checkout's src/gisnav/viewer (give a copy of the viewer at an older commit for "before").
Packs come from GISNAV_PACKS (default the main checkout's packs/). Writes <out_dir>/<name>.png and
<out_dir>/<name>-details.png, and prints the panel's visible text for each.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from gisnav import paths, serve  # noqa: E402
from test_viewer import Server  # noqa: E402

A = (-79.220, 25.700)          # east of North Bimini, on the bank
B = (-77.995, 25.140)          # off Nicholl's Town / Morgan's Bluff, Andros
VIEW = "8.6/25.42/-78.62"
DFT = 3


def main() -> int:
    from playwright.sync_api import sync_playwright
    out, name = Path(sys.argv[1]), sys.argv[2]
    vdir = Path(sys.argv[3]) if len(sys.argv) > 3 else REPO / "src" / "gisnav" / "viewer"
    out.mkdir(parents=True, exist_ok=True)
    app = serve.create_app(packs_dir=paths.PACKS, viewer_dir=vdir)
    with Server(app) as srv, sync_playwright() as pw:
        br = pw.webkit.launch()
        ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True,
                             has_touch=True)
        ctx.add_init_script(f"""try {{ localStorage.setItem('gisnav:plan:mode:bahamas', 'water');
            localStorage.setItem('gisnav:plan:dft:bahamas', '{DFT}');
            localStorage.setItem('gisnav:plan:bahamas', JSON.stringify([[{A[0]}, {A[1]}], [{B[0]}, {B[1]}]])); }}
            catch (e) {{}}""")
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(f"{srv.url}/?pack=bahamas&sw=0#map={VIEW}")
        page.wait_for_function("document.body.dataset.ready === '1'", timeout=180_000)
        page.wait_for_function("window.gisnav.state.packId === 'bahamas'", timeout=180_000)
        page.click("#route")
        page.wait_for_function("""(() => { const s = window.gisnav.plan._state;
            return s.mode === 'water' && !s.busy && s.legs.length === 1; })()""", timeout=600_000)
        page.wait_for_function("document.querySelector('#pl-tide').textContent.length > 0", timeout=60_000)
        page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=180_000)
        page.evaluate(f"""window.gisnav.map.fitBounds([[{A[0]}, {A[1]}], [{B[0]}, {B[1]}]],
            {{ padding: {{ top: 60, bottom: 0.47 * innerHeight, left: 30, right: 30 }}, animate: false }})""")
        time.sleep(1.0)
        page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=180_000)
        time.sleep(2.0)
        page.add_style_tag(content=".maplibregl-ctrl-attrib { display: none !important; }")
        page.screenshot(path=str(out / f"{name}.png"))
        print(f"== {name}\n" + page.locator("#plan").inner_text())
        page.evaluate("document.getElementById('pl-more').open = true")       # Details open, panel scrolled down
        page.evaluate("document.getElementById('routes').scrollTop = 1e6")
        time.sleep(0.5)
        page.screenshot(path=str(out / f"{name}-details.png"))
        print(f"== {name}-details\n" + page.locator("#plan").inner_text())
        print("page errors:", errs[:3])
        br.close()
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
