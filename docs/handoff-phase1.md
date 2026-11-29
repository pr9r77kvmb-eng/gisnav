Goal
Start Phase 1 of the Offline GIS + Marine Nav platform: fix what the first real-device test showed, close the chart-duplicate gap, build full-region imagery at the accepted caps, and reach the Phase 1 gate (packs open in QGIS and QField). Work in the order below and stop at each checkpoint for the owner.

Context
- Repo: C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV (public: github.com/pr9r77kvmb-eng/gisnav). Read CLAUDE.md, docs/phase0-report.md, the end of docs/phase0-log.md (section "owner actions") and docs/decisions/INDEX.md first.
- Decisions 0001-0010 are ACCEPTED by the owner (2026-11-28). Rulings appended to 0002 (no WSL2/Tippecanoe; GeoPackages stay off the phone pack unless GISNAV_SHIP_FEATURES=1), 0003 (follow-ups: text labels displacing shoal soundings; feet snapping rounds up to 0.17 ft deeper), 0006 (repo public, unlimited macOS minutes), 0007 (land z15, shallow z17, WebP q85; WebP condition now met).
- Phase 0 owner actions are done: mkcert CA trusted on Windows and on the iPhone; web viewer works over HTTPS; iOS CI run #1 passed first time (3 min 48 s, IPA 3.52 MB); GisNav installed on an iPhone 17 Pro Max, iOS 27.2.1, via Sideloadly 0.72 (bundle local.gisnav.offline); Wi-Fi sync into the native app works; native app renders south-florida from local PMTiles, and WebP (imagery-shallow, alpha) decodes on the phone. Risks 1 and 2 of the Phase 0 report are closed.
- SideStore is NOT working: sign-in fails with Apple HTTP 503 (SideStore issue #1745, since 2026-11-20). The owner re-signs with Sideloadly weekly for now. The current install expires about 2026-12-06.
- The laptop's LAN IP changes (192.168.1.154 on home Wi-Fi, 172.20.10.10 on the iPhone hotspot); the server re-issues its certificate automatically.
- Issues seen on the device (owner's screenshot, Cutler Bay / Biscayne Bay, native app):
  1. The red "Not for navigation" banner overlaps the scale bar (top left).
  2. Duplicate POI labels: "Cutler Wetlands" x3, "Mangrove Preserve" x2 (the Phase 0 report already lists POI clutter and duplicated NPS peak labels in GY).
  3. A dense unbroken run of lateral marks on the Goulds Canal channel: possibly correct, possibly the same aids drawn from two ENC bands.
  4. A rectangular block with no imagery south of Cutler Bay (likely a NAIP footprint gap; unverified).
- The owner also has a list of UI and map-style issues from the web viewer and the app. Ask for it at the start (step 1) and sort each item as "pack style" (fix once in the pipeline style, both viewers get it) or "viewer UI" (web viewer and SwiftUI app are separate code).

Constraints
- All CLAUDE.md hard rules apply: free only; "Not for navigation" on every chart view; data/ and packs/ git-ignored, never commit data, keys or certificates; budget guard (stop and ask before any single download over 20 GB or free disk under 150 GB); no admin installs or reboots; LAN-only server.
- The pack contract (docs/pack-format.md, schemas/manifest.schema.json, decision 0001) must stay backward compatible. A breaking change needs a PROPOSED decision and the owner's approval first.
- Chart safety rules from 0003 stay: hazards visible at every zoom, one band per location, the raw-ENC hazard test must keep passing.
- iOS: free Apple ID only; keep the bundle id local.gisnav.offline so a Sideloadly re-sign keeps the owner's packs. Every iOS change is checked by the GitHub Actions run (pushes touching ios/ trigger it; you may push only when the owner says so, so ask before pushing).

Steps
1. Ask the owner for their UI/style issue list. Combine it with the four device issues above into docs/phase1-issues.md (columns: issue, where seen, pack style or viewer UI, proposed fix, status). Checkpoint: show the owner the table and agree the order.
2. Duplicate-band check for lines and aids (Phase 0 report, scope item 4): write a slow test that reads aids (BOYLAT, BCNLAT, BOYCAR, BCNCAR, LIGHTS and the other aid classes in the marine config) and line features straight from the raw .000 cells, maps each to the band that should draw it at each zoom (0003 rules), and fails if the tiles hold the same object from two bands at one location. Run it on the Goulds Canal channel first (around -80.33, 25.53) and report whether issue 3 is real. Fix the tiling if it is.
3. Fix the "pack style" items from step 1, including POI label de-duplication (same name within a distance threshold, keep one; propose the threshold) and issue 1 if it is in the style. Rebuild both packs (python -m gisnav build --region <id> --layers all; finished steps are skipped).
4. Fix the "viewer UI" items: web viewer under src/gisnav/viewer, iOS app under ios/. For issue 1, move the scale bar or the banner so neither covers the other in both viewers. Before asking to push iOS changes, make sure the iOS unit tests still describe the behaviour.
5. Full-region imagery at the accepted caps (0007): south-florida land z15 plus imagery-shallow z17 over the full shallow mask; greater-yellowstone land z15; WebP q85. Phase 0 only built sizing archives for sub-boxes, so add a full-build mode to the imagery group (keep the sizing study available). Estimate download volume and build time from the Phase 0 numbers and tell the owner before starting. Ship through GISNAV_OPTIONAL_LAYERS (off by default in the style). Record the NAIP coverage gaps (issue 4) in the manifest or the layer description.
6. Robustness items from the Phase 0 report: an all-water tiny bbox must skip terrain instead of failing; propose (do not switch silently) Planetiler as the default for OSM land tiles per 0002; drop duplicated peak elevation labels from NPS data.
7. Phase 1 gate: open each pack in QGIS and QField (docs/qfield.md; vector PMTiles need pmtiles_to_mbtiles for QGIS). Write down exactly what works and what does not.
8. Docs: update docs/ios-build-and-install.md (section 6 still says the repo is private by default; add the SideStore 503 status and the weekly Sideloadly re-sign as the current method). Update README status.

Acceptance checks
- python -m pytest passes (fast and slow), including the raw-ENC hazard test and the new duplicate-band test.
- Both packs rebuild and validate against the schema; per-layer size report regenerated; pack sizes with imagery reported against the 0007 targets (SF about 1.1 GB, GY about 1.8 GB).
- Screenshots of the fixed issues (web viewer through scripts/screenshots.py) saved in docs/screenshots/.
- If ios/ changed: ask the owner to push, then confirm the ios-build run is green.
- docs/phase1-issues.md shows every item's status.

Decision log
Draft a PROPOSED record (docs/decisions/README.md format, added to INDEX.md) for any new rule: POI de-duplication threshold, the imagery full-build mode and its encoding/coverage rules, a Planetiler default for OSM, and any change to label/sounding priority (the 0003 follow-up). Never set a status other than PROPOSED.

Check before inventing
Look for an existing convention in CLAUDE.md, docs/ and src/gisnav/config before adding any new file, config key or test pattern.

Git
Commit at sensible checkpoints with descriptive messages. Do not push unless the owner says so. Follow the context budget in CLAUDE.md (target 400k, ceiling 500k): at the target, finish the current step and write docs/handoff-phase1b.md.

Report back
A short summary: files changed, checks run and results, pack sizes, which issues are fixed, which are open, and questions for the owner.

---

# Addendum 2026-11-29 (owner chat session, after the handoff above was written; not yet run)

Run the original Phase 1 handoff above AND this addendum together, in one session. Model: Opus. Where this addendum
conflicts with the text above or with CLAUDE.md, this addendum wins: the owner gave these instructions in chat on
2026-11-29. Where something stays unclear, stop and ask the owner; do not guess. Context budget per CLAUDE.md.

## A. What the owner decided in chat (summary)

1. Two apps, two roles.
   - The sideloaded native app (ios/, GisNav) is the main app and continues as Phase 1 describes.
   - The web viewer (src/gisnav/viewer) becomes the owner's offline backup "paper map": it must work fully offline
     on the iPhone with no laptop, no server and no network. It shows a live GPS fix while open, plus a simple
     breadcrumb track (B4). It has NO NMEA, Signal K, Simrad or other connectivity, and no background tracking.
   - Friends may use the web viewer too, so it must not depend on the owner's laptop or LAN.
   - The chat once suggested putting the native app "on hold". That was before anyone checked that the native app is
     already installed and working. Ignore it. Native work continues.
2. Remove ALL "Not for navigation" text and safety disclaimers in both apps: the red banner, the attribution text, the
   popup footer `.nfn` divs, the style name suffix, and any metadata only used to show a disclaimer. Personal use;
   the owner wants no disclaimers. This replaces Phase 1 issue 1 (banner overlaps the scale bar): delete the banner,
   do not move it. Update the CLAUDE.md hard rule "Label every chart view Not for navigation" to say the owner
   removed all disclaimers on 2026-11-29. Constraints line in the handoff above is superseded on this point.
   Keep source attribution (OSM ODbL, NOAA, USGS, NAIP); attribution is a licence requirement, not a disclaimer.
3. Download and build BOTH packs fully: every layer group at the accepted caps (0007: land imagery z15, WebP q85),
   nothing skipped. For south-florida, the shallow-water imagery must be COMPLETE over the whole shallow mask, not
   only where NAIP exists (see C). Budget guards in CLAUDE.md still apply (ask before any single download over
   20 GB or free disk under 150 GB). Open question for the owner at the step 5 checkpoint:
   - Earlier in chat the owner said inland/large-zoom satellite imagery has little value and shallow-water imagery is
     what matters. Confirm whether to build land z15 imagery for both regions (0007: about 0.4 GB SF, about 1.4 GB GY)
     or ship shallow imagery only. Default if no answer: build it per 0007, as an optional layer, off by default.
4. Map style: trails always drawn on top and highly visible, in the style of USGS topographic survey maps (C2).
5. Tracking: simple only. Web viewer: tracking toggle, session breadcrumbs, saved tracks that are easy to hide (B4).
   Dropped after discussion: iOS Shortcuts location loops, Overland GPS Tracker integration, Signal K/NMEA in Safari,
   AirPlay to the Simrad. Parked: GPX import of tracks recorded elsewhere (Simrad SD card, watch, Overland).
6. Pack hosting: the owner wants the packs (imagery included) hosted on GitHub so friends can download them; the
   laptop stays master and backup (D). This changes 0004 and needs a PROPOSED decision first.

## B. Web viewer: make it work offline (do this FIRST; it is broken for daily use)

Observed 2026-11-29 09:58: after the Home Screen web app sat closed overnight, the app shell loaded (Layers button,
zoom, GPS dot) but the map was completely blank at every zoom. Toast: "Response served by service worker is an error".
The phone was on Wi-Fi; the laptop server was not reachable.

Root cause (from the code, check it yourself first):
- sw.js is a best-effort cache by design. Pack range requests are network-first, and only byte ranges fetched before
  are cached. With the laptop off or on another network, every unviewed tile makes rangeFetch() return
  Response.error(). The Phase 0 log (22:40 entry) already notes "unviewed zooms blank".
- The viewer's origin is https://<laptop LAN IP>:<port>. The LAN IP changes (192.168.1.154 at home, 172.20.10.10 on
  the hotspot). iOS keeps separate storage per origin, so a Home Screen app added from one IP never sees data cached
  under the other.

Build this:
1. A stable origin for the web viewer shell. Recommended: GitHub Pages from the public repo (the viewer is static
   files). Then mkcert is not needed for the viewer, and friends can install it. Tell the owner the URL before
   enabling Pages; enabling it is an owner action. Keep serve.py working for the native app's Wi-Fi sync, which is
   unchanged.
2. Store packs on the phone, completely. Each pack's PMTiles files go in the Origin Private File System (OPFS), not
   the Cache API. Read them through a custom pmtiles Source that does range reads straight from the OPFS file, so tiles
   never go through the service worker. Also store the pack's style, glyphs, sprites and manifest locally.
3. Ways to get a pack in:
   - (a) Download from a URL. The GitHub Release asset URL once D lands; the LAN server URL until then.
   - (b) Import from the Files app with a file picker.
   - Both show progress, check bytes/hash against the manifest, and record the pack in an IndexedDB catalog.
   - Packs can be multi-GB: stream to OPFS in chunks and never hold a whole file in memory.
4. sw.js covers only the app shell, with a versioned cache name. It deletes old shell caches only after the new one
   is fully installed. It must not intercept pack or tile requests, and it must never return Response.error() for a
   navigation request; return a readable offline page instead.
5. Call navigator.storage.persist() on first run and after every import. Show the result.
6. Storage screen (from Layers):
   - "persisted" yes/no, and usage/quota from navigator.storage.estimate();
   - every pack with its size, a "verify" action that test-reads a tile, and delete with confirmation;
   - a "check for updates" action that compares local manifests with the source and downloads changed files only
     (reuse the manifest file hashes already used for the native app's diff-sync).
7. A missing or unreadable pack shows a message naming it and offering re-download or import. Never a blank map.
8. Test: desktop Chrome and Safari/WebKit with the network off (hard reload, close and reopen). Then write the exact
   iPhone test for the owner:
   - add to Home Screen from the Pages URL, download south-florida;
   - Airplane Mode, force-quit, reopen;
   - pan and zoom across Key Largo, Biscayne Bay, Key West and the Dry Tortugas at every zoom.

## B4. Web viewer tracking (small; after B)

- One-tap tracking on/off toggle on the map screen. The live position dot always works; the toggle only controls
  logging. Turning it ON starts a new track (default name "Nov 29 09:26"). If the app is closed or locked while ON,
  reopening resumes the same track.
- iOS stops web-app geolocation when the screen locks or another app is in front; do not fight it.
- Logging from watchPosition (high accuracy):
  - save a point after 5 s or 5 m, whichever comes first;
  - drop fixes with accuracy worse than 30 m, and jumps implying more than 40 kn;
  - put these thresholds in one config object;
  - store lat, lon, time, accuracy and speed in IndexedDB.
- Drawing:
  - the active track is a solid line that grows live;
  - a gap of more than 60 s with no fixes is a thin dashed segment, so it is never mistaken for a path actually taken.
- Track list (one tap from the map):
  - name, date, distance in nm and duration;
  - per-track show/hide, colour and rename, and delete with confirmation;
  - one "Hide all past tracks" button; the active track always stays visible;
  - visibility persists across launches;
  - GPX export per track.
- Optional keep-screen-awake toggle (Screen Wake Lock) for when the owner wants a continuous track.

## C. Full packs and complete shallow-water imagery (extends step 5 above)

1. Build both packs fully at the accepted caps, as in step 5 above and A3. Estimate download volume and build time
   first and tell the owner. Split any file over 2 GiB (the GitHub Release asset limit; see D) by zoom band or
   sub-area, and add the parts to the manifest.
2. Complete shallow imagery for south-florida, z17, WebP q85 with alpha, over the whole 0-20 ft shallow mask
   (Naples - Fort Lauderdale - Key West - Dry Tortugas):
   - 0007 measured that only about 50 % of the shallow mask (6 653 of 13 301 km2) lies inside NAIP. NAIP quads stop
     near land, so the Gulf shelf off Collier and western Monroe, parts of Florida Bay and the outer Atlantic shelf
     have no pixels. The owner wants that gap filled.
   - Fill it from free public-domain sources in this priority order, and record the source and vintage per tile area
     in the manifest:
     1. NOAA NGS / Office for Coastal Management ortho mosaics via the NOAA Digital Coast Data Access Viewer
        (coast.noaa.gov/dataviewer; CC0). Examples already seen: the 2023 NOAA NGS 4-band mosaic of Western Florida
        Bay (InPort item 76332) and Big Carlos Pass 2016. These are high resolution but in strips; find what covers
        the gap.
     2. USGS coastal swath orthomosaics (for example the USGS St. Petersburg Coastal and Marine Science Center
        Gulf-coast flights).
     3. A Sentinel-2 cloud-free composite (10 m) for whatever is still uncovered. Label it as lower resolution (useful
        to about z14; MapLibre overzooms above that).
   - Before downloading, report coverage percentage per source and the estimated download size and pack size, and get
     the owner's go-ahead (budget guard).
   - Do NOT use Esri, Google, Bing or other commercial basemap imagery. Their terms forbid bulk caching, and the packs
     will be public (D).
   - Write a PROPOSED decision for the gap-fill sources and how mixed resolution/vintage is shown, or append to 0007's
     follow-ups if the owner prefers.
3. Record any remaining NAIP/no-imagery gaps (issue 4 of Phase 1) in the manifest or the layer description. No
   imagery is not the same as no water.

## C2. Trails on top, USGS topographic survey style (pack style; both viewers)

Current state (src/gisnav/style/fragments/land.json):
- land-trail is order 745, minzoom 10, width 0.8 to 2.2 px, coloured by difficulty in reds/orange, dashed;
- land-trail-urban is order 740;
- trail labels are order 1002.
Too thin to read over hillshade or imagery. The web viewer's group reorder (sortedLayers/applyToMap in app.js) can
also push trails under other groups.

1. Always on top: trail lines draw above every non-label layer, in both viewers: landcover, hillshade, contours,
   imagery (land and shallow), protected areas, boundaries, roads, tracks, rail and marine areas. Raise their
   gisnav:order above the highest non-label layer in every fragment. Then make the web viewer's group reorder unable
   to move trails below that band. Check the SwiftUI/MapLibre Native app's layer ordering does the same
   (StyleResolver.swift). Labels and hazard symbols stay above trails; 0003 hazards stay visible at every zoom.
2. High visibility, in the style of USGS 7.5-minute topographic quads / US Topo:
   - trails as black (or near-black) dashed lines over a light halo or casing, so they stand out on imagery,
     hillshade and forest tint;
   - width about 1.5 px at z11 rising to 4 px or more at z16;
   - show from z9 or z10;
   - encode difficulty with dash pattern or weight (USGS style), not colour alone;
   - trail labels in a style matching the map, along the line.
   Verify the symbols against the USGS "Topographic Map Symbols" sheet and the US Topo symbology, and cite what you
   used in the commit or a decision.
3. Bring the land style toward the USGS survey-map look as a whole:
   - brown contours, with index contours heavier and labelled;
   - blue water and blue water labels;
   - green woodland tint over a white/very light base;
   - black cultural features (buildings, trails, minor roads);
   - red or red-cased major roads;
   - restrained colours and classic USGS-like typography, within the glyph fonts the packs already ship (check before
     adding fonts; a font change touches pack assets and the 0001 contract).
   Keep the night palette working. Marine chart styling (0003) is unchanged.
4. Rebuild the styles. Take before/after screenshots (scripts/screenshots.py) at GY z11, z14 (Jenny Lake) and SF
   z13, with and without imagery on, and save them in docs/screenshots/.
5. PROPOSED decision: "USGS topo visual style and trail priority".

## D. Pack hosting on GitHub Releases (PROPOSED decision first; changes 0004)

- Laptop stays master and backup. Packs are published as GitHub Release assets on the public repo, one release per
  data refresh (for example data-2026.12).
- GitHub facts (from GitHub docs, checked in chat):
  - each release asset must be smaller than 2 GiB; no limit on total release size or bandwidth;
  - normal repo files over 100 MiB are blocked;
  - Git LFS free tier is only 1 GiB storage and 1 GiB/month bandwidth, so do not use LFS for packs.
- A small top-level index (release manifest: packs, files, sizes, sha256, optional flags) lets both the web viewer and
  the native app download only what changed. The native app may keep LAN sync as an alternative source.
- Licences: everything published must be redistributable. NAIP, NOAA ENC, NOAA NGS, USGS and NPS are public
  domain. OSM-derived tiles need ODbL attribution in the pack and the viewers.
- Draft the PROPOSED decision (amending 0004; it touches the "LAN-only" and data-quarantine rules in CLAUDE.md
  because packs leave the laptop). Do not publish anything, and do not change CLAUDE.md for this, until the owner
  accepts. Publishing and enabling Pages are owner actions; write the exact steps.

## E. Corrections to earlier assumptions (for context)

- In chat the owner was given two standalone Claude Code prompts: "service worker/OPFS fix" and "tracking toggle +
  banner removal". They were written without access to this repo and are superseded by B, B4 and A2 here. Do not look
  for them.
- Sideloading: the 7-day free-Apple-ID re-sign stays (SideStore is down; see the handoff above). The current install
  expires about 2026-12-06. Remind the owner at the end of the session.

## F. Order of work and checkpoints

1. Phase 1 step 1 (owner's issue list) and B (web viewer offline fix). Checkpoint: the owner runs the iPhone offline
   test.
2. A2 (disclaimer removal) and C2 (trails/USGS style), done together with Phase 1 step 3 (pack style fixes).
   Checkpoint: screenshots.
3. Phase 1 step 2 (duplicate-band test) and step 4 (viewer UI), plus B4 (web tracking).
4. D: decision draft. Checkpoint: owner accepts or edits.
5. C (full packs and complete shallow imagery). Checkpoint before downloading: sizes, sources, coverage, the A3
   land-imagery question.
6. Phase 1 steps 6-8, with the docs updated for everything above (README, iphone-setup.md for the web viewer via
   Pages, ios-build-and-install.md).

Decisions to draft (PROPOSED only, added to INDEX.md):
- web viewer offline architecture (OPFS packs, shell-only service worker, stable Pages origin);
- web viewer scope and tracking;
- removal of disclaimers (records the owner's ruling and the CLAUDE.md change);
- USGS topo style and trail priority;
- pack hosting on GitHub Releases (amends 0004);
- shallow-imagery gap-fill sources.

Report back: as in the handoff above, plus the iPhone test results for B, final pack sizes per layer, shallow-mask
imagery coverage per source, and every open question.
