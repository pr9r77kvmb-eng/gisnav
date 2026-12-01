# 0026 Bahamas: NOAA ENC for Cay Sal Bank and Bimini (amends 0023)
Status: ACCEPTED (owner, 2026-11-30; licence line kept in manifest metadata)
Date: 2026-11-30

## Context
0023 says there is no free Bahamas ENC. Research of 2026-11-30 (data/work/bahamas/research/free-charts.md) found that
wrong for the western fringe: NOAA publishes free S-57 cells over Cay Sal Bank and Bimini / the western Great Bahama
Bank, under the NOAA ENC agreement (download, use and redistribute without restriction; reference NOAA; cite DOI
10.25923/jyyk-j845). The rest of the country has no free chart data at usable scale. O7 (docs/phase1-issues.md) wants
charted depths for routing there. Cell facts below are from the cached NOAA catalogue (data/raw/noaa-enc/ENCProdCat.xml,
retrieved 2026-11-28); all are Active. US2EC01M, listed in the research note, is Cancelled.

## Decision
1. Cells: a fixed list of 16, set in regions.yaml (`marine_cells`), not selected by bbox.
   - Band 5: US5PP2U4 Cay Sal 1:12k.
   - Band 4: US4PP2U0, US4PP2Z0, US4PQ1Q0, US4PQ1V0 (Cay Sal Bank, 1:45k); US4FL2AL, 2AM, 2BL, 2BM, 2CL, 2CM
     (Bimini / Great Bahama Bank / Straits, 1:90k, 25.5-26.4 N, 79.5-78.9 W).
   - Band 3: US3FL1BG, US3FL1CG (1:180k, to 79.2 W); US3FL1BH, US3FL1CH (1:350k, to 78.17 W); US3CU1EH Hurricane
     Flats (1:350k, 79.08-77.93 W).
   - Band 2 (US2ATLLB, LC, MB, MC; 1:700k-1:1.5M) does not enter the pack. Under 0003, a location covered only by
     band 2 shows band 2 at every zoom to z14, i.e. a 1:700k-1:1.5M chart overscaled up to about 100x
     (z14 = 1:15.5k at lat 25, config/marine.yaml), and its hazards show at every zoom; SF measured coarse-band
     hazards a median 337 m from the finer charted position (0003). In the fringe, z7-8 falls back to band 3.
2. Content: the SF marine feature set (build.py KEEP: soundings, depth areas, contours, dredged areas, lights, buoys
   and beacons, wrecks/obstructions/rocks, M_QUAL/CATZOC, M_COVR with overscale, unsurveyed areas, SEAARE/FAIRWY
   names to search), with the 0003 band-zoom map and hazard rule unchanged. Clipped to the Bahamas `marine_clip`
   (Geofabrik bahamas.poly minus OSM land, 0023), not to the bbox: US3FL1BG/CG reach 80.43/80.4 W, the Miami and
   upper Keys coast, which belongs to the SF pack.
   - ENC land is not used for the mask; OSM coastline land (0023) stays the mask everywhere. One coastline for the
     whole pack, no seam where ENC coverage ends, and the ENC land here is compiled from old surveys. LNDARE and
     COALNE are left out of the Bahamas tiles (the style draws them as "Chart land" fill and coast line, which would
     double the OSM coast); LNDARE stays in marine-full.gpkg for island names in search and for a one-off check
     of ENC land against OSM land.
3. Imagery: no change. ENC depth areas could later refine the GEBCO 18 m cap (0021) inside ENC coverage; deferred
   until O7 is designed, because the imagery is built and accepted and Cay Sal / Bimini are a small part of it.
4. Source entry (manifest) for the Bahamas marine layer:
   - attribution: "Chart data: NOAA Office of Coast Survey, Electronic Navigational Charts (S-57), doi:10.25923/jyyk-j845"
   - licence: "NOAA ENC user agreement: free to download, use and redistribute; copies are not official NOAA ENC"
   - cells[] with edition and dates as for SF, plus `survey_note`: much depth information predates 1940; large parts
     rest on lead-line surveys; some soundings are compiled from Admiralty chart 1496 (NOAA and IHO, per the research
     note). Sampled M_QUAL in cached cells: US4PP2Z0 and US4PQ1V0 CATZOC C (11 of 13 areas), survey years 1953-1963
     and 2016-2017; US3FL1CG CATZOC C/D/U, survey years 1910-1969. This is source metadata, not a label in the app.
5. Pipeline: the marine group runs for `bahamas` with the fixed list.
   - marine/__init__.py REGIONS adds bahamas; catalog.fetch_cells takes a cell-name list (fails if a cell is not
     Active); prepare clips to marine_clip from mask.gpkg; a region flag drops LNDARE/COALNE from tiles;
     source_entry takes per-region attribution, licence and survey_note. mask.py unchanged.
   - Tests: list subset of Active cells; no tile feature outside marine_clip; the 0003 raw-cell hazard test on the
     Bahamas build.
   - Size (estimate, unverified): 16 zips total 0.84 MB (catalogue). SF ratios (20.9 MB zips -> 31.6 MB
     marine.pmtiles, 81 MB marine.gpkg; data/work/south-florida/marine/, 0003) give about 1.3 MB tiles and 3.3 MB
     gpkg, less after the Florida parts of BG/CG are clipped off. Five cells are cached already (SF build).

## Alternatives considered
- Keep 0023 (no ENC): loses free soundings, depth areas and hazards where they exist. Rejected.
- Select cells by catalogue intersection with the Bahamas marine polygon: 28 cells, adding Florida-side cells
  (US1GLBCF, US3FL1BF, US3FL1DG, US4FL1EX/FZ, US4FL2AK/BK/CK). Their content belongs to the SF pack or is deep
  Straits water. Not chosen; the three K-column cells (50 KB) could be added for band 4 on the Bimini approach.
- Band 2 everywhere as a coarse fallback, capped at z8: would add archipelago-wide major lights (US2ATLMB alone has
  99 LIGHTS) and coarse contours, but needs a per-band max zoom that 0003 does not have. Not chosen now.
- ENC land as the mask inside coverage: better match to ENC depth areas there, but two coastline sources with a seam
  at the cell edge and old survey shorelines. Rejected.

## Consequences
- Charted depths, hazards and quality (CATZOC) in the western fringe; O7 can route there on MLLW chart depths.
- ENC depth areas and the OSM coast may disagree by tens of metres (not measured); depth fill can stop short of or
  overlap OSM land. The one-off LNDARE vs OSM check measures it.
- The Bahamas pack carries ENC data from 1:12k to 1:350k with visible seams at cell edges (as in SF, 0003).
- The Straits between the SF bbox (79.95 W) and bahamas.poly (about 79.6 W at Bimini, estimated from the poly
  vertices) is in neither pack's marine layer.

## Weak points; what would change this
- Survey age: the depths are old and sparse; if owner checks on the water show large errors, keep ENC for hazards
  and lights only and drop soundings and depth areas from routing.
- Admiralty chart 1496 as a source: NOAA's licence imposes no restriction, but the underlying copyright is unclear
  (research note). If NOAA or UKHO states otherwise, drop the affected cells.
- M_COVR inside each cell and the approach-scale contents were not verified for 11 of the 16 cells (not cached).
- If NOAA adds or cancels cells, the fixed list needs a manual edit; the Active check fails the build rather than
  silently changing coverage.
