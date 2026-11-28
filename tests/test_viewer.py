"""Headless viewer checks (Playwright Chromium): renders the fixture pack over HTTPS with the banner, no console
errors; service-worker offline replay; NMEA position source with a fake WebSocket. No network."""
import json
import shutil
import threading
import time
from pathlib import Path

import pytest

from gisnav import paths, serve

playwright_sync = pytest.importorskip("playwright.sync_api")

FIXTURE = Path(__file__).parent / "fixtures" / "pack-root"
SCREENSHOT = paths.DATA / "work" / "viewer-check.png"
CHROMIUM_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]


class Server:
    """uvicorn on 127.0.0.1:<free port> in a thread."""

    def __init__(self, app, certfile=None, keyfile=None):
        import uvicorn
        self.sock = serve._bind("127.0.0.1", 0)
        self.port = self.sock.getsockname()[1]
        kw = {"ssl_certfile": str(certfile), "ssl_keyfile": str(keyfile)} if certfile else {}
        self.server = uvicorn.Server(uvicorn.Config(app, log_level="warning", proxy_headers=False, **kw))
        self.scheme = "https" if certfile else "http"
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.sock]}, daemon=True)

    @property
    def url(self):
        return f"{self.scheme}://127.0.0.1:{self.port}"

    def __enter__(self):
        self.thread.start()
        t0 = time.time()
        while not self.server.started:
            if time.time() - t0 > 10:
                raise RuntimeError("server did not start")
            time.sleep(0.05)
        return self

    def __exit__(self, *a):
        self.server.should_exit = True
        self.thread.join(10)


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    root = tmp_path_factory.mktemp("packs")
    shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
    return root


@pytest.fixture(scope="module")
def tls_cert(tmp_path_factory):
    if not serve.mkcert_exe():
        pytest.skip("mkcert not available")
    d = tmp_path_factory.mktemp("certs")
    return serve.ensure_cert(["localhost", "127.0.0.1"], d)


@pytest.fixture(scope="module")
def browser():
    with playwright_sync.sync_playwright() as p:
        try:
            b = p.chromium.launch(args=CHROMIUM_ARGS)
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"chromium not installed for playwright: {e}")
        yield b
        b.close()


def watch_console(page):
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    return errors


def wait_ready(page, timeout=30000):
    page.wait_for_function("document.body.dataset.ready === '1'", timeout=timeout)
    page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=timeout)


def rendered(page):
    return page.evaluate("""() => {
        const feats = window.gisnav.map.queryRenderedFeatures();
        const by = {}; for (const f of feats) by[f.layer.id] = (by[f.layer.id] || 0) + 1; return by; }""")


def test_viewer_renders_fixture_over_https(packs, tls_cert, browser):
    app = serve.create_app(packs_dir=packs)
    with Server(app, *tls_cert) as srv:
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1100, "height": 750})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?level=full&sw=0")
        wait_ready(page)
        banner = page.locator("#nfn")
        assert banner.is_visible() and "NOT FOR NAVIGATION" in banner.inner_text()
        by = rendered(page)
        assert by.get("fx-areas") and by.get("fx-points") and by.get("fx-lines") and by.get("fx-labels"), by
        # Layer list from gisnav:group, toggles work.
        groups = page.eval_on_selector_all("#layers li", "els => els.map(e => e.dataset.group)")
        assert set(groups) == {"base", "areas", "lines", "points"}
        SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SCREENSHOT))
        page.locator('#layers li[data-group="points"] input').uncheck()
        page.wait_for_timeout(300)
        assert "fx-points" not in rendered(page)
        # Display level base hides 'standard' lines.
        page.select_option("#level", "base")
        page.wait_for_timeout(300)
        by = rendered(page)
        assert "fx-lines" not in by and by.get("fx-areas")
        # Night palette swaps the style and keeps the banner.
        page.click('[data-palette="night"]')
        page.wait_for_function("document.body.classList.contains('night')")
        page.wait_for_timeout(500)
        assert page.evaluate("window.gisnav.map.getPaintProperty('background', 'background-color')") == "#101418"
        assert banner.is_visible()
        # Tap-to-inspect lists attributes.
        page.select_option("#level", "full")
        page.locator('#layers li[data-group="points"] input').check()
        page.wait_for_timeout(300)
        xy = page.evaluate("(() => { const p = window.gisnav.map.project([-80.27, 25.53]); return [p.x, p.y]; })()")
        box = page.locator("#map").bounding_box()
        page.mouse.click(box["x"] + xy[0], box["y"] + xy[1])
        popup = page.locator(".maplibregl-popup-content")
        popup.wait_for(timeout=5000)
        assert "Rock A" in popup.inner_text() and "Not for navigation" in popup.inner_text()
        assert not errors, errors
        ctx.close()


