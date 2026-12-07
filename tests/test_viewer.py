"""Headless viewer checks (Playwright Chromium; WebKit where installed): renders the fixture pack over HTTPS, no
console errors, no disclaimer text; packs stored on the device (OPFS) render with the server stopped and the network
off, after reload and after close/reopen; import from .tar bundle volumes; a missing pack file shows a message,
never a blank map. No network."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import warnings as pywarnings
from pathlib import Path

import pytest

from gisnav import bundle, paths, serve

playwright_sync = pytest.importorskip("playwright.sync_api")

FIXTURE = Path(__file__).parent / "fixtures" / "pack-root"
SCREENSHOT = paths.DATA / "work" / "viewer-check.png"
CHROMIUM_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "src" / "gisnav" / "viewer"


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
def pw():
    with playwright_sync.sync_playwright() as p:
        yield p


@pytest.fixture(scope="module")
def browser(pw):
    try:
        b = pw.chromium.launch(args=CHROMIUM_ARGS)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"chromium not installed for playwright: {e}")
    yield b
    b.close()


def watch_console(page, errors=None):
    """Collect the page's console errors and uncaught exceptions into `errors` (a new list unless one is given)."""
    errors = [] if errors is None else errors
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




def test_viewer_always_full_detail_ignores_old_level_pref(packs, tls_cert, browser):
    """Owner, 2026-12-03: no Detail control. A layer marked display: full shows with no setting; a stored level pref
    (Base) and ?level=base have no effect, and the stored pref is cleared."""
    app = serve.create_app(packs_dir=packs)
    with Server(app, *tls_cert) as srv:
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1100, "height": 750})
        ctx.add_init_script("try { localStorage.setItem('gisnav:level', 'base'); } catch (e) {}")
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0&level=base")
        wait_ready(page)
        by = rendered(page)
        assert by.get("fx-labels") and by.get("fx-lines"), by      # 'full' and 'standard' layers both draw
        assert page.locator("#level").count() == 0
        assert page.evaluate("window.gisnav.state.level") is None
        assert page.evaluate("localStorage.getItem('gisnav:level')") is None
        assert not errors, errors


def test_viewer_never_draws_bottom_type_from_an_older_pack(packs, tls_cert, browser):
    """Owner, 2026-12-03 (0043): packs built before 0043 carry Bottom type layers in their style and presets; the
    viewer drops them at load, so the overlay is gone after the app update alone, with no pack rebuild."""
    import json as _json
    app = serve.create_app(packs_dir=packs)
    with Server(app, *tls_cert) as srv:
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1100, "height": 750})
        page = ctx.new_page()
        errors = watch_console(page)
        injected = []

        def add_bottom(route):
            injected.append(route.request.url)
            resp = route.fetch()
            style = resp.json()
            base = next(l for l in style["layers"] if l["id"] == "fx-lines")
            extra = _json.loads(_json.dumps(base))
            extra["id"] = "fx-bottom"
            extra.setdefault("metadata", {})["gisnav:group"] = "Bottom type"
            style["layers"].append(extra)
            for p in (style.get("metadata") or {}).get("gisnav:presets", []):
                p["groups"] = list(p.get("groups", [])) + ["Bottom type"]
            route.fulfill(response=resp, body=_json.dumps(style), content_type="application/json")

        page.route("**/styles/day.json", add_bottom)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        assert injected, "the style request was not intercepted"
        ids = page.evaluate("window.gisnav.map.getStyle().layers.map((l) => l.id)")
        assert "fx-lines" in ids and "fx-bottom" not in ids, ids
        assert "Bottom type" not in page.evaluate("window.gisnav.state.groups")
        assert not errors, errors


def open_tracks(page):
    """Route panel, Tracks tab (Tracks and Route share one panel since 2026-12-01). The panel opens on Plan, which
    loads routing/trails.json; the fixture pack has none, so serve the synthetic network (no 404 in the console)."""
    import json as _json
    if not getattr(page, "_gisnav_trails", False):
        g = _json.loads((Path(__file__).parent / "fixtures" / "routing-synthetic.json").read_text(encoding="utf-8"))
        page.route("**/routing/trails.json",
                   lambda route: route.fulfill(body=_json.dumps(g["graph"]), content_type="application/json"))
        page._gisnav_trails = True
    if page.locator("#routes").is_hidden():
        page.click("#route")
    page.click("#tab-tracks")
    page.wait_for_selector("#tracks:not([hidden])")

def test_viewer_renders_fixture_over_https(packs, tls_cert, browser):
    app = serve.create_app(packs_dir=packs)
    with Server(app, *tls_cert) as srv:
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1100, "height": 750})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        assert "not for navigation" not in page.locator("body").inner_text().lower()
        by = rendered(page)
        assert by.get("fx-areas") and by.get("fx-points") and by.get("fx-lines") and by.get("fx-labels"), by
        # Groups from gisnav:group; no per-group checkboxes or order buttons (0049 owner direction item 6).
        assert set(page.evaluate("window.gisnav.state.groups")) == {"base", "areas", "lines", "points"}
        assert page.locator("#panel input[type=checkbox]:visible").count() == 0
        assert page.locator("#layers button").count() == 0
        assert page.locator("#inferred-row").is_hidden()          # the fixture has no inferred layer
        SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SCREENSHOT))
        # No Detail control (owner, 2026-12-03): every layer draws at full detail.
        assert page.locator("#level").count() == 0
        assert rendered(page).get("fx-lines")
        # No night mode (owner, 2026-12-01): no palette switch; the day style is used.
        assert page.locator("[data-palette]").count() == 0
        assert page.evaluate("window.gisnav.state.palette") == "day"
        # Tap-to-inspect lists attributes.
        xy = page.evaluate("(() => { const p = window.gisnav.map.project([-80.27, 25.53]); return [p.x, p.y]; })()")
        box = page.locator("#map").bounding_box()
        page.mouse.click(box["x"] + xy[0], box["y"] + xy[1])
        popup = page.locator("#inspect")
        popup.wait_for(state="visible", timeout=5000)
        assert "Rock A" in popup.inner_text() and "not for navigation" not in popup.inner_text().lower()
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
        assert page.locator("#panel").is_hidden()
        # On the map: only Menu, Find and Route (owner, 2026-12-01); GPS and Rec live in the Menu.
        assert page.locator("#panel-toggle").inner_text() == "Menu"
        assert page.locator("#open-search").is_visible() and page.locator("#route").is_visible()
        assert page.locator("#gps").is_hidden() and page.locator("#rec").is_hidden()
        assert page.locator(".maplibregl-ctrl-zoom-in, .maplibregl-ctrl-zoom-out").count() == 0   # gestures only
        page.click("#panel-toggle")
        assert page.locator("#panel").is_visible()
        assert page.locator("#gps").is_visible() and page.locator("#rec").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        # No page zoom from the menus: 16 px fields (no iOS focus zoom), no pinch/double-tap on panels.
        assert page.evaluate("getComputedStyle(document.getElementById('pack')).fontSize") == "16px"
        assert "maximum-scale=1" in page.get_attribute('meta[name="viewport"]', "content")
        assert page.evaluate("getComputedStyle(document.getElementById('panel')).touchAction") == "pan-y"
        page.screenshot(path=str(SCREENSHOT.with_name("viewer-check-phone-menu.png")))
        # Route opens one sheet with Plan and Tracks tabs, and closes the Menu sheet (both are bottom sheets).
        page.click("#route")
        assert page.locator("#routes").is_visible() and page.locator("#panel").is_hidden()
        assert page.locator("#plan").is_visible() and page.locator("#tracks").is_hidden()
        page.click("#tab-tracks")
        assert page.locator("#tracks").is_visible() and page.locator("#plan").is_hidden()
        assert page.evaluate("window.gisnav.plan.active()") is False      # map taps do not add points on Tracks
        page.click("#close-routes")
        assert page.locator("#routes").is_hidden()
        page.screenshot(path=str(SCREENSHOT.with_name("viewer-check-phone.png")))
        # Opening Route asks for routing/trails.json, which this fixture pack does not have (404, handled).
        errors = [e for e in errors if "404" not in e]
        assert not errors, errors
        ctx.close()


def test_sw_build_stamp_is_current():
    """sw.js BUILD must change whenever a shell file changes, or phones keep the old shell (scripts/stamp_sw.py)."""
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "stamp_sw.py"), "--check"], capture_output=True,
                       text=True)
    assert r.returncode == 0, r.stdout + r.stderr + " -> run: python scripts/stamp_sw.py"


def test_shell_list_covers_viewer_code():
    """Every script, page, style and icon of the viewer is in the service worker's SHELL list (works offline)."""
    sw = (VIEWER / "sw.js").read_text(encoding="utf-8")
    shell = set(re.findall(r"'([^']+)'", re.search(r"const SHELL = \[(.*?)\];", sw, re.S).group(1)))
    code = {p.relative_to(VIEWER).as_posix() for p in VIEWER.rglob("*")
            if p.suffix in (".js", ".mjs", ".css", ".html", ".png", ".webmanifest") and p.name != "sw.js"}
    assert code <= shell, f"not in SHELL: {sorted(code - shell)}"
    assert {p for p in shell if not (VIEWER / p).is_file()} == set()


def test_viewer_text_files_have_no_control_characters():
    """The recording dot's CSS escape once lost its backslash on the way into the file and became a raw control byte
    (0x15), so the Menu button drew a box and "CF" while recording. No viewer source file carries a control byte."""
    bad = {}
    for p in VIEWER.rglob("*"):
        if p.suffix in (".js", ".mjs", ".css", ".html", ".json", ".webmanifest") and "vendor" not in p.parts:
            hits = sorted({b for b in p.read_bytes() if b < 0x20 and b not in (0x09, 0x0A, 0x0D)})
            if hits:
                bad[p.relative_to(VIEWER).as_posix()] = [hex(b) for b in hits]
    assert not bad, bad
    assert 'content: " ' + chr(92) + '25CF"' in (VIEWER / "style.css").read_text(encoding="utf-8")


def store_pack_from_server(page, server_url):
    page.click("#open-storage")
    page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", server_url)   # the Storage box is gone (owner)
    page.wait_for_function("document.querySelector('#st-log').innerText.includes('every file checked')",
                           timeout=30000)
    page.click("#close-storage")


def offline_noise(e):
    return any(s in e for s in ("ERR_INTERNET_DISCONNECTED", "Failed to fetch", "Failed to load resource",
                                "NetworkError", "network connection was lost"))


# On GPU-less CI Macs (macos-26-intel) WebKit logs "WebGL: context lost." around page reloads and closes, and its
# webglcontextlost event can fire before pagehide (runs 3 and 4), so event order cannot tell a teardown loss from a
# loss while the map is shown. That browser message is therefore ignored, and offline_check instead requires the map's
# WebGL context to be live (lost at most briefly, then restored) at every checkpoint while the page is shown. This
# script logs each loss/restore with its timing (console.info, not an error) so CI output shows when they happen.
WEBGL_LOSS_LOG = """(() => {
    const seen = { beforeunload: false, pagehide: false };
    addEventListener('beforeunload', () => { seen.beforeunload = true; }, true);
    addEventListener('pagehide', () => { seen.pagehide = true; }, true);
    for (const kind of ['webglcontextlost', 'webglcontextrestored']) {
        document.addEventListener(kind, () => console.info(`gisnav-gl: ${kind} t=${Math.round(performance.now())}ms ` +
            `beforeunload=${seen.beforeunload} pagehide=${seen.pagehide} visibility=${document.visibilityState}`), true);
    }
})();"""

GL_LIVE = """() => { const c = window.gisnav && window.gisnav.map && window.gisnav.map.getCanvas();
    const gl = c && (c.getContext('webgl2') || c.getContext('webgl')); return !!gl && !gl.isContextLost(); }"""


# The same CI Macs (run 47353024378, both attempts, a CSS-only commit) log a blob URL refused "due to access control
# checks" across the reloads of the app-update test: MapLibre loads its worker from a blob URL, and the viewer itself
# makes none in that flow (its only createObjectURL is the track export). Only that exact shape is ignored; every
# functional assertion still runs.
BLOB_ACCESS = re.compile(r"/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12} due to access control checks\.$")


def teardown_noise(e):
    return e.strip() == "WebGL: context lost." or bool(BLOB_ACCESS.search(e.strip()))


def gl_live(page):
    """The map's WebGL context is live now, or restored within 5 s (MapLibre restores a lost context)."""
    try:
        page.wait_for_function(GL_LIVE, timeout=5000)
        return True
    except Exception:  # noqa: BLE001
        return False


OPFS_PROBE = """() => new Promise((res) => {
    const src = `onmessage = async () => { try { const r = await navigator.storage.getDirectory();
      const f = await r.getFileHandle('probe', {create: true}); const h = await f.createSyncAccessHandle();
      h.close(); await r.removeEntry('probe'); postMessage('ok'); } catch (e) { postMessage(e.name + ': ' + e.message); } };`;
    const w = new Worker(URL.createObjectURL(new Blob([src], {type: 'text/javascript'})));
    w.onmessage = (e) => res(e.data); w.postMessage(1); })"""


@pytest.fixture
def webkit_ctx(pw, tmp_path):
    """Persistent WebKit context: Playwright's ephemeral WebKit contexts have no OPFS root at all."""
    try:
        ctx = pw.webkit.launch_persistent_context(str(tmp_path / "wk-profile"), viewport={"width": 900, "height": 700})
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"webkit not installed for playwright (python -m playwright install webkit): {e}")
    yield ctx
    ctx.close()


