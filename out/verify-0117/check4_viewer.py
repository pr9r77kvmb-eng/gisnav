"""verify-bahamas-0117 check 4: the viewer on the built Bahamas pack (serve.create_app over packs/, Playwright
Chromium, phone size 390 x 844). Presets only (no per-group toggles), "Include inferred features" off by default and
hiding / showing the inferred (orange) layers, tap readout on a satellite cell, a charted wide-band cell and a filled
cell, no console errors. Screenshots and out/verify-0117/check4.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from gisnav import paths, serve  # noqa: E402
from test_viewer import CHROMIUM_ARGS, Server, rendered, wait_ready, watch_console  # noqa: E402

OUT = paths.REPO / "out" / "verify-0117"
# east Andros owner line (satellite water), Bimini wide band (ENC US4FL2AL 0-5.4 m), Cay Sal Bank chart
PLACES = {"east-andros": (-77.835, 24.79, 13.5), "bimini-band": (-79.25, 25.70, 13.5), "nassau": (-77.35, 25.08, 12)}


def jump(page, lon, lat, z):
    page.evaluate(f"window.gisnav.map.jumpTo({{center: [{lon}, {lat}], zoom: {z}}})")
    page.wait_for_timeout(500)
    page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=60000)
    page.wait_for_timeout(500)


def tap(page, lon, lat):
    xy = page.evaluate(f"(() => {{ const p = window.gisnav.map.project([{lon}, {lat}]); return [p.x, p.y]; }})()")
    box = page.locator("#map").bounding_box()
    page.mouse.click(box["x"] + xy[0], box["y"] + xy[1])
    pop = page.locator(".maplibregl-popup-content")
    try:
        pop.wait_for(timeout=8000)
        page.wait_for_timeout(800)
        txt = pop.inner_text()
    except Exception as e:  # noqa: BLE001
        txt = f"(no popup: {type(e).__name__})"
    page.keyboard.press("Escape")
    page.evaluate("document.querySelectorAll('.maplibregl-popup').forEach(p => p.remove())")
    return txt


def menu(page, action):
    """Open the Menu sheet, act on it like a user (select / tap), close it."""
    if page.locator("#panel").is_hidden():
        page.click("#panel-toggle")
        page.wait_for_timeout(300)
    action()
    page.wait_for_timeout(300)
    if page.locator("#panel").is_visible():
        page.click("#panel-toggle")
        page.wait_for_timeout(300)


def main() -> int:
    from playwright.sync_api import sync_playwright
    rep = {"errors": []}
    app = serve.create_app(packs_dir=paths.PACKS)
    with Server(app) as srv, sync_playwright() as pw:
        br = pw.chromium.launch(args=CHROMIUM_ARGS)
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                             device_scale_factor=2)
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0&pack=bahamas")
        wait_ready(page, timeout=90000)
        rep["pack"] = page.evaluate("window.gisnav.state.packId")
        rep["version"] = page.evaluate("window.gisnav.state.manifest && window.gisnav.state.manifest.pack_version")
        rep["presets"] = page.eval_on_selector_all("#preset option", "els => els.map(e => [e.value, e.textContent])")
        rep["preset_default"] = page.input_value("#preset")
        rep["group_controls"] = page.locator("#layers input, #layers button").count()
        rep["panel_checkboxes_visible"] = page.locator("#panel input[type=checkbox]:visible").count()
        inf = page.evaluate("window.gisnav.state.layers.filter(l => l.inferred).map(l => l.id)")
        rep["inferred_layers"] = inf
        rep["inferred_row_visible"] = page.locator("#inferred-row").is_visible() or page.evaluate(
            "!document.getElementById('inferred-row').hidden")
        rep["inferred_default"] = page.is_checked("#inferred")
        # paint colours of the inferred layers (orange expected, 0049 owner direction)
        rep["inferred_paint"] = page.evaluate("""(ids) => ids.map(id => { const m = window.gisnav.map;
            const l = m.getLayer(id); if (!l) return [id, null]; const t = l.type;
            const k = {line: 'line-color', fill: 'fill-color', symbol: 'text-color', circle: 'circle-color'}[t];
            return [id, t, k ? JSON.stringify(m.getPaintProperty(id, k)).slice(0, 200) : null]; })""", inf)
        page.click("#panel-toggle")
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "viewer-phone-menu.png"))
        page.click("#panel-toggle")
        lon, lat, z = PLACES["east-andros"]
        presets = [v for v, _ in rep["presets"]]
        rep["by_preset"] = {}
        for p in presets:
            menu(page, lambda: page.select_option("#preset", p))
            jump(page, lon, lat, z)
            by = rendered(page)
            off = {i: by.get(i, 0) for i in inf if by.get(i)}
            on_ = None
            menu(page, lambda: page.check("#inferred"))
            jump(page, lon, lat, z)
            by2 = rendered(page)
            on_ = {i: by2.get(i, 0) for i in inf if by2.get(i)}
            page.screenshot(path=str(OUT / f"viewer-phone-{p}-inferred-on.png"))
            menu(page, lambda: page.uncheck("#inferred"))
            jump(page, lon, lat, z)
            by3 = rendered(page)
            off2 = {i: by3.get(i, 0) for i in inf if by3.get(i)}
            rep["by_preset"][p] = {"layers_drawn": len(by), "inferred_drawn_off": off, "inferred_drawn_on": on_,
                                   "inferred_drawn_off_again": off2}
            print(p, rep["by_preset"][p], flush=True)
        menu(page, lambda: page.select_option("#preset", presets[0]))
        # tap readouts
        taps = {}
        for name, (lo, la, zz) in PLACES.items():
            jump(page, lo, la, 14)
            taps[name] = tap(page, lo, la)
            page.screenshot(path=str(OUT / f"viewer-phone-tap-{name}.png"))
        menu(page, lambda: page.check("#inferred"))
        jump(page, *PLACES["east-andros"][:2], 14)
        taps["east-andros-inferred-on"] = tap(page, *PLACES["east-andros"][:2])
        menu(page, lambda: page.uncheck("#inferred"))
        rep["taps"] = taps
        rep["errors"] = list(errors)
        ctx.close()
        br.close()
    (OUT / "check4.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(rep, indent=1)[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
