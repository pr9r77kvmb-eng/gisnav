Model: Opus (or Fable), effort high: raster-compaction numerics, size math and decision records that the owner's approval rests on.

# Handoff: Phase 2 Bahamas, session B (bench, hierarchy, estimate, decisions, then the approval gate)

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). The Phase 2 brief covers Bahamas research, design and a
small test build only. No full-region downloads and no full pack build. Stop at the approval gate (brief step 8).
Phase 1 is still open: nothing may change the south-florida or greater-yellowstone packs, outputs or open work. Shared
modules may change only in backward-compatible ways.

Read first: CLAUDE.md (both levels), this file, docs/bahamas-research.md, docs/masks.md (Bahamas section),
src/gisnav/priority.py, src/gisnav/bench_raster.py, src/gisnav/imagery/compact.py, docs/pack-format.md,
docs/decisions/0014-*.md and INDEX.md.

## State (verified)
Commits on phase2-bahamas:
- 1a17fc9: the region (regions/regions.yaml `bahamas`, two pilot sub_boxes), coastline.py, coastmask.py, and a backward-compatible
  mask.py dispatch. s2.py takes a `Job`; the SF caches were checked unchanged.
- 3151f32: depthmask.py (18 m layer `shallow`), tests/test_coastline.py and tests/test_depthmask.py, and the docs/masks.md Bahamas column.
- e998fd4: docs/bahamas-research.md, priority.py, bench_bahamas.py, bench_raster.py and imagery/compact.py.
- This commit: this handoff only.

Facts, re-read from files:
- Land mask (data/work/bahamas/mask/mask-stats.json):
  - 15,459 coastline ways form 14,700 closed CCW rings, with 0 nested and 0 open.
  - Coastline land is 12,122.4 km² and inland water 705.6 km², so land is 11,416.8 km². The CIA figure is 10,010 km², so the mask is 14 % larger.
  - Marine 375,402.5 km²; tidal wetland 185.9 km².
- 18 m layer (shallow-stats.json):
  - Source: GEBCO 2026 15″. Bilinear between cell centres, resampled to 1/8 cell, contoured at −18 and cut to OSM marine. No padding.
  - 117,284.8 km² in 463 polygons.
  - 20,000 check points: 0 deeper than 18 m by bilinear; 35 deeper by nearest cell.
  - TID shares: 16 (optical/SDB) 0.9877, 40 0.0078, 0 0.0036, 44 0.0008.
  - Error band (research E): about ±250 m on walls, up to 1-2 km on terraces.
  - Spot check (spotcheck.json): 6 points agree; 2 ETOPO misses were resolved for GEBCO by Sentinel-2; 2 are doubtful (Cat Island wall at −75.2914, 24.1478; south Great Bahama Bank at −78.1481, 22.9312).
- Priority classes (data/work/bahamas/priority/classes-stats.json and classes.gpkg; the build took 68 min):
  - P1 688.4 km², P2 10,067.3, P3 31,225.5, P4 52,643.0. The classes are exclusive and their sum is the imagery water in coverage, 94,624.2 km².
  - Coverage polygon (land + 30 mi, plus corridors, P1 and P2): 299,723.2 km².
  - Parameters: buffers of 1 km for high/med confidence and 2 km for low; coast band 8,047 m; route corridor ±3,000 m; cover 48,280 m.
  - NOTE: shallow (117,285) minus classes (94,624) leaves about 22,660 km² of water ≤18 m outside coverage. This is probably the interior of the Great Bahama Bank and parts of Cay Sal more than 30 mi from land. The owner's coverage list includes west Andros and Cay Sal, so measure where it is (task 1) and raise it as an owner question.
- POIs (data/work/bahamas/research/poi-verified.geojson, 416 features):
  - Confidence: 13 high, 178 med, 225 low.
  - Kinds: dive 96, other 51, marina 44, fishing 40, harbour 38, route 34, flat 32, cut 31, anchorage 25, protected 25.
  - 120 review items in docs/bahamas-research.md.
  - The file is not committed: it is ODbL-derived, so committing it is an owner question.
- Imagery sources (research F):
  - Sentinel-2 is the only source that covers the whole country.
  - NOAA NGS Dorian 2019: about 15 cm, public domain, 531 COGs, 35.4 GB, only the Abaco and Grand Bahama strips, post-storm.
  - Maxar Dorian is no longer hosted. The only Maxar open data is Melissa 2025 for west Mayaguana (CC BY-NC).
  - ACA is NC-SA with no redistribution. EOX 2016 is CC BY.
- S2 pilot (Exumas, all water, all depths, q90): z10-14 about 3.7 MB for 3,687 km²; z14 has 806 tiles at 3.0 KB each.
- Vector bench (data/work/bahamas/bench/vector.json), pack size and change:
  - g0 production: 6.32 MB (baseline).
  - g1 all tags: +17.0 %.
  - g2 simplification 8: −4.5 %.
  - g3 simplification 16: −9.0 %.
  - g4 maxzoom 12: −22.4 %.
  - g5 landcover 5 m: −1.8 %.
  - g6 maxzoom 14: +32 %.