def test_offline_from_device_storage(packs, browser):
    """Download the pack into OPFS, stop the server, go offline: reload and close/reopen still render every layer.
    Plain HTTP on 127.0.0.1 (a secure context) because Chromium refuses SW scripts with certificate errors."""
    ctx = browser.new_context(viewport={"width": 900, "height": 700}, device_scale_factor=3)   # iPhone density
    offline_check(packs, ctx)


def test_offline_from_device_storage_webkit(packs, webkit_ctx):
    """The same on WebKit, Safari's engine. Playwright's Windows WebKit has no OPFS sync access handles ("Backend
    does not support this operation"), so there it skips; the macOS CI job (viewer-webkit) runs it fully."""
    page = webkit_ctx.new_page()
    with Server(serve.create_app(packs_dir=packs)) as srv:
        page.goto(srv.url + "/?sw=0&server=0")
        probe = page.evaluate(OPFS_PROBE)
    page.close()
    if probe != "ok":
        if os.environ.get("GISNAV_REQUIRE_WEBKIT_OPFS"):        # set in the macOS CI job: a skip there is a failure
            pytest.fail(f"WebKit cannot write OPFS from a worker: {probe}")
        pytest.skip(f"this WebKit build cannot write OPFS from a worker: {probe}")
    offline_check(packs, webkit_ctx, engine="webkit")


def offline_check(packs, ctx, engine="chromium"):
    """Store the pack on the device, then reload/reopen offline. The map's WebGL context must be live at every
    checkpoint, with one exception (owner, 2026-11-30): WebKit on a machine without working WebGL (GitHub's GPU-less
    macos-26-intel runners lose the context ~0.2 s after load and never restore it, run 5). There, if the context is
    already lost at the first checkpoint and was never restored, map drawing is not checked on WebKit (a pytest
    warning says so); every offline-storage check still runs, and Chromium still checks map drawing."""
    app = serve.create_app(packs_dir=packs)
    gl_checked = True

    def check_gl(label):
        nonlocal gl_checked
        if not gl_checked or gl_live(page):
            return
        if (label == "online" and engine == "webkit" and gl_log
                and not any("webglcontextrestored" in e for e in gl_log)):
            gl_checked = False
            pywarnings.warn("WebKit has no working WebGL on this machine (context lost at load, never restored): "
                            "map drawing not checked on WebKit; offline storage checks still run. "
                            "Events: " + " | ".join(gl_log))
            return
        pytest.fail(f"map WebGL context lost while shown ({label}); events: {gl_log}")

    ctx.add_init_script(WEBGL_LOSS_LOG)
    gl_log = []

    def watch_gl(pg):
        pg.on("console", lambda m: gl_log.append(m.text) if m.text.startswith("gisnav-gl:") else None)

    page = ctx.new_page()
    errors = watch_console(page)
    watch_gl(page)
    warnings = []
    page.on("console", lambda m: warnings.append(m.text) if m.type == "warning" else None)
    with Server(app) as srv:
        page.goto(srv.url + "/")
        wait_ready(page)
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
        store_pack_from_server(page, srv.url)
        wait_ready(page)
        assert page.evaluate("window.gisnav.state.packWhere") == "device"
        online = rendered(page)
        check_gl("online")
        # Up to date against the server.
        page.click("#open-storage")
        page.locator('#st-packs li[data-pack="fixture-tiny"] [data-act="update"]').click()
        page.wait_for_function("(document.querySelector('#st-packs .result')?.innerText || '').includes('Up to date')")   # not there until the check answers
        page.click("#close-storage")
        url = page.url
        # A server probe that never answers (captive portal, one bar of signal) must not hold up the stored pack.
        page.route("**/packs", lambda route: None)
        page.reload()
        wait_ready(page, timeout=6000)
        assert page.evaluate("window.gisnav.state.packWhere") == "device"
        check_gl("probe held")
        page.unroute("**/packs")
    ctx.set_offline(True)
    for label in ("reload", "reopen"):
        if label == "reopen":
            page.close()
            page = ctx.new_page()
            watch_console(page, errors)     # into the same list (`+=` copied the new page's list while empty)
            watch_gl(page)
            page.goto(url)
        else:
            page.reload()                   # a real reload (goto of the same URL is only a hash change)
        wait_ready(page)
        offline = rendered(page)
        assert page.evaluate("window.gisnav.state.packWhere") == "device", label
        for lid in ("fx-areas", "fx-points", "fx-lines", "fx-labels"):
            assert offline.get(lid), (label, lid, online, offline)
        assert page.locator("#packmsg").is_hidden()
        check_gl(label)
    page.screenshot(path=str(SCREENSHOT.with_name("viewer-check-offline.png")))
    # Verify reads a tile from every archive in storage.
    page.click("#open-storage")
    page.locator('#st-packs li[data-pack="fixture-tiny"] [data-act="verify"]').click()
    page.wait_for_selector('#st-packs li[data-pack="fixture-tiny"][data-verify="ok"]', timeout=10000)
    assert "Persisted:" in page.locator("#st-quota").inner_text()
    # Deep check re-hashes every stored file.
    page.evaluate("document.querySelector('#st-packs li[data-pack=\"fixture-tiny\"]').removeAttribute('data-verify')")
    page.locator('#st-packs li[data-pack="fixture-tiny"] [data-act="deep"]').click()
    page.wait_for_selector('#st-packs li[data-pack="fixture-tiny"][data-verify="ok"]', timeout=10000)
    assert "matches its sha256" in page.locator('#st-packs li[data-pack="fixture-tiny"] .result').inner_text()
    page.click("#close-storage")
    assert not [w for w in warnings if "not in the pack" in w], warnings     # glyphs/sprites (incl. @2x) all found
    # An archive deleted while the map is open: the next tile reads fail and the pack is named, not a blank map.
    page.evaluate("""async () => {
        const rec = await window.gisnav.store.getPack('fixture-tiny');
        const f = rec.manifest.files.find((x) => x.path.endsWith('.pmtiles'));
        const dir = await (await navigator.storage.getDirectory()).getDirectoryHandle('blobs');
        await dir.removeEntry(f.sha256);
        window.gisnav.map.jumpTo({ zoom: window.gisnav.map.getZoom() + 1.5 });
    }""")
    page.wait_for_selector("#packmsg:not([hidden])", timeout=10000)
    assert "cannot be read" in page.locator("#packmsg").inner_text()
    check_gl("archive deleted")
    # A pack file gone from storage at start: a message naming the pack, not a blank map.
    page.evaluate("""async () => {
        const rec = await window.gisnav.store.getPack('fixture-tiny');
        const f = rec.manifest.files.find((x) => x.path.endsWith('.json'));
        await window.gisnav.store.removeBlob(f.sha256);
    }""")
    page.reload()
    page.wait_for_selector("#packmsg:not([hidden])", timeout=10000)
    assert "fixture" in page.locator("#packmsg").inner_text().lower()
    assert page.locator("#packmsg [data-act='import']").is_visible()
    real = [e for e in errors if not offline_noise(e) and not teardown_noise(e)]
    assert not real, real
    if gl_log:                                      # shown in the pytest warnings summary, pass or fail
        pywarnings.warn("map WebGL context events: " + " | ".join(gl_log))
    ctx.close()


def test_import_from_tar_bundle(packs, browser, tmp_path):
    """Files-app import: pick the bundle's .tar volumes; every file is checked against the manifest."""
    out = bundle.bundle(packs / "fixture-tiny", tmp_path, max_bytes=100_000)   # forces several volumes
    vols = sorted(str(p) for p in out.glob("*.tar"))
    assert len(vols) >= 2
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 900, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0&server=0")
        page.wait_for_selector("#packmsg:not([hidden])")          # no packs yet: says so
        demo = page.locator("#packmsg a.demo")                     # and links the demo video (the public site's page)
        assert demo.is_visible() and demo.get_attribute("href").endswith("/gisnav/demo/")
        page.click("#open-storage")
        page.set_input_files("#st-import", vols[:1])               # one volume: pack recorded as incomplete
        page.wait_for_function("document.querySelector('#st-log').innerText.includes('still missing')", timeout=20000)
        page.set_input_files("#st-import", vols[1:])
        page.wait_for_function("document.querySelector('#st-log').innerText.includes('every file checked')",
                               timeout=20000)
        page.click("#close-storage")
        wait_ready(page)
        by = rendered(page)
        assert by.get("fx-areas") and by.get("fx-points"), by
        assert not errors, errors
        ctx.close()


def test_webkit_shell_offline_never_blank(packs, webkit_ctx):
    """WebKit: with the server gone and the network off, the cached shell still opens and says what is missing
    (no pack stored here), instead of a blank map or a service-worker error page."""
    page = webkit_ctx.new_page()
    with Server(serve.create_app(packs_dir=packs)) as srv:
        page.goto(srv.url + "/")
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
        url = srv.url + "/?server=0"
    webkit_ctx.set_offline(True)
    page.goto(url)
    page.wait_for_selector("#packmsg:not([hidden])", timeout=15000)
    assert "No packs on this device" in page.locator("#packmsg").inner_text()
    demo = page.locator("#packmsg a.demo")                                   # the demo video, one tap from the first screen
    assert demo.is_visible() and demo.get_attribute("href").endswith("/gisnav/demo/")
    assert page.locator("#panel-toggle").is_visible()


def _bump_fixture(pack_dir, version, style_sha=None):
    """New pack version on the server: day.json changes; style_sha overrides its manifest hash (a broken file)."""
    import hashlib
    import json as _json
    day = pack_dir / "styles" / "day.json"
    body = day.read_bytes()
    if not body.endswith(b"\r\n\r\n"):
        day.write_bytes(body + b"\r\n")
    m = _json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
    m["pack_version"] = version
    for f in m["files"]:
        if f["path"] == "styles/day.json":
            b = day.read_bytes()
            f["size_bytes"], f["sha256"] = len(b), style_sha or hashlib.sha256(b).hexdigest()
    m["total_bytes"] = sum(f["size_bytes"] for f in m["files"])
    (pack_dir / "manifest.json").write_text(_json.dumps(m, indent=2), encoding="utf-8")


