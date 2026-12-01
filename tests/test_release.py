"""Decision 0031: packs on GitHub Releases with one-tap install in the web viewer.

bundle.json records each member's byte offset; release.build_index writes packs.json (one byte range per pack file);
tools/pack-proxy/worker.js passes release downloads through with CORS; the viewer installs a pack from byte ranges
of the release volumes (checked against the manifest's sha256)."""
import http.server
import json
import mimetypes
import re
import shutil
import tarfile
import threading
from pathlib import Path

import pytest

from gisnav import bundle as B
from gisnav import paths
from gisnav import release as R

FIXTURE = Path(__file__).parent / "fixtures" / "pack-root"
WORKER = paths.REPO / "tools" / "pack-proxy" / "worker.js"
TAG = "data-2026.12"


@pytest.fixture(scope="module")
def dist(tmp_path_factory):
    d = tmp_path_factory.mktemp("dist")
    B.bundle(FIXTURE / "fixture-tiny", d, max_bytes=100_000)         # small volumes: two, like a big pack
    return d


def test_bundle_records_member_offsets(dist):
    b = json.loads(next(dist.glob("*/bundle.json")).read_text(encoding="utf-8"))
    assert len(b["volumes"]) >= 2
    for v in b["volumes"]:
        raw = (next(dist.glob("*/")) / v["name"]).read_bytes()
        names = [e["path"] for e in v["entries"]]
        assert names[0] == "manifest.json" and set(names[1:]) == set(v["files"])
        for e in v["entries"]:
            src = FIXTURE / "fixture-tiny" / e["path"]
            assert raw[e["offset"]:e["offset"] + e["size"]] == src.read_bytes(), e["path"]


def test_release_index_lists_every_file_once(dist, tmp_path):
    idx = R.build_index(TAG, "https://proxy.example.workers.dev/", dist=dist)
    assert idx["proxy"] == "https://proxy.example.workers.dev" and idx["tag"] == TAG
    (p,) = idx["packs"]
    m = json.loads((FIXTURE / "fixture-tiny" / "manifest.json").read_text(encoding="utf-8"))
    assert p["id"] == "fixture-tiny" and p["version"] == m["pack_version"]
    assert set(p["files"]) == {f["path"] for f in m["files"]}
    assert all(v["url"] == f"https://github.com/{R.REPO}/releases/download/{TAG}/{v['name']}" for v in p["volumes"])
    vi, off, size = p["manifest"]
    raw = (next(dist.glob("*/")) / p["volumes"][vi]["name"]).read_bytes()
    import hashlib
    assert hashlib.sha256(raw[off:off + size]).hexdigest() == p["manifest_sha256"]
    out = R.write(idx, dist=tmp_path, viewer_copy=tmp_path / "viewer" / "packs.json")
    assert [o.read_text(encoding="utf-8") for o in out][0] == out[1].read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        R.build_index("v1.0", None, dist=dist)
    with pytest.raises(ValueError):
        R.build_index(TAG, "http://insecure.example", dist=dist)


def test_old_bundle_without_offsets_is_refused(dist, tmp_path):
    old = tmp_path / "old"
    shutil.copytree(dist, old)
    bj = next(old.glob("*/bundle.json"))
    b = json.loads(bj.read_text(encoding="utf-8"))
    for v in b["volumes"]:
        del v["entries"]
    bj.write_text(json.dumps(b), encoding="utf-8")
    with pytest.raises(ValueError, match="re-run"):
        R.build_index(TAG, None, dist=old)


# ---------------------------------------------------------------- the Cloudflare Worker (in Chromium)

pw = pytest.importorskip("playwright.sync_api")

WORKER_PAGE = """<!doctype html><html><body><script type="module">
import * as W from './worker.js';
window.W = W; window.ready = true;
</script></body></html>"""

WORKER_CHECK = """async () => {
  const calls = [];
  const fake = async (url, init) => {
    calls.push([url, init.headers.Range || null, init.redirect]);
    if (url.startsWith('https://github.com/')) {
      return new Response(null, { status: 302, headers: { Location:
        'https://release-assets.githubusercontent.com/github-production-release-asset/1/abc?sig=x' } });
    }
    return new Response('0123456789'.slice(2, 6), { status: 206,
      headers: { 'Content-Range': 'bytes 2-5/10', 'Content-Length': '4', 'Set-Cookie': 'x=1' } });
  };
  const req = (path, init = {}) => new Request('https://proxy.example' + path, init);
  const out = {};
  let r = await window.W.handle(req('/data-2026.12/pack-0.1.0-1of1.tar', { headers: { Range: 'bytes=2-5' } }), fake);
  out.ok = { status: r.status, body: await r.text(), cors: r.headers.get('Access-Control-Allow-Origin'),
             expose: r.headers.get('Access-Control-Expose-Headers'), cr: r.headers.get('Content-Range'),
             cookie: r.headers.get('Set-Cookie'), calls: calls.splice(0) };
  r = await window.W.handle(req('/data-2026.12/x.tar', { method: 'OPTIONS' }), fake);
  out.options = [r.status, r.headers.get('Access-Control-Allow-Headers'), calls.splice(0).length];
  out.badPath = [(await window.W.handle(req('/v1/x.tar'), fake)).status,
                 (await window.W.handle(req('/data-2026.12/x.exe'), fake)).status,
                 (await window.W.handle(req('/data-2026.12/../x.tar'), fake)).status, calls.splice(0).length];
  out.badRange = (await window.W.handle(req('/data-2026.12/x.tar', { headers: { Range: 'bytes=0-1,5-9' } }), fake)).status;
  out.post = (await window.W.handle(req('/data-2026.12/x.tar', { method: 'POST', body: 'x' }), fake)).status;
  const evil = async () => new Response(null, { status: 302, headers: { Location: 'https://evil.example/x' } });
  out.evil = (await window.W.handle(req('/data-2026.12/x.tar'), evil)).status;
  return out;
}"""


