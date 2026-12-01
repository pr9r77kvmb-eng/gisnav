# 0011 Web viewer offline: packs in OPFS, shell-only service worker, GitHub Pages origin
Status: ACCEPTED (owner, 2026-11-29)
Native-app parts frozen by 0025 (2026-11-30); the web viewer is the only supported app.
Date: 2026-11-29

## Context
The owner's Home Screen web app went blank after a night closed (2026-11-29 09:58; toast "Response served by service
worker is an error"). Two causes, both confirmed in the code:
- The 0004 service worker cached only PMTiles byte ranges viewed before, network first. With the laptop off, every
  unviewed tile became `Response.error()`.
- The viewer's origin was `https://<laptop LAN IP>:8443`. The IP changes (192.168.1.154 at home, 172.20.10.10 on the
  hotspot) and iOS keeps storage per origin, so data cached under one IP is invisible under the other.

The owner decided (handoff-phase1 addendum A1, B) that the web viewer becomes the offline backup map. It must work
on the iPhone with no laptop, server or network, and friends may use it.

## Decision
- Origin: GitHub Pages from the public repo, `https://pr9r77kvmb-eng.github.io/gisnav/`, deployed by
  `.github/workflows/viewer-pages.yml` (publishes `src/gisnav/viewer` only). Enabling Pages is an owner action. All
  viewer URLs are relative, so the same files also run from `python -m gisnav serve` at `/`.
- Pack storage: the Origin Private File System. Each distinct pack file is one immutable blob `blobs/<sha256>`. An
  IndexedDB catalog (`packs`, `blobs`, `kv`, `tracks`, `points`) records each pack's manifest and which blobs are
  verified. A pack is usable only when every file in its manifest has a verified blob.
- Reading: a pmtiles `Source` over the OPFS `File` (`File.slice()` range reads), registered with the pmtiles protocol
  as `pmtiles://opfs/<pack>/<path>`. Glyphs, sprites and other small files go through a MapLibre custom protocol
  `gisnavpack://<pack>/<path>`. Styles keep `{PACK}`; the viewer substitutes those two schemes. Tiles never touch the
  network or the service worker.
- Writing: a dedicated worker (`packworker.js`) streams each file into OPFS with a `FileSystemSyncAccessHandle`,
  4 MiB at a time, hashing as it goes (vendored js-sha256 1.1.0, MIT, incremental). It checks size and sha256
  against the manifest and resumes a partial download with `Range`. No whole file is ever held in memory.
- Getting packs in:
  - (a) Download from a pack server, file by file from the manifest. "Check for updates" compares the server
    manifest with the verified blobs and fetches changed files only (the native app's diff-sync rule, 0004).
  - (b) Import from the Files app: pick the pack's `.tar` volumes (`python -m gisnav bundle`), or `manifest.json`
    plus `.pmtiles` files. Tar volumes keep pack-relative paths with `manifest.json` first, and are under 1.9 GiB
    each. Volumes can be imported one at a time; the pack stays "incomplete" until every file is there.
- Updates are atomic: blobs first. The pack record is replaced only when the new version has every file; until then
  the new manifest waits in `pending` and the map keeps the complete old version (Resume / import the rest).
  Unreferenced blobs are deleted only after the map has switched. "Have" means a verified catalog record whose file
  is on disk with the right size.
- Copies resume for downloads and imports alike (blobs are content-addressed, so bytes on disk are a valid prefix;
  the final sha256 check catches anything else). Writes are checked for short writes; a 206 must start at the
  requested offset; a refused resume restarts the file. The screen is kept awake during a copy (Wake Lock).
- Reads: a failed archive read takes a fresh `File` from OPFS and retries once; if that fails, the viewer names the
  pack and offers Verify / download / import. A style naming an archive the pack lacks is reported, not fetched.
  Storage also has a Deep check that re-hashes every stored file.
- Start-up never waits on the network: stored packs open first; the page's own server is probed (1.5 s timeout, not
  on github.io) only to list server packs. An inline watchdog reports a viewer that failed to start.