def test_cross_origin_download_and_partial_update_keeps_old_version(browser, tmp_path):
    """As on the phone: the viewer (origin A, like GitHub Pages) downloads from a separate pack server (origin B).
    An update whose download fails part-way must leave the complete old version in use; resuming completes it."""
    packs_b = tmp_path / "packs-b"
    shutil.copytree(FIXTURE, packs_b)
    empty = tmp_path / "packs-a"
    empty.mkdir()
    pack_dir = packs_b / "fixture-tiny"
    with Server(serve.create_app(packs_dir=empty)) as a, Server(serve.create_app(packs_dir=packs_b)) as b:
        ctx = browser.new_context(viewport={"width": 900, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(a.url + "/?sw=0")
        page.wait_for_selector("#packmsg:not([hidden])")
        store_pack_from_server(page, b.url)                       # cross-origin: CORS from the pack server
        wait_ready(page)
        assert page.evaluate("window.gisnav.state.manifest.pack_version") == "0.0.1"
        # v0.0.2 with a broken file: the download fails verification for that file.
        _bump_fixture(pack_dir, "0.0.2", style_sha="0" * 64)
        page.click("#open-storage")
        page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", b.url)
        page.wait_for_function("document.querySelector('#st-log').innerText.includes('the map keeps using v0.0.1')",
                               timeout=20000)
        page.wait_for_selector('#st-packs li[data-pack="fixture-tiny"] [data-pending]', timeout=10000)
        page.click("#close-storage")
        page.reload()
        wait_ready(page)
        assert page.evaluate("window.gisnav.state.manifest.pack_version") == "0.0.1"
        assert page.locator("#packmsg").is_hidden()
        # Server fixed: resume completes the update and the map switches to it.
        _bump_fixture(pack_dir, "0.0.2")
        page.click("#open-storage")
        page.locator('#st-packs li[data-pack="fixture-tiny"] [data-act="resume"]').click()
        page.wait_for_function("document.querySelector('#st-log').innerText.includes('v0.0.2: downloaded, every file checked')",
                               timeout=20000)
        page.wait_for_function("window.gisnav.state.manifest.pack_version === '0.0.2'", timeout=10000)
        page.wait_for_selector('#st-packs li[data-pack="fixture-tiny"] [data-pending]', state="detached", timeout=10000)
        assert not [e for e in errors if "sha256" not in e], errors
        ctx.close()


class _Stall:
    """ASGI wrapper: while `on`, a GET of a path ending in `suffix` sends its headers and the first half of the body,
    then sends nothing more until `on` is cleared (a dead connection, as on a boat losing the cell signal)."""

    def __init__(self, app, suffix):
        self.app, self.suffix, self.on, self.hits = app, suffix, False, 0

    async def __call__(self, scope, receive, send):
        import asyncio
        if scope["type"] != "http" or not self.on or not scope["path"].endswith(self.suffix):
            return await self.app(scope, receive, send)
        self.hits += 1
        start, body = None, b""

        async def grab(m):
            nonlocal start, body
            if m["type"] == "http.response.start":
                start = m
            else:
                body += m.get("body", b"")
        await self.app(scope, receive, grab)
        await send(start)
        await send({"type": "http.response.body", "body": body[: len(body) // 2], "more_body": True})
        while self.on:
            await asyncio.sleep(0.05)
        await send({"type": "http.response.body", "body": b"", "more_body": False})


def test_stalled_or_cancelled_download_keeps_old_version(browser, tmp_path):
    """Critique 2026-12-05 finding 16: a download that stops receiving bytes ends with a visible message after the
    stall time (60 s; 1.5 s here), Cancel stops a running one, and neither replaces the complete installed version nor
    leaves the busy flag set; the next run resumes and completes."""
    packs_b = tmp_path / "packs-b"
    shutil.copytree(FIXTURE, packs_b)
    empty = tmp_path / "packs-a"
    empty.mkdir()
    pack_dir = packs_b / "fixture-tiny"
    stall = _Stall(serve.create_app(packs_dir=packs_b), "/styles/day.json")
    with Server(serve.create_app(packs_dir=empty)) as a, Server(stall) as b:
        ctx = browser.new_context(viewport={"width": 900, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(a.url + "/?sw=0")
        page.wait_for_selector("#packmsg:not([hidden])")
        store_pack_from_server(page, b.url)
        wait_ready(page)
        assert page.evaluate("window.gisnav.state.manifest.pack_version") == "0.0.1"
        _bump_fixture(pack_dir, "0.0.2")
        stall.on = True
        # 1. stalled: stops by itself with a message, the old version stays in use
        page.evaluate("window.gisnav.packio.config.stallMs = 1500")
        page.click("#open-storage")
        page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", b.url)
        page.wait_for_selector("#st-stop:not([hidden])", timeout=15000)
        msg = page.inner_text("#st-stop")
        assert msg.startswith("Download stopped:") and "no data for 2 s" in msg and "installed version" in msg, msg
        assert page.locator("#st-cancel").is_hidden()
        assert page.evaluate("window.gisnav.packio.isBusy()") is False
        assert page.evaluate("window.gisnav.state.manifest.pack_version") == "0.0.1"
        # the map keeps 0.0.1; the stopped run is recorded as the unfinished update, so its files are kept (review
        # #147 finding 4)
        assert page.evaluate("window.gisnav.store.getPack('fixture-tiny').then((p) => [p.pack_version, "
                             "p.pending && p.pending.pack_version])") == ["0.0.1", "0.0.2"]
        # 2. Cancel during a (long) stall
        page.evaluate("window.gisnav.packio.config.stallMs = 60000")
        page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", b.url)
        page.wait_for_selector("#st-cancel:not([hidden])", timeout=15000)
        assert page.locator("#st-stop").is_hidden()
        page.click("#st-cancel")
        page.wait_for_function("document.querySelector('#st-stop').innerText.startsWith('Download cancelled')",
                               timeout=10000)
        assert page.evaluate("window.gisnav.packio.isBusy()") is False
        assert page.evaluate("window.gisnav.state.manifest.pack_version") == "0.0.1"
        assert "(run it again to resume)" not in page.inner_text("#st-log")
        # 3. connection back: the next run resumes and completes; the map switches to the new version
        stall.on = False
        page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", b.url)
        page.wait_for_function("document.querySelector('#st-log').innerText.includes('v0.0.2: downloaded, every file checked')",
                               timeout=20000)
        page.wait_for_function("window.gisnav.state.manifest.pack_version === '0.0.2'", timeout=10000)
        assert stall.hits >= 2
        assert not errors, errors
        ctx.close()


class _Log:
    """ASGI wrapper: records the path of every GET."""

    def __init__(self, app):
        self.app, self.paths = app, []

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            self.paths.append(scope["path"])
        return await self.app(scope, receive, send)


def _second_pack(root):
    """A pack 'second-tiny': the fixture with another id and two changed files (day.json, night.json); returns their
    sha256 by path."""
    shutil.copytree(FIXTURE, root)
    (root / "fixture-tiny").rename(root / "second-tiny")
    d = root / "second-tiny"
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["pack_id"] = "second-tiny"
    sh = {}
    for f in m["files"]:
        if f["path"] in ("styles/day.json", "styles/night.json"):
            p = d / f["path"]
            p.write_bytes(p.read_bytes() + b"\r\n \r\n")
            b = p.read_bytes()
            f["size_bytes"], f["sha256"] = len(b), hashlib.sha256(b).hexdigest()
            sh[f["path"]] = f["sha256"]
    m["total_bytes"] = sum(f["size_bytes"] for f in m["files"])
    (d / "manifest.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    return sh


def test_stopped_download_keeps_its_files_when_another_pack_is_deleted(browser, tmp_path):
    """Review #147 finding 4: a stopped first install is recorded as an incomplete pack, so a Delete of another pack
    (what the storage-full message advises) keeps the files it brought, finished and half-written; the next run fetches
    only what is still missing."""
    empty, p1, p2 = tmp_path / "a", tmp_path / "p1", tmp_path / "p2"
    empty.mkdir()
    shutil.copytree(FIXTURE, p1)
    sh = _second_pack(p2)
    stall = _Stall(serve.create_app(packs_dir=p2), "/styles/day.json")
    logged = _Log(stall)
    with Server(serve.create_app(packs_dir=empty)) as a, Server(serve.create_app(packs_dir=p1)) as s1, \
            Server(logged) as s2:
        ctx = browser.new_context(viewport={"width": 900, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(a.url + "/?sw=0")
        page.wait_for_selector("#packmsg:not([hidden])")
        store_pack_from_server(page, s1.url)
        wait_ready(page)
        on_disk = """async (sh) => { const dir = await window.gisnav.store.blobDir(), o = {};
            for (const [k, v] of Object.entries(sh)) {
              try { o[k] = (await (await dir.getFileHandle(v)).getFile()).size; } catch (e) { o[k] = e.name; } }
            return o; }"""
        stall.on = True
        page.evaluate("window.gisnav.packio.config.stallMs = 1500")
        page.click("#open-storage")
        page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", s2.url)
        page.wait_for_selector("#st-stop:not([hidden])", timeout=20000)
        assert page.inner_text("#st-stop").startswith("Download stopped:")
        rec = page.evaluate("window.gisnav.store.getPack('second-tiny').then((p) => p && p.missing)")
        assert rec == ["styles/day.json"], rec
        before = page.evaluate(on_disk, sh)
        assert isinstance(before["styles/night.json"], int) and before["styles/night.json"] > 0, before
        assert isinstance(before["styles/day.json"], int) and before["styles/day.json"] > 0, before   # half written
        stall.on = False
        page.click("#close-storage")
        page.click("#open-storage")                                   # Storage lists the stopped pack as not finished
        page.wait_for_selector('li[data-pack="second-tiny"]', timeout=10000)
        assert "incomplete: 1 file(s) missing" in page.inner_text('li[data-pack="second-tiny"]')
        page.click('li[data-pack="fixture-tiny"] [data-act="delete"]')
        page.click('li[data-pack="fixture-tiny"] [data-yes]')
        page.wait_for_function("document.querySelector('#st-log').innerText.includes('Deleted')", timeout=10000)
        after = page.evaluate(on_disk, sh)
        assert after == before, (before, after)
        logged.paths.clear()
        page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", s2.url)
        page.wait_for_function("document.querySelector('#st-log').innerText.split('every file checked').length > 2",
                               timeout=20000)
        fetched = [x for x in logged.paths if "/styles/" in x or "/tiles/" in x]
        assert fetched and all(x.endswith("/styles/day.json") for x in fetched), logged.paths
        assert page.evaluate("window.gisnav.store.getPack('second-tiny').then((p) => p.missing.length)") == 0
        assert not [e for e in errors if "404" not in e], errors
        ctx.close()


def test_manifest_fetch_stall_stops_with_a_message_and_cancel_works(browser, tmp_path):
    """Review #147 finding 5: a stalled manifest.json ends after the stall time with the stall message and clears the
    busy flag; the progress box and Cancel show from the first request, and Cancel (packio.cancel) aborts it."""
    empty, pb = tmp_path / "a", tmp_path / "b"
    empty.mkdir()
    shutil.copytree(FIXTURE, pb)
    stall = _Stall(serve.create_app(packs_dir=pb), "/manifest.json")
    with Server(serve.create_app(packs_dir=empty)) as a, Server(stall) as b:
        ctx = browser.new_context(viewport={"width": 900, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(a.url + "/?sw=0")
        page.wait_for_selector("#packmsg:not([hidden])")
        page.click("#open-storage")
        stall.on = True
        try:
            page.evaluate("window.gisnav.packio.config.stallMs = 1500")
            page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", b.url)
            page.wait_for_selector("#st-stop:not([hidden])", timeout=15000)
            msg = page.inner_text("#st-stop")
            assert msg.startswith("Download stopped: manifest.json: no data for 2 s"), msg
            assert page.evaluate("window.gisnav.packio.isBusy()") is False
            page.evaluate("window.gisnav.packio.config.stallMs = 60000")
            page.evaluate("(u) => { window.gisnav.downloadFromServer(u); }", b.url)
            page.wait_for_selector("#st-cancel:not([hidden])", timeout=10000)
            assert page.locator("#st-stop").is_hidden()
            page.click("#st-cancel")
            page.wait_for_function("document.querySelector('#st-stop').innerText.startsWith('Download cancelled')",
                                   timeout=5000)
            assert page.evaluate("window.gisnav.packio.isBusy()") is False
            assert page.evaluate("window.gisnav.store.getPack('fixture-tiny')") is None
        finally:
            stall.on = False
        assert not [e for e in errors if "404" not in e], errors
        ctx.close()


def _viewer_copy(tmp_path):
    """A copy of the viewer to serve, so a test can publish a new version of it (sw.js BUILD and a shell file)."""
    vdir = tmp_path / "viewer"
    shutil.copytree(VIEWER, vdir)
    (vdir / "packs.json").write_text('{"format":"gisnav-release-v1","packs":[]}', encoding="utf-8")
    return vdir


def _publish_build(vdir, build):
    """What a deploy does: a shell file changes and sw.js carries a new BUILD."""
    with open(vdir / "style.css", "a", encoding="utf-8") as f:
        f.write(f"\n/* build {build} */\n")
    sw = vdir / "sw.js"
    sw.write_text(re.sub(r"const BUILD = '[0-9a-f]+';", f"const BUILD = '{build}';", sw.read_text(encoding="utf-8")),
                  encoding="utf-8")


def _controls(page, build):
    """The page is controlled by the worker of `build`, its shell cache is the only one, and it serves that shell.
    After Update now the page may reload once more when the new worker claims it (clients.claim fires
    controllerchange); wait for the page to settle before reading it (night 3: 1 run in 2 hit that reload)."""
    for _ in range(5):
        try:
            page.evaluate("window.gisnav.appBuild()")
            break
        except Exception as e:  # context destroyed by that reload: wait for the next page
            if "context was destroyed" not in str(e) and "navigation" not in str(e):
                raise
            page.wait_for_function("document.body.dataset.ready === '1'", timeout=60000)
    assert page.evaluate("window.gisnav.appBuild()") == build
    assert page.evaluate("caches.keys()") == [f"gisnav-shell-{build}"]
    assert f"/* build {build} */" in page.evaluate("fetch('style.css').then((r) => r.text())")


def app_update_check(ctx, tmp_path, engine="chromium", with_pack=True):
    """The Home Screen app updates in place (decision 0042): shell v1 with the fixture pack in device storage; a new
    version is offered on launch (banner over the map, Storage closed) and from Storage > Check for app update; after
    Update now the new BUILD controls the page, the pack is still listed and opens, and an offline reload shows the
    map. Offline or with nothing new, the check says so and changes nothing. Then Update all packs fetches a changed
    pack version."""
    vdir = _viewer_copy(tmp_path)
    packs_dir = tmp_path / "packs"
    shutil.copytree(FIXTURE, packs_dir)
    v1 = re.search(r"const BUILD = '([0-9a-f]+)';", (vdir / "sw.js").read_text(encoding="utf-8")).group(1)
    page = ctx.new_page()
    errors = watch_console(page)
    with Server(serve.create_app(packs_dir=packs_dir, viewer_dir=vdir)) as srv:
        page.goto(srv.url + "/")
        page.wait_for_function("document.body.dataset.ready === '1'", timeout=120000)
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=60000)
        assert page.evaluate("window.gisnav.appBuild()") == v1
        if with_pack:
            store_pack_from_server(page, srv.url)
            wait_ready(page)
            assert page.evaluate("window.gisnav.state.packWhere") == "device"
        msg = "document.querySelector('#st-app-msg').innerText"
        # Nothing new: says so, changes nothing.
        page.click("#open-storage")
        page.click("#st-app-check")
        page.wait_for_function(f"{msg}.includes('latest version') && {msg}.includes('{v1}')", timeout=60000)
        assert page.locator("#app-update").is_hidden()
        # Offline: says so, changes nothing (no update fetched even though one is published meanwhile).
        ctx.set_offline(True)
        page.click("#st-app-check")
        page.wait_for_function(f"{msg}.startsWith('Offline')", timeout=30000)
        ctx.set_offline(False)
        page.click("#close-storage")
        assert page.evaluate("window.gisnav.appBuild()") == v1

        # v2 published: the launch check finds it and the banner shows over the map (Storage closed).
        v2 = "0000000000a2"
        _publish_build(vdir, v2)
        page.reload()
        page.wait_for_selector("#app-update:not([hidden])", timeout=80000)
        assert page.locator("#storage").is_hidden()
        assert page.evaluate("window.gisnav.appBuild()") == v1          # waits for the user
        with page.expect_navigation(timeout=80000):
            page.click("#app-update [data-act='update-now']")
        page.wait_for_function("document.body.dataset.ready === '1'", timeout=120000)
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=60000)
        _controls(page, v2)

        # v3 published: Storage > Check for app update > Update now.
        v3 = "0000000000a3"
        _publish_build(vdir, v3)
        page.click("#open-storage")
        page.click("#st-app-check")
        page.wait_for_selector("#st-app-msg [data-act='update-now']", timeout=80000)
        with page.expect_navigation(timeout=80000):
            page.click("#st-app-msg [data-act='update-now']")
        page.wait_for_function("document.body.dataset.ready === '1'", timeout=120000)
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=60000)
        _controls(page, v3)
        assert page.locator("#app-update").is_hidden()
        if with_pack:
            wait_ready(page)
            assert page.evaluate("window.gisnav.state.packWhere") == "device"
            page.click("#open-storage")
            page.wait_for_selector('#st-packs li[data-pack="fixture-tiny"]', timeout=40000)
            # Open reloads the pack and its style asynchronously; `ready` is still '1' from the first load, so clear it
            # or wait_ready returns at once and the offline reload below unloads the page mid-read (B11: Linux WebKit
            # then rejects the in-flight OPFS File.text() with NotReadableError, 1 run in 3).
            page.evaluate("delete document.body.dataset.ready")
            page.locator('#st-packs li[data-pack="fixture-tiny"] [data-act="open"]').click()
            wait_ready(page)
            assert page.evaluate("window.gisnav.state.packWhere") == "device"

        # Offline reload: the new shell opens from the cache and the stored pack draws.
        ctx.set_offline(True)
        page.reload()
        if with_pack:
            wait_ready(page)
            by = rendered(page)
            for lid in ("fx-areas", "fx-points", "fx-lines", "fx-labels"):
                assert by.get(lid), (lid, by)
            assert page.locator("#packmsg").is_hidden()
        else:
            page.wait_for_selector("#packmsg:not([hidden])", timeout=60000)
        _controls(page, v3)

        if with_pack:
            # Update all packs: offline it changes nothing; online it fetches the new pack version.
            pmsg = "document.querySelector('#st-packs-msg').innerText"
            page.click("#open-storage")
            page.click("#st-packs-update")
            page.wait_for_function(f"{pmsg}.startsWith('Offline')", timeout=30000)
            ctx.set_offline(False)
            page.click("#st-packs-update")
            page.wait_for_function(f"{pmsg}.includes('up to date (v0.0.1)')", timeout=60000)
            _bump_fixture(packs_dir / "fixture-tiny", "0.0.2")
            page.click("#st-packs-update")
            page.wait_for_function(f"{pmsg}.includes('updated to v0.0.2')", timeout=120000)
            page.wait_for_function("window.gisnav.state.manifest.pack_version === '0.0.2'", timeout=40000)
            assert page.locator('#st-packs li[data-pack="fixture-tiny"]').count() == 1
        else:
            ctx.set_offline(False)
    assert page.evaluate("navigator.storage.persisted()") in (True, False)
    real = [e for e in errors if not offline_noise(e) and not teardown_noise(e)]
    assert not real, real


def test_app_updates_in_place_keeping_packs(browser, tmp_path):
    ctx = browser.new_context(viewport={"width": 900, "height": 700})
    try:
        app_update_check(ctx, tmp_path)
    finally:
        ctx.close()


def test_app_updates_in_place_keeping_packs_webkit(webkit_ctx, tmp_path):
    """WebKit (Safari's engine). Where this WebKit build cannot write OPFS (Playwright on Windows), the shell update
    runs without a stored pack; the macOS CI job runs it with the pack."""
    page = webkit_ctx.new_page()
    with Server(serve.create_app(packs_dir=FIXTURE)) as srv:
        page.goto(srv.url + "/?sw=0&server=0")
        probe = page.evaluate(OPFS_PROBE)
    page.close()
    if probe != "ok" and os.environ.get("GISNAV_REQUIRE_WEBKIT_OPFS"):
        pytest.fail(f"WebKit cannot write OPFS from a worker: {probe}")
    app_update_check(webkit_ctx, tmp_path, engine="webkit", with_pack=probe == "ok")


TRACK_STATE = ("(() => { const T = window.gisnav.tracks._state; return { active: T.active && T.active.id, "
               "n: T.pts.length, last: T.last && T.last.t }; })()")


def track_features(page):
    return page.evaluate("""() => {
        const s = window.gisnav.map.getSource('gisnav-tracks');
        const d = s && s._data;
        const fs = d ? (d.features || (d.geojson || {}).features || []) : null;
        return fs && fs.map((f) => ({ gap: f.properties.gap, n: f.geometry.coordinates.length }));
    }""")


def feed(page, fixes):
    """Synthetic fixes through the same hook as the GPS watch (pos.listeners), timed relative to the last saved
    point, so the 5 s / 5 m / 60 s rules are tested without waiting. Each fix: [dt s, north m, east m, accuracy m]."""
    page.evaluate("""(fixes) => {
        const T = window.gisnav.tracks._state;
        const base = T.last.t, lat0 = T.pts[0].lat, lon0 = T.pts[0].lon;
        for (const [dt, dn, de, acc] of fixes) {
            const f = { t: base + dt * 1000, lat: lat0 + dn / 111320,
                        lon: lon0 + de / (111320 * Math.cos(lat0 * Math.PI / 180)), acc, spd: 1 };
            for (const fn of window.gisnav.pos.listeners) fn(f);
        }
    }""", fixes)


def test_tracking_logging_gaps_persistence_and_gpx(packs, browser, tmp_path):
    """B4: the Rec toggle logs fixes (5 s or 5 m, accuracy 30 m, 40 kn jumps), draws gaps > 60 s dashed, resumes the
    track after a reload, keeps visibility, renames, exports GPX and deletes with confirmation."""
    import xml.etree.ElementTree as ET
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700}, permissions=["geolocation"],
                                  geolocation={"latitude": 25.53, "longitude": -80.27, "accuracy": 5},
                                  accept_downloads=True)
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.click("#rec")
        page.wait_for_function("window.gisnav.tracks._state.pts.length === 1", timeout=10000)
        assert page.get_attribute("#rec", "aria-pressed") == "true"
        assert page.get_attribute("#gps", "aria-pressed") == "true"            # Rec turns the GPS on
        # A real move of about 6 m in about 1 s through the browser's geolocation: logged at once (5 m rule).
        page.wait_for_timeout(1000)
        ctx.set_geolocation({"latitude": 25.530055, "longitude": -80.27, "accuracy": 5})
        page.wait_for_function("window.gisnav.tracks._state.pts.length === 2", timeout=10000)
        page.evaluate("navigator.geolocation.clearWatch(window.gisnav.pos.watch)")   # only synthetic fixes now
        feed(page, [
            [1, 7, 0, 5],         # 1 s, 1 m: skipped
            [6, 7, 0, 5],         # 6 s since the last saved point: saved (5 s rule)
            [6.5, 17, 0, 5],      # 10 m: saved (5 m rule)
            [7.5, 20, 0, 50],     # accuracy 50 m: dropped
            [8.5, 1100, 0, 5],    # 1 km in 2 s: dropped (jump)
            [130, 117, 0, 5],     # 2 min with no fix: saved, joined by a gap
            [135, 137, 0, 5],     # saved
            [136, 5000, 0, 5],    # three jumps in a row: the first two dropped ...
            [137, 5000, 0, 5],
            [138, 5000, 0, 5],    # ... the third saved (the last saved point was the bad one)
        ])
        st = page.evaluate(TRACK_STATE)
        assert st["n"] == 7, st
        page.wait_for_timeout(300)
        feats = track_features(page)
        assert [f["gap"] for f in feats] == [False, True, False], feats
        assert [f["n"] for f in feats] == [4, 2, 3], feats
        # Drawn above every layer below the point-symbol band (900), below hazards, aids and labels.
        def check_order():
            order = page.evaluate("""() => window.gisnav.map.getStyle().layers.map((l) => [l.id,
                Number((l.metadata || {})['gisnav:order'] ?? 0)])""")
            order = [x for x in order if not x[0].startswith("gisnav-plan-")]   # route plan: own test
            ids = [i for i, _ in order]
            k = ids.index("gisnav-track-casing")
            assert ids[k:k + 3] == ["gisnav-track-casing", "gisnav-track-line", "gisnav-track-gap"], ids
            assert all(o < 900 for _, o in order[:k]) and all(o >= 900 for _, o in order[k + 3:]), order
        check_order()
        page.evaluate("window.gisnav.setImagery(false)")                     # a switch change re-applies the layers
        check_order()
        page.evaluate("window.gisnav.loadStyle()")                           # a style reload re-adds them
        page.wait_for_function("!!window.gisnav.map.getLayer('gisnav-track-line')")
        check_order()
        assert len(track_features(page)) == 3

        # Close and reopen while recording: the same track resumes.
        page.reload()
        wait_ready(page)
        page.wait_for_function(f"(window.gisnav.tracks._state.active || {{}}).id === {st['active']} && "
                               "window.gisnav.tracks._state.pts.length === 7", timeout=10000)
        assert page.get_attribute("#rec", "aria-pressed") == "true"
        # Stop; the track list shows it.
        page.click("#rec")
        page.wait_for_function("window.gisnav.tracks._state.active === null")
        assert page.get_attribute("#rec", "aria-pressed") == "false"
        page.wait_for_function("""(() => { const d = window.gisnav.map.getSource('gisnav-tracks')._data;
            return (d.features || (d.geojson || {}).features || []).length === 3; })()""")   # still drawn, as past
        page.wait_for_timeout(200)
        page.evaluate("Promise.all([window.gisnav.tracks.setTracking(true), window.gisnav.tracks.setTracking(true)])")
        assert page.evaluate("!!window.gisnav.tracks._state.active")
        page.wait_for_timeout(300)
        page.evaluate("navigator.geolocation.clearWatch(window.gisnav.pos.watch)")
        assert page.evaluate("window.gisnav.tracks.listTracks().then((t) => t.length)") == 2   # double tap: one track
        page.click("#rec")
        page.wait_for_function("window.gisnav.tracks._state.active === null")
        page.evaluate("""async () => { const T = window.gisnav.tracks;
            for (const r of await T.listTracks()) if (r.id !== %d) await T.deleteTrack(r.id); }""" % st["active"])
        open_tracks(page)
        li = page.locator("#tr-list li[data-track]")
        li.first.wait_for()
        assert li.count() == 1
        txt = li.first.inner_text()
        assert " mi" in txt and "min" in txt and "7 points" in txt, txt        # a land pack (no sea routing): miles
        li.first.locator('[data-act="name"]').fill("Biscayne <test>")
        li.first.locator('[data-act="name"]').dispatch_event("change")
        page.wait_for_timeout(300)
        # Hide all past tracks: nothing drawn, and it stays hidden after a reload.
        page.click("#tr-hide-all")
        page.wait_for_function("!document.querySelector('#tr-list [data-act=\"show\"]').checked")
        assert track_features(page) == []
        page.reload()
        wait_ready(page)
        page.wait_for_timeout(500)
        assert track_features(page) == []
        open_tracks(page)
        row = page.locator("#tr-list li[data-track]").first
        row.wait_for()
        assert row.locator('[data-act="name"]').input_value() == "Biscayne <test>"
        row.locator('[data-act="show"]').check()
        page.wait_for_function("""(() => { const d = window.gisnav.map.getSource('gisnav-tracks')._data;
            return (d.features || (d.geojson || {}).features || []).length === 3; })()""")
        # Show on map: the solid line and the dashed gap are rendered.
        row.locator('[data-act="zoom"]').click()
        page.wait_for_timeout(800)
        by = rendered(page)
        assert by.get("gisnav-track-line") and by.get("gisnav-track-gap"), by
        page.screenshot(path=str(SCREENSHOT.with_name("viewer-check-tracks.png")))
        # GPX: one trkseg per solid run (split at the gap), every point, the new name.
        open_tracks(page)
        row = page.locator("#tr-list li[data-track]").first
        with page.expect_download() as dl:
            row.locator('[data-act="gpx"]').click()
        path = tmp_path / dl.value.suggested_filename
        dl.value.save_as(path)
        assert path.suffix == ".gpx"
        ns = {"g": "http://www.topografix.com/GPX/1/1"}
        root = ET.parse(path).getroot()
        assert root.find("g:trk/g:name", ns).text == "Biscayne <test>"
        segs = root.findall("g:trk/g:trkseg", ns)
        assert [len(s.findall("g:trkpt", ns)) for s in segs] == [4, 3], [len(s) for s in segs]
        assert all(p.find("g:time", ns).text.endswith("Z") for s in segs for p in s)
        # Delete asks first, then removes the track and its points.
        row.locator('[data-act="delete"]').click()
        row.locator("[data-no]").click()
        assert page.locator("#tr-list li[data-track]").count() == 1
        row.locator('[data-act="delete"]').click()
        row.locator("[data-yes]").click()
        page.wait_for_function("!document.querySelector('#tr-list li[data-track]')")
        assert page.evaluate("window.gisnav.store.getAll('points').then((p) => p.length)") == 0
        assert track_features(page) == []
        assert not errors, errors
        ctx.close()


def _with_presets(route):
    """Serve the fixture style with gisnav:presets and gisnav:legend, as compose() writes them for real packs, fx-lines
    marked inferred (shipped hidden, with its own legend), as the satellite-depth layers are (0049), and the background
    in the Imagery group (order 0), so fx-areas (a fill above it) is a layer that covers the imagery."""
    import json as _json
    st = route.fetch().json()
    st["metadata"]["gisnav:presets"] = [{"id": "boating", "name": "Boating", "groups": ["base", "areas", "Imagery"]},
                                        {"id": "hiking", "name": "Hiking", "groups": ["base", "points", "lines"]},
                                        {"id": "imagery", "name": "Imagery", "groups": ["Imagery"]}]
    for lyr in st["layers"]:
        if lyr["id"] == "background":
            lyr["metadata"]["gisnav:group"] = "Imagery"
        if lyr["id"] == "fx-areas":
            lyr["metadata"]["gisnav:legend"] = [{"label": "Shoal", "color": "#a0c8f0"},
                                                {"label": "Deep", "color": "#ffffff"}]
        if lyr["id"] == "fx-lines":
            lyr["metadata"]["gisnav:inferred"] = True
            lyr["metadata"]["gisnav:legend"] = [{"label": "Inferred line", "color": "#9a3d00"}]
            lyr.setdefault("layout", {})["visibility"] = "none"
    route.fulfill(body=_json.dumps(st), content_type="application/json")


def test_one_view_two_switches_legend_and_ownership_summary(packs, browser):
    """Owner, 2026-12-04: one view, the Boating and Hiking presets together; no view menu, no pack default, no channel
    review button; the only switches are Imagery and "Inferred features" (0049 item 2), both off by default and
    remembered. With Imagery on, layers that would cover the photo (fills above it) are hidden. No legend in the menu
    (owner, 2026-12-04): one callout for the inferred features while that switch is on, from the pack's own legend, and
    a Symbols page, full screen, the same for every pack. PAD-US codes read as words (O3)."""
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        ctx.route("**/packs/fixture-tiny/styles/*.json", _with_presets)
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        assert page.locator("#preset").count() == 0 and page.locator("#open-review").count() == 0
        assert page.locator("#panel select").count() == 1                     # the pack picker only
        assert page.locator("#imagery-row").is_visible() and not page.is_checked("#imagery")
        assert page.locator("#inferred-row").is_visible() and not page.is_checked("#inferred")
        assert page.locator("#layers, #legend-h").count() == 0
        assert page.locator("#inferred-note").is_hidden()                    # switch off: no callout
        vis = "(id) => window.gisnav.map.getLayoutProperty(id, 'visibility') || 'visible'"
        page.wait_for_timeout(300)
        by = rendered(page)
        assert by.get("fx-areas") and by.get("fx-points") and not by.get("fx-lines"), by     # both presets' groups
        assert page.evaluate(vis, "background") == "none"                                  # imagery off
        assert "Shoal" not in page.locator("#panel").inner_text()           # other legends: the Symbols page
        page.check("#inferred")
        page.wait_for_timeout(400)
        assert rendered(page).get("fx-lines")
        assert page.locator("#panel .small:visible", has_text="Inferred line").count() == 1
        assert page.locator("#inferred-note").inner_text() == (
            "Inferred line. Figures in the chart's own colour are published.")
        page.click("#open-glossary")
        page.wait_for_selector("#glossary h3", timeout=10000)
        box = page.locator("#glossary").bounding_box()
        assert box["x"] == 0 and box["y"] == 0 and box["width"] == 1000 and box["height"] == 700   # full screen
        heads = page.locator("#glossary h3").all_inner_texts()
        assert heads[:2] == ["Compass", "Depths"] and "Buoys" in heads and "Land ownership" in heads, heads
        first = page.locator("#glossary li").first                    # the compass rose leads the page (owner)
        assert first.locator("svg.rose path.rim").count() == 1 and first.locator("svg.rose text, svg.rose circle").count() == 0   # one outline with the chevron, no N, no pin
        assert "red tip points north" in first.inner_text()
        assert page.locator("#glossary li").count() > 150
        assert page.evaluate("""[...document.querySelectorAll('#glossary img')].every((i) => i.complete && i.naturalWidth > 0)""")
        page.click("#close-glossary")
        assert page.locator("#glossary").is_hidden()
        page.check("#imagery")
        page.wait_for_timeout(400)
        by = rendered(page)
        assert page.evaluate(vis, "background") == "visible"
        assert by.get("fx-points") and by.get("fx-lines"), by
        ids = page.evaluate("window.gisnav.map.getStyle().layers.map((l) => l.id)")
        # the photo above the fill that would cover it, below the line, points and labels
        assert ids.index("fx-areas") < ids.index("background") < ids.index("fx-lines") < ids.index("fx-points"), ids
        # Both persist across a reload.
        page.reload()
        wait_ready(page)
        assert page.is_checked("#imagery") and page.is_checked("#inferred")
        page.uncheck("#imagery")
        page.uncheck("#inferred")
        # wait for the redraw, not a fixed 400 ms: the CI mac had not redrawn yet (2026-12-04, 64f4175)
        page.wait_for_function("""() => { const f = window.gisnav.map.queryRenderedFeatures();
            return !f.some((x) => x.layer.id === 'fx-lines') && f.some((x) => x.layer.id === 'fx-areas'); }""",
                               timeout=10000)
        by = rendered(page)
        ids = page.evaluate("window.gisnav.map.getStyle().layers.map((l) => l.id)")
        assert ids.index("background") < ids.index("fx-areas"), ids                         # back to the pack's order
        assert by.get("fx-areas") and by.get("fx-points") and not by.get("fx-lines"), by
        # PAD-US codes in words (owner item O3).
        rows = page.evaluate("""async () => (await import('./padus.js')).summary('protected', {name: 'Grand Teton National Park',
            owner: 'NPS', own_type: 'FED', manager: 'NPS', mang_type: 'FED', designation: 'NP',
            access: 'OA', feat_class: 'fee'})""")
        assert dict(rows) == {"Type": "National Park", "Owner": "National Park Service (federal)",
                              "Manager": "National Park Service (federal)", "Access": "Open to the public"}, rows
        assert page.evaluate("async () => (await import('./padus.js')).summary('poi', {name: 'x'})") is None
        assert not errors, errors
        ctx.close()


def _with_shoal(route):
    """_with_presets plus fx-shoal: a copy of fx-areas marked inferred and gisnav:over-imagery, as the satellite 0-3 ft
    shoal fill is (owner, 2026-12-07: inferred features too busy; gisnav.sdb.style)."""
    import json as _json
    st = route.fetch().json()
    st["metadata"]["gisnav:presets"] = [{"id": "boating", "name": "Boating", "groups": ["base", "areas", "Imagery"]}]
    for lyr in st["layers"]:
        if lyr["id"] == "background":
            lyr["metadata"]["gisnav:group"] = "Imagery"
    i = next(k for k, l in enumerate(st["layers"]) if l["id"] == "fx-areas")
    sh = _json.loads(_json.dumps(st["layers"][i]))
    sh["id"] = "fx-shoal"
    sh["metadata"].update({"gisnav:inferred": True, "gisnav:over-imagery": True})
    sh.setdefault("layout", {})["visibility"] = "none"
    st["layers"].insert(i + 1, sh)
    route.fulfill(body=_json.dumps(st), content_type="application/json")


def test_over_imagery_fill_only_with_imagery_and_above_it(packs, browser):
    """A fill marked gisnav:over-imagery (the satellite shoal tint) draws only while Imagery and Inferred features are
    on, and then above the photo, where other fills go under it."""
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        ctx.route("**/packs/fixture-tiny/styles/*.json", _with_shoal)
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        vis = "(id) => window.gisnav.map.getLayoutProperty(id, 'visibility') || 'visible'"
        ids = "window.gisnav.map.getStyle().layers.map((l) => l.id)"
        page.check("#inferred")
        page.wait_for_timeout(300)
        assert page.evaluate(vis, "fx-shoal") == "none"                       # imagery off: no tint
        page.check("#imagery")
        page.wait_for_function(f"({vis})('fx-shoal') === 'visible'", timeout=10000)
        order = page.evaluate(ids)
        assert order.index("fx-areas") < order.index("background") < order.index("fx-shoal"), order
        page.uncheck("#inferred")
        page.wait_for_function(f"({vis})('fx-shoal') === 'none'", timeout=10000)
        assert not errors, errors
        ctx.close()


SEARCH_INDEX = {"version": 1, "kinds": [["place", "Place"], ["peak", "Peak"], ["sea", "Bay, sound, channel"],
                                        ["aid", "Marker, light"]],
                "names": [["Rock A", 3, -80.27, 25.53], ["Rockchuck Peak", 1, -80.21, 25.59],
                          ["Test Channel", 2, -80.26, 25.56, -80.29, 25.52, -80.21, 25.57],
                          ["Mount Centre", 1, -80.25, 25.55]]}


def test_offline_search_finds_and_shows_names(packs, browser):
    """O2: Find searches the pack's search/names.json on the device (prefix, typo, abbreviation, distance from the
    map centre); a result moves the map and marks the place. A pack without an index says so."""
    import json as _json
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        ctx.route("**/packs/fixture-tiny/search/names.json",
                  lambda route: route.fulfill(body=_json.dumps(SEARCH_INDEX), content_type="application/json"))
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.click("#open-search")
        page.fill("#sr-q", "rokc")                                         # swapped letters: one typo
        page.wait_for_function("document.querySelectorAll('#sr-list button').length === 2")
        rows = page.eval_on_selector_all("#sr-list button", "els => els.map(e => e.innerText)")
        assert rows[0].startswith("Rockchuck Peak"), rows                 # equal match: peaks rank before markers
        assert rows[1].startswith("Rock A") and "Marker, light" in rows[1] and " nm " in rows[1], rows
        page.fill("#sr-q", "mt centre")                                    # abbreviation
        page.wait_for_function("document.querySelector('#sr-list button') && "
                               "document.querySelector('#sr-list button').innerText.startsWith('Mount Centre')")
        assert "4 names in this pack" in page.locator("#sr-note").inner_text()
        page.fill("#sr-q", "channel")
        page.wait_for_function("document.querySelector('#sr-list button') && "
                               "document.querySelector('#sr-list button').innerText.startsWith('Test Channel')")
        page.locator("#sr-q").press("Enter")                               # Enter opens the first result
        assert page.locator("#search").is_hidden()
        b = page.evaluate("window.gisnav.map.getBounds().toArray()")
        assert b[0][0] <= -80.29 and b[1][0] >= -80.21 and b[0][1] <= 25.52 and b[1][1] >= 25.57, b
        assert page.locator(".maplibregl-marker").count() >= 1
        page.click("#open-search")
        page.fill("#sr-q", "zzzz")
        page.wait_for_function("document.querySelector('#sr-list').innerText.includes('No match')")
        assert not errors, errors
        ctx.close()
        # The committed fixture pack has no index: a message, not an error.
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        page = ctx.new_page()
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.click("#open-search")
        page.wait_for_function("document.querySelector('#sr-note').innerText.includes('no search index')")
        ctx.close()


def test_route_planner_follows_trails_and_matches_scipy(packs, browser, tmp_path):
    """O5 option A: Route mode snaps taps to routing/trails.json and fills each leg with the cheapest path. The leg
    length equals scipy's Dijkstra on the same graph; points on networks that do not connect give a straight dashed
    leg; undo, reload persistence, save as track and GPX work; a pack without the file says so."""
    import json as _json

    # graph and scipy's answer from tests/test_routing.py (kept current by test_viewer_fixture_is_current)
    fx = _json.loads((Path(__file__).parent / "fixtures" / "routing-synthetic.json").read_text(encoding="utf-8"))
    g, want = fx["graph"], fx["scipy_length_m"]
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700}, accept_downloads=True)
        ctx.route("**/packs/fixture-tiny/routing/trails.json",
                  lambda route: route.fulfill(body=_json.dumps(g), content_type="application/json"))
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.evaluate("window.gisnav.map.jumpTo({center: [-80.28, 25.54], zoom: 14})")   # tap point clear of the panel
        page.click("#route")
        page.wait_for_function("window.gisnav.plan._state.graph")
        assert page.locator("#plan").is_visible()
        # first point by a real tap on the map (the click handler must add a point, not open a popup)
        xy = page.evaluate("(() => { const p = window.gisnav.map.project([-80.28, 25.54]); return [p.x, p.y]; })()")
        page.mouse.click(xy[0], xy[1])
        page.wait_for_function("window.gisnav.plan._state.pts.length === 1")
        assert page.locator("#inspect").is_hidden()
        page.evaluate("window.gisnav.plan.add(-80.255, 25.55)")
        got = page.evaluate("window.gisnav.plan.totals()")
        assert abs(got["dist_m"] - want) < 1.5, (got, want)
        assert got["off_m"] == 0
        assert got["up_m"] > 0
        stats = page.locator("#pl-stats").inner_text()
        assert " mi " in stats and "up " in stats and "2 points" in stats, stats
        legs = page.locator("#pl-legs").inner_text()
        assert "Bravo Trail" in legs and "Delta Trail" in legs, legs
        # a point on the Foxtrot network: no connection -> straight dashed leg and a note
        page.evaluate("window.gisnav.plan.add(-80.225, 25.58)")
        assert "do not connect" in page.locator("#pl-note").inner_text()
        assert page.evaluate("window.gisnav.plan._state.legs[1].offTrail") is True
        page.click("#pl-undo")
        assert page.evaluate("window.gisnav.plan._state.pts.length") == 2
        # GPX export
        with page.expect_download() as dl:
            page.click("#pl-gpx")
        text = Path(dl.value.path()).read_text(encoding="utf-8")
        assert text.count("<trkpt") >= 4 and "<ele>" in text
        # save as track -> listed with the planned distance
        page.click("#pl-save")
        page.wait_for_function("document.querySelector('#status').innerText.includes('Saved')")
        open_tracks(page)
        page.wait_for_function("document.querySelector('#tr-list').innerText.includes('planned route')")
        assert re.search(r"planned route · \d+\.\d\d mi", page.locator("#tr-list").inner_text())   # a land route: miles
        page.click("#close-routes")
        # reload: the plan comes back when Route is opened again
        page.reload()
        wait_ready(page)
        page.click("#route")
        page.wait_for_function("window.gisnav.plan._state.pts.length === 2")
        again = page.evaluate("window.gisnav.plan.totals()")
        assert abs(again["dist_m"] - got["dist_m"]) < 0.01
        # the route line draws above every fill, line and the imagery of the pack and below hazards, aids and labels
        # (0003); only the numbered points sit on top. Owner, 2026-12-04 (east Andros): with Imagery on, a covering
        # fill of order 1100 (marine-overscale) sits under the photo, and the route went under the imagery with it.
        for imagery in (True, False):
            page.evaluate(f"window.gisnav.setImagery && window.gisnav.setImagery({str(imagery).lower()})")
            order = page.evaluate("""() => window.gisnav.map.getStyle().layers.map((l) => [l.id,
                (l.metadata || {})['gisnav:order'] ?? null, l.type])""")
            ids = [i for i, _, _ in order]
            pack = [(i, o, ty) for i, (lid, o, ty) in enumerate(order) if o is not None and not lid.startswith("gisnav-")]
            below = [i for i, o, ty in pack if o < 900 or ty == "raster"]
            band = [i for i, o, ty in pack if o >= 900 and i > max(below)]
            line = ids.index("gisnav-plan-line")
            assert max(below) < line < min(band) < ids.index("gisnav-plan-pts"), (imagery, order)
            assert max(below) < ids.index("gisnav-track-line") < min(band), (imagery, order)
        # the Bahamas stack with Imagery on (test packs carry no photo): covering fills, overscale (1100) among them,
        # the photo, the pack's lines, then labels; routes and tracks go under the first label above the lines
        got_band = page.evaluate("""async () => {
            const t = await import('./tracks.js');
            const L = [['background', 0, 'background'], ['marine-depare', 100, 'fill'], ['marine-overscale', 1100, 'fill'],
                       ['imagery', 200, 'raster'], ['channels-owner', 850, 'line'], ['gisnav-plan-line', null, 'line'],
                       ['marine-soundg', 1000, 'symbol'], ['land-place', 1200, 'symbol']]
              .map(([id, o, type]) => ({ id, type, metadata: o === null ? {} : { 'gisnav:order': o } }));
            return t.labelBand({ getStyle: () => ({ layers: L }) })?.id; }""")
        assert got_band == "marine-soundg", got_band
        page.screenshot(path=str(paths.DATA / "work" / "viewer-check-route.png"))
        assert not errors, errors
        ctx.close()
        # the committed fixture pack has no routing file: a note, straight legs, no error
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.click("#route")
        page.wait_for_function("document.querySelector('#pl-note').innerText.includes('no route network')")
        page.evaluate("window.gisnav.plan.add(-80.28, 25.54)")
        page.evaluate("window.gisnav.plan.add(-80.27, 25.55)")
        assert page.evaluate("window.gisnav.plan._state.legs[0].offTrail") is True
        assert not [e for e in errors if "404" not in e], errors
        ctx.close()


def test_route_planner_water_mode(browser, tmp_path):
    """0027 step 6: a pack with routing/depth.pmtiles offers Land / Water. Water legs keep to water charted at least as
    deep as the slider; with no such passage the least-shallow route is drawn with a red stretch; the slider re-routes;
    mode and slider persist per pack; a pack without the file shows no switch."""
    root, pack = _water_pack(tmp_path)
    _add_tides(pack, int(time.time() * 1000))
    A, B, C = (-80.265, 25.535), (-80.235, 25.535), (-80.24, 25.56)     # B -> C ends inside the 3 ft shoal
    app = serve.create_app(packs_dir=root)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.click("#route")
        assert page.locator("#pl-modes").is_visible()
        page.click("#pl-water")
        assert page.locator("#pl-depth-l").is_visible()
        for p in (A, B, C):
            page.evaluate("([x, y]) => window.gisnav.plan.add(x, y)", list(p))
        st = page.evaluate("window.gisnav.plan._state")
        assert st["mode"] == "water" and st["dft"] == 4 and len(st["legs"]) == 2
        l0, l1 = st["legs"]
        assert not l0.get("noRoute") and l0["shallow_m"] == 0 and l0["shoalest_ft"] == 12
        assert {p["kind"] for p in l0["pieces"]} <= {"deep", "off"}
        assert l1["shallow_m"] > 100 and any(p["kind"] == "shoal" for p in l1["pieces"]) and l1["shoalest_ft"] == 3
        note = page.locator("#pl-note").inner_text()
        assert "shallower than 4 ft (red)" in note and "satellite" not in note, note
        assert page.locator("#pl-stats").inner_text().endswith("shallowest 3 ft charted")
        assert " nm (" in page.locator("#pl-stats").inner_text()
        page.click("#pl-save")                                               # a water route is listed in nautical miles
        page.wait_for_function("document.querySelector('#status').innerText.includes('Saved')")
        page.click("#tab-tracks")
        page.wait_for_function("/planned route · \\d+\\.\\d\\d nm/.test(document.querySelector('#tr-list').innerText)")
        page.click("#tab-plan")
        page.wait_for_function("document.querySelector('#pl-tide').textContent.length > 0")
        tide = page.locator("#pl-tide").inner_text()                         # 0027 item 5: tide now, first point
        assert tide.startswith("Tide now ") and "ft above MLLW" in tide and "Alpha Marina" in tide, tide
        assert l0["zoc_m"] > 0.9 * l0["dist_m"] - 600 and "survey zone C, D or U" in page.locator("#pl-note").inner_text()
        # slider to 16 ft (release): every leg re-routed, the 12 ft basin is now red too
        page.evaluate("""() => { const s = document.querySelector('#pl-depth'); s.value = '16';
                                  s.dispatchEvent(new Event('change')); }""")
        page.wait_for_function("window.gisnav.plan._state.dft === 16 && !window.gisnav.plan._state.busy")
        st = page.evaluate("window.gisnav.plan._state")
        assert st["legs"][0]["shallow_m"] > 0 and page.locator("#pl-depth-v").inner_text() == "16 ft"
        # mode and slider persist across a reload; the plan is restored in water mode
        page.reload()
        wait_ready(page)
        page.click("#route")
        page.wait_for_function("window.gisnav.plan._state.legs.length === 2")
        st = page.evaluate("window.gisnav.plan._state")
        assert st["mode"] == "water" and st["dft"] == 16
        # land mode: no trail network in this pack, straight legs
        page.click("#pl-land")
        page.wait_for_function("!window.gisnav.plan._state.busy && window.gisnav.plan._state.legs.length === 2")
        assert page.evaluate("window.gisnav.plan._state.legs[0].offTrail") is True
        assert page.locator("#pl-depth-l").is_hidden()
        assert page.locator("#pl-tide").inner_text() == ""
        assert not page.evaluate("!!window.gisnav.map.getLayer('gisnav-plan-tint')")
        assert not [e for e in errors if "404" not in e], errors
        ctx.close()
        # the committed fixture pack (no depth raster): no switch
    app = serve.create_app(packs_dir=FIXTURE)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        page = ctx.new_page()
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.click("#route")
        assert page.locator("#pl-modes").is_hidden()
        ctx.close()


def _water_pack(tmp_path, basin_m=3.6, shoal_m=0.9, version=None):
    """The fixture pack with a synthetic depth raster (routing/depth.pmtiles): a basin of basin_m (12 ft) around
    (-80.25, 25.55), its NE quadrant a shoal of shoal_m (3 ft), survey zone C. Called again on the same tmp_path it
    rebuilds the raster in place and sets pack_version (an update installed in place). Returns (packs root, pack)."""
    import json as _json

    gpd = pytest.importorskip("geopandas", reason="pipeline library (builds the test chart); not in the CI viewer job")
    pyogrio = pytest.importorskip("pyogrio")
    from shapely.geometry import box as _box

    from gisnav import manifest as _manifest
    from gisnav import waterroute as W
    root = tmp_path / "packs"
    pack = root / "fixture-tiny"
    if not root.exists():
        shutil.copytree(FIXTURE, root)
    lon0, lat0, d = -80.25, 25.55, 0.02
    cov = _box(lon0 - d, lat0 - d, lon0 + d, lat0 + d)
    shoal = _box(lon0, lat0, lon0 + d, lat0 + d)
    g = tmp_path / "full.gpkg"
    g.unlink(missing_ok=True)
    pyogrio.write_dataframe(gpd.GeoDataFrame({"band": [5]}, geometry=[cov], crs=4326), g, layer="m_covr")
    pyogrio.write_dataframe(gpd.GeoDataFrame({"drval1_m": [basin_m, shoal_m]}, geometry=[cov.difference(shoal), shoal],
                                             crs=4326), g, layer="depare")
    pyogrio.write_dataframe(gpd.GeoDataFrame({"catzoc": [4]}, geometry=[cov], crs=4326), g, layer="m_qual")  # zone C
    (pack / "routing").mkdir(exist_ok=True)
    f = pack / W.PACK_PATH
    f.unlink(missing_ok=True)
    W.build(g, list(cov.bounds), f, log=lambda *_: None)
    m = _json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    m["format_version"] = max(m["format_version"], "0.2.1")
    m["routing"] = {**m.get("routing", {}),
                    "depth": {"file": W.PACK_PATH, "format": W.FORMAT, "fine_zoom": 14, "coarse_zoom": 11,
                              "sounding_datum": {"MLLW": 1}, "cells_not_mllw": []}}
    m["files"] = [x for x in m["files"] if x["path"] != W.PACK_PATH]
    m["files"].append({"path": W.PACK_PATH, "size_bytes": f.stat().st_size, "sha256": _manifest.sha256(f)})
    m["total_bytes"] = sum(x["size_bytes"] for x in m["files"])
    if version:
        m["pack_version"] = version
    _manifest.validate(m)
    (pack / "manifest.json").write_text(_json.dumps(m, indent=2), encoding="utf-8")
    return root, pack


def test_channelnet_pilot_switch_overlay_and_router_plane(browser, tmp_path):
    """Decision 0055, PILOT LIVE 2026-12-07: a pack without routing.channelnet shows no switch; with it the switch
    "Channels traced from imagery (pilot)" is on by default, the overlay holds the pieces (classes A and C here) and
    the router reads connectors plane 1 (plan cnet); off hides the overlay, stops plane 1 and is kept per pack."""
    import json as _json

    pytest.importorskip("numpy", reason="pipeline library (channel tracer); not in the CI viewer job")
    from gisnav import channelnet as CN
    from gisnav import manifest as _manifest
    root, pack = _water_pack(tmp_path)
    app = serve.create_app(packs_dir=root)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.wait_for_function("window.gisnav.state.manifest && window.gisnav.state.manifest.routing")
        assert page.evaluate("document.getElementById('channelnet-row').hidden") is True
        assert not page.locator("#channelnet-row").is_visible()                 # [hidden] wins over label.switch
        feats = [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-80.26, 25.54], [-80.24, 25.545]]},
                  "properties": {"cls": "A", "strict_dm": 31, "feat_dm": 31, "line_dm": 34, "km": 2.0, "backed": ["laser"],
                                 "laser_n": 4, "ais": 0}},
                 {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-80.25, 25.555], [-80.24, 25.56]]},
                  "properties": {"cls": "C", "strict_dm": 0, "feat_dm": 16, "line_dm": 0, "km": 1.1, "backed": []}}]
        f = pack / CN.OVERLAY_PATH
        f.write_text(_json.dumps(CN.overlay(feats, (-80.3, 25.5, -80.2, 25.6))), encoding="utf-8")
        m = _json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
        m["routing"]["channelnet"] = {"file": CN.OVERLAY_PATH, "format": CN.FORMAT_OVERLAY, "pilot": True,
                                      "bbox": [-80.3, 25.5, -80.2, 25.6], "router_plane": False}
        m["files"].append({"path": CN.OVERLAY_PATH, "size_bytes": f.stat().st_size, "sha256": _manifest.sha256(f)})
        m["total_bytes"] = sum(x["size_bytes"] for x in m["files"])
        m["pack_version"] = "9.9.9"
        _manifest.validate(m)
        (pack / "manifest.json").write_text(_json.dumps(m, indent=2), encoding="utf-8")
        page.reload()
        wait_ready(page)
        page.wait_for_function("window.gisnav.channelnet._state.data && window.gisnav.map.getLayer('gisnav-channelnet-ab')")
        st = page.evaluate("""() => ({ row: document.getElementById('channelnet-row').hidden,
            on: document.getElementById('channelnet').checked, n: window.gisnav.channelnet._state.data.features.length,
            vis: window.gisnav.map.getLayoutProperty('gisnav-channelnet-ab', 'visibility'),
            visc: window.gisnav.map.getLayoutProperty('gisnav-channelnet-c', 'visibility'),
            cnet: window.gisnav.plan._state.cnet,
            card: window.gisnav.channelnet.describe(window.gisnav.channelnet._state.data.features[0].properties),
            cardc: window.gisnav.channelnet.describe(window.gisnav.channelnet._state.data.features[1].properties) })""")
        assert st["row"] is False and st["on"] is True and st["n"] == 2 and st["cnet"] is True, st
        assert st["vis"] == "visible" and st["visc"] == "visible", st
        assert "class A" in st["card"] and "10 ft or more" in st["card"] and "ICESat-2 laser depths" in st["card"], st
        assert "class C" in st["cardc"] and "about 5 ft" in st["cardc"] and "not routed" in st["cardc"], st
        assert page.locator("#channelnet-row").is_visible()
        page.uncheck("#channelnet")
        page.wait_for_function("window.gisnav.plan._state.cnet === false")
        assert page.evaluate("window.gisnav.map.getLayoutProperty('gisnav-channelnet-ab', 'visibility')") == "none"
        page.reload()
        wait_ready(page)
        page.wait_for_function("window.gisnav.state.manifest && window.gisnav.state.manifest.routing.channelnet")
        page.wait_for_function("window.gisnav.channelnet._state.packId === 'fixture-tiny'")
        assert page.evaluate("document.getElementById('channelnet').checked") is False
        assert page.evaluate("window.gisnav.plan._state.cnet") is False
        assert errors == [], errors
        ctx.close()


