# 0021 Bahamas imagery hierarchy and the 18 m depth cap
Status: ACCEPTED (owner, 2026-11-30)
Date: 2026-11-30

## Context
The owner's brief (2026-11-30): free imagery only; no imagery deeper than 18 m; no padding past 18 m without asking.
There is no ENC depth data for the Bahamas (0023), so the 18 m line needs a free depth model. Free imagery is
Sentinel-2 (10 m, whole country) plus one high-resolution source with real coverage, NOAA NGS Dorian 2019 (about
15-25 cm, Abaco and Grand Bahama shores only). Priority classes P1-P4 come from 0020.

## Decision
- Depth cap: `shallow` = GEBCO 2026 15 arc-second grid, bilinear between cell centres, resampled to 1/8 cell
  (about 55 m), contoured at -18 m and cut to `marine`. No padding. 117,284.8 km2 in 463 polygons. Check: 0 of
  20,000 random mask points deeper than 18 m by bilinear (35 by nearest cell). 98.8 % of sampled cells are TID 16
  (satellite-derived depths), so the line is an SDB estimate: about +-250 m on walls, up to 1-2 km on terraces.
- Hierarchy (per pixel the best available source wins):
  - Sentinel-2 composite at z8-14 on all imagery water in coverage (P1-P4).
  - Free high-res (NOAA Dorian) at z15-17 in P1-P3 and z18-19 in P1-P2, inside its footprint.
  - P4 gets no high-res. Outside coverage: S2 only (owner, 0020).
- Encoding: WebP with alpha, quality and the other compaction steps per 0024.
- Imagery layers ship as optional layers like SF (`GISNAV_OPTIONAL_LAYERS`), with one PMTiles file per source and
  licence (0022).

## Alternatives considered
- Contour the raw 450 m GEBCO cells: 35 of 20,000 check points too deep (one at -107 m). Rejected; the 8x
  bilinear upsample fixed it.
- ETOPO 2022 for the line: in the spot check its 18 m line was kilometres off where Sentinel-2 shows bottom
  features (2 of 10 points); GEBCO agreed with S2. Not chosen.
- Pad the mask by one GEBCO cell (about 450 m) to catch wall edges: declined by the owner (2026-11-30).
- Own SDB from Sentinel-2 bands: weeks of work and calibration with no free soundings. Not chosen for Phase 2.
- z18-19 in P3 too: each zoom step costs about 4x the tiles, and P3 inside the NOAA strips is 1,604 km2 against
  524 km2 of P1-P2. Not chosen (size in docs/bahamas-imagery-hierarchy.md).

## Consequences
- Imagery may stop short of real shallow water by up to the error band (walls, terraces) and may show a little
  deeper water where GEBCO's SDB reads shallow. Two spot-check points are doubtful (Cat Island wall at -75.2914,
  24.1478; south Great Bahama Bank at -78.1481, 22.9312).
- Outside Abaco and Grand Bahama, every class tops out at z14 (Sentinel-2): harbours and cuts there get no detail
  until another free source appears.
- NOAA Dorian is post-storm (2-3 weeks after a Cat 5 landfall): debris and damaged docks show near settlements.
