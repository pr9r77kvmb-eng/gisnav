# 0020 Bahamas region, imagery coverage and priority classes
Status: ACCEPTED (owner, 2026-11-30)
Date: 2026-11-30

## Context
Phase 2 adds a third pack, the Bahamas (Abacos to Inagua and Cay Sal Bank). The country has about 117,000 km2 of water
no deeper than 18 m, far more than SF (about 9,000 km2 under 20 ft). Imagery detail everywhere is not affordable, so
detail has to follow what the owner uses: harbours and cuts first, then dive, fishing and flats spots, then the coast
and the usual routes. The owner's brief lists the coverage: all island groups including west Andros and Cay Sal;
open water about 30 miles from land and off any route needs no imagery.

## Decision
- Region `bahamas` in regions/regions.yaml: box W -80.75, S 20.80, E -72.60, N 27.60; metric CRS Albers
  (lat_1 21.5, lat_2 26.5, lon_0 -77); two pilot sub-boxes (exumas-north-pilot, hope-town-pilot).
- Imagery water = `shallow` (at most 18 m, decision 0021) plus OSM tidal wetlands, kept off land beyond 200 m.
- Coverage = land + 30 statute miles (48,280 m), route corridors, and the P1 and P2 areas.
- Four exclusive classes inside coverage (gisnav.priority, data/work/bahamas/priority/classes.gpkg). A place
  belongs to the best class that covers it:
  - P1: harbours, marinas, anchorages, cuts/passes/bars; buffer 1 km (high/med confidence), 2 km (low).
  - P2: dive and fishing spots not known to be deeper than 18 m (same buffers), and flats as drawn.
  - P3: 5-mile (8,047 m) coastal band and route corridors (3 km either side).
  - P4: all other imagery water inside coverage.
- Build of 2026-11-30: P1 688.4 km2, P2 10,067.3, P3 31,225.5, P4 52,643.0; sum 94,624.2 km2 (imagery water in
  coverage); coverage 299,723.2 km2. Inputs: 416 verified POIs (docs/bahamas-research.md).
- 24,599 km2 of water no deeper than 18 m lies outside coverage: south Great Bahama Bank 12,823, west Great Bahama
  Bank (west of Andros) 10,619, the bank east of Bimini 1,074, north-west Little Bahama Bank 76, slivers 6
  (data/work/bahamas/priority/outside-coverage.gpkg and .png). Owner ruling 2026-11-30: Sentinel-2 there too
  (S2 only, no high-res; about 37 MB; see docs/bahamas-imagery-hierarchy.md).

## Alternatives considered
- One class for all shallow water: either every km2 at z19 (unaffordable, and no free source) or S2 only (no
  detail at harbours and cuts). Rejected.
- Coverage = all water no deeper than 18 m at every zoom: adds 24,599 km2 of open bank. Taken for S2 only (owner, above).
- Buffers by kind only (no confidence term): low-confidence points are placed from descriptions and can be 1 km off,
  so they get 2 km.

## Consequences
- Classes depend on the POI set. 120 POIs have review items (17 on land, 44 single-source low-confidence P1 points,
  14 routes over land, 32 flats drawn as rough rectangles). Corrections rebuild classes.gpkg (68 min).
- The large flats boxes (west Andros 2,030 km2 and others) are P2 in full. They hold most of P2's 10,067 km2.
- poi-verified.geojson is ODbL-derived and stays under data/, not committed (owner, 2026-11-30).
- The 120 review items go to the owner one by one (review page `python -m gisnav.review_bahamas`, verdicts in
  data/work/bahamas/review/decisions.json); the verdicts are applied and classes.gpkg rebuilt before the build.
