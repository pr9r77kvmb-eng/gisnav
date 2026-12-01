# 0023 Bahamas land/water mask without ENC
Status: ACCEPTED (owner, 2026-11-30)
Date: 2026-11-30

## Context
The SF mask (0008) and several SF layers rest on NOAA ENC: land (LNDARE), marine coverage (M_COVR), depth areas
(DEPARE/DRGARE) for the shallow-imagery mask, tidal seam (DEPARE DRVAL1 < 0, VEGATN, LNDRGN), the marine vector
layer, inland ENC classification and the search names (SEAARE, FAIRWY, buoys). There is no free ENC or DNC for the
Bahamas (data/work/bahamas/research/depth-sources.md row 7f: NGA and UKHO hold no free Bahamas ENC); chart
products are paid and out under the free-only rule.

## Decision
- `land` = OSM `natural=coastline` rings (Geofabrik bahamas-261129), land left of the way, minus OSM inland water
  whose interior point is on coastline land. 15,459 ways -> 14,700 closed CCW rings, 0 nested, 0 open.
  12,122.4 km2 coastline land - 705.6 km2 inland water = 11,416.8 km2 (CIA: 10,010 km2; OSM counts interior swamp
  and mangrove as land, +14 %).
- `marine` = the Geofabrik extract polygon (bahamas.poly, which keeps Florida and Cuba out) inside the box, minus land.
- `seam` = OSM tidal wetlands (mangrove, tidalflat, saltmarsh, marsh, swamp, saltern) + a 200 m coast band.
- `shallow` (new, Bahamas only) = water no deeper than 18 m from GEBCO 2026 (decision 0021).
- Code: coastline.py, coastmask.py, depthmask.py; mask.py dispatches on `rules.mask: osm-coastline`. SF and GY
  masks are unchanged (the SF caches were checked unchanged).
- Lost without ENC, and not replaced in Phase 2: charted depth areas and contours, aids to navigation, the
  M_QUAL/overscale layer, ENC search names. OSM seamarks may stand in later (not benchmarked).

## Alternatives considered
- OSM processed land polygons (osmdata.openstreetmap.de): same coastline data, but a world file; the region
  extract keeps the build to one source and one date. Not benchmarked.
- Coarse global coastlines (GSHHG, Natural Earth): too coarse for small cays (not benchmarked here).
- Paid ENC or chart products: against the free-only rule. Rejected.

## Consequences
- Land is about 14 % larger than the published figure, so imagery stops at mangrove edges a little early.
- No depth soundings or aids to navigation in the Bahamas pack; depth information is the 18 m mask edge only.
- The mask follows OSM edits: a rebuild on a new extract can move the coast.