- Pilot caches:
  - 105 z19 NOAA blocks for Hope Town: data/work/bahamas/bench/hopetown-noaa/, 1.5 GB.
  - S2 store: data/work/bahamas/imagery/bench/s2-exumas-pilot-all-water-q90.sqlite.
- Disk: 369 GB free on C:.

Not yet done or not verified:
- bench_raster.py has never run.
- No aggregation or report function exists.
- The full test suite was last run before the session-B work. Run it.
- No SF or GY pack was rebuilt. The only shared changes are backward-compatible (mask dispatch, s2 Job default = SF, water.py new source); state this in the report.

## Decisions and constraints
- Owner (in the brief): free imagery only; coverage as listed; no imagery deeper than 18 m; no padding past 18 m without asking.
- Hierarchy:
  - S2 at z8-14 everywhere.
  - Free high-res at z15-17 in P1-P3.
  - z18-19 only in P1 and P2.
  - The best source wins per pixel.
  - CC BY-NC layers go in separate pmtiles files, each with its attribution string.
- Option f (AVIF) is skipped: Pillow has no AVIF, and MapLibre Native iOS decode is unverified.
- Rejected: contouring raw GEBCO cells, which left 35 of 20,000 points too deep (up to −107 m). The fix was the 8× bilinear upsample.
- Draft records 0020-0024 as PROPOSED. 0020: region, coverage and classes. 0021: hierarchy and 18 m cap. 0022: free-only, per-layer licensing including CC BY-NC. 0023: mask without ENC. 0024: compaction combination. Add each to INDEX.md. The next free number is 0020. 0019 is Phase 1 and still pending.

## Next tasks (each ends at a natural break)
1. Locate the shallow water outside coverage: shallow minus the union of P1-P4, as a quick figure and a map. Acceptance check: km² by sub-area noted for the owner question.
2. Raster bench:
   - Run `python -m gisnav.bench_raster s2` first, then `python -m gisnav.bench_raster noaa 5` as a timing probe, then the full noaa run (105 blocks). Run it in the background if it takes over 10 min.
   - Write `report()` in bench_raster.py. It computes options a (P123 mask vs B0), b (z18-19 in P12 only), c (Q_BY_CLASS), d (snap plus sha dedup), e (512 px tiles), f (skipped, with the reason), g (from vector.json) and h (optional, explained first).
   - For each option give size, % change, SSIM per class (mean and p5) and notes, plus the q-curve for P3/P4.
   - Acceptance check: SSIM ≥ 0.98 vs q90 inside P1/P2 for the recommended combination.
   - Then write docs/bahamas-compaction-bench.md and commit.
3. Write docs/bahamas-imagery-hierarchy.md and docs/bahamas-imagery-hierarchy.png (map of P1-P4, coverage and the NOAA strips).
   - Content: the step 1 ENC summary (in the compacted transcript notes: SF mask/DEPARE/M_COVR, imagery/shallow, the marine module, the inland ENC classification, terrain land_clip, CUDEM/BlueTopo, search names), the class definitions with the figures above, per-class quality, the source per class, and packaging.
   - Packaging: one pack vs sub-packs (north, central, south, caysal). Check docs/pack-format.md and 0014.
   - Commit.
4. Size estimate for the whole coverage. Show the math: km² per class → tiles per zoom (tile area at about 24° N), times KB per tile from the bench. Give totals for one pack and per sub-pack. Put it in the hierarchy doc. Acceptance check: the totals are present and the math can be reproduced.
5. Draft decision records 0020-0024 (PROPOSED) and their INDEX rows. Commit.
6. Run the full pytest suite and report the result. Commit; do not push.
7. APPROVAL GATE: stop and report back, in short form:
   - branch and commits;
   - research counts and review items;
   - depth model and error;
   - hierarchy;
   - bench winner and savings;
   - size estimate;
   - owner questions.

## Owner questions to carry (with defaults)
- Pad the 18 m mask by one GEBCO cell (about 450 m)? Default: no.
- Should the shallow water outside coverage (about 22,660 km²) get S2? Default: yes for S2 (it is cheap), no high-res.
- Commit poi-verified.geojson (ODbL-derived, 515 KB)? Default: no; keep it under data/.
- Accept CC BY-NC layers? Default: none needed now (Maxar Dorian is gone).
- Optional sign-ups: Copernicus Data Space (S2 mosaics), Earthdata, ACA (NC-SA). Default: none.
- Review the 44 single-source low-confidence cuts, the 14 routes crossing land and the large flats/park polygons.
- S2 full-read budget: about 60 GB with whole-file reads, much less with block reads. Default: block reads.
- 0019 is still pending from Phase 1.

## Rule
Follow the session-handoff rule in CLAUDE.md again: plan from 350k, target 400k, ceiling 500k. A compacted history counts as over the target.
