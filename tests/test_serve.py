"""LAN server: /packs index, manifest-listed files only, Range/ETag, client filter, binding. Fast, no network."""
import hashlib
import json
import shutil
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from gisnav import FORMAT_VERSION, serve

FIXTURE = Path(__file__).parent / "fixtures" / "pack-root"
PACK = "fixture-tiny"
TILE = "tiles/fixture.pmtiles"


@pytest.fixture()
def packs(tmp_path, monkeypatch):
    root = tmp_path / "packs"
    shutil.copytree(FIXTURE, root)
    monkeypatch.setenv("GISNAV_PACKS", str(root))
    return root


@pytest.fixture()
def client(packs, tmp_path):
    ca = tmp_path / "ca" / "rootCA.pem"
    ca.parent.mkdir()
    ca.write_text("-----BEGIN CERTIFICATE-----\nfake\n-----END CERTIFICATE-----\n")
    (ca.parent / "rootCA-key.pem").write_text("SECRET KEY")
    app = serve.create_app(ca_cert=ca)
    return TestClient(app, client=("192.168.1.50", 50000))


def manifest(packs):
    return json.loads((packs / PACK / "manifest.json").read_text(encoding="utf-8"))


def test_packs_index_lists_fixture_with_manifest_sha(client, packs):
    r = client.get("/packs")
    assert r.status_code == 200
    body = r.json()
    assert body["format_version"] == FORMAT_VERSION
    (p,) = body["packs"]
    raw = (packs / PACK / "manifest.json").read_bytes()
    assert p["id"] == PACK and p["manifest_sha256"] == hashlib.sha256(raw).hexdigest()
    assert set(p) == {"id", "name", "pack_version", "created", "total_bytes", "manifest_sha256", "manifest_url"}
    assert p["manifest_url"].endswith(f"/packs/{PACK}/manifest.json")
    assert p["total_bytes"] == manifest(packs)["total_bytes"]


def test_manifest_etag_and_304(client, packs):
    r = client.get(f"/packs/{PACK}/manifest.json")
    assert r.status_code == 200 and r.content == (packs / PACK / "manifest.json").read_bytes()
    etag = r.headers["etag"]
    assert etag == f'"{hashlib.sha256(r.content).hexdigest()}"'
    assert client.get(f"/packs/{PACK}/manifest.json", headers={"If-None-Match": etag}).status_code == 304


def test_full_file_has_etag_from_manifest(client, packs):
    entry = next(f for f in manifest(packs)["files"] if f["path"] == TILE)
    r = client.get(f"/packs/{PACK}/{TILE}")
    data = (packs / PACK / TILE).read_bytes()
    assert r.status_code == 200 and r.content == data
    assert r.headers["etag"] == f'"{entry["sha256"]}"'
    assert r.headers["accept-ranges"] == "bytes"
    assert "content-encoding" not in r.headers          # never gzip a .pmtiles
    assert client.get(f"/packs/{PACK}/{TILE}", headers={"If-None-Match": f'"{entry["sha256"]}"'}).status_code == 304


@pytest.mark.parametrize("rng,sl", [("bytes=0-15", slice(0, 16)), ("bytes=100-", slice(100, None)),
                                    ("bytes=-10", slice(-10, None)), ("bytes=5-999999", slice(5, None))])
def test_range_returns_206_and_exact_bytes(client, packs, rng, sl):
    data = (packs / PACK / TILE).read_bytes()
    r = client.get(f"/packs/{PACK}/{TILE}", headers={"Range": rng})
    assert r.status_code == 206
    assert r.content == data[sl]
    start = range(len(data))[sl][0]
    assert r.headers["content-range"] == f"bytes {start}-{start + len(r.content) - 1}/{len(data)}"
    assert int(r.headers["content-length"]) == len(r.content)


def test_range_unsatisfiable_and_head(client, packs):
    size = (packs / PACK / TILE).stat().st_size
    r = client.get(f"/packs/{PACK}/{TILE}", headers={"Range": f"bytes={size}-"})
    assert r.status_code == 416 and r.headers["content-range"] == f"bytes */{size}"
    h = client.head(f"/packs/{PACK}/{TILE}", headers={"Range": "bytes=0-99"})
    assert h.status_code == 206 and h.headers["content-length"] == "100" and h.content == b""


def test_if_range_mismatch_gives_full_body(client, packs):
    r = client.get(f"/packs/{PACK}/{TILE}", headers={"Range": "bytes=0-9", "If-Range": '"stale"'})
    assert r.status_code == 200 and len(r.content) == (packs / PACK / TILE).stat().st_size


def test_unlisted_and_traversal_blocked(client, packs):
    (packs / PACK / "secret.txt").write_text("not listed")
    (packs / "outside.txt").write_text("outside")
    for path in [f"/packs/{PACK}/secret.txt", f"/packs/{PACK}/../outside.txt", f"/packs/{PACK}/..%2Foutside.txt",
                 f"/packs/{PACK}/%2e%2e/%2e%2e/pyproject.toml", f"/packs/{PACK}/tiles\\..\\secret.txt",
                 f"/packs/{PACK}//etc/passwd", "/packs/..%2F..%2Fpyproject.toml/x", "/packs/nope/manifest.json",
                 "/ca-key.pem", "/rootCA-key.pem", "/../pyproject.toml"]:
        r = client.get(path)
        assert r.status_code == 404, path
        assert b"not listed" not in r.content and b"outside" not in r.content