def test_route_planner_after_pack_update_failed_reroute_and_no_passage(browser, tmp_path):
    """Fable app critique 2026-12-05 (pg-run #92), findings 1, 3 and 8.
    1: a pack updated in place (same id, new raster: 12 ft -> 2 ft) is routed and read on its new depths at once,
       from the saved taps, without a restart.
    3: a re-route that fails (depth reads throw, the B11 kind) removes the old route and says so; nothing unhandled.
    8: a leg with no passage gives a 'No passage on leg N' headline, is left out of the distance, blocks Save / GPX."""
    root, pack = _water_pack(tmp_path)
    A, B = (-80.265, 25.535), (-80.235, 25.535)
    app = serve.create_app(packs_dir=root)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.click("#route")
        page.click("#pl-water")
        for p in (A, B):
            page.evaluate("([x, y]) => window.gisnav.plan.add(x, y)", list(p))
        st = page.evaluate("window.gisnav.plan._state")
        assert len(st["legs"]) == 1 and st["legs"][0]["shoalest_ft"] == 12
        assert page.evaluate("([x, y]) => window.gisnav.plan.depthAt(x, y).then((c) => c.v)", list(A)) == 37
        # 1: the same pack, rebuilt at 2 ft and reloaded as the app does after an install
        _water_pack(tmp_path, basin_m=0.6, shoal_m=0.6, version="0.0.2")
        page.evaluate("window.gisnav.loadPack('server', 'fixture-tiny', false)")
        page.wait_for_function("""(() => { const s = window.gisnav.plan._state;
            return !s.busy && s.legs.length === 1 && s.legs[0].shoalest_ft <= 2; })()""", timeout=20000)
        assert page.evaluate("([x, y]) => window.gisnav.plan.depthAt(x, y).then((c) => c.v)", list(A)) < 10
        assert page.evaluate("window.gisnav.plan._state.legs[0].shallow_m") > 100
        assert "shallower than 4 ft (red)" in page.locator("#pl-note").inner_text()
        # 8: a tap well outside the chart: no passage
        page.evaluate("([x, y]) => window.gisnav.plan.add(x, y)", [-80.10, 25.62])
        st = page.evaluate("window.gisnav.plan._state")
        assert len(st["legs"]) == 2 and st["legs"][1]["noRoute"]
        head = page.locator("#pl-stats").inner_text()
        assert head.startswith("No passage on leg 2"), head
        assert page.evaluate("window.gisnav.plan.totals().dist_m") == pytest.approx(st["legs"][0]["dist_m"])
        assert page.is_disabled("#pl-save") and page.is_disabled("#pl-gpx")
        assert page.evaluate("window.gisnav.map.getSource('gisnav-plan').serialize().data.features"
                             ".some((f) => f.properties.none === true)")
        page.click("#pl-undo")
        assert page.is_enabled("#pl-save")
        # 3: reads fail from now on; the slider moves to 16 ft
        page.evaluate("""() => { const d = window.gisnav.plan._state.depth; d.c.clear();
            d.get = async () => { throw new DOMException('test read failure', 'NotReadableError'); }; }""")
        page.evaluate("""() => { const s = document.querySelector('#pl-depth'); s.value = '16';
                                  s.dispatchEvent(new Event('change')); }""")
        page.wait_for_function("window.gisnav.plan._state.dft === 16 && !window.gisnav.plan._state.busy")
        st = page.evaluate("window.gisnav.plan._state")
        assert st["legs"] == [] and len(st["pts"]) == 2 and "test read failure" in st["failed"]
        head = page.locator("#pl-stats").inner_text()
        assert head.startswith("Route not recalculated: test read failure"), head
        assert "removed" in page.locator("#pl-note").inner_text()
        assert page.is_disabled("#pl-save")
        assert not page.evaluate("window.gisnav.map.getSource('gisnav-plan').serialize().data.features"
                                 ".some((f) => f.geometry.type === 'LineString')")
        # reads work again: the next change routes every leg again
        page.evaluate("() => { const s = window.gisnav.plan._state; s.depth = null; }")
        page.evaluate("""() => { const s = document.querySelector('#pl-depth'); s.value = '5';
                                  s.dispatchEvent(new Event('change')); }""")
        page.wait_for_function("!window.gisnav.plan._state.busy && window.gisnav.plan._state.legs.length === 1")
        assert page.evaluate("window.gisnav.plan._state.failed") is None
        assert not [e for e in errors if "404" not in e], errors
        ctx.close()


