# 0031 One-tap pack download in the web viewer through a CORS proxy (amends 0014)
Status: PROPOSED (the owner chose this approach in chat on 2026-12-01: "One-tap in viewer")
Date: 2026-12-01

## Context
0014 hosts the packs as GitHub release assets. GitHub sends no CORS headers on release downloads, so the web viewer
cannot fetch them: under 0014 a friend opens each .tar volume in Safari, saves it to Files, then imports it. The owner
asked on 2026-12-01 for easier downloads and chose one-tap installs in the viewer, with a free Cloudflare Worker in
front of GitHub.

## Decision
- Releases stay as in 0014: tag `data-YYYY.MM` on the public repo, the `python -m gisnav bundle` volumes as assets,
  uploaded by the owner. `bundle.json` now also records each member's byte offset inside its volume.
- `python -m gisnav release-index --tag data-YYYY.MM --proxy <worker URL>` (gisnav.release) writes `packs.json`
  (format gisnav-release-v1) to packs/_dist/ (a release asset) and to src/gisnav/viewer/packs.json, which is
  committed and served with the viewer on GitHub Pages (same origin). Per pack it lists the manifest's location and
  sha256, the volumes, and the volume and byte offset of every pack file.
- The proxy (tools/pack-proxy/worker.js), a Cloudflare Worker on the free plan:
  - `GET <worker>/<tag>/<asset>` → `https://github.com/pr9r77kvmb-eng/gisnav/releases/download/<tag>/<asset>`.
  - It follows GitHub's redirect by hand so the Range header reaches the host that serves the bytes.
  - It streams the body with `Access-Control-Allow-Origin: *` and exposes Content-Range. It stores nothing.
  - It is not an open proxy: one repository only, `data-YYYY.MM` tags only, `.tar` / `.json` names only, GET, HEAD and
    OPTIONS only, a single byte range only, and redirects only to GitHub's asset hosts.
- Viewer, Storage > Get packs online, shown when the site has a packs.json:
  - Download fetches the manifest's byte range and checks its sha256 against packs.json.
  - Then every file the device lacks is fetched as its own byte range of the volume. This uses the existing worker
    copy (packworker.js), which checks size and sha256 and resumes after an interruption.
  - Updates fetch changed files only, and the map keeps the old version until the new one is complete (as for LAN
    downloads, 0011).
  - Without a proxy in packs.json, the list shows the volume links (the 0014 Files-app route).
- Claude Code builds the bundles and packs.json, and pushes the repo when the owner says so. The owner creates the
  Cloudflare account, deploys the Worker and uploads the release assets.

## Alternatives considered
- 0014 as is (Safari download, Files, import): no account; two taps per volume and a manual import. Kept as the
  fallback when packs.json has no proxy.
- Cloudflare R2 bucket with CORS: needs a card on the account (0014). Rejected.
- Downloading a whole volume through the proxy into memory or a temporary file and then unpacking it: a 1.2 GB
  volume does not fit in an iPhone's memory, and OPFS would hold the data twice. Byte ranges per file avoid both and
  reuse the verified, resumable copy path.
- Packs as GitHub Pages files or Git LFS: the size limits in 0014. Rejected.

## Consequences
- A pack installs in one tap. One request per pack file: about 790 for a pack, most of them small glyph files
  shared by every pack, so a second pack fetches fewer. The free Worker plan allows 100,000 requests a day.
- Not verified here (no Cloudflare account; checked only with a local stand-in proxy and a fake GitHub in tests):
  - that Workers stream a 1+ GB response without a size limit (the viewer only asks for one pack file's range at a
    time; the largest file is about 1 GB, south-florida imagery-shallow);
  - Cloudflare's current free-plan limits.
  The check is the first real download once the Worker is deployed: one byte range through it from the laptop
  (docs/release-packs.md step 5), then a pack download on the iPhone.
- The Worker URL is public; anyone can download the public release through it, within the free quota. If abuse
  shows, restrict Access-Control-Allow-Origin to the Pages origin.
- Every data release needs a new packs.json commit and push (the Pages copy), after the assets are uploaded.