def test_ca_pem_serves_public_cert_only(client):
    r = client.get("/ca.pem")
    assert r.status_code == 200 and b"BEGIN CERTIFICATE" in r.content and b"SECRET" not in r.content
    assert r.headers["content-type"].startswith("application/x-x509-ca-cert")


def test_viewer_served_with_js_mime(client):
    r = client.get("/")
    assert r.status_code == 200 and b'id="map"' in r.content and b"NOT FOR NAVIGATION" not in r.content
    assert client.get("/app.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/vendor/maplibre-gl/maplibre-gl.mjs").headers["content-type"].startswith("text/javascript")
    assert client.get("/sw.js").status_code == 200


def test_cors_exposes_range_headers(client):
    lan = "https://192.168.1.20:8443"
    r = client.get(f"/packs/{PACK}/{TILE}", headers={"Origin": lan, "Range": "bytes=0-3"})
    assert r.headers["access-control-allow-origin"] == lan
    assert "content-range" in r.headers["access-control-expose-headers"].lower()
    r = client.get(f"/packs/{PACK}/{TILE}", headers={"Origin": "https://evil.example", "Range": "bytes=0-3"})
    assert "access-control-allow-origin" not in r.headers


def test_cors_allows_the_viewer_pages_origin_and_pna_preflight(client):
    """The viewer installed from GitHub Pages downloads packs from the LAN server (decision 0011)."""
    pages = "https://pr9r77kvmb-eng.github.io"
    r = client.get(f"/packs/{PACK}/{TILE}", headers={"Origin": pages, "Range": "bytes=0-3"})
    assert r.status_code == 206 and r.headers["access-control-allow-origin"] == pages
    r = client.get(f"/packs/{PACK}/{TILE}", headers={"Origin": "https://other.github.io", "Range": "bytes=0-3"})
    assert "access-control-allow-origin" not in r.headers
    r = client.options(f"/packs/{PACK}/{TILE}", headers={
        "Origin": pages, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "range",
        "Access-Control-Request-Private-Network": "true"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == pages
    assert r.headers["access-control-allow-private-network"] == "true"


def test_public_clients_refused(packs):
    app = serve.create_app()
    assert TestClient(app, client=("8.8.8.8", 1)).get("/packs").status_code == 403
    assert TestClient(app, client=("100.64.0.1", 1)).get("/packs").status_code == 403
    for ip in ("127.0.0.1", "10.1.2.3", "172.20.10.2", "192.168.0.9", "::1", "fe80::1"):
        assert TestClient(app, client=(ip, 1)).get("/packs").status_code == 200, ip


def test_invalid_manifest_is_skipped(client, packs):
    bad = packs / "broken-pack"
    bad.mkdir()
    (bad / "manifest.json").write_text('{"pack_id": "broken-pack"}')
    ids = [p["id"] for p in client.get("/packs").json()["packs"]]
    assert ids == [PACK]
    assert client.get("/packs/broken-pack/manifest.json").status_code == 404


def test_changed_file_is_not_served_with_old_etag(client, packs):
    (packs / PACK / TILE).write_bytes(b"truncated")
    assert client.get(f"/packs/{PACK}/{TILE}").status_code == 409


def test_parse_range():
    assert serve.parse_range("bytes=0-0", 10) == (0, 0)
    assert serve.parse_range("bytes=0-1,4-5", 10) is None        # multiple ranges -> full 200
    assert serve.parse_range("items=0-1", 10) is None
    with pytest.raises(serve.Unsatisfiable):
        serve.parse_range("bytes=10-", 10)


def test_bind_hosts_never_default_to_all_interfaces(monkeypatch):
    monkeypatch.setattr(serve, "detect_lan_ipv4", lambda: "192.168.1.20")
    assert serve.resolve_hosts(None) == ["192.168.1.20", "127.0.0.1"]
    monkeypatch.setattr(serve, "detect_lan_ipv4", lambda: None)
    assert serve.resolve_hosts(None) == ["127.0.0.1"]
    with pytest.raises(ValueError):
        serve.resolve_hosts("8.8.8.8")


def test_detect_lan_ipv4_is_private_or_none():
    ip = serve.detect_lan_ipv4()
    assert ip is None or serve.is_lan_ipv4(ip)


def test_sprites_from_svg_and_empty_fallback(tmp_path):
    from gisnav import assets
    assert assets.build_sprites(tmp_path / "empty", tmp_path / "no-icons") == []
    assert json.loads((tmp_path / "empty" / "sprite@2x.json").read_text()) == {}
    try:
        assets.spreet_exe()
    except RuntimeError:
        pytest.skip("spreet not installed")
    names = assets.build_sprites(tmp_path / "s", Path(__file__).parent / "fixtures" / "icons")
    assert names == ["fixture-star"]
    for f in ("sprite.json", "sprite.png", "sprite@2x.json", "sprite@2x.png"):
        assert (tmp_path / "s" / f).stat().st_size > 0
    assert json.loads((tmp_path / "s" / "sprite@2x.json").read_text())["fixture-star"]["pixelRatio"] == 2


def test_server_has_no_opentelemetry(packs):
    """fastapi 0.165's native telemetry raised on every request with opentelemetry-api 1.46.0 (CI viewer job,
    2026-12-04); the pack server turns it off."""
    app = serve.create_app(packs_dir=packs)
    tel = getattr(app, "_telemetry", None)
    if tel is None:
        pytest.skip("this fastapi has no native telemetry")
    assert not (tel["tracing"] or tel["metrics"] or tel["logs"])
