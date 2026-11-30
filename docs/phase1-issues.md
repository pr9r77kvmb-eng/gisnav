# Phase 1 issues

Current state, overwritten as items move. Kinds: **pack style** = fixed once in the pipeline or style, both viewers
get it; **viewer UI** = web viewer (src/gisnav/viewer) and SwiftUI app (ios/) are separate code; **pipeline** = data
build. Work order follows docs/handoff-phase1.md section F; "Step" is the F step that carries the item.

| # | Issue | Where seen | Kind | Proposed fix | Step | Status |
| --- | --- | --- | --- | --- | --- | --- |
| D1 | "Not for navigation" banner overlaps the scale bar | native app, Cutler Bay | viewer UI + pack style | Superseded by A2: banner deleted in both apps | 2 | done (native: after the new build is installed) |
| D2 | Duplicate POI labels ("Cutler Wetlands" x3, "Mangrove Preserve" x2; NPS peaks doubled in GY) | native app; Phase 0 report | pipeline | Cause: per-polygon protected-area labels and NPS peak names with the elevation inside. Fix: protected_label points, peak name cleanup, 300 m peak dedupe (decision 0016) | 2 | done; packs SF 0.1.11, GY 0.1.6; screenshots *-d2 |
| D3 | Dense unbroken run of lateral marks on the Goulds Canal channel | native app | pipeline | Duplicate-band test from the raw .000 cells (step 2 of the handoff); fix the tiling if two bands draw the same aid | 3 | open |
| D4 | Rectangle with no imagery south of Cutler Bay | native app | pipeline | Confirm it is a NAIP footprint gap; fill it from the C gap-fill sources and record any remaining gap in the manifest | 5 | open |
| O1 | Satellite imagery for the lakes around Jackson / Yellowstone | owner | pipeline | Owner ruling 2026-11-29: water imagery only, both packs (SF shallow mask + lakes; GY lakes), no land imagery (decision 0017). Max zoom = source detail (SF z19, GY z18), WebP q90; pilot, then size estimate before download | 5 | open |
| O2 | Search box: how accurate and intuitive would it be? | owner | pipeline + viewer UI | Offline name search from a small index per pack (places, peaks, lakes, rivers, trails, trailheads, campsites, protected areas, marinas, ramps, named marine areas). Finds only named features in the pack: no street addresses, no businesses beyond OSM POIs. Prefix and typo-tolerant matching, ranked by kind and distance from the map centre | 3 | open |
| O3 | Do the ownership layers work, and are they easy to use? | owner | pack style + viewer UI | Check the PAD-US / agency layers render and that tapping shows owner, manager and access. Add a small legend and an "Ownership" preset | 2-3 | open |
| O4 | Layer presets per kind of view | owner | pack style + viewer UI | Presets defined once in the style metadata so both viewers read them: Boating (chart, depths, aids, shallow imagery), Hiking (topo, trails, contours, hillshade), Ownership (land ownership fills, boundaries, roads), Imagery (imagery plus labels). Custom layer choices stay possible | 3 | open |
| A2 | Remove all disclaimers, both apps | owner (addendum) | viewer UI + pack style | Includes the manifest key `not_for_navigation`, removed now (owner, 2026-11-29); format 0.2.0; iOS reads 0.1.x and 0.2.x (decision 0013) | 2 | done in code and packs (SF 0.1.9, GY 0.1.4); iOS build needs push + re-sign |
| B | Web viewer blank offline ("Response served by service worker is an error") | iPhone, 2026-11-29 | viewer UI | OPFS pack storage, shell-only service worker, stable GitHub Pages origin (addendum B, decision 0011) | 1 | built and tested headless (Chromium); WebKit full run on macOS CI after push; iPhone test (docs/iphone-setup.md G) open |
| B4 | Web viewer tracking | owner (addendum) | viewer UI | Rec toggle, breadcrumbs with dashed gaps, track list, GPX export, wake lock (addendum B4, decision 0012) | 3 | built and tested headless (Chromium, mocked GPS); iPhone test docs/iphone-setup.md H open |
| C2 | Trails on top, USGS topographic style | owner (addendum) | pack style | Trail band 880-899, black dashes on light casing, difficulty by dash; US Topo colours (decision 0015) | 2 | done; packs SF 0.1.10, GY 0.1.5; screenshots *-before/*-after |
| R1 | All-water tiny bbox fails in terrain instead of skipping | Phase 0 report | pipeline | Skip terrain when the land mask is empty | 6 | open |
