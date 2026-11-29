Model: Opus, high effort. The remaining work mixes web-viewer architecture (tracking), chart-safety tests (duplicate bands) and a multi-source imagery build plan.

# Phase 1b handoff (written 2026-11-29 at the end of a long session)

## Project and goal
Offline GIS + marine nav platform. Repo: C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV (public:
github.com/pr9r77kvmb-eng/gisnav). Phase 1 = docs/handoff-phase1.md plus its 2026-11-29 addendum (sections A-F; the
addendum wins where they conflict). This file records what is done and queues the rest. Read first: CLAUDE.md,
docs/handoff-phase1.md (addendum), docs/phase1-issues.md (status table, kept current), docs/decisions/INDEX.md,
docs/decisions/0011, 0013-0016.

## Done and verified (commits on main; the first three are pushed)
- fc2850a, 1046493: **web viewer offline (addendum B)**.
  - How it works: packs are stored in OPFS (blobs/<sha256> plus an IndexedDB catalog). The service worker caches
    the app shell only, versioned by BUILD (scripts/stamp_sw.py). There is a Storage screen; downloads come from a
    pack server (CORS for the Pages origin) and imports come from Files (`python -m gisnav bundle` .tar volumes).
  - Red-team findings fixed:
    - a failed partial update keeps the old version (the new one waits in `pending`);
    - start-up never waits on the network;
    - read errors retry with a fresh File, then name the pack;
    - copies resume and short writes are caught; Deep check re-hashes every file;
    - Wake Lock during copies; an inline watchdog reports a viewer that did not start.
  - Decision 0011 PROPOSED.
  - Tests: tests/test_viewer.py, headless Chromium at DPR 3, incl. cross-origin download and partial update.
  - CI: .github/workflows/viewer-pages.yml ran on macOS WebKit and the **full OPFS test passed** (run
    46322976676). Its deploy job failed only because Pages was not enabled yet.
- bc1659c: **disclaimers removed (A2)** in packs, the web viewer and the iOS app. Pack format 0.2.0: no
  `not_for_navigation`; the schema still accepts 0.1.0. iOS reads 0.1.x and 0.2.x. CLAUDE.md hard rule updated.
  Decision 0013 PROPOSED. iOS CI run 46322976565 **green**: the new IPA is ready, but the owner must re-sign it before
  the phone accepts 0.2.0 packs.
