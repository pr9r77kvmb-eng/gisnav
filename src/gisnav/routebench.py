"""Run the viewer's water router (viewer/waterrouting.js) on real routing rasters in headless Chromium, without the
app: tests on a built pack, the hard-bottom pilot (decision 0044) and its before/after records.

    run_legs(legs, dft, depth=Path, opt={}) -> [{coords, pieces, km, shallow_km, hard_km, stats, ...}]

Files are served from memory through Playwright's request interception (no server, nothing leaves the machine).
"""
from __future__ import annotations

import json
import mimetypes
from pathlib import Path

from . import paths

VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
ORIGIN = "http://routebench.local/"

PAGE = """<!doctype html><html><head><meta charset="utf-8"><script src="pmtiles.js"></script></head><body>
<script type="module">
import * as WR from './waterrouting.js';
async function arch(name) {
  const p = new pmtiles.PMTiles(new pmtiles.FetchSource(name));
  await p.getHeader();
  return async (z, x, y) => { const r = await p.getZxy(z, x, y); return r ? new Uint8Array(r.data) : null; };
}
window.runLegs = async (legs, d, opt) => {
  const out = [];
  for (const [a, b] of legs) {
    const depth = new WR.Depth(await arch('depth.pmtiles'));            // cold cache per leg
    const r = await WR.routeLeg(depth, a, b, d, opt);
    const shoal = r.shoalest ?? 255;                                   // under the drawn line, not the search path
    out.push({ found: !!r.coords, reason: r.reason ?? null, coords: r.coords,
               pieces: r.pieces.map((p) => ({ shallow: p.shallow, coords: p.coords })),
               km: r.coords ? WR.lineKm(r.coords) : 0, shallow_km: r.shallow_km, shoalest: shoal,
               hard_km: r.hard_km ?? null, hard_max_dm: r.hard_max_dm ?? null, thin_km: r.thin_km ?? null,
               zoc_km: r.zoc_km ?? null, inf_km: r.inf_km ?? null,
               stats: r.stats });
  }
  return out;
};
window.ready = true;
</script></body></html>"""


def run_legs(legs, dft: float, depth: Path, opt: dict | None = None, browser: str = "chromium",
             module: bytes | None = None) -> list[dict]:
    """module: another waterrouting.js to run instead of the checkout's (e.g. `git show <rev>:...`), for comparisons."""
    from playwright.sync_api import sync_playwright
    files = {"index.html": PAGE.encode(), "waterrouting.js": VIEWER / "waterrouting.js",
             "pmtiles.js": VIEWER / "vendor" / "pmtiles" / "pmtiles.js", "depth.pmtiles": Path(depth)}
    blobs = {k: (v if isinstance(v, bytes) else v.read_bytes()) for k, v in files.items()}
    if module is not None:
        blobs["waterrouting.js"] = module

    def handler(route):
        name = route.request.url.split(ORIGIN, 1)[1].split("?")[0]
        body = blobs.get(name)
        if body is None:
            return route.fulfill(status=404)
        _range_reply(route, body, mimetypes.guess_type(name)[0] or "application/octet-stream")

    with sync_playwright() as pw:
        br = getattr(pw, browser).launch()
        page = br.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.route(ORIGIN + "**", handler)
        page.goto(ORIGIN + "index.html")
        page.wait_for_function("window.ready === true", timeout=30000)
        res = page.evaluate("([l, d, o]) => window.runLegs(l, d, o)",
                            [[[list(a), list(b)] for a, b in legs], dft, opt or {}])
        br.close()
    if errs:
        raise RuntimeError("; ".join(errs))
    return res


def _range_reply(route, body: bytes, ct: str):
    rng = route.request.headers.get("range")
    if rng and rng.startswith("bytes="):
        s, e = rng[6:].split("-")
        s = int(s)
        e = min(int(e) if e else len(body) - 1, len(body) - 1)
        return route.fulfill(status=206, body=body[s:e + 1], content_type=ct,
                             headers={"Content-Range": f"bytes {s}-{e}/{len(body)}", "Accept-Ranges": "bytes"})
    return route.fulfill(status=200, body=body, content_type=ct)


