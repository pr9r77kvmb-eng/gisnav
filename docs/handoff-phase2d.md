Model: Opus (or Fable), effort high: applies the POI review to the priority classes, then rebuilds imagery masks and stores incrementally (pipeline numerics, network budget).

# Handoff: Phase 2 Bahamas, imagery built

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). Phase 2 builds the Bahamas pack under decisions
0020-0024 (ACCEPTED 2026-11-30) and 0025 (native app frozen, HTML viewer only). Phase 1 is still open: nothing may
change the south-florida or greater-yellowstone packs; shared modules change only backward-compatibly.

Read first: CLAUDE.md (both levels), this file, docs/bahamas-imagery-hierarchy.md (sections 4-5), docs/handoff-phase2c.md
(owner rulings, still valid), src/gisnav/imagery/bahamas.py.

## State (verified, commits on phase2-bahamas)
- 5c09e4a decision 0025 follow-ups (0006/0010 notes, ios guide note, README, CLAUDE.md, phase1-issues won't-do rows).
- 478afb8 task 1: S2 area = all imagery water (`priority.outside()`, `priority.s2_area()`); estimate S2 187.1 MB.
- c299dc1 task 2: held-out NOAA check, all four bands pass; data share 0.501 (5 of 10 blocks) vs 0.691 assumed.
- 6ecf525 + 81c95af task 4 code: `gisnav.imagery.bahamas` (masks, build_s2, build_noaa, package), water.py `hi`
  (per-block read zoom, narrow mask above z18), `snap`, block-level failure tolerance, Dorian alpha band kept
  (`SOURCES["noaa-dorian"]["bands"] = None`), style fragment with three layers.
- eeb2917 task 4 built and packaged (figures in hierarchy doc section 4):
  - packs/bahamas/tiles/imagery-s2.pmtiles 152.5 MB z8-14 (estimate 187.1).
  - imagery-noaa.pmtiles 148.7 MB z15-17 + imagery-noaa-detail.pmtiles 697.5 MB z18-19 = 846.2 MB (estimate 552.9,
    range 378-1,004). Total 998.7 MB.
  - Stores: data/work/bahamas/imagery/water-bahamas-s2-q90.sqlite (4.0 GB, 2,031 z12 blocks) and
    water-bahamas-noaa-q90.sqlite (1.09 GB, 2,439 z15 blocks, none failed); masks.gpkg (s2 119,222.3 km2,
    noaa 2,127.4, noaa_hi 523.5); manifest part data/work/bahamas/imagery/manifest-part.json.
  - Build times: S2 about 2.5 h (render 1 h, then the pyramid loads 3.85 GB of z14 PNGs, slow while NOAA wrote to
    the same disk); NOAA 2.4 h at 4 workers. Reads: S2 13.82 GB planned, NOAA about 6.7 GB.
- Full pytest at eeb2917: 251 passed, 2 skipped (8.8 min).
- `docs/phase1-issues.md` has an uncommitted O7 row from another session; not ours, leave it.

## Open issues
- NOAA bytes 846 MB are above the held-out re-pricing (490.9-677.4 MB) though inside the original range. Not
  explained. Cheapest check: per-zoom bytes of the store against the estimate's per-zoom densities
  (data/work/bahamas/bench/heldout-check.json, priority/estimate.json); report only, no decision depends on it
  unless the pack nears 1.9 GiB per volume (it is about 1.0 GB).
- Native-app statements outside the 0025 commit's scope (owner to decide whether to annotate): decisions 0004
  (lines 6, 35), 0011 (32, 66, 93, 95), 0012 (12, 45), 0013 (33), 0014 (29, 35, 67), 0018 (26); docs/nmea-input.md
  sections 7-8; historical phase0 log/prompt/report.
- Owner rulings still pending from 2c: CC BY-NC layers (ruling 6); optional sign-ups unused until the owner says
  the accounts exist (ruling 7).

## Next tasks
0. Blocked until the POI review chat has finished: data/work/bahamas/review/decisions.json had 120 of 120 verdicts
   null at 2026-11-30 20:10. Then: apply the verdicts to poi-verified.geojson (keep a copy of the old file; verified
   -> confidence med; demote -> drives_imagery false; move/redraw -> new geometry, confidence med; drop -> remove),
   rebuild classes.gpkg (68 min; now also writes layer `outside`), rerun `python -m gisnav.estimate_bahamas`.
   Check: class areas and estimate.json reported against the 2026-11-30 figures.
1. Imagery after task 0: `B.masks(force=True)`. The stores were built from the old masks, so blocks whose mask
   changed hold stale alpha. Do not rebuild from scratch (S2 about 2.5 h and 13.8 GB, NOAA 2.4 h and 6.7 GB):
   write a small helper that deletes from `done`, `tiles` and `base` the blocks touching the symmetric difference
   of old and new masks (keep a copy of the old masks.gpkg first), then rerun build_s2 / build_noaa (they resume)
   and `B.package()`. Tests first. Check: package() succeeds, layer sizes reported against eeb2917.
2. The rest of the Bahamas pack is not defined yet (only imagery is in packs/bahamas). Ask the owner for the next
   scope (vector layers, manifest assembly, viewer test) in one batched question with a recommended default.

Follow the session-handoff rule in CLAUDE.md again: plan from 350k, target 400k, ceiling 500k. A compacted history
counts as over the target.
