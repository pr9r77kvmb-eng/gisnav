"""LAN pack server and web viewer (docs/pack-format.md section 5).

- GET /packs                      index built from packs/*/manifest.json
- GET /packs/<id>/manifest.json   the manifest (ETag = sha256 of its bytes = manifest_sha256 in the index)
- GET /packs/<id>/<path>          only files listed in the manifest's files[]; Range (single), ETag, If-None-Match
- GET /                           the web viewer (src/gisnav/viewer/)
- GET /ca.pem                     the mkcert root CA PUBLIC certificate (never the key)

Binds to the laptop's private LAN IPv4 and 127.0.0.1 (never 0.0.0.0 by default) and refuses clients outside
private address ranges. HTTPS with a mkcert certificate kept in data/certs/ (git-ignored).
"""
from __future__ import annotations

import hashlib
import inspect
import ipaddress
import json
import logging
import os
import re
import shutil
import socket
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from . import FORMAT_VERSION, paths

log = logging.getLogger("gisnav.serve")

VIEWER_DIR = Path(__file__).parent / "viewer"
PACK_ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
CHUNK = 1 << 20

# Explicit types: the Windows registry can map .js/.mjs to text/plain, which breaks ES modules.
MIME = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".json": "application/json", ".webmanifest": "application/manifest+json",
    ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8",
    ".pbf": "application/x-protobuf", ".pmtiles": "application/vnd.pmtiles",
    ".gpkg": "application/geopackage+sqlite3", ".md": "text/markdown; charset=utf-8",
}

# CORS: pages served from this machine or the LAN, plus the web viewer's own GitHub Pages origin (decision 0011), so
# the installed viewer can download packs from this server. Other public websites must not read packs through a phone.
# GISNAV_VIEWER_ORIGINS (comma-separated exact origins) replaces the Pages default.
LAN_ORIGIN = (r"^https?://(localhost|127\.0\.0\.1|\[::1\]|10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}"
              r"|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2}|[A-Za-z0-9-]+\.local)(:\d+)?$")
PAGES_ORIGINS = ("https://pr9r77kvmb-eng.github.io",)


def allowed_origin_regex() -> str:
    extra = [o.strip().rstrip("/") for o in os.environ.get("GISNAV_VIEWER_ORIGINS", ",".join(PAGES_ORIGINS)).split(",")]
    exact = "|".join(re.escape(o) for o in extra if o)
    return f"(?:{LAN_ORIGIN})" + (f"|^(?:{exact})$" if exact else "")


ALLOWED_NETS = [ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "::1/128", "fe80::/10", "fc00::/7")]