FAKE_GEO = """window.__geo = { ok: null, err: null };
const fake = { watchPosition(ok, err) { window.__geo.ok = ok; window.__geo.err = err; return 1; },
               clearWatch() {}, getCurrentPosition() {} };
Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => fake, configurable: true });"""


def test_position_marker_shows_an_old_or_lost_fix(packs, browser):
    """Fable app critique findings 2 and 19: after 10 s without a fix, at once on a GPS error and on return to the
    foreground, the dot is drawn hollow grey and 'Last fix m:ss ago' shows on the map (and in the Menu); a new fix
    clears it. A stopped phone's NaN heading never prints 'NaN'."""
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        ctx.add_init_script(FAKE_GEO)
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.evaluate("window.gisnav.startGps()")
        page.wait_for_function("!!window.__geo.ok")
        fix = """(h) => window.__geo.ok({ coords: { latitude: 25.53, longitude: -80.27, accuracy: 6, speed: 0,
                                                    heading: h }, timestamp: Date.now() })"""
        stale = "document.querySelector('.own').classList.contains('stale')"
        page.evaluate(fix, None)
        page.evaluate("(h) => window.__geo.ok({ coords: { latitude: 25.53, longitude: -80.27, accuracy: 6, speed: 0, "
                      "heading: NaN }, timestamp: Date.now() })")
        assert not page.evaluate(stale) and page.is_hidden("#fixage")
        assert "NaN" not in page.locator("#posinfo").text_content()
        page.evaluate(fix, 112)
        assert "COG 112°T" in page.locator("#posinfo").text_content()
        # 11 s later, no fix. Drawn and read in one evaluate: the app's 1 s ticker redraws with the real clock (fresh
        # fix, not stale), so on a loaded machine it can fire between separate Playwright calls.
        got = page.evaluate("""() => {
            const ret = window.gisnav.drawFixAge(Date.now() + 11000), fa = document.querySelector('#fixage');
            return { ret, stale: document.querySelector('.own').classList.contains('stale'),
                     shown: fa.checkVisibility(), text: fa.innerText,
                     pos: document.querySelector('#posinfo').textContent,
                     dot: getComputedStyle(document.querySelector('.own .dot')).backgroundColor };
        }""")
        assert got["ret"] is True and got["stale"] and got["shown"], got
        assert got["text"] == "Last fix 0:11 ago", got
        assert "Last fix 0:11 ago" in got["pos"], got
        assert got["dot"] == "rgb(255, 255, 255)", got                         # hollow, not the live blue
        page.evaluate(fix, 112)
        assert not page.evaluate(stale) and page.is_hidden("#fixage")
        # an error: at once
        page.evaluate("window.__geo.err({ code: 3, message: 'Timeout expired' })")
        assert page.evaluate(stale) and page.locator("#fixage").inner_text().startswith("GPS lost · Last fix 0:0")
        page.evaluate(fix, 112)
        assert not page.evaluate(stale)
        # back to the foreground: at once, until the next fix
        page.evaluate("""() => { Object.defineProperty(document, 'visibilityState', { get: () => 'visible',
                                                                                   configurable: true });
                                  document.dispatchEvent(new Event('visibilitychange')); }""")
        assert page.evaluate(stale) and page.is_visible("#fixage")
        page.evaluate(fix, 112)
        assert not page.evaluate(stale) and page.is_hidden("#fixage")
        # review #147 finding 2: a fix stamped 5 min ago (a phone's last known position on resume) draws stale with
        # the 'Last fix' label, its speed and course are not shown as live, and it does not clear 'GPS lost'
        old = ("(a) => window.__geo.ok({ coords: { latitude: 25.53, longitude: -80.27, accuracy: 6, speed: 3, "
               "heading: 90 }, timestamp: Date.now() - a })")
        page.evaluate(old, 300000)
        got = page.evaluate("() => ({ stale: " + stale + ", fa: document.querySelector('#fixage').innerText, "
                            "pos: document.querySelector('#posinfo').textContent })")
        assert got["stale"] and got["fa"].startswith("Last fix 5:0"), got
        assert "mph" not in got["pos"] and " kn" not in got["pos"] and "COG" not in got["pos"], got
        assert "Last fix 5:0" in got["pos"], got
        page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
        page.evaluate(old, 300000)
        assert page.evaluate(stale) and page.locator("#fixage").inner_text().startswith("GPS lost · Last fix 5:0")
        page.evaluate(fix, 112)                                                # a fresh fix clears it
        assert not page.evaluate(stale) and page.is_hidden("#fixage")
        # clock skew: a stamp a minute ahead is not trusted (arrival time used), a stamp 3 s ahead counts as now
        assert page.evaluate("window.gisnav.fixTime(1e6 + 60000, 1e6)") == 1e6
        assert page.evaluate("window.gisnav.fixTime(1e6 + 3000, 1e6)") == 1e6
        assert page.evaluate("window.gisnav.fixTime(1e6 - 300000, 1e6)") == 1e6 - 300000
        assert page.evaluate("window.gisnav.fixTime(undefined, 1e6)") == 1e6
        page.evaluate(old, -60000)
        assert not page.evaluate(stale) and "COG 090°T" in page.locator("#posinfo").text_content()
        if not page.is_visible("#panel"):
            page.click("#panel-toggle")
        page.click("#gps")                                                     # GPS off: no marker, no age
        assert page.is_hidden("#fixage") and page.locator(".own").count() == 0
        assert not [e for e in errors if "404" not in e], errors
        ctx.close()


