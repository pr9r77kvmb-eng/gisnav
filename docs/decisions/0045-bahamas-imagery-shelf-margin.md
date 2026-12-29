# 0045 Bahamas imagery: 800 m seaward past the 18 m line, every bank edge (amends 0021)
Status: PROPOSED
Date: 2026-12-03
Uses: 0021 (18 m cap), 0024 / 0041 (snapping, compaction), 0033 (OrbView-3), 0036 (composite).

## Context
Owner, 2026-12-03 (docs/screenshots/owner/2026-12-03-imagery-edge-*.png): along east Andros (Tongue of the Ocean),
the west end of New Providence and Green Cay the imagery stops abruptly at the bank drop-off; "extend the imagery
another half mile away from shore or so in these areas to better represent the bottom structure."

Every Bahamas imagery layer is cut by one mask: the GEBCO 2026 18 m line (`shallow` in mask.gpkg, 0021; no
padding, owner 2026-11-30) plus the tidal seam (`priority.imagery_water`). The priority classes (classes.gpkg) split
it; `imagery.bahamas.masks()` gives imagery-s2, -composite and -orbview3 all of it (`s2`), imagery-noaa P1-P3 and
imagery-noaa-detail P1-P2 inside the NOAA footprint. 0021 had declined a one-cell (450 m) pad; this request
replaces that ruling for imagery.

## Decision
1. New region rule `imagery_shelf_margin_m` (regions.yaml); the Bahamas sets 800 (about half a statute mile).
   Imagery water = `shallow` + the water within 800 m of it (`mask.shelf_band`: the 18 m line buffered, cut to
   `marine`, minus the line itself) + the seam. No other region sets it (test). The `shallow` layer itself is
   unchanged, so the depth tint, satellite-derived depths and routing keep the 18 m line.
2. Bahamas-wide: every bank edge, not only the three places. Band 5,624.5 km2 (+4.7 % on the 119,755 km2 imaged);
   measured size increase about 25 MB of imagery, at most 40 MB (table), against the 150 MB limit of the brief.
3. Classes: `python -m gisnav.priority extend` adds the band to the existing classes.gpkg under build()'s rules
   (P1 29.9, P2 333.5, P3 3,394.2, P4 1,461.3, outside 405.6 km2). The coast (8 km) and coverage (30 mi) lines are
   drawn to 250 m pieces there; a full build() with the margin ran over 32 min at 30-41 GB without finishing.
   extend runs in about 4 min, a second run adds nothing, and a test checks it against a full build (per class
   within 2 %: the 8 km line moves by up to about 180 m; on the test geometry the 30-mile line is not reached).
   It keeps the classes as classes.pre-margin.gpkg before its first rewrite. `--clip W,S,E,N` (repeatable) adds
   the band only inside given boxes.
