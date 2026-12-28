"""Run the viewer's water router (viewer/waterrouting.js) on real routing rasters in headless Chromium, without the
app: tests on a built pack, the hard-bottom pilot (decision 0044) and its before/after records.

    run_legs(legs, dft, depth=Path, opt={}, connectors="auto") -> [{coords, pieces, km, shallow_km, hard_km, stats, ...}]

Bank connectors (decision 0054) are loaded as the app loads them (plan.js: depth.connectors(archive getter) when the
pack's manifest names routing/connectors.pmtiles): connectors="auto" takes the connectors.pmtiles next to the raster,
or, for a pack raster (packs/<region>/routing/depth.pmtiles) without one, the staged whole-region file the next
assemble ships with that very raster (connectors.for_pack); a Path loads that file; None loads none.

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
window.runLegs = async (legs, d, opt, conn, pilot, shared, rocks, warnings, prefer) => {
  const out = [];
  let depth = null;
  for (const [a, b] of legs) {
    if (!depth || !shared) {                                           // cold cache per leg, or one for all (plan.js)
      depth = new WR.Depth(await arch('depth.pmtiles'));
      if (conn && depth.connectors) depth.connectors(await arch('connectors.pmtiles'));   // as plan.js does (older routers: none)
    }
    if (rocks && depth.rocks && !depth.rl) await depth.rocks(rocks);   // unverified rocks (0057), as plan.js does
    if (warnings && depth.warnings && !depth.wl) await depth.warnings(warnings);   // depth warnings (0061), as plan.js does
    if (prefer && depth.prefer) depth.prefer(prefer.lines);            // preferred lines (0069), as plan.js does
    if (pilot === false) depth.pilot = false;                          // bench only: plane 0 alone (0055)
    const r = await WR.routeLeg(depth, a, b, d, opt);
    const shoal = r.shoalest ?? 255;                                   // under the drawn line, not the search path
    out.push({ found: !!r.coords, reason: r.reason ?? null, coords: r.coords,
               pieces: r.pieces.map((p) => ({ shallow: p.shallow, coords: p.coords })),
               km: r.coords ? WR.lineKm(r.coords) : 0, shallow_km: r.shallow_km, shoalest: shoal,
               hard_km: r.hard_km ?? null, hard_max_dm: r.hard_max_dm ?? null, thin_km: r.thin_km ?? null,
               zoc_km: r.zoc_km ?? null, inf_km: r.inf_km ?? null, out_km: r.out_km ?? null,
               net_km: r.net_km ?? null, bank_km: r.bank_km ?? null, loose_km: r.loose_km ?? null,
               edge_km: r.edge_km ?? null, rocks_near: r.rocks_near ?? null, warn: r.warn ?? [],
               stats: r.stats });
  }
  return out;
};
window.ready = true;
</script></body></html>"""


def connectors_for(depth: Path) -> Path | None:
    """The connectors the app would load with this raster (module docstring, connectors="auto")."""
    depth = Path(depth)
    own = depth.with_name("connectors.pmtiles")
    if own.exists():
        return own
    try:
        rel = depth.resolve().relative_to(paths.PACKS.resolve())
    except ValueError:
        return None
    if len(rel.parts) == 3 and rel.parts[1:] == ("routing", "depth.pmtiles"):
        from . import connectors
        return connectors.for_pack(rel.parts[0], paths.PACKS / rel.parts[0])
    return None


def prefer_for(depth: Path) -> dict | None:
    """The preferred lines (decision 0069) the app would load with this raster: the manifest entry routing.prefer of
    its pack or, for a pack of paths.PACKS built before the entry existed, the one its next assemble writes."""
    depth = Path(depth)
    man = depth.parent.parent / "manifest.json"
    if depth.parent.name != "routing" or not man.exists():
        return None
    m = json.loads(man.read_text(encoding="utf-8"))
    if "prefer" in m.get("routing", {}):
        return m["routing"]["prefer"]
    if man.resolve().parent.parent != paths.PACKS.resolve():
        return None
    from . import channels
    return channels.prefer_entry(man.resolve().parent.name)