def screenshots(cases: dict, out_dir: Path, suffix: str, raster: Path | None = None, dft: float = 4,
                pack: str = "bahamas", module: bytes | None = None, layer: dict | None = None,
                preset: str = "imagery", depth_notes: dict | None = None) -> dict:
    """Viewer screenshots of planned water routes (Imagery preset), one per case {name: [[lon, lat], ...] or
    {"pts": [...], "view": [w, s, e, n]}} (the map fits the route, or the view): the app
    served from this checkout on 127.0.0.1 with the built pack; with `raster`, the pack's routing/depth.pmtiles and
    the manifest's routing entry are replaced in flight by that raster (decision 0044 planes), so nothing under
    packs/ changes. module: another waterrouting.js served to the app (a "before" run). layer: a layer not yet in
    the pack, added in flight: {"fragment": style fragment group, "files": {pack path: bytes}, "entry": manifest layer,
    "attribution": text} (decision 0047's Channels layer). preset: the layer preset selected. depth_notes: keys
    set on the manifest's routing depth entry with `raster` (default: the 0044 bottom note).
    Returns {name: {stats, note, legs}}; writes <out_dir>/<name><suffix>.png."""
    import socket
    import threading
    import time

    import uvicorn
    from playwright.sync_api import sync_playwright

    from .serve import create_app
    from .waterroute import BOTTOM_NOTE
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    body = Path(raster).read_bytes() if raster else None
    res = {}
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for name, case in cases.items():
            pts, view = (case["pts"], case.get("view")) if isinstance(case, dict) else (case, None)
            page = br.new_page(viewport={"width": 1280, "height": 900})
            errs = []
            page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
            page.on("console", lambda m, errs=errs: errs.append(m.text) if m.type == "error" else None)
            if module is not None:
                page.route("**/waterrouting.js*", lambda route: route.fulfill(status=200, body=module,
                                                                               content_type="text/javascript"))
            if layer is not None:
                for rel, data in layer["files"].items():
                    # a one-argument handler: Playwright passes (route, request) to a two-argument one
                    page.route(f"**/packs/{pack}/{rel}", (lambda d: lambda route: _range_reply(
                        route, d, "application/octet-stream"))(data))
                page.route(f"**/packs/{pack}/styles/*.json", lambda route: route.fulfill(
                    status=200, body=json.dumps(_with_fragment(route.fetch().json(), layer)),
                    content_type="application/json"))
            if body is not None or layer is not None:
                def manifest(route):
                    m = route.fetch().json()
                    if body is not None:
                        m["routing"]["depth"].update({"bottom": BOTTOM_NOTE} if depth_notes is None else depth_notes)
                    if layer is not None:
                        m["layers"] = [x for x in m["layers"] if x["id"] != layer["entry"]["id"]] + [layer["entry"]]
                    route.fulfill(status=200, body=json.dumps(m), content_type="application/json")
                page.route(f"**/packs/{pack}/manifest.json", manifest)
            if body is not None:
                page.route(f"**/packs/{pack}/routing/depth.pmtiles",
                           lambda route: _range_reply(route, body, "application/octet-stream"))
            lon = sum(p[0] for p in pts) / len(pts)
            lat = sum(p[1] for p in pts) / len(pts)
            page.goto(f"http://127.0.0.1:{port}/?sw=0&pack={pack}#map=12/{lat}/{lon}")
            try:
                page.wait_for_selector("body[data-ready='1']", timeout=120_000)
            except Exception as e:
                raise RuntimeError(f"{name}{suffix}: viewer not ready; page errors: {errs}") from e
            page.select_option("#preset", preset)
            if page.locator("#panel").is_visible():
                page.click("#panel-toggle")          # the layer list would hide the west half of the route
            page.click("#route")
            page.click("#pl-water")
            page.evaluate(f"""() => {{ const s = document.querySelector('#pl-depth'); s.value = '{dft:g}';
                                       s.dispatchEvent(new Event('change')); }}""")
            page.wait_for_function(f"window.gisnav.plan._state.dft === {dft:g}")
            for x, y in pts:
                page.evaluate("([x, y]) => window.gisnav.plan.add(x, y)", [x, y])
            page.wait_for_function(f"window.gisnav.plan._state.legs.length === {len(pts) - 1} && "
                                   "!window.gisnav.plan._state.busy", timeout=120_000)
            page.evaluate("""(v) => { const c = window.gisnav.plan.coords(), xs = c.map((p) => p[0]), ys = c.map((p) => p[1]);
                const b = v ? [[v[0], v[1]], [v[2], v[3]]] : [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]];
                window.gisnav.map.fitBounds(b, { padding: { top: 60, bottom: 110, left: 60, right: 440 }, animate: false }); }""",
                          view)
            page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=120_000)
            time.sleep(1.5)
            page.screenshot(path=str(out_dir / f"{name}{suffix}.png"))
            res[name] = {"stats": page.locator("#pl-stats").inner_text(), "note": page.locator("#pl-note").inner_text(),
                         "help": page.locator("#pl-help").inner_text(),
                         "legs": page.evaluate("window.gisnav.plan._state.legs.map((l) => ({dist_m: l.dist_m, "
                                               "shallow_m: l.shallow_m, hard_m: l.hard_m, ms: l.ms}))"),
                         "errors": errs}
            page.close()
        br.close()
    server.should_exit = True
    return res


def _with_fragment(st: dict, layer: dict) -> dict:
    """A built style with one more fragment group composed in (sources, layers, the Boating preset's group list)."""
    from . import style as S
    frag = S.compose("x", (st.get("metadata") or {}).get("gisnav:palette", "day"), {layer["entry"]["id"]: layer["entry"]})
    src = {k: v for k, v in frag["sources"].items() if k == layer["entry"]["id"]}
    for v in src.values():
        v["attribution"] = layer.get("attribution", v.get("attribution"))
    st["sources"].update(src)
    new = [lyr for lyr in frag["layers"] if lyr.get("source") in src]
    st["layers"] = [lyr for lyr in st["layers"] if lyr.get("source") not in src] + new
    groups = {lyr["metadata"]["gisnav:group"] for lyr in new}
    for p in (st.get("metadata") or {}).get("gisnav:presets", []):
        if p["id"] == "boating":
            p["groups"] = p["groups"] + sorted(groups - set(p["groups"]))
    return st


def main(argv=None) -> int:
    import sys
    a = argv or sys.argv[1:]
    legs = json.loads(a[0])
    res = run_legs(legs, float(a[1]), Path(a[2]), json.loads(a[3]) if len(a) > 3 else None)
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
