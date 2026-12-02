Model: Opus or Fable, effort high. Numerics that a boat is routed on; the open items are validation work, not wiring.

# Handoff: Bahamas satellite-derived depths (decision 0032) and what is left

## Project and goal
OFFLINE GIS NAV: offline topo and marine maps for the owner's iPhone, built by `python -m gisnav` on this Windows
laptop into region packs, shown in the web viewer. Owner request of 2026-12-01: the Bahamas pack "drastically lacks
imagery and depth detail"; fix it with free sources that can go into the GitHub release packs.

## State (verified 2026-12-01)
- Branch `bahamas-sdb`, worktree `.claude/worktrees/bahamas-sdb`, 4 commits on top of main 9b46cbc (last: see
  `git log`). Not merged, not pushed. Environment as in docs/handoff-phase5.md ("Where to work").
- New package `src/gisnav/sdb/` (refl, atl24, model, grid, check, layers, style), tests/test_sdb.py (17 tests),
  decision docs/decisions/0032 (PROPOSED), source note docs/sources/icesat2-atl24.md.
- Data on disk (shared data/): `data/work/bahamas/sdb/` (refl/ 46 tiles, depth/ 31 tiles, models.joblib,
  fit-report.json, heldout.csv.gz, check-report.json, layers-report.json, run-*.log), `data/raw/icesat2-atl24/bins/`.
- Pack `packs/bahamas` is 0.1.9, 973.1 MB: new layer `tiles/depth-sdb.pmtiles` (59.8 MB), `routing/depth.pmtiles`
  now 56.3 MB with satellite depths in 63,938 km2 of cells outside ENC coverage. Not bundled, not released.
- Results: decision 0032 "Results". In short: 31 of 46 tiles ship (89 % of imagery water); held-out median error
  0.23 m at 1-10 m on 1.67 M ICESat-2 samples (GEBCO 0.78 m, biased 0.63 m shallow); routing gate passed on 25
  tiles; chart check on Cay Sal within 0.1 m at 6-14 m, but charted shoals under 3 m still read 1.15 m too deep.
- Imagery: no free, redistributable source sharper than Sentinel-2 was found outside Abaco / Grand Bahama (0032
  Context lists what was tested and why each was rejected). Nothing changed in the imagery layers.

## Decisions and constraints
- Pass criteria and the routing gate are in src/gisnav/sdb/model.py (docstring and constants). They were fixed
  before the national run. Do not change them, or the truth filtering, without the owner (CLAUDE.md).
- Tried and rejected: calibration on GEBCO or on ENC soundings; Stumpf ratio and Lyzenga linear models; 10 m
  reflectance (40 GB); SDB fills drawn over chart depth areas; routing from the median model.
- ICESat-2 comes through the OpenAltimetry API without an account; at most 3 requests at a time.
- Unverified: that ATL24 `surface_h` is EGM2008 (consistent with the data: pass medians 0.06-0.92 m); the cause of
  the 2018-12-27 false shoal returns (afterpulse is a guess).

## Questions for the owner (defaults in brackets)
1. Tiles that fail only on the 2 % shoal rule because of suspect returns from 2018-12-27 passes: 18RTN (Nassau,
   3 of 38 samples) and 17QPG (290 of 291). Add a truth filter for that artefact and re-run with the same criteria?
   [Default: no depths there until you rule; Nassau has none now.]
2. Routing in tiles with no ICESat-2 samples under 3 m (17QQF, 18QUK, 18QTK, 18QTL; deep even banks): allow routing
   from the pooled model's check instead? [Default: display only.]
3. Accept 0032, merge `bahamas-sdb` into main, bundle and release as data-2026.12b? [Default: wait for you.]
4. Optional sign-ups: USGS EarthExplorer (about a dozen clear OrbView-3 scenes, 1-4 m, 2004-2007, public domain;
   best is the Andros east coast strip of 2005-10-10) and Allen Coral Atlas (10 m bathymetry and benthic map for
   cross-checks). [Default: skip.]

## Next tasks (each ends at a commit)
1. Error by bottom type: Allen Coral Atlas benthic/geomorphic polygons are on a public WFS (no login, CC BY 4.0;
   data/raw/allen-coral-atlas/wfs-transects has samples). Stratify heldout.csv.gz (pred - y, true depth 0.5-5 m) by
   class. Acceptance: a table per class with n, signed p90, and the class's share of ATL24 samples against its
   share of water pixels; say which classes ICESat-2 under-samples.
2. Known-flats check: OSM `wetland=tidalflat` and the Andros west flats; share of predicted water deeper than 1.5 m
   there. Acceptance: the number, and a mask rule if it is over 2 %.
3. Tile overlaps that disagree by more than 0.5 m (check-report.json: 18QVK-18QVL, 18QXJ-18QXK, 18QTK-18QUK,
   18QTK-18QTL, 18QVL-18QWL and four more). For each, compare both tiles' held-out errors on samples inside the
   overlap. Acceptance: which side is wrong and why (pooled tile, few samples, scene dates).
4. After the owner rules on question 1: the truth filter (model-independent, e.g. bins at a constant depth under
   the surface along more than 5 km of track), re-run fit, grid, check, layers; update 0032 Results.
5. Release (after question 3): `python -m gisnav bundle --region bahamas`, `release-index` with a new tag, owner
   uploads (docs/release-packs.md), commit packs.json, push when told.
6. iPhone check of the layer and of a route across the Exuma bank (amber legs over satellite depths).

## Files to read first
CLAUDE.md (both levels), docs/decisions/0032, src/gisnav/sdb/model.py and grid.py docstrings,
data/work/bahamas/sdb/fit-report.json and check-report.json, docs/handoff-phase5.md for the environment.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again.