def run_legs(legs, dft: float, depth: Path, opt: dict | None = None, browser: str = "chromium",
             module: bytes | None = None, connectors="auto", pilot: bool = True, shared: bool = False,
             rocks="auto", warnings="auto", prefer="auto") -> list[dict]:
    """module: another waterrouting.js to run instead of the checkout's (e.g. `git show <rev>:...`), for comparisons.
    connectors: "auto" (as the app: module docstring), a Path, or None. Each result carries "connectors": the file
    loaded or None. pilot: False reads plane 0 of the connectors only (bench comparisons; the app has had no switch
    since the 0055 amendment 2026-12-07 and always reads the traced pieces). shared: the legs route on one cache, in
    order, as the app's plan does (plan.js depthRaster(): verify #331 finding 1, a route can depend on what earlier legs
    loaded); False: a cold cache per leg. rocks: the unverified rocks (decision 0057): "auto" the map-rocks.json beside the
    raster, if any, as the app; a Path; None for none. warnings: the same for depth-warnings.json (decision 0061).
    prefer: the preferred lines (decision 0069): "auto" as prefer_for; an entry {"lines": [...]}; None for none."""
    from playwright.sync_api import sync_playwright
    conn = connectors_for(depth) if connectors == "auto" else (Path(connectors) if connectors else None)
    rk = Path(depth).with_name("map-rocks.json") if rocks == "auto" else (Path(rocks) if rocks else None)
    rk = json.loads(rk.read_text(encoding="utf-8"))["rocks"] if rk is not None and rk.exists() else None
    wn = Path(depth).with_name("depth-warnings.json") if warnings == "auto" else (Path(warnings) if warnings else None)
    wn = json.loads(wn.read_text(encoding="utf-8")) if wn is not None and wn.exists() else None
    pf = prefer_for(depth) if prefer == "auto" else prefer
    files = {"index.html": PAGE.encode(), "waterrouting.js": VIEWER / "waterrouting.js",
             "pmtiles.js": VIEWER / "vendor" / "pmtiles" / "pmtiles.js", "depth.pmtiles": Path(depth)}
    if conn is not None:
        files["connectors.pmtiles"] = conn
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
        res = page.evaluate("([l, d, o, c, p, s, r, w, f]) => window.runLegs(l, d, o, c, p, s, r, w, f)",
                            [[[list(a), list(b)] for a, b in legs], dft, opt or {}, conn is not None, bool(pilot),
                             bool(shared), rk, wn, pf])
        br.close()
    if errs:
        raise RuntimeError("; ".join(errs))
    for r in res:
        r["connectors"] = str(conn) if conn is not None else None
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
            # the viewer has had no preset menu since the one-view layout; the Imagery switch (app.js) is the
            # imagery preset (verify #331 finding 7: select_option("#preset") timed out)
            want = preset == "imagery"
            if page.locator("#imagery-row").is_visible() and page.locator("#imagery").is_checked() != want:
                page.click("#imagery")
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



# ---------------------------------------------------------------- route check against the raster (pack tests)
class _Fine:
    """Fine (z14) cells of a routing raster: plane 0 depth dm (255 no data, as are absent tiles), plane 1 code."""

    def __init__(self, path: Path):
        from pmtiles.reader import MmapSource, Reader
        self._fh = Path(path).open("rb")
        self._rd = Reader(MmapSource(self._fh))
        self._c: dict = {}

    def val(self, x: int, y: int, plane: int = 0) -> int:
        import gzip

        import numpy as np
        k = (x >> 8, y >> 8)
        t = self._c.get(k, False)
        if t is False:
            d = self._rd.get(14, *k)
            t = None if d is None else np.frombuffer(gzip.decompress(d), np.uint8)
            if len(self._c) > 4000:
                self._c.pop(next(iter(self._c)))
            self._c[k] = t
        if t is None or len(t) < (plane + 1) * 65536:
            return 255 if plane == 0 else 0
        return int(t[plane * 65536 + (y & 255) * 256 + (x & 255)])

    def close(self):
        self._fh.close()