def _tide_pack(tmp_path, now_ms):
    root = tmp_path / "packs"
    shutil.copytree(FIXTURE, root)
    return root, _add_tides(root / "fixture-tiny", now_ms)


def _add_tides(pack, now_ms):
    """Adds a synthetic routing/tides.json to a pack: station Alpha at the test position, Bravo 40 km away; highs of
    0.9 m and lows of 0.1 m every 372-373 min from 10 h before now, window yesterday..tomorrow (UTC)."""
    import datetime as _dt
    import json as _json

    from gisnav import manifest as _manifest
    from gisnav import tides as TD
    t0 = now_ms // 60000 - 600
    day = _dt.datetime.fromtimestamp(now_ms / 1000, _dt.timezone.utc).date()
    st = lambda i, n, lon, lat: {"id": i, "name": n, "lon": lon, "lat": lat, "kind": "S", "ref": "R", "t0": t0,
                                 "dt": [372 + k % 2 for k in range(11)], "h": [900, 100] * 6, "first": "H"}
    table = {"format": TD.FORMAT, "datum": "MLLW", "time": "minutes since 1970-01-01 UTC", "height": "mm",
             "window": [str(day - _dt.timedelta(days=1)), str(day + _dt.timedelta(days=1))], "source": "test",
             "retrieved": str(day), "stations": [st("A1", "Alpha Marina", -80.271, 25.531),
                                                 st("B2", "Bravo", -79.9, 25.6)]}
    (pack / "routing").mkdir(exist_ok=True)
    f = pack / TD.PACK_PATH
    f.write_text(_json.dumps(table), encoding="utf-8")
    m = _json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    m["format_version"] = "0.2.2"
    m.setdefault("routing", {})["tides"] = {"file": TD.PACK_PATH, "format": TD.FORMAT, "datum": "MLLW",
                                            "window": table["window"], "stations": 2, "retrieved": table["retrieved"]}
    m["files"].append({"path": TD.PACK_PATH, "size_bytes": f.stat().st_size, "sha256": _manifest.sha256(f)})
    m["total_bytes"] = sum(x["size_bytes"] for x in m["files"])
    _manifest.validate(m)
    (pack / "manifest.json").write_text(_json.dumps(m, indent=2), encoding="utf-8")
    return table


