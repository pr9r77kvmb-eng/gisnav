Model: Opus (or Fable), effort high: pipeline changes for the Bahamas imagery layers (per-class zoom masks, NOAA warp at scale) and a held-out size check that the build budget rests on.

# Handoff: Phase 2 Bahamas, after the approval gate

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). Session B reached the brief's approval gate (step 8)
on 2026-11-30. Nothing beyond the gate starts until the owner answers the questions below. Phase 1 is still open:
nothing may change the south-florida or greater-yellowstone packs; shared modules change only backward-compatibly.

Read first: CLAUDE.md (both levels), this file, docs/bahamas-imagery-hierarchy.md, docs/bahamas-compaction-bench.md,
docs/decisions/0020-0024 (all PROPOSED), docs/bahamas-research.md.

## State (verified, commits on phase2-bahamas)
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

## Owner questions (defaults in brackets)
1. Accept 0020-0024? [as drafted]
2. S2 on the 24,599 km2 outside coverage (about 37 MB)? [yes, S2 only]
3. Keep z19 (553 MB high-res) or drop it (233 MB)? [keep]
4. Pad the 18 m mask by one GEBCO cell? [no]
5. Commit poi-verified.geojson (ODbL-derived)? [no]
6. Accept CC BY-NC layers? [none]
7. Optional sign-ups (Copernicus Data Space, Earthdata, ACA)? [none]
8. Review list: 44 single-source low-confidence P1 points, 14 routes over land, large flats boxes, 17 deep fishing spots still driving imagery.
9. One pack, not sub-packs? [one pack]
10. 0019 (Phase 1) is still pending.

## Next tasks after the owner's answers
1. Apply answers: rebuild classes.gpkg if the POI review changes points (68 min), rerun `python -m gisnav.estimate_bahamas`.
   Check: estimate.json updated, totals reported.
2. Held-out high-res check (before any full download): bench 5-10 random z15 NOAA blocks in footprint P2/P3 away from
   Hope Town (about 150 MB of reads). Pass if their P2/P3 bytes per km2 at z17-19 lie inside the low-high range of
   the estimate; on a miss, re-price with the new figures and report before the build.
3. Budget-guard report for the full build: NOAA reads (footprint tiles, up to 35.4 GB) and S2 block reads; ask before
   any download over the guard.
4. Pipeline: Bahamas imagery layers `imagery-s2` and `imagery-noaa` per 0021/0022/0024 (z18-19 masked to P1-P2, snap
   before encode), manifest sources and attributions, optional layers. Tests first.

Follow the session-handoff rule in CLAUDE.md again: plan from 350k, target 400k, ceiling 500k. A compacted history
counts as over the target.
