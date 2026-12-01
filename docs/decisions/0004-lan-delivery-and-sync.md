# 0004 LAN delivery and sync
Status: ACCEPTED (owner, 2026-11-28)
Native-app parts frozen by 0025 (2026-11-30); the web viewer is the only supported app.
Date: 2026-11-28

## Context
Packs are built on the Windows laptop and must reach the iPhone (web viewer now, native app later) over Wi-Fi, with no
internet exposure, no paid services and no Apple developer account. iPhone Safari gives geolocation only to secure
contexts, so the viewer needs HTTPS that the phone trusts. Packs are large (hundreds of MB to GB) and change layer by
layer, so the phone should fetch only what changed and read PMTiles by byte range.

## Decision
- One Python process (`python -m gisnav serve`, FastAPI + uvicorn) serves the pack API of docs/pack-format.md
  section 5 and the static viewer.
- Binding: the private IPv4 of the adapter carrying the default route, plus 127.0.0.1; never 0.0.0.0 unless the owner
  passes it explicitly. An ASGI middleware refuses (403, or WebSocket close 1008) any client outside
  10/8, 172.16/12, 192.168/16, 127/8, 169.254/16, ::1, fe80::/10, fc00::/7. Proxy headers are ignored.
- Files: `/packs/<id>/<path>` serves only exact paths listed in that pack's manifest `files[]` (no directory
  listing, no traversal). A file whose size differs from the manifest answers 409 (pack being rebuilt).
  Manifests that fail the schema are not listed or served.
- HTTP: single byte ranges (206, `Content-Range`, `Accept-Ranges: bytes`), suffix ranges, 416 past the end; multiple
  ranges get the full 200 (RFC 9110 allows it; pmtiles never asks). `ETag` = `"<sha256 from the manifest>"`;
  `If-None-Match` -> 304; `If-Range` honoured. No compression (`.pmtiles` tiles are already gzip; compressing a
  range would break offsets). `Cache-Control: no-cache` so clients revalidate by ETag. CORS for GET/HEAD from
  localhost/LAN/`.local` origins only, with `Content-Range`, `ETag` exposed.
- Index: `GET /packs` lists each valid pack with `manifest_sha256` (sha256 of the manifest bytes, also the manifest's
  ETag) and an absolute `manifest_url`.
- TLS: mkcert. `CAROOT=data/certs/ca`; the server makes the CA on first run and a leaf certificate for the LAN IP,
  hostname, hostname.local, localhost, 127.0.0.1 and ::1 (re-issued automatically when the IP changes). The public
  root certificate is served at `/ca.pem` for the iPhone profile; the CA key is never routed. `mkcert -install` is an
  owner step (docs/iphone-setup.md).
- Diff-sync (contract for the app): fetch `/packs`; if `manifest_sha256` differs from the local copy, fetch the
  manifest, download only files whose `sha256` changed into a temp folder (resume with `Range` +
  `If-Range: "<sha256>"`), verify each hash, then swap the pack in atomically.
- Web viewer offline: a service worker caches the shell and replays previously fetched PMTiles byte ranges (stored as
  synthetic 200 responses keyed by URL + range). This is a stopgap; the native app with local files is the offline
  answer.

## Alternatives considered
- `python -m http.server`: no Range support, serves the whole tree. Rejected.
- Caddy or nginx: robust Range/TLS, but a second binary and config, and the manifest-only file rule and `/packs`
  index still need code. Rejected for Phase 0; easy to revisit since the API is plain HTTP.
- `pmtiles serve` (go-pmtiles): serves z/x/y tiles, not files; the app needs whole files for diff-sync, and the
  viewer would need different source URLs from the `{PACK}` styles. Rejected as the delivery path.
- Self-signed certificate without a CA: iOS cannot "fully trust" a leaf easily and every IP change would need a new
  profile. Plain HTTP: no geolocation on iOS. Rejected.
- Tunnels, port forwarding, cloud hosting: violate the LAN-only rule. Rejected.
- Zip download per pack: simple, but no partial updates and no resume. Rejected.

## Consequences
- The owner installs and fully trusts one CA profile on the iPhone, once. The CA key on the laptop becomes sensitive.
- Sync granularity is one file: a changed layer re-downloads its whole `.pmtiles`. Keeping one archive per layer (as
  the contract does) limits that.
- Measured on localhost (2026-11-28, one run, 100 MB file): one Range request 821 MB/s HTTP and 586 MB/s HTTPS
  (curl); 100 sequential 1 MB ranges 258 / 180 MB/s; 500 random tile-sized ranges 730 / 531 requests/s (httpx). Wi-Fi,
  not the server, will be the limit.
- The web viewer's offline mode covers only what was viewed online, and iOS may evict its cache.