def _tide_at(table, i, t_ms):
    import math
    from gisnav import tides as TD
    ex = TD.decode_station(table["stations"][i])
    m = t_ms / 60000
    k = max(j for j, e in enumerate(ex) if e[0] <= m)
    (t1, h1, _), (t2, h2, y2) = ex[k], ex[k + 1]
    h = h1 + (h2 - h1) * (1 - math.cos(math.pi * (m - t1) / (t2 - t1))) / 2
    return round(h) / 1000, "rising" if y2 == "H" else "falling"


def test_tracks_record_tide_samples_and_gpx(browser, tmp_path):
    """0027 step 5: a logged track carries tide samples at its start, every 10 min and its end (nearest station,
    cosine height, trend); the list shows them in feet; GPX carries them in a gisnav extension; a saved route gets one
    sample at departure; outside the table's window the track says it has no tide."""
    import xml.etree.ElementTree as ET
    root, table = _tide_pack(tmp_path, int(time.time() * 1000))
    app = serve.create_app(packs_dir=root)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 1000, "height": 700}, permissions=["geolocation"],
                                  geolocation={"latitude": 25.53, "longitude": -80.27, "accuracy": 5},
                                  accept_downloads=True)
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.click("#rec")
        page.wait_for_function("window.gisnav.tracks._state.pts.length === 1", timeout=10000)
        page.evaluate("navigator.geolocation.clearWatch(window.gisnav.pos.watch)")
        feed(page, [[60 * k, 10 * k, 0, 5] for k in range(1, 26)])          # 25 min, a point a minute
        assert page.evaluate(TRACK_STATE)["n"] == 26
        page.click("#rec")
        page.wait_for_function("window.gisnav.tracks._state.active === null")
        rec = page.evaluate("window.gisnav.tracks.listTracks().then((t) => t[0])")
        ss = rec["tide"]["samples"]
        t0 = rec["start"]
        assert [round((s["t"] - t0) / 1000) for s in ss] == [0, 600, 1200, 1500], ss
        for s in ss:
            h, trend = _tide_at(table, 0, s["t"])
            assert s["station"] == "A1" and s["name"] == "Alpha Marina" and s["distance_m"] < 200
            assert abs(s["h_m"] - h) < 0.0011 and s["trend"] == trend, (s, h, trend)
        assert not rec["tide"].get("outside")
        open_tracks(page)
        row = page.locator("#tr-list li[data-track]").first
        row.wait_for()
        txt = row.locator("[data-tide]").inner_text()
        assert txt.startswith("Tide above MLLW: start") and " ft " in txt and "Alpha Marina" in txt and "end" in txt, txt
        with page.expect_download() as dl:
            row.locator('[data-act="gpx"]').click()
        path = tmp_path / dl.value.suggested_filename
        dl.value.save_as(path)
        ns = {"g": "http://www.topografix.com/GPX/1/1", "x": "urn:gisnav:gpx:1"}
        gx = ET.parse(path).getroot()
        smp = gx.findall("g:trk/g:extensions/x:tide/x:sample", ns)
        assert len(smp) == 4 and gx.find("g:trk/g:extensions/x:tide", ns).get("datum") == "MLLW"
        assert float(smp[0].get("height_m")) == ss[0]["h_m"] and smp[0].get("station") == "A1"
        assert abs(float(smp[0].get("height_ft")) - ss[0]["h_m"] / 0.3048) < 0.06
        assert [c.tag.split("}")[1] for c in gx.find("g:trk", ns)][:3] == ["name", "extensions", "trkseg"]
        # a planned route saved as a track: one sample at departure (when saved), at its first point
        r = page.evaluate("""async () => { const r = await window.gisnav.tracks.saveRoute('Plan',
                                 [[-79.9, 25.6], [-79.95, 25.6]], 5000); return r; }""")
        assert len(r["tide"]["samples"]) == 1 and r["tide"]["samples"][0]["t"] == r["start"]
        assert r["tide"]["samples"][0]["station"] == "B2"
        # outside the window: no sample, and the track says so
        out = page.evaluate("""(tb) => { const td = new window.gisnav.tides.Tides(tb); const rec = {};
            const T = window.gisnav.tracks;
            T.addTide(rec, td, { lon: -80.27, lat: 25.53, t: Date.parse('2032-06-01T00:00:00Z') });
            return rec.tide; }""", table)
        assert out == {"datum": "MLLW", "samples": [], "outside": True}
        assert not errors, errors
        ctx.close()


