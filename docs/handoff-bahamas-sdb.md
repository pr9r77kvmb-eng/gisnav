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

## Priority task (owner, 2026-12-01 after the report): more granular data for Andros, Bimini, the Abacos, Grand Bahama and the Berry Islands
Owner's words: "I need more granular data especially around Andros Bimini abacos grand Bahama and berry island.
If I don't have free account pause for me to create them. I have created both accounts." Which two accounts is not
confirmed: assumed USGS EarthExplorer and Allen Coral Atlas (question 4 above). Check the sign-in state in Chrome
(read-only) and ask before anything else if it is not those two. Never type passwords; the owner signs in.
Do these in order; each ends at a commit.
P1. Depth at 10 m in the priority tiles (17RQH, 17RRH, 17QRG, 17QRF north part: Andros; 17RPJ, 17RPH: Bimini;
    17RQJ, 17RRJ, 18RTP: Berry Islands; 17RPK, 17RQK, 17RQL, 17RPL: Grand Bahama and Little Bahama Bank; 18RTQ,
    18RTR: Abacos). refl.py reads the 20 m overview; add a 10 m mode (full-resolution blocks, same plan). Size the
    read from the block tables first: stop and ask if it passes 20 GB. Then fit, grid, check, layers for those tiles
    with the same criteria; contours every foot to 12 ft and a z14 tile level there. Acceptance: fit-report verdicts
    for the 10 m tiles next to the 20 m ones, check-report, pack size, screenshots at z15 of Fresh Creek, Great
    Harbour Cay, Marsh Harbour and West End.
P2. Owner question 1 decides Bimini (17RPJ), Little Bahama Bank (17RQL, 17RPL) and Nassau: they have no depths
    now. If the owner agrees, add the model-independent truth filter (next task 4) before P1's fit.
P3. OrbView-3 imagery (needs the owner signed in to EarthExplorer in Chrome; list each scene with size and get the
    owner's yes before downloading). Clear scenes seen in the previews: Andros east coast 1 m pan strip
    3V051010P0000929251A52000* (6 scenes), Fresh Creek 3V060328M0001145221A520000100072M_001658764, Andros west side
    3V050909M0000904281A52000* (rows at 25.13, 24.27, 24.06, 23.43), Freeport 1 m pans (pick the clearest of 25),
    Abaco 3V061220M0001512741A52000* (26.65). Orthorectify with the RPCs at sea level, register to the Sentinel-2
    composite, colour the pan from Sentinel-2, one PMTiles file `imagery-orbview3` with its own attribution
    ("OrbView-3 imagery courtesy of USGS / GeoEye, public domain"), optional layer (0022 rule). Acceptance: a
    footprint map, km2 of clear water imaged, a side-by-side with Sentinel-2 at z16, and a PROPOSED decision.
    No Berry Islands or Bimini scenes exist in that archive.
P4. Allen Coral Atlas (owner signed in; the package arrives by e-mail to the owner): bathymetry and benthic map for
    the Bahamas, for next tasks 1 and 2 and a depth cross-check. Not shipped in the pack.
Rough time: P1 with P2 about 8-10 hours, mostly unattended downloads and builds; P3 about half a day once the
scenes are approved; P4 about 2 hours after the e-mail link arrives.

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