def test_worker_proxies_only_release_assets_with_cors():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))

        def handler(route):
            name = route.request.url.split("http://wk.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=WORKER_PAGE, content_type="text/html")
            if name == "worker.js":
                return route.fulfill(status=200, body=WORKER.read_bytes(), content_type="text/javascript")
            route.fulfill(status=404)
        pg.route("http://wk.local/**", handler)
        pg.goto("http://wk.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        out = pg.evaluate(WORKER_CHECK)
        br.close()
    assert errors == []
    ok = out["ok"]
    assert ok["status"] == 206 and ok["body"] == "2345" and ok["cors"] == "*" and ok["cr"] == "bytes 2-5/10"
    assert "Content-Range" in ok["expose"] and ok["cookie"] is None
    assert ok["calls"] == [
        [f"https://github.com/{R.REPO}/releases/download/data-2026.12/pack-0.1.0-1of1.tar", "bytes=2-5", "manual"],
        ["https://release-assets.githubusercontent.com/github-production-release-asset/1/abc?sig=x", "bytes=2-5",
         "manual"]]                                                    # the Range goes to the host with the bytes
    assert out["options"] == [204, "Range", 0]
    assert out["badPath"] == [404, 404, 404, 0]
    assert out["badRange"] == 416 and out["post"] == 405 and out["evil"] == 502
    assert re.search(r"REPO = '([^']+)'", WORKER.read_text(encoding="utf-8")).group(1) == R.REPO


# ---------------------------------------------------------------- viewer: one-tap install from a release

class RangeProxy(http.server.ThreadingHTTPServer):
    """Stands in for the Worker in front of GitHub: /<tag>/<asset> with byte ranges and CORS, another origin."""

    def __init__(self, root: Path):
        self.root, self.requests = root, []
        super().__init__(("127.0.0.1", 0), _RangeHandler)

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"


class _RangeHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Range")
        self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Range")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        self.server.requests.append((self.path, rng))
        m = re.match(rf"^/{re.escape(TAG)}/([A-Za-z0-9._-]+)$", self.path)
        f = next(self.server.root.glob(f"*/{m.group(1)}"), None) if m else None
        if f is None:
            self.send_response(404)
            self._cors()
            self.end_headers()
            return
        data = f.read_bytes()
        r = re.match(r"^bytes=(\d+)-(\d+)$", rng or "")
        if r:
            a, z = int(r.group(1)), int(r.group(2))
            body = data[a:z + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{z}/{len(data)}")
        else:
            body = data
            self.send_response(200)
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_viewer_installs_a_pack_from_release_byte_ranges(dist, tmp_path):
    from test_viewer import Server, wait_ready, watch_console, CHROMIUM_ARGS   # same helpers as the viewer tests
    from gisnav import serve
    proxy = RangeProxy(dist)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    idx = R.build_index(TAG, proxy.url, dist=dist)
    empty = tmp_path / "packs-a"
    empty.mkdir()
    try:
        with pw.sync_playwright() as p, Server(serve.create_app(packs_dir=empty)) as a:
            br = p.chromium.launch(args=CHROMIUM_ARGS)
            ctx = br.new_context(viewport={"width": 900, "height": 700})
            ctx.route(a.url + "/packs.json", lambda route: route.fulfill(body=json.dumps(idx),
                                                                          content_type="application/json"))
            page = ctx.new_page()
            errors = watch_console(page)
            page.goto(a.url + "/?sw=0")
            page.wait_for_selector("#packmsg:not([hidden])")
            page.click("#open-storage")
            btn = page.locator('#st-online li[data-online="fixture-tiny"] button')
            btn.wait_for(timeout=10000)
            assert "Release data-2026.12" in page.locator("#st-online-note").inner_text()
            btn.click()
            page.wait_for_function("document.querySelector('#st-log').innerText.includes('every file checked')",
                                   timeout=30000)
            page.click("#close-storage")
            wait_ready(page)
            m = json.loads((FIXTURE / "fixture-tiny" / "manifest.json").read_text(encoding="utf-8"))
            assert page.evaluate("window.gisnav.state.manifest.pack_version") == m["pack_version"]
            assert page.evaluate("window.gisnav.state.packWhere") == "device"
            # Up to date afterwards; the list says so.
            page.click("#open-storage")
            page.wait_for_function("""document.querySelector('#st-online li[data-online="fixture-tiny"]')
                .innerText.includes('up to date')""", timeout=10000)
            assert not errors, errors
            br.close()
    finally:
        proxy.shutdown()
    gets = [r for r in proxy.requests]
    assert gets and all(rng and re.match(r"^bytes=\d+-\d+$", rng) for _, rng in gets), gets   # ranges only
    files = {f["sha256"] for f in m["files"]}
    assert len(gets) == len(files) + 1                                  # the manifest, then each distinct file once
