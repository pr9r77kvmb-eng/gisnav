"""Headless viewer checks (Playwright Chromium; WebKit where installed): renders the fixture pack over HTTPS, no
console errors, no disclaimer text; packs stored on the device (OPFS) render with the server stopped and the network
off, after reload and after close/reopen; import from .tar bundle volumes; a missing pack file shows a message,
never a blank map. No network."""
import os
import re
import shutil
import subprocess
import sys
import threading
import time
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
        assert "not for navigation" not in page.locator("body").inner_text().lower()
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
        # Night palette swaps the style.
        page.click('[data-palette="night"]')
        page.wait_for_function("document.body.classList.contains('night')")
        page.wait_for_timeout(500)
        assert page.evaluate("window.gisnav.map.getPaintProperty('background', 'background-color')") == "#101418"
        # Tap-to-inspect lists attributes.
        page.select_option("#level", "full")
        page.locator('#layers li[data-group="points"] input').check()
        page.wait_for_timeout(300)
        xy = page.evaluate("(() => { const p = window.gisnav.map.project([-80.27, 25.53]); return [p.x, p.y]; })()")
        box = page.locator("#map").bounding_box()
        page.mouse.click(box["x"] + xy[0], box["y"] + xy[1])
        popup = page.locator(".maplibregl-popup-content")
        popup.wait_for(timeout=5000)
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
        page.click("#panel-toggle")
        assert page.locator("#panel").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.screenshot(path=str(SCREENSHOT.with_name("viewer-check-phone.png")))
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


def store_pack_from_server(page, server_url):
    page.click("#open-storage")
    page.fill("#st-server", server_url)
    page.click("#st-list")
    page.locator("#st-remote button").first.click()
    page.wait_for_function("document.querySelector('#st-log').innerText.includes('every file checked')",
                           timeout=30000)
    page.click("#close-storage")


def offline_noise(e):
    return any(s in e for s in ("ERR_INTERNET_DISCONNECTED", "Failed to fetch", "Failed to load resource",
                                "NetworkError", "network connection was lost"))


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
    offline_check(packs, webkit_ctx)


def offline_check(packs, ctx):
    app = serve.create_app(packs_dir=packs)
    page = ctx.new_page()
    errors = watch_console(page)
    warnings = []
    page.on("console", lambda m: warnings.append(m.text) if m.type == "warning" else None)
    with Server(app) as srv:
        page.goto(srv.url + "/?level=full")
        wait_ready(page)
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
        store_pack_from_server(page, srv.url)
        wait_ready(page)
        assert page.evaluate("window.gisnav.state.packWhere") == "device"
        online = rendered(page)
        # Up to date against the server.
        page.click("#open-storage")
        page.locator('#st-packs li[data-pack="fixture-tiny"] [data-act="update"]').click()
        page.wait_for_function("document.querySelector('#st-packs .result').innerText.includes('Up to date')")
        page.click("#close-storage")
        url = page.url
        # A server probe that never answers (captive portal, one bar of signal) must not hold up the stored pack.
        page.route("**/packs", lambda route: None)
        page.reload()
        wait_ready(page, timeout=6000)
        assert page.evaluate("window.gisnav.state.packWhere") == "device"
        page.unroute("**/packs")
    ctx.set_offline(True)
    for label in ("reload", "reopen"):
        if label == "reopen":
            page.close()
            page = ctx.new_page()
            errors += watch_console(page)
            page.goto(url)
        else:
            page.reload()                   # a real reload (goto of the same URL is only a hash change)
        wait_ready(page)
        offline = rendered(page)
        assert page.evaluate("window.gisnav.state.packWhere") == "device", label
        for lid in ("fx-areas", "fx-points", "fx-lines", "fx-labels"):
            assert offline.get(lid), (label, lid, online, offline)
        assert page.locator("#packmsg").is_hidden()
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
    real = [e for e in errors if not offline_noise(e)]
    assert not real, real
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
        page.fill("#st-server", b.url)
        page.click("#st-list")
        page.locator("#st-remote button").first.click()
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
