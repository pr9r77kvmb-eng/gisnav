"""Headless check that the built Bahamas pack's imagery-traced channel overlay (decision 0055 pilot) and the channel
review candidates load in the viewer (pg-run #311). Serves packs/ with the LAN pack server (gisnav.serve, local only),
opens the viewer in Chromium, loads the bahamas pack and reads the overlay and switch state.

    python viewer_check.py [out.json]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from gisnav import paths, serve  # noqa: E402
from test_viewer import CHROMIUM_ARGS, Server, wait_ready, watch_console  # noqa: E402


def main():
    from playwright.sync_api import sync_playwright
    app = serve.create_app(packs_dir=paths.PACKS)
    with Server(app) as srv, sync_playwright() as pw:
        br = pw.chromium.launch(args=CHROMIUM_ARGS)
        page = br.new_context(viewport={"width": 1000, "height": 700}, ignore_https_errors=True).new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page, 60000)
        page.evaluate("window.gisnav.loadPack('server', 'bahamas', true)")
        page.wait_for_function("window.gisnav.state.packId === 'bahamas' && window.gisnav.state.manifest", timeout=60000)
        page.wait_for_function("window.gisnav.channelnet._state.data && window.gisnav.map.getLayer('gisnav-channelnet-ab')",
                               timeout=60000)
        st = page.evaluate("""() => {
            const f = window.gisnav.channelnet._state.data.features, n = {};
            for (const x of f) n[x.properties.c] = (n[x.properties.c] || 0) + 1;
            const m = window.gisnav.state.manifest;
            return { version: m.pack_version, channelnet: m.routing.channelnet, connectors: m.routing.connectors,
                     features: f.length, by_class: n, row_hidden: document.getElementById('channelnet-row').hidden,
                     switch_on: document.getElementById('channelnet').checked, cnet: window.gisnav.plan._state.cnet,
                     vis_ab: window.gisnav.map.getLayoutProperty('gisnav-channelnet-ab', 'visibility'),
                     vis_c: window.gisnav.map.getLayoutProperty('gisnav-channelnet-c', 'visibility'),
                     card: window.gisnav.channelnet.describe(f[0].properties) }; }""")
        rv = page.evaluate("""async () => { const r = await fetch('review/bahamas-channels.json'); const j = await r.json();
            const fs = j.features || []; const c = fs.filter((x) => (x.properties || {}).area === 'imagery-channels');
            return { status: r.status, features: fs.length, imagery_candidates: c.length }; }""")
        st["review"] = rv
        st["console_errors"] = errors
        br.close()
    print(json.dumps(st, indent=1))
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps(st, indent=1))


if __name__ == "__main__":
    main()