- The service worker caches the app shell only, in `gisnav-shell-<BUILD>`. BUILD is a hash of the shell files
  (`scripts/stamp_sw.py`; a test fails when it is stale). Install fetches `<file>?v=<BUILD>` so neither the browser
  nor the Pages CDN returns an older file. Old shell caches are deleted on activate, which runs only after the new
  cache installed completely. An update waits until no page uses the old version, or until "Update now" in Storage. The worker does not intercept packs, tiles or `/packs`. A navigation is
  answered with the cached `index.html`, else the network, else `offline.html`, else an inline readable page, never
  `Response.error()`.
- The viewer calls `navigator.storage.persist()` on first run and after every download or import, and shows the
  result. The Storage screen (from Layers) shows persisted yes/no, usage/quota, every pack with its size, Verify
  (all files present, then one real tile read per archive), Check for updates, and Delete with confirmation.
- A missing, incomplete or unreadable pack shows a message naming it, with Download again / Import files /
  Storage. A first run with no pack says so. No path leads to a silent blank map.
- LAN server: CORS also allows the exact Pages origin (`GISNAV_VIEWER_ORIGINS` overrides it), and answers Chrome's
  Private Network Access preflight (`allow_private_network`). Everything else in 0004 stays.

## Finding that affects 0014 (pack hosting)
GitHub release asset downloads send no `Access-Control-Allow-Origin`. Checked 2026-11-29 with a public release: the
`github.com/.../releases/download/...` 302 and the `release-assets.githubusercontent.com` 206 carry no CORS headers.
So the web viewer cannot download packs straight from Releases. From Releases the path is: download the `.tar`
volumes in Safari (they land in Files > Downloads), then Import (b). The native app has no CORS limit.

## Alternatives considered
- Keep the Cache API range replay of 0004: only viewed tiles, evictable, origin-bound. This is what failed. Rejected.
- Cache API holding whole `.pmtiles` responses: no partial reads without a custom reader, poor for multi-GB files,
  and Cache API entries are evicted on the same terms as OPFS. Rejected; OPFS is built for large random-access files.
- IndexedDB blobs per tile or per chunk: millions of records for imagery, slow to import. Rejected.
- `createWritable()` from the main thread instead of the worker: in Safari only since 26, and it blocks hashing on
  the UI thread. The worker path works on every engine with OPFS (Safari 15.2+, Chrome 102+, Firefox 111+).
- Keep the LAN origin and pin one IP (DHCP reservation): still laptop-bound, friends cannot use it, mkcert on every
  phone. Rejected.
- Byte-split volumes of one big file: needs reassembly on the phone. Rejected; whole files per volume, and layers over
  1.9 GiB are split in the pipeline (C1).

## Consequences
- The web viewer works with no network once a pack is stored. Storage can still be evicted if persistence is not
  granted; the Storage screen shows that.
- Testing: Chromium covers headless, at iPhone pixel density: download, cross-origin download, a failed partial
  update (old version kept, then resumed), reload and reopen offline, a hung server probe, Verify and Deep check,
  a file deleted while the map is open, a missing file at start, and tar import. Not covered headless: multi-GB files,
  iOS suspension, eviction. Playwright's Windows WebKit has no OPFS sync access handles
  ("Backend does not support this operation"), so the full WebKit test runs on the macOS CI job (`viewer-webkit`)
  before every Pages deploy. The iPhone test itself is manual (docs/iphone-setup.md).
- Packs are stored once per origin: the Pages app and the LAN-served viewer keep separate copies. On iOS a Home
  Screen app also has storage separate from Safari tabs, and removing the icon deletes its packs; the Storage screen
  says so when opened in a Safari tab.
- What would change this design: an iPhone test showing OPFS reads failing after an overnight suspension even with a
  fresh `getFile()`, or iOS evicting a Home Screen app's OPFS data while persistence is granted. Then the native app
  is the only offline map and the web viewer stays a planning view.
- The web viewer no longer has NMEA/AIS (addendum A1). `serve.py` keeps `/nmea/ws` for the native app and the
  tools.
