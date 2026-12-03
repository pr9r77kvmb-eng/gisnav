Model: Opus (or Fable), effort high: next work is the 0026 marine build for the Bahamas and the 0027 routing pilot (pipeline numerics, browser search), after the owner rules.

# Handoff: Phase 2 Bahamas, first usable pack built

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). Phase 2 builds the Bahamas pack under decisions
0020-0025 (ACCEPTED). Phase 1 is still open: nothing may change the south-florida or greater-yellowstone packs;
shared modules change only backward-compatibly.

Read first: CLAUDE.md (both levels), this file, docs/decisions/0026 and 0027 (PROPOSED), docs/handoff-phase2d.md
(task list this one continues), src/gisnav/coast.py, src/gisnav/imagery/bahamas.py (remask).

## Owner rulings 2026-11-30 (this session)
- POI review: later, in its own Sonnet chat (docs/handoff-phase2-poi-review.md); build on the current classes meanwhile.
- Next scope: all three at once: first usable pack, ENC for Cay Sal / Bimini, water routing design (O7).
- CC BY-NC: allowed for personal use (recorded in 0022, Consequences).

## State (verified, commits on phase2-bahamas)
- a9ce0b6 remask helper: `B.remask(dry_run=...)` recomputes masks, deletes stale blocks (S2 z12 / NOAA z15, incl.
  noaa_hi changes; S2 loses its z8-13 pyramid so render rebuilds it); backup masks-before-remask.gpkg until done.
  Real-data dry run with unchanged classes: 0 stale blocks (1.7 min). NOAA bytes explained in
  docs/bahamas-imagery-hierarchy.md section 4 (z18-19 P1-P2 water at the top of the pilot density spread).
- 3c32f8e first usable pack: layer `coast` (mask.coast step; land + water shallow/deep/inland; GEBCO + OSM sources),
  land group OSM-only for the Bahamas (AGENCY_REGIONS, MASK_REGIONS), must_contain countrycodes bs.
  `GISNAV_OPTIONAL_LAYERS=imagery-s2,imagery-noaa,imagery-noaa-detail python -m gisnav build --region bahamas
  --layers land` -> packs/bahamas 0.1.0: coast 7.23 MB, land 3.54 MB, imagery 998.7 MB; 5 layers 1,014.7 MB;
  search 765 names; routing 3.8 MB (1,003 components); must_contain 6/6; serve PackStore accepts it.
  data/work/bahamas/.done/mask.build.json was written by hand (mask.gpkg built 2026-11-30 11:52 before markers).
- 3bfee61 decisions: 0022 ruling; 0026 PROPOSED (16 fixed NOAA cells bands 3-5, clipped to marine_clip, OSM land
  stays the mask, LNDARE/COALNE out of tiles); 0027 PROPOSED (ENC band 3+ depth areas, charted-feet test,
  routing/depth.pmtiles, coarse+fine A* with string-pulling, NOAA high/low tide tables, Biscayne Bay pilot first).
- Full pytest at 3c32f8e: 263 passed, 3 skipped (2 = bahamas has no marine layer; 1 = WebKit OPFS).
- `docs/phase1-issues.md` has an uncommitted O7 row from another session; not ours, leave it.

## Open issues
- Not tested in the viewer yet: owner to open the Bahamas pack on the iPhone (python -m gisnav serve) and report.
- Bahamas style presets: hiking, ownership, imagery. Ownership is empty here; no boating preset until a marine
  layer exists (presets.yaml requires Depths/Aids). Fix with 0026 or drop ownership for regions without it.
- 0026 open point for the owner: licence line "copies are not official NOAA ENC" (manifest metadata only) - keep or drop under 0013.
- 0027 unverified: depth raster size (10-40 MB est.), iPhone search time, channel loss on an 8.7 m grid, neaps not
  run, cosine tide interpolation error, Bahamas cell datums.
- Still pending from 2d: POI verdicts (decisions.json 0/120), then task 0 (apply, rebuild classes.gpkg 68 min,
  estimate) and task 1 (`B.remask()`, resume build_s2 / build_noaa, `B.package()`, re-assemble).

## Next tasks (each ends with its check)
1. When the owner accepts 0026: marine group for bahamas per 0026 section 5 (tests first). Check: marine.pmtiles
   built, no feature outside marine_clip, 0003 hazard test passes, re-assemble, boating preset appears.
2. When the owner accepts 0027: step 1 pilot only (Biscayne Bay depth raster sample, size, channel loss, WebKit
   timing). Check: figures against 0027's 50 MB / 2 s limits, reported to the owner before step 2.
3. When the POI verdicts exist: handoff 2d tasks 0-1 with `B.remask()`.
4. Optional: Maxar Melissa 2025 (west Mayaguana, CC BY-NC) as a separate off-by-default layer (0022 ruling).

Follow the session-handoff rule in CLAUDE.md again: plan from 350k, target 400k, ceiling 500k. A compacted history
counts as over the target.