def _fine_cell(lon: float, lat: float) -> tuple[int, int]:
    import math
    n = 256 * 2 ** 14
    s = math.sin(math.radians(lat))
    return (math.floor((lon + 180) / 360 * n), math.floor((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n))


def _crossed(a, b) -> tuple[set, set]:
    """Cells the segment between the centres of fine cells a and b passes through, and the cells touched only where it
    runs exactly through a grid corner (the four round it), in exact arithmetic."""
    from fractions import Fraction
    (x0, y0), (x1, y1) = a, b
    dx, dy = x1 - x0, y1 - y0
    ts = {Fraction(0), Fraction(1)}
    ts |= {Fraction(2 * i + 1, 2 * abs(dx)) for i in range(abs(dx))}
    ts |= {Fraction(2 * i + 1, 2 * abs(dy)) for i in range(abs(dy))}
    ts = sorted(ts)
    half = Fraction(1, 2)
    thr = {tuple(a), tuple(b)}
    for t0, t1 in zip(ts[:-1], ts[1:]):
        tm = (t0 + t1) / 2
        thr.add((math_floor(x0 + half + tm * dx), math_floor(y0 + half + tm * dy)))
    cor = set()
    for t in ts[1:-1]:
        px, py = x0 + half + t * dx, y0 + half + t * dy
        if px.denominator == 1 and py.denominator == 1:
            cor |= {(int(px) + i, int(py) + j) for i in (-1, 0) for j in (-1, 0)}
    return thr, cor - thr


def math_floor(v) -> int:
    import math
    return math.floor(v)


def check_route(r: dict, raster: Path, dft: float, fine=None) -> dict:
    """A routed leg (run_legs) against the raster, cell by cell, the drawn line itself (not the search path):
    - under_not_red: pieces drawn as water (not red) that cross a cell under the slider or without data (a corner
      the line runs exactly through counts both side cells). Must be 0: the app would show a passable line where the
      pack holds less than the slider.
    - red_on_deep: red pieces without any cell under the slider on them (red drawn over water the pack holds at the
      slider). Must be 0.
    - red: every red piece: km, ends, its least cell (dm, code)."""
    import math
    nd = math.ceil(round(dft * 3.048, 6))
    own = fine is None
    fine = fine or _Fine(raster)
    out = {"need_dm": nd, "found": bool(r.get("found")), "under_not_red": 0, "red_on_deep": 0, "red_km": 0.0,
           "red": [], "examples": []}
    try:
        for p in r.get("pieces") or []:
            cs = [_fine_cell(*c) for c in p["coords"]]
            thr, cor = set(), set()
            for a, b in zip(cs[:-1], cs[1:]):
                t, c = _crossed(a, b)
                thr |= t
                cor |= c
            cor -= thr
            vals = {c: fine.val(*c) for c in thr | cor}
            under = [(c, v) for c, v in vals.items() if v < nd or v == 255]
            km = lineKm(p["coords"])
            if not p["shallow"]:
                if under:
                    out["under_not_red"] += 1
                    c, v = min(under, key=lambda cv: cv[1])
                    out["examples"].append({"not_red_over": v, "at": _cell_ll(c), "cells": len(under)})
            else:
                out["red_km"] += km
                if not under:
                    out["red_on_deep"] += 1
                    out["examples"].append({"red_on_deep_km": round(km, 4), "from": p["coords"][0]})
                least = min(under, key=lambda cv: cv[1]) if under else None
                out["red"].append({"km": round(km, 4), "from": [round(v, 5) for v in p["coords"][0]],
                                   "least": None if not least else {"at": _cell_ll(least[0]), "dm": least[1],
                                                                    "code": fine.val(*least[0], 1)}})
    finally:
        if own:
            fine.close()
    out["red_km"] = round(out["red_km"], 4)
    return out


def _cell_ll(c) -> list[float]:
    import math
    n = 256 * 2 ** 14
    lon = (c[0] + 0.5) / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (c[1] + 0.5) / n))))
    return [round(lon, 5), round(lat, 5)]


def lineKm(coords) -> float:
    import math
    return sum(math.hypot((b[0] - a[0]) * 111.32 * math.cos(math.radians(a[1])), (b[1] - a[1]) * 110.57)
               for a, b in zip(coords[:-1], coords[1:]))


if __name__ == "__main__":
    raise SystemExit(main())
