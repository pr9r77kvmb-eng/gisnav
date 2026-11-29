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
