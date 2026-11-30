Model: Opus (or Fable), effort high: pipeline changes for the Bahamas imagery layers (per-class zoom masks, NOAA warp at scale) and a held-out size check that the build budget rests on.

# Handoff: Phase 2 Bahamas, after the approval gate

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). Session B reached the brief's approval gate (step 8)
on 2026-11-30; the owner answered the same day (rulings below). Phase 1 is still open:
nothing may change the south-florida or greater-yellowstone packs; shared modules change only backward-compatibly.

Read first: CLAUDE.md (both levels), this file, docs/bahamas-imagery-hierarchy.md, docs/bahamas-compaction-bench.md,
docs/decisions/0020-0024 (ACCEPTED 2026-11-30), docs/bahamas-research.md.

## State (verified, commits on phase2-bahamas)
- next commit after d2d525d: owner rulings, review page (src/gisnav/review_bahamas.py, tests/test_review_bahamas.py),
  review-chat prompt docs/handoff-phase2-poi-review.md.
- c32b4dc: bench_raster.report() and estimate_bahamas.py (zones, areas, estimate, figure); tests/test_bench_raster.py.
- 687c6c1: bench results, hierarchy doc and map, size estimate, decision records 0020-0024 + INDEX rows.
- Full pytest at c32b4dc: 241 passed, 2 skipped (8.5 min). Later changes touch only bench_raster.py and
  estimate_bahamas.py; their tests pass (7 passed with test_coastline and test_depthmask).
- No SF or GY pack rebuilt. Shared changes stay the backward-compatible ones of 1a17fc9 (mask dispatch, s2 Job, water.py source).
- `docs/phase1-issues.md` has an uncommitted O7 row (water route planning) written by another session; not ours, left as is.
- Figures, from data/work/bahamas (not committed):
  - priority/estimate.json: S2 149.7 MB; NOAA high-res 552.9 MB (range 378.4-1,004.0); no z19 232.6 MB; S2 outside
    coverage 37.4 MB. NOAA data share inside the footprint 0.691.
  - priority/areas.json: classes per zone; NOAA footprint north P1 118.3, P2 405.2, P3 1,603.9 km2.
  - priority/outside-coverage.gpkg/.png: 24,598.6 km2 of water <= 18 m outside coverage.
  - bench/bench-report.json, rows-noaa.jsonl (24,630 rows), rows-s2.jsonl (719 rows).

## Owner rulings (2026-11-30)
1. 0020-0024 accepted as drafted; 0019 accepted too (status lines and INDEX updated).
2. S2 also on the 24,599 km2 outside coverage (S2 only). Imagery to build: 740.0 MB (range 565-1,191).
3. z19 kept. 4. No mask padding. 5. poi-verified.geojson not committed. 9. One pack `bahamas`.
6. CC BY-NC layers: the owner asked for an explanation (given in chat 2026-11-30); none accepted until the owner rules.
7. Optional sign-ups: yes. The owner creates the accounts (Copernicus Data Space, NASA Earthdata, Allen Coral Atlas);
   credentials never go into chat or git. Unused until the owner says they exist; then check each layer's licence.
8. Review items: a review page (`python -m gisnav.review_bahamas` -> data/work/bahamas/review/review.html) and a
   separate chat with the owner (docs/handoff-phase2-poi-review.md) that writes verdicts to
   data/work/bahamas/review/decisions.json.

## Next tasks
0. When the review chat has finished (no null verdict in decisions.json): apply the verdicts to
   poi-verified.geojson (keep a copy of the old file; verified -> confidence med; demote -> drives_imagery false;
   move/redraw -> new geometry and confidence med; drop -> remove), rebuild classes.gpkg (68 min), rerun
   `python -m gisnav.estimate_bahamas`. Check: class areas and estimate.json reported against the 2026-11-30 figures.
1. (independent of 0, may run first) the S2 mask must now include the water outside coverage: S2 layer area =
   classes + outside-coverage.gpkg, high-res unchanged. Check: S2 estimate 149.7 + 37.4 MB before the review changes.
2. Held-out high-res check (before any full download): bench 5-10 random z15 NOAA blocks in footprint P2/P3 away from
   Hope Town (about 150 MB of reads). Pass if their P2/P3 bytes per km2 at z17-19 lie inside the low-high range of
   the estimate; on a miss, re-price with the new figures and report before the build.
3. Budget-guard report for the full build: NOAA reads (footprint tiles, up to 35.4 GB) and S2 block reads; ask before
   any download over the guard.
4. Pipeline: Bahamas imagery layers `imagery-s2` and `imagery-noaa` per 0021/0022/0024 (z18-19 masked to P1-P2, snap
   before encode), manifest sources and attributions, optional layers. Tests first.

Follow the session-handoff rule in CLAUDE.md again: plan from 350k, target 400k, ceiling 500k. A compacted history
counts as over the target.