def test_compass_rose_north_up(packs, browser):
    """Owner, 2026-12-04: a compass rose on the map; the map stays north-up, the needle shows where the phone points.
    iOS path (permission tap, webkitCompassHeading) and Android path (deviceorientationabsolute); the needle is true
    (WMM2025 variation at the map centre), the number magnetic."""
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        ctx.add_init_script("window.__asked = 0; if (window.DeviceOrientationEvent) "
                            "DeviceOrientationEvent.requestPermission = async () => { window.__asked++; return 'granted'; };")
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        rose, attr = page.locator("#compass").bounding_box(), page.locator(".maplibregl-ctrl-attrib").bounding_box()
        # bottom right, above the attribution button (owner's screenshot; the test pack may have no attribution to show)
        assert rose["x"] + rose["width"] >= 390 - 30 and 844 - 160 < rose["y"] + rose["height"] <= 844, rose
        assert attr is None or rose["y"] + rose["height"] <= attr["y"] + 1, (rose, attr)
        assert page.locator("#map").bounding_box()["y"] == 0                    # the map always starts at the top (owner)
        assert page.get_attribute("#compass", "aria-pressed") == "false"
        page.evaluate("window.gisnav.map.jumpTo({center: [-80.2, 25.8], zoom: 9})")   # Miami: variation 7.4 W
        page.click("#compass")
        page.wait_for_function("document.querySelector('#compass').getAttribute('aria-pressed') === 'true'")
        assert page.evaluate("window.__asked") == 1                              # iOS asks from the tap
        page.evaluate("""() => { for (let i = 0; i < 60; i++) { const e = new Event('deviceorientationabsolute');
            Object.defineProperty(e, 'absolute', {value: true}); Object.defineProperty(e, 'alpha', {value: 249});
            window.dispatchEvent(e); } }""")
        page.wait_for_function("document.querySelector('#compass .hdg').textContent === '111°M'")
        rot = page.get_attribute("#compass .needle", "transform")
        assert abs(float(rot[7:-1]) - (360 - (111 - 7.4))) < 0.3, rot           # red tip at true north as the phone sees it
        assert page.locator("#compass svg text").count() == 0                    # no N anywhere (owner)
        assert "°T" in page.get_attribute("#compass", "title")
        hf = "(a) => window.gisnav.compass.headingFrom(a[0], a[1])"
        assert page.evaluate(hf, [{"webkitCompassHeading": 350}, 90]) == 80     # landscape: the screen's top
        assert page.evaluate(hf, [{"alpha": 10}, 0]) is None                     # relative alpha: no heading
        assert page.evaluate("window.gisnav.compass.declination(40, -100)") is None
        # owner, 2026-12-04: a tap switches the rose between small and large (60 % bigger: "even bigger"); a long press turns it off
        small, b0 = page.locator("#compass svg").bounding_box(), page.locator("#compass").bounding_box()
        page.click("#compass")
        page.wait_for_timeout(300)                                              # the .15 s grow
        big, b1 = page.locator("#compass svg").bounding_box(), page.locator("#compass").bounding_box()
        assert page.evaluate("window.gisnav.compass.BIG") == 1.6
        assert 1.55 <= big["width"] / small["width"] <= 1.65, (small, big)
        assert abs((b1["x"] + b1["width"]) - (b0["x"] + b0["width"])) < 1 and abs((b1["y"] + b1["height"]) - (b0["y"] + b0["height"])) < 1   # grows up and left from the corner
        assert page.get_attribute("#compass", "aria-pressed") == "true"
        page.click("#compass")
        page.wait_for_timeout(300)
        assert abs(page.locator("#compass svg").bounding_box()["width"] - small["width"]) < 0.5
        assert page.get_attribute("#compass", "aria-pressed") == "true"
        b = page.locator("#compass").bounding_box()
        page.mouse.move(b["x"] + b["width"] / 2, b["y"] + 20)
        page.mouse.down()
        page.wait_for_timeout(800)
        page.mouse.up()
        page.wait_for_timeout(100)
        assert page.get_attribute("#compass", "aria-pressed") == "false"         # held: off, and the click swallowed
        assert page.locator("#compass .hdg").inner_text() == ""
        assert "big" not in (page.get_attribute("#compass", "class") or "")
        assert not errors, errors


def test_velocity_tracker_rules(packs, browser):
    """SOG/COG averaging (velocity.js): GPS speed first, mean heading across north, the positions fallback, GPS
    jitter read as stopped, no course under 0.5 kn, nothing once the last fix is 15 s old."""
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        page = browser.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        r = page.evaluate("""async () => {
            const V = await import('./velocity.js');
            const north = (m) => m / 111320, east = (m) => m / (111320 * Math.cos(25.53 * Math.PI / 180));
            const run = (fixes, dtLast = 0) => { const t = V.tracker(); for (const f of fixes) t.add(f);
                return t.get(fixes[fixes.length - 1].t + dtLast); };
            const at = (s, n, e, extra) => ({ t: 1e6 + s * 1000, lat: 25.53 + north(n), lon: -80.27 + east(e), acc: 5,
                spd: null, cog: null, ...extra });
            const out = {};
            // 3 m/s east for 12 s, then 1 m/s: the mean of the last 10 s of GPS speeds
            out.gps = run([...Array(12)].map((_, i) => at(i, 0, 3 * i, { spd: 3, cog: 90 }))
                .concat([at(12, 0, 37, { spd: 1, cog: 90 })]));
            out.north = run([at(0, 0, 0, { spd: 2, cog: 350 }), at(1, 2, 0, { spd: 2, cog: 10 })]);
            out.pos = run([...Array(11)].map((_, i) => at(i, 3 * i, 0)));          // no GPS speed: 30 m north in 10 s
            out.jitter = run([...Array(11)].map((_, i) => at(i, i % 2 ? 3 : -3, i % 3 ? 2 : -2)));
            out.slow = run([at(0, 0, 0, { spd: 0.1, cog: 200 }), at(1, 0, 0, { spd: 0.1, cog: 210 })]);
            out.short = run([at(0, 0, 0), at(3, 30, 0)]);                         // under 5 s of positions
            out.fresh = run([at(0, 0, 0, { spd: 3, cog: 90 })], 15000);
            out.stale = run([at(0, 0, 0, { spd: 3, cog: 90 })], 15001);
            out.text = [V.speedText(5.83, true), V.speedText(5.83, false)];
            return out; }""")
        g = r["gps"]
        # fixes 2..12 are in the last 10 s: ten at 3 m/s and one at 1 m/s
        assert g["src"] == "gps" and abs(g["sog_kn"] - (10 * 3 + 1) / 11 * 1.943844) < 1e-6 and g["cog"] == 90, g
        assert min(r["north"]["cog"], 360 - r["north"]["cog"]) < 1e-6, r["north"]
        p = r["pos"]
        assert p["src"] == "positions" and abs(p["sog_kn"] - 3 * 1.943844) < 0.01, p
        assert min(p["cog"], 360 - p["cog"]) < 0.1, p
        assert r["jitter"]["sog_kn"] == 0 and r["jitter"]["cog"] is None, r["jitter"]
        assert r["slow"]["cog"] is None and r["slow"]["sog_kn"] < 0.5, r["slow"]
        assert r["text"] == ["5.8 kn", "6.7 mph"], r["text"]                 # sea pack; land pack
        assert r["short"] is None
        assert r["fresh"] is not None and r["stale"] is None
        assert not errors, errors


def test_velocity_readout(packs, browser):
    """Plain text at the top right on the Menu button's row: SOG (mph in a land pack, knots in a pack with sea routing)
    and COG in degrees true while the GPS has recent fixes; hidden with no GPS, on a stale fix and after GPS off (the
    GPS button is its only switch)."""
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        for width in (390, 1000):                                            # phone; desktop (Find at the top right)
            ctx = browser.new_context(viewport={"width": width, "height": 700}, permissions=["geolocation"],
                                      geolocation={"latitude": 25.53, "longitude": -80.27, "accuracy": 5})
            page = ctx.new_page()
            errors = watch_console(page)
            page.goto(srv.url + "/?sw=0")
            wait_ready(page)
            assert not page.is_visible("#velocity")                          # GPS off: nothing
            page.evaluate("window.gisnav.startGps()")
            page.wait_for_function("!!window.gisnav.pos.on && window.gisnav.pos.watch != null")
            page.wait_for_timeout(500)
            page.evaluate("navigator.geolocation.clearWatch(window.gisnav.pos.watch)")   # only synthetic fixes now
            page.evaluate("window.gisnav.vel.t.reset()")

            def send(fixes):
                page.evaluate("""(fixes) => { const now = Date.now();
                    for (const [ago, spd, cog] of fixes) { const f = { t: now - ago * 1000, lat: 25.53, lon: -80.27,
                        acc: 5, spd, cog }; for (const fn of window.gisnav.pos.listeners) fn(f); } }""", fixes)

            send([[2, 3, 90], [1, 3, 90], [0, 3, 90]])
            assert page.is_visible("#velocity")
            assert page.evaluate("window.gisnav.compass.declination(25.53, -80.27)") is not None   # variation known here,
            text = page.locator("#velocity").inner_text()                    # and the course still reads true (owner)
            assert text == "6.7 mph · COG 090°T", text                       # the fixture is a land pack
            page.evaluate("window.gisnav.state.manifest.routing = { depth: {} }")           # a pack with sea routing
            send([[0, 3, 90]])
            assert page.locator("#velocity").inner_text() == "5.8 kn · COG 090°T"
            page.evaluate("delete window.gisnav.state.manifest.routing")
            send([[0, 3, 90]])
            v, m = page.locator("#velocity").bounding_box(), page.locator("#panel-toggle").bounding_box()
            assert abs((v["y"] + v["height"] / 2) - (m["y"] + m["height"] / 2)) <= 2, (v, m)   # the Menu row
            assert v["x"] + v["width"] >= width - 100 and v["x"] > m["x"] + m["width"], (v, m, width)
            for other in ("#open-search", "#route"):
                o = page.locator(other).bounding_box()
                assert (v["x"] + v["width"] <= o["x"] or o["x"] + o["width"] <= v["x"]
                        or v["y"] + v["height"] <= o["y"] or o["y"] + o["height"] <= v["y"]), (other, v, o)
            page.evaluate("window.gisnav.vel.t.reset()")
            send([[0, 0.1, None]])                                           # drifting: a speed, no course
            assert page.locator("#velocity").inner_text() == "0.2 mph · COG ---"
            send([[20, 3, 90]])                                              # an old fix (clock went back): stale
            assert not page.is_visible("#velocity")
            send([[0, 3, 90]])
            assert page.is_visible("#velocity")
            if not page.is_visible("#panel"):
                page.click("#panel-toggle")
            assert page.locator("#show-velocity").count() == 0                # no separate switch (owner)
            page.click("#gps")                                               # GPS off: gone
            assert page.get_attribute("#gps", "aria-pressed") == "false"
            assert not page.is_visible("#velocity")
            assert not errors, errors
            ctx.close()