- dbe83f9: **trails on top + USGS topo look (C2)**.
  - Trails: own band 880-899; black dashes on a light casing; difficulty by dash length.
  - Style: US Topo colours (contours, woodland, water, red major roads).
  - Test: tests/test_land.py::test_trails_draw_above_every_non_label_layer.
  - Screenshots: docs/screenshots/*-before.png / *-after.png.
  - Decision 0015 PROPOSED. Sources: usgs.gov US Topo cartographic specification pages. The classic symbol sheet on
    pubs.usgs.gov returned 403 and was not read.
- f18309f: test race fix.
- **D2 de-duplication (committed with this file)**: derived land source-layer `protected_label` (one point per named
  PAD-US unit) used by `land-protected-label`; NPS peak names lose an embedded elevation; named peaks/passes
  de-duplicate within 300 m. Config `dedupe.*` in src/gisnav/config/land.yaml; tests in tests/test_land.py; decision
  0016 PROPOSED. Verified: "Cutler Wetlands" and "Mangrove Preserve" have 1 label point each
  (docs/screenshots/sf-z12-cutler-bay-d2.png); no GY peak name contains an elevation.
- Decision 0014 (pack hosting on GitHub Releases, amends 0004) drafted, PROPOSED.
- Packs on disk: south-florida 0.1.11 (7 layers, 108.8 MB, with the imagery-shallow demo via
  GISNAV_OPTIONAL_LAYERS=imagery-shallow; rebuild SF with that set) and greater-yellowstone 0.1.6 (6 layers,
  380.7 MB). Re-read from packs/<id>/manifest.json.

## Verified facts vs assumptions
- Verified:
  - GitHub release assets send no CORS headers (tested 2026-11-29), so the web viewer cannot download them; it
    imports them from Files.
  - Playwright's Windows WebKit has no OPFS sync access handles; macOS WebKit does.
- Assumed, not verified:
  - GitHub release limits (2 GiB per asset, no total or bandwidth cap): owner's chat check.
  - iOS Home Screen app storage persistence and eviction: the iPhone test (docs/iphone-setup.md G) is the check.

## Owner actions / open questions (ask in one batch)
1. **Enable Pages**: Settings > Pages > Source: GitHub Actions. Then re-run viewer-pages. The URL will be
   https://pr9r77kvmb-eng.github.io/gisnav/.
2. **iPhone offline test**, docs/iphone-setup.md F and G. Record the results table in docs/phase1-issues.md (row B).
   This is the addendum F1 checkpoint.
3. **Re-sign the new IPA** with Sideloadly; the ios-build artifact is from run 46322976565. The current install
   expires about 2026-12-06. Remind the owner.
4. Decisions to accept, edit or reject: 0011, 0013, 0014 (hosting; CLAUDE.md data-quarantine wording changes only
   after acceptance), 0015, 0016.
5. A3 answered by the owner on 2026-11-29: "shallow water imagery and lakes only on both packs. No need for land
   sat imagery at all." Recorded in decision 0017 (PROPOSED). Build no land imagery.
6. O1 (lake imagery) is now part of 0017. Owner set: max zoom = native source detail (SF z19, GY lakes z18) and
   WebP q90, falling back to q85 if a pack does not fit within 80 % of the web app quota the iPhone reports
   (Storage screen); ask if q85 does not fit either. Still open: the minimum lake size. Run a Biscayne Bay pilot at z18/z19 q90 first, then bring the
   measured sizes to the C checkpoint (budget guard).

## Next tasks (numbered; each ends at a natural break with its check)
1. **B4 web tracking**, in src/gisnav/viewer/tracks.js. Add it to the sw.js SHELL list and run
   scripts/stamp_sw.py.
   - Toggle on the map screen; IndexedDB stores `tracks` and `points` already exist in store.js.
   - Thresholds in one config: 5 s or 5 m, drop accuracy > 30 m, drop jumps > 40 kn. A gap > 60 s is drawn dashed.
   - Track list: show/hide, colour, rename, delete with confirmation, "Hide all past tracks", GPX export.
   - Optional Wake Lock toggle.
   - Hook: `pos.listeners` in app.js receives every fix.
   - Write decision 0012 "web viewer scope and tracking" (PROPOSED).
   - Check: Playwright test with a mocked geolocation (context.set_geolocation plus moves) covering logging, the
     gap dash, persistence across reload, and GPX contents.
2. **Phase 1 step 2: duplicate-band test** for aids and lines from the raw .000 cells (the 0003 rules). Run it first
   on Goulds Canal (-80.33, 25.53) and report issue D3. Fix the tiling if it is real. Check: slow test passes; the
   raw-ENC hazard test still passes.
3. **Step 4 viewer UI and owner items**:
   - O4 layer presets, defined in style metadata so both viewers read them;
   - O3 ownership legend and check;
   - O2 offline search, from a per-pack name index written by the pipeline. Tell the owner what it can and cannot
     find.
   - The iOS StyleResolver needs the presets too. Ask before pushing ios/.
4. **C full packs and water imagery (decision 0017: no land imagery)**:
   - SF: shallow mask plus lakes. GY: lakes only. Build a lake mask from the inland-water `water` polygons.
   - The size, source and coverage checkpoint comes before any download (budget guard). Gap-fill order:
   1. NOAA NGS/OCM ortho mosaics;
   2. USGS coastal orthomosaics;
   3. a Sentinel-2 composite.
   - No commercial imagery. Split layers over 1.9 GiB. Record the per-area source and vintage, and D4/no-imagery
     gaps, in the manifest.
   - Decision on gap-fill sources (PROPOSED).
5. Phase 1 steps 6-8:
   - an all-water tiny bbox skips terrain;
   - a Planetiler proposal;
   - the QGIS/QField gate;
   - docs: README status; ios-build-and-install.md (SideStore 503 and weekly Sideloadly re-sign; section 6 still
     says private repo).

## Constraints that still apply
- Free only. Budget guard: ask before any single download over 20 GB or with free disk under 150 GB (391 GB free on
  2026-11-29).
- No pushes without the owner's OK; the owner OK'd only the 2026-11-29 push.
- Pack contract changes need a PROPOSED decision.
- 0003 hazards stay visible at every zoom.
- Never set a decision status other than PROPOSED.
- Keep phase1-issues.md current.

Follow the session-handoff rule in C:\Users\Pierre\Desktop\Claude\CLAUDE.md again: plan at 350k, target 400k, write
docs/handoff-phase1c.md at the target.
