"""Slider re-route "Route not recalculated: Failed to fetch" in Chromium (pg-run #291 diagnosis, #293 fix).

The case (#246): in the app, on the pack server, route Gun Cay -> Bimini -> Morgan's Bluff at 4 ft, then move the slider
to 6 ft. Chromium revalidated a depth range it had cached (If-None-Match -> 304) and handed the page a 206 with an empty
body; PMTiles' gzip of the empty tile failed as "Failed to fetch" (10 of 12 tries before the fix). The fix: packArchive
(app.js) reads pack-server archives with cache: 'no-store' (FetchSource.chromeWindowsNoCache, vendored pmtiles 4.5.0).

Each try asserts that the re-route finished, that no depth read reached the server as a conditional request (the
broken path; with the cache bypassed there are none, so even one try catches a regression), and that every try in
both browsers gives the same legs.

Per-commit suite: GISNAV_REROUTE_TRIES (default 2) tries per browser, Chromium and WebKit, about 1 min in all.
Long check (owner brief: at least 10 per browser):
    GISNAV_REROUTE_TRIES=10 pytest tests/test_viewer_reroute_fetch.py -v
Needs the built Bahamas pack (GISNAV_PACKS); skipped without it."""
import os
import re
import threading
import time

import pytest

from gisnav import paths, serve

pw = pytest.importorskip("playwright.sync_api")

ROOT = paths.REPO
VIEWER = ROOT / "src" / "gisnav" / "viewer"
PACK = paths.PACKS / "bahamas"
DEPTH = PACK / "routing" / "depth.pmtiles"
GPX = ROOT / "tests" / "fixtures" / "owner-route-morgans-bluff-bimini-20261206.gpx"
TRIES = int(os.environ.get("GISNAV_REROUTE_TRIES", "2"))
GUN_CAY = (-79.3031, 25.5713)
CHROMIUM_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
BUSY = "!window.gisnav.plan._state.busy"
LEGS = "() => ({ legs: window.gisnav.plan._state.legs.map((l) => +(l.dist_m / 1000).toFixed(3)), " \
       "failed: window.gisnav.plan._state.failed })"
SLIDER = "(v) => { const s = document.querySelector('#pl-depth'); s.value = String(v); " \
         "s.dispatchEvent(new Event('change')); }"


def test_vendored_pmtiles_still_has_the_no_store_switch():
    """The fix sets a field of the vendored FetchSource; a re-vendor that renames it would bring the bug back silently."""
    js = (VIEWER / "vendor" / "pmtiles" / "pmtiles.js").read_text(encoding="utf-8")
    assert 'this.chromeWindowsNoCache&&(f="no-store")' in js
    assert re.search(r"src\.chromeWindowsNoCache = true;", (VIEWER / "app.js").read_text(encoding="utf-8"))


class _Count:
    """ASGI wrapper: depth.pmtiles requests and how many were conditional (If-None-Match / If-Modified-Since)."""

    def __init__(self, app):
        self.app, self.n = app, {"req": 0, "cond": 0, "304": 0}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].endswith("routing/depth.pmtiles"):
            return await self.app(scope, receive, send)
        h = dict(scope["headers"])
        self.n["req"] += 1
        self.n["cond"] += int(b"if-none-match" in h or b"if-modified-since" in h)

        async def snd(m):
            if m["type"] == "http.response.start" and m["status"] == 304:
                self.n["304"] += 1
            await send(m)
        return await self.app(scope, receive, snd)


@pytest.fixture(scope="module")
def server():
    if not (DEPTH.exists() and (PACK / "manifest.json").exists()):
        pytest.skip("Bahamas pack not built")
    import uvicorn
    app = _Count(serve.create_app(packs_dir=paths.PACKS, viewer_dir=VIEWER))
    sock = serve._bind("127.0.0.1", 0)
    srv = uvicorn.Server(uvicorn.Config(app, log_level="warning", proxy_headers=False))
    th = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
    th.start()
    t0 = time.time()
    while not srv.started:
        assert time.time() - t0 < 10, "server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{sock.getsockname()[1]}", app.n
    srv.should_exit = True
    th.join(10)


def _taps():
    line = [(float(lo), float(la)) for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"',
                                                            GPX.read_text(encoding="utf-8"))]
    return [GUN_CAY, line[-1], line[0]]          # Gun Cay -> Bimini -> Morgan's Bluff


def _try(br, url, count):
    page = br.new_page(viewport={"width": 1280, "height": 900})   # a new context each try: a fresh HTTP cache
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(f"{url}/?sw=0&pack=bahamas#map=8/25.4/-78.6")
        page.wait_for_selector("body[data-ready='1']", timeout=120_000)
        page.click("#route")
        page.click("#pl-water")
        page.evaluate(SLIDER, 4)
        page.wait_for_function(BUSY, timeout=120_000)
        page.evaluate("() => window.gisnav.plan.clear()")
        for x, y in _taps():
            page.evaluate("([x, y]) => window.gisnav.plan.add(x, y)", [x, y])
            page.wait_for_function(BUSY, timeout=120_000)
        at4 = page.evaluate(LEGS)
        c0 = dict(count)
        page.evaluate(SLIDER, 6)
        page.wait_for_function("window.gisnav.plan._state.dft !== 4", timeout=10_000)
        page.wait_for_function(BUSY, timeout=120_000)
        at6 = page.evaluate(LEGS)
        return {"at4": at4, "at6": at6, "errors": errors,
                "reroute": {k: count[k] - c0[k] for k in count}}
    finally:
        page.close()


@pytest.mark.pack
@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_slider_reroute_on_the_pack_server_never_fails_to_fetch(server, engine):
    url, count = server
    with pw.sync_playwright() as p:
        try:
            br = getattr(p, engine).launch(**({"args": CHROMIUM_ARGS} if engine == "chromium" else {}))
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"{engine} not installed for playwright: {e}")
        n0 = dict(count)
        runs = [_try(br, url, count) for _ in range(TRIES)]
        br.close()
    for i, r in enumerate(runs):
        assert r["errors"] == [], (i, r)
        assert r["at4"]["failed"] is None and len(r["at4"]["legs"]) == 2, (i, r)
        assert r["at6"]["failed"] is None, (i, r)                         # was "Failed to fetch"
        assert len(r["at6"]["legs"]) == 2, (i, r)
        assert r["reroute"]["req"] > 0, (i, r)                            # the re-route did read depth tiles
    assert count["cond"] - n0["cond"] == 0, runs                          # no revalidated range: the broken path
    assert len({(tuple(r["at4"]["legs"]), tuple(r["at6"]["legs"])) for r in runs}) == 1, runs
    _LEGS.setdefault("all", set()).add((tuple(runs[0]["at4"]["legs"]), tuple(runs[0]["at6"]["legs"])))
    assert len(_LEGS["all"]) == 1, _LEGS                                  # same legs in both browsers
    print(engine, runs[0]["at4"]["legs"], runs[0]["at6"]["legs"], [r["reroute"] for r in runs])


_LEGS = {}
