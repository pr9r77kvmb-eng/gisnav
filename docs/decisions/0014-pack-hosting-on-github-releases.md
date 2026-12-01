# 0014 Pack hosting on GitHub Releases (amends 0004)
Status: ACCEPTED (owner, 2026-11-29)
Native-app parts frozen by 0025 (2026-11-30); the web viewer is the only supported app.
Date: 2026-11-29

## Context
0004 delivers packs only over the LAN from the laptop. The owner wants the packs, imagery included, hosted on
GitHub so friends can download them, with the laptop as master and backup (handoff-phase1 addendum A6, D). Packs
then leave the laptop. That touches two CLAUDE.md rules: "LAN server binds to the local network only" (the server
is unchanged; publishing is separate) and data quarantine ("never commit data"; release assets are not commits).

GitHub facts (from GitHub docs as checked by the owner in chat on 2026-11-29; not re-checked here):
- each release asset must be under 2 GiB;
- no limit on total release size or bandwidth;
- normal repository files over 100 MiB are blocked;
- Git LFS free tier is 1 GiB storage and 1 GiB/month bandwidth.

Checked here on 2026-11-29 with a public release (protomaps/go-pmtiles): release downloads send no CORS headers.
The `github.com/.../releases/download/...` 302 and the `release-assets.githubusercontent.com` 206 both lack
`Access-Control-Allow-Origin`. A web page cannot fetch release assets.

## Decision
- One GitHub release per data refresh on the public repo, tag `data-YYYY.MM` (for example `data-2026.12`). Assets are
  the `python -m gisnav bundle` volumes of each pack: `<pack>-<version>-<k>of<n>.tar`, each under 1.9 GiB, whole
  files only, `manifest.json` first in every volume. A layer over 1.9 GiB is split in the pipeline (C1), never
  byte-split.
- A small index, `packs.json`, is generated from the bundles (`bundle.json`). It lists per pack: id, name,
  version, manifest sha256, total bytes, and the volumes with name, size, sha256, release URL and the files each
  holds. It is published two ways:
  - as a release asset, for the native app and scripts;
  - with the web viewer on GitHub Pages (same origin, so no CORS), so the viewer can list packs and their volumes.
- Web viewer: a "Get packs online" list from `packs.json`. Each volume is a link the user opens in Safari; Safari
  saves it to Files > Downloads. Then Storage > Import from Files, selecting the volumes. Import checks every file
  against the manifest (0011). Updates: compare the local manifest sha256 with `packs.json` and name the volumes that
  hold changed files.
- Native app: downloads volumes directly (no CORS in native code), extracts them, and diff-syncs by manifest
  hashes. LAN sync (0004) stays as the other source.
- Laptop: stays master and backup. `packs/` and `packs/_dist/` stay git-ignored; nothing is committed. Publishing
  is an owner action (steps below). Claude Code never publishes.
- Licences, all redistributable:
  - Public domain (US Government works): NAIP (USDA FSA), NOAA ENC, NOAA NGS imagery, USGS 3DEP / NHD / PAD-US /
    NWIS, NPS, USFS, BLM.
  - RIDB (Recreation.gov) data: open data. Its exact licence terms are not verified here.
  - OSM-derived layers (`land`, `inland-water`, and any GeoPackage with OSM data) are ODbL 1.0 databases: (c)
    OpenStreetMap contributors. Each release note states this, and the attribution in the pack styles and viewers
    stays.

## Owner steps when accepted
1. Build and bundle: `python -m gisnav bundle --region south-florida` and `--region greater-yellowstone`
   (output in `packs\_dist\<pack>-<version>\`). Then `python -m gisnav release-index` (to be written after
   acceptance) writes `packs\_dist\packs.json` and the copy for the viewer.
2. github.com/pr9r77kvmb-eng/gisnav > Releases > Draft a new release > tag `data-2026.12` (create on publish), title
   "Data 2026.12".
3. Drag in every `.tar` from both `packs\_dist\...` folders and `packs.json`. Paste the release note (licences
   above). Publish.
4. Tell Claude Code the release is up. It commits the viewer copy of `packs.json` and asks you to push (Pages
   redeploys).

## Alternatives considered
- Git LFS: 1 GiB storage and 1 GiB/month on the free tier. Rejected.
- Packs as Pages files: per-file limit and roughly 1 GB site size. Rejected.
- A free CORS-enabled object store (Cloudflare R2 free tier, 10 GB): direct web-viewer downloads would work, but it
  needs an account the owner would create, and a card for R2. Not chosen; open option if Files-app import proves
  clumsy.
- Keep LAN-only (0004): friends could not get packs. Rejected by the owner.

## Consequences
- Friends use the web viewer: two taps per volume to download, then one import. The native app can automate it.
- CLAUDE.md changes only after the owner accepts this record: the data-quarantine rule gains "release assets are
  published by the owner from packs/_dist; nothing under data/ or packs/ is committed".
- Each refresh adds a release. Old releases can be deleted by the owner to keep the list short (no storage limit
  forces it).