4. Sentinel-2 keeps each tile's scenes: `s2.extend_plan` adds the COG blocks the larger mask touches (48 blocks in
   25 tiles, about 0.38 GB, estimated from each tile's bytes per block) and `composite_tile` reads only those into
   a copy of the median. Re-rendered blocks then match their neighbours (a fresh plan could pick other scenes).
   build_s2 refuses to run when more than 1 km2 of the mask lies outside every planned tile (0.0 km2 now), and its
   20 GB guard counts what composite_tile will really read (`s2.pending_bytes`: full rows for medians it cannot
   extend in place; every median's stats match the plan now). Swath edges: of the 48 added blocks, 7 have fewer
   than three of their tile's scenes over the new water; that is 0.1 km2 with no scene (it stays transparent)
   and 0.8 km2 with one look (no median, cloud removed by SCL only), out of 44.4 km2 in the added blocks.

## Pilot (two z13 blocks, local inputs, no network)
`python -m gisnav.imagery.shelf_margin pilot` renders each layer of a block with the shipped mask and with the band;
data/work/bahamas/shelf-margin/pilot.json. Blocks: east Andros z13 (2328, 3522), 24.41-24.45 N 77.65-77.70 W, and
New Providence west z13 (2331, 3506), 25.05-25.09 N 77.52-77.56 W: in each place box, the block with most band.
"MB, pilot rate" uses the higher of the two blocks.

| layer | added km2 (Andros / Nassau) | added kB per km2, shipped quality | national band km2 | MB, pilot rate | MB, layer average (bound) |
|---|---|---|---|---|---|
| imagery-s2 (z14 + z13; q87) | 7.49 / 8.52 | -0.01 / 0.37 | 5,624.5 | 2.1 | 5.6 |
| imagery-composite (z15; q87) | 7.49 / 8.52 | 0.26 / 0.53 | 5,624.5 | 3.0 | 13.7 |
| imagery-orbview3 (z15-17) | 0 / 0 (strip not in either block) | - | 13.5 | - | 4.5 |
| imagery-noaa (z15-17) | outside the NOAA footprint | - | 164.6 mask, about 86 with pixels | - | 8.8 |
| imagery-noaa-detail (z18-19) | outside the NOAA footprint | - | 6.5 mask, about 3.4 with pixels | - | 6.2 |
| total | | | | about 25 | 38.8 |

Layer average = the compacted pack file over its imaged km2 (s2 119.4 MB / 119,755; composite 291.0 / 119,755;
orbview3 168.0 / 505.9; noaa 114.2 / 1,116.8; noaa-detail 421.6 / 232 with pixels, P1-P2 at the same 52.5 % data
share as P1-P3). Deep water is near-uniform, so snapped tiles (0024 d) cost far less than the average: the pilot
rate is a tenth of it for S2 and the composite. The east Andros block's S2 bytes fall slightly because
edge tiles become fully opaque and lose their alpha channel. NOAA and OrbView-3 deep water could not be piloted (no band in their
coverage at the two places; NOAA needs network reads); their bound is the layer average, and even three times
that keeps the total under 120 MB. Rule set before the rebuild: if the assembled imagery grows by more than 150 MB,
restore the step-0 copies and run the chain again with `python -m gisnav.priority extend --clip ...` boxes around
east Andros, New Providence, Green Cay, the Tongue of the Ocean and Exuma Sound, and tell the owner what was left
out.

## Check of the band (docs/screenshots/imagery-shelf/)
- `*-before-after-s2-z13.jpg` (the three places, z13 pixels, shipped mask left, with band right) and
  `*-before-after-{s2-z14,composite-z15}-block.jpg` (the pilot blocks).
- Band pixels are Sentinel-2 data, not padding: transparent or exact (0,0,0) 3.7 % at east Andros (COG blocks the
  plan has not read yet; extend_plan reads them), 0 % at Nassau west and Green Cay; no cloud (0 % brighter than 170);
  970-2,822 distinct colours per place.
- What it shows: the wall face and its fall-off for the first few hundred metres, then dark open water (median RGB
  about 4, 8, 19; 90-100 % of band pixels have luminance under 20). The edge moves 800 m into deep water and becomes
  less abrupt, but past the wall there is little bottom to see in any free imagery.

## Alternatives considered
- Only the three places, or the Tongue of the Ocean and Exuma Sound edges: the bound is a quarter of the limit, and
  the same cut happens on every other wall (Exumas, Eleuthera, Long Island, Abaco).
- A depth rule (GEBCO contour at 30 m or 50 m) instead of a distance: the owner asked for a distance; on walls the
  450 m GEBCO cells hold little between 18 m and the deep floor, so a deeper contour would move the edge by an
  uncertain amount there and by more on gentle slopes (not measured).
- A full priority rebuild with the margin: over 32 min and 41 GB without finishing (stopped); extend gives the
  same classes to within the 250 m pieces (test) in 4 min.
- A fresh Sentinel-2 plan for the grown mask: re-chooses scenes, so re-rendered blocks would seam against kept ones;
  extend_plan keeps the scenes and reads 0.38 GB instead of 13.8 GB.

## Consequences
- Seen on the phone (owner, 2026-12-29): the band's dark water ends in a black rim against the pale map. The app now fades it
  into the sea colour, the picture files unchanged: docs/research/2026-12-29-imagery-edge.md, gisnav.imagery.edge.
  A new outline or new pictures need that cover built again.
- Imagery now covers water deeper than 18 m out to 800 m past GEBCO's line; 0021's "no imagery deeper than 18 m"
  holds for the line, not the imagery. Depth layers and routing are unchanged.
- The style titles and manifest notes say "to 18 m and 800 m past it".
- `priority.build()` now includes the band. Its run time with the margin is the 32+ min / 41 GB above; without it
  it was not measured here. A future POI-driven class rebuild should be timed first, or use `extend` after a
  build with `imagery_shelf_margin_m` set to 0.
- Rebuild (not done here), from the main checkout, Git Bash, `set -e; . scripts/env.sh`, in this order, stopping
  at the first failure (composite reads the fresh NOAA and OrbView-3 tiles; compaction backs up and re-encodes
  every rebuilt file, overwriting compaction/original/, so the steps cannot be undone without step 0):
  0. copy aside, into data/work/bahamas/shelf-margin/before/: priority/classes.gpkg and classes-stats.json,
     imagery/masks.gpkg, imagery/water-bahamas-{s2,noaa}-q90.sqlite, imagery/s2-plan-bahamas-national.json,
     imagery/s2-national/*-median.{tif,json}, packs/bahamas/tiles/imagery-*.pmtiles, compaction/original/
     (about 10 GB: stores 4.9, medians 2.6, originals 1.4, pack imagery 1.1; check free disk)
  1. `python -m gisnav.priority extend` (about 4 min)
  2. `python -c "from gisnav.imagery import bahamas as B; B.remask()"` (dry run: S2 827 of 2,092 z12 blocks,
     NOAA 441 z15 blocks stale; about 1 min)
  3. `python -c "from gisnav.imagery import bahamas as B; B.build_s2(); B.build_noaa(); B.package()"` (S2 about
     0.38 GB of reads and 827 blocks plus the pyramid, about 45 min; NOAA 441 blocks from the network, about
     26 min at the last build's rate of 142 min for 2,439; package a few min)
  4. `python -m gisnav.imagery.orbview3 build` (about 10 min) then
     `python -m gisnav.imagery.composite build --workers 6` (about 25 min; 7,466 z13 blocks, was 7,210)
  5. `python -m gisnav.imagery.compaction bahamas --workers 20` (about 50 min, as on 2026-12-03)
  6. `GISNAV_OPTIONAL_LAYERS=imagery-s2,imagery-noaa,imagery-noaa-detail,imagery-orbview3,imagery-composite
     python -m gisnav build --region bahamas --layers assemble` (under 1 min)
  About 2.5-3 h in all (S2 render time is an estimate: the 2026-11-30 log has no render timing); the pack's tiles go from about 1,324 MB to about 1,350 MB (at most 1,365 MB).