def test_phone_width_layout(packs, browser):
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                  device_scale_factor=2)
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        assert page.locator("#nfn").is_visible()
        assert page.locator("#panel").is_hidden()
        page.click("#panel-toggle")
        assert page.locator("#panel").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.screenshot(path=str(SCREENSHOT.with_name("viewer-check-phone.png")))
        assert not errors, errors
        ctx.close()


def test_service_worker_replays_cached_ranges_offline(packs, browser):
    """Warm load through the service worker, stop the server, reload: shell and viewed tiles still render.
    Plain HTTP on 127.0.0.1 (a secure context) because Chromium refuses SW scripts with certificate errors."""
    app = serve.create_app(packs_dir=packs)
    ctx = browser.new_context(viewport={"width": 900, "height": 700})
    page = ctx.new_page()
    with Server(app) as srv:
        page.goto(srv.url + "/?level=full")
        wait_ready(page)
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
        page.reload()                       # now every request goes through the SW and gets cached
        wait_ready(page)
        page.wait_for_timeout(800)          # let cache.put() finish
        online = rendered(page)
        url = page.url
    # Server stopped: the page origin is unreachable now.
    page.goto(url)
    wait_ready(page)
    offline = rendered(page)
    assert page.locator("#nfn").is_visible()
    assert offline.get("fx-areas") and offline.get("fx-points"), (online, offline)
    page.screenshot(path=str(SCREENSHOT.with_name("viewer-check-offline.png")))
    ctx.close()


def test_nmea_source_with_fake_websocket(packs, browser):
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 900, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        sockets = []
        page.route_web_socket("**/nmea/ws", lambda ws: sockets.append(ws))
        page.goto(srv.url + "/?sw=0&pos=nmea&nmea_fallback_s=2&ais_max_age_s=2")
        wait_ready(page)
        page.wait_for_function("window.gisnav.pos.ws !== null")
        assert sockets, "viewer did not open /nmea/ws"
        ws = sockets[0]
        fix = {"type": "fix", "lat": 25.55, "lon": -80.25, "sog_kn": 5.2, "cog_deg": 45, "hdg_deg": 40,
               "fix_quality": 1, "ts": "2026-11-28T12:00:00Z", "source": "test", "stale": False}
        ws.send(json.dumps(fix))
        ws.send(json.dumps({"type": "ais", "mmsi": 367000001, "lat": 25.56, "lon": -80.24, "sog_kn": 8,
                            "cog_deg": 90, "hdg_deg": 88, "name": "TEST VESSEL", "ship_type": 37, "class": "B",
                            "ts": "2026-11-28T12:00:00Z"}))
        page.wait_for_selector(".own.nmea.has-heading", state="attached")
        assert page.locator(".own.stale").count() == 0
        page.wait_for_selector(".ais-target", state="attached")
        page.locator(".ais-target").click()
        assert "TEST VESSEL" in page.locator(".maplibregl-popup-content").inner_text()
        ws.send(json.dumps({**fix, "stale": True}))
        page.wait_for_selector(".own.stale", state="attached")
        # No good fix for > nmea_fallback_s -> phone GPS fallback; AIS target dropped after ais_max_age_s.
        page.wait_for_function("document.body.dataset.posSource === 'phone-fallback'", timeout=6000)
        page.wait_for_function("document.querySelectorAll('.ais-target').length === 0", timeout=6000)
        ws.send(json.dumps(fix))
        page.wait_for_function("document.body.dataset.posSource === 'nmea'", timeout=4000)
        assert not [e for e in errors if "geolocation" not in e.lower()], errors
        ctx.close()