def is_private_client(host: str | None) -> bool:
    try:
        ip = ipaddress.ip_address((host or "").split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return any(ip in n for n in ALLOWED_NETS)


def is_lan_ipv4(ip: str) -> bool:
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return any(a in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


class PrivateClientsOnly:
    """ASGI middleware: 403 (HTTP) or close 1008 (WebSocket) for clients outside private ranges."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            client = scope.get("client")
            if not is_private_client(client[0] if client else None):
                log.warning("refused client %s", client)
                if scope["type"] == "http":
                    await Response("Forbidden: LAN clients only", status_code=403)(scope, receive, send)
                else:
                    await send({"type": "websocket.close", "code": 1008})
                return
        await self.app(scope, receive, send)




# --------------------------------------------------------------------------------------------- packs


@dataclass
class Pack:
    id: str
    dir: Path
    manifest: dict
    manifest_bytes: bytes
    manifest_sha256: str
    files: dict[str, dict] = field(default_factory=dict)
    stamp: tuple = ()


class PackStore:
    """Reads packs/<id>/manifest.json, cached by (mtime, size). Packs whose manifest fails the schema are skipped."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._cache: dict[str, Pack] = {}
        self._bad: dict[str, tuple] = {}

    def ids(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return sorted(d.name for d in self.root.iterdir()
                      if d.is_dir() and PACK_ID_RE.match(d.name) and (d / "manifest.json").is_file())

    def get(self, pack_id: str) -> Pack | None:
        if not PACK_ID_RE.match(pack_id or ""):
            return None
        mpath = self.root / pack_id / "manifest.json"
        try:
            st = mpath.stat()
        except OSError:
            return None
        stamp = (st.st_mtime_ns, st.st_size)
        hit = self._cache.get(pack_id)
        if hit and hit.stamp == stamp:
            return hit
        if self._bad.get(pack_id) == stamp:
            return None
        raw = mpath.read_bytes()
        try:
            m = json.loads(raw)
            from .manifest import validate
            validate(m)
            if m["pack_id"] != pack_id:
                raise ValueError(f"pack_id {m['pack_id']!r} != directory {pack_id!r}")
        except Exception as e:  # noqa: BLE001 - any bad manifest is skipped, never served
            log.warning("skipping pack %s: invalid manifest (%s)", pack_id, str(e).splitlines()[0][:200])
            self._bad[pack_id] = stamp
            return None
        pack = Pack(id=pack_id, dir=(self.root / pack_id).resolve(), manifest=m, manifest_bytes=raw,
                    manifest_sha256=hashlib.sha256(raw).hexdigest(),
                    files={f["path"]: f for f in m["files"]}, stamp=stamp)
        self._cache[pack_id] = pack
        return pack

    def all(self) -> list[Pack]:
        return [p for p in (self.get(i) for i in self.ids()) if p]


# --------------------------------------------------------------------------------------------- byte serving


class Unsatisfiable(Exception):
    pass


def parse_range(header: str, size: int) -> tuple[int, int] | None:
    """One 'bytes=' range -> (start, end) inclusive. None = ignore the header (malformed or multiple ranges:
    RFC 9110 lets a server answer those with the full 200). Raises Unsatisfiable for a range past the end."""
    m = re.fullmatch(r"\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*", header or "")
    if not m or (m.group(1) == "" and m.group(2) == ""):
        return None
    a, b = m.group(1), m.group(2)
    if a == "":                          # suffix range: last N bytes
        n = int(b)
        if n == 0:
            raise Unsatisfiable
        return max(0, size - n), size - 1
    start = int(a)
    if start >= size:
        raise Unsatisfiable
    end = int(b) if b else size - 1
    if end < start:
        return None
    return start, min(end, size - 1)


def _etag_match(header: str, etag: str) -> bool:
    tags = [t.strip() for t in header.split(",")]
    bare = etag.strip('"')
    return "*" in tags or any(t.removeprefix("W/").strip('"') == bare for t in tags)


def _iter_file(path: Path, start: int, length: int):
    with path.open("rb") as f:
        f.seek(start)
        left = length
        while left > 0:
            buf = f.read(min(CHUNK, left))
            if not buf:
                break
            left -= len(buf)
            yield buf


def byte_response(request: Request, path: Path, size: int, etag: str, ctype: str) -> Response:
    base = {"Accept-Ranges": "bytes", "ETag": etag, "Cache-Control": "no-cache, no-transform"}
    inm = request.headers.get("if-none-match")
    if inm and _etag_match(inm, etag):
        return Response(status_code=304, headers=base)
    rng = None
    rh = request.headers.get("range")
    if rh:
        ifr = request.headers.get("if-range")
        if not ifr or ifr.strip() == etag:
            try:
                rng = parse_range(rh, size)
            except Unsatisfiable:
                return Response(status_code=416, headers={**base, "Content-Range": f"bytes */{size}"})
    headers = {**base, "Content-Type": ctype}
    if rng:
        start, end = rng
        status, length = 206, end - start + 1
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    else:
        status, start, length = 200, 0, size
    headers["Content-Length"] = str(length)
    if request.method == "HEAD":
        return Response(status_code=status, headers=headers)
    return StreamingResponse(_iter_file(path, start, length), status_code=status, headers=headers)


def _mime(path: str) -> str:
    return MIME.get(Path(path).suffix.lower(), "application/octet-stream")


# --------------------------------------------------------------------------------------------- app


def packs_root() -> Path:
    return Path(os.environ.get("GISNAV_PACKS", paths.PACKS))


def cert_dir() -> Path:
    return paths.DATA / "certs"


def create_app(packs_dir: Path | None = None, viewer_dir: Path | None = None,
               ca_cert: Path | None = None) -> FastAPI:
    store = PackStore(packs_dir or packs_root())
    vdir = (viewer_dir or VIEWER_DIR).resolve()
    ca = ca_cert or cert_dir() / "ca" / "rootCA.pem"
    viewer_files = {p.relative_to(vdir).as_posix(): p for p in vdir.rglob("*") if p.is_file()}

    # No OpenTelemetry: a LAN pack server has nothing to report, and fastapi 0.165's native telemetry raised on every
    # request with opentelemetry-api 1.46.0 (get_logger() TypeError; the CI viewer job, 2026-12-04). Older fastapi has
    # no `telemetry` argument.
    off = ({"telemetry": {"tracing": False, "metrics": False, "logs": False}}
           if "telemetry" in inspect.signature(FastAPI).parameters else {})
    app = FastAPI(title="gisnav pack server", docs_url=None, redoc_url=None,
                  openapi_url=None, **off)
    app.state.store = store

    @app.api_route("/packs", methods=["GET", "HEAD"])
    def index(request: Request):
        base = str(request.base_url).rstrip("/")
        out = []
        for p in store.all():
            m = p.manifest
            out.append({"id": p.id, "name": m["region"].get("name", p.id), "pack_version": m["pack_version"],
                        "created": m["created"], "total_bytes": m["total_bytes"],
                        "manifest_sha256": p.manifest_sha256,
                        "manifest_url": f"{base}/packs/{p.id}/manifest.json"})
        return JSONResponse({"format_version": FORMAT_VERSION, "packs": out},
                            headers={"Cache-Control": "no-cache"})

    @app.api_route("/packs/{pack_id}/manifest.json", methods=["GET", "HEAD"])
    def manifest(pack_id: str, request: Request):
        p = store.get(pack_id)
        if not p:
            return Response("pack not found", status_code=404)
        etag = f'"{p.manifest_sha256}"'
        inm = request.headers.get("if-none-match")
        hdr = {"ETag": etag, "Cache-Control": "no-cache"}
        if inm and _etag_match(inm, etag):
            return Response(status_code=304, headers=hdr)
        return Response(p.manifest_bytes if request.method == "GET" else b"", media_type="application/json",
                        headers={**hdr, "Content-Length": str(len(p.manifest_bytes))})

    @app.api_route("/packs/{pack_id}/{file_path:path}", methods=["GET", "HEAD"])
    def pack_file(pack_id: str, file_path: str, request: Request):
        p = store.get(pack_id)
        entry = p.files.get(file_path) if p else None
        # Only exact manifest paths are served; anything else (traversal, backslashes, unlisted files) is 404.
        if not entry or "\\" in file_path or ".." in file_path.split("/") or file_path.startswith("/"):
            return Response("not found", status_code=404)
        full = (p.dir / file_path).resolve()
        if not full.is_relative_to(p.dir) or not full.is_file():
            return Response("not found", status_code=404)
        size = full.stat().st_size
        if size != entry["size_bytes"]:
            log.warning("%s/%s: size on disk %d != manifest %d (pack being rebuilt?)",
                        pack_id, file_path, size, entry["size_bytes"])
            return Response("file changed since the manifest was written", status_code=409)
        return byte_response(request, full, size, f'"{entry["sha256"]}"', _mime(file_path))

    @app.get("/ca.pem")
    def ca_pem():
        # Public root certificate only. The CA key (rootCA-key.pem) is never routed.
        if not ca.is_file():
            return Response("no CA yet: start the server with TLS once", status_code=404)
        return FileResponse(ca, media_type="application/x-x509-ca-cert", filename="gisnav-rootCA.pem",
                            headers={"Cache-Control": "no-cache"})

    try:  # Workstream H (NMEA over Wi-Fi), optional
        from .nmea.bridge import router as nmea_router  # type: ignore[import-not-found]
        app.include_router(nmea_router)
    except ImportError:
        pass

    def viewer_file(rel: str):
        f = viewer_files.get(rel)
        if not f:
            return Response("not found", status_code=404)
        hdr = {"Cache-Control": "no-cache"}
        if rel == "sw.js":
            hdr["Service-Worker-Allowed"] = "/"
        return FileResponse(f, media_type=_mime(rel), headers=hdr)

    @app.get("/")
    def root():
        return viewer_file("index.html")

    @app.get("/{rel:path}")
    def viewer(rel: str):
        return viewer_file(rel)

    app.add_middleware(CORSMiddleware, allow_origin_regex=allowed_origin_regex(),
                       allow_methods=["GET", "HEAD", "OPTIONS"], allow_private_network=True,
                       allow_headers=["Range", "If-None-Match", "If-Range"],
                       expose_headers=["Content-Range", "Accept-Ranges", "ETag", "Content-Length"])
    app.add_middleware(PrivateClientsOnly)
    return app


# --------------------------------------------------------------------------------------------- network + TLS


def detect_lan_ipv4() -> str | None:
    """Private IPv4 of the adapter that carries the default route (Wi-Fi or Ethernet).
    A UDP connect() sends no packets; it only asks the OS which source address it would use."""
    for probe in ("192.0.2.1", "10.255.255.255"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((probe, 9))
                ip = s.getsockname()[0]
            if is_lan_ipv4(ip):
                return ip
        except OSError:
            pass
    # No default route (e.g. laptop hosting its own hotspot): take a private address of this host.
    try:
        ips = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        ips = []
    ips = [ip for ip in ips if is_lan_ipv4(ip)]
    ips.sort(key=lambda ip: (not ip.startswith("192.168."), not ip.startswith("10."), ip))
    return ips[0] if ips else None


def mkcert_exe() -> str | None:
    p = paths.tool("mkcert")
    return str(p) if p.is_file() else shutil.which("mkcert")


def ensure_cert(names: list[str], certs: Path | None = None) -> tuple[Path, Path]:
    """mkcert certificate for names, CA in <certs>/ca (CAROOT). Regenerated when a name is missing (new LAN IP).
    Never runs `mkcert -install`: trusting the CA on this PC is an owner step (docs/iphone-setup.md)."""
    certs = certs or cert_dir()
    caroot, cert, key, meta = certs / "ca", certs / "lan.pem", certs / "lan-key.pem", certs / "lan-cert.json"
    if cert.is_file() and key.is_file() and (caroot / "rootCA.pem").is_file() and meta.is_file():
        if set(names) <= set(json.loads(meta.read_text(encoding="utf-8"))["names"]):
            return cert, key
    exe = mkcert_exe()
    if not exe:
        raise RuntimeError("mkcert not found (expected %USERPROFILE%/gisnav-tools/mkcert.exe or on PATH)")
    caroot.mkdir(parents=True, exist_ok=True)
    # Drop JAVA_HOME: with it set (scripts/env.sh does, for Planetiler) mkcert also probes the Java keystore and fails.
    env = {k: v for k, v in os.environ.items() if k != "JAVA_HOME"} | {"CAROOT": str(caroot), "TRUST_STORES": "system"}
    r = subprocess.run([exe, "-cert-file", str(cert), "-key-file", str(key), *names], env=env,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"mkcert failed: {r.stderr.strip()}")
    meta.write_text(json.dumps({"names": names}, indent=1), encoding="utf-8")
    return cert, key


def _bind(host: str, port: int) -> socket.socket:
    fam = socket.AF_INET6 if ":" in host else socket.AF_INET
    s = socket.socket(fam, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, port))
    s.listen(128)
    s.setblocking(False)
    return s


def resolve_hosts(host: str | None) -> list[str]:
    if host:
        hosts = [h.strip() for h in host.split(",") if h.strip()]
    else:
        lan = detect_lan_ipv4()
        hosts = ([lan] if lan else []) + ["127.0.0.1"]
    for h in hosts:
        if h in ("0.0.0.0", "::"):
            log.warning("binding %s listens on EVERY interface; the client filter still refuses public IPs", h)
        elif not is_private_client(h):
            raise ValueError(f"refusing to bind public address {h}: LAN only")
    return hosts


class _QuietResets(logging.Filter):
    """Windows Proactor loop logs a traceback whenever a phone drops a connection (benign); hide those."""

    def filter(self, record: logging.LogRecord) -> bool:
        exc = record.exc_info[1] if record.exc_info else None
        return not isinstance(exc, (ConnectionResetError, ConnectionAbortedError))


def main(host: str | None = None, port: int = 8443, tls: bool = True) -> int:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("asyncio").addFilter(_QuietResets())
    try:
        hosts = resolve_hosts(host)
    except ValueError as e:
        print(f"error: {e}")
        return 2
    lan = [h for h in hosts if is_lan_ipv4(h)]
    if not lan and not host:
        print("warning: no private LAN IPv4 found; serving on localhost only (is Wi-Fi connected?)")
    kw = {}
    scheme = "http"
    if tls:
        hn = socket.gethostname()
        names = sorted(set(lan + [hn, f"{hn}.local", "localhost", "127.0.0.1", "::1"]))
        cert, key = ensure_cert(names)
        kw = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
        scheme = "https"
    app = create_app()
    store: PackStore = app.state.store
    print("gisnav pack server")
    print(f"packs dir: {store.root}  packs: {', '.join(store.ids()) or '(none yet)'}")
    for h in hosts:
        hh = f"[{h}]" if ":" in h else h
        print(f"  viewer   {scheme}://{hh}:{port}/")
        if tls:
            print(f"  CA cert  {scheme}://{hh}:{port}/ca.pem   (install on the iPhone, see docs/iphone-setup.md)")
    try:
        socks = [_bind(h, port) for h in hosts]
    except OSError as e:
        print(f"error: cannot bind port {port}: {e}")
        return 1
    config = uvicorn.Config(app, proxy_headers=False, server_header=False, log_level="info", **kw)
    uvicorn.Server(config).run(sockets=socks)
    return 0
