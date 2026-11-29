# 0008 Land / water mask from NOAA ENC (best band per location)
Status: ACCEPTED (owner, 2026-11-28)
Date: 2026-11-28

## Context
Every layer is clipped to land or to water plus a 200 m seam so packs carry no hillshade over sea and no bathymetry
over land, and the coastline shows no gap. The mask must exist before any other workstream clips, must treat the
Keys and Dry Tortugas as land, and must separate inland water (lakes, canals the charts do not cover) from marine.

## Decision
- south-florida: build the mask from the NOAA ENC cells already downloaded for the marine layer (176 cells,
  21 MB of zips). For each location use the largest-scale usage band whose M_COVR (CATCOV=1) covers it;
  land = that band's LNDARE areas; inland_water = LAKARE/RIVERS/CANALS areas on land not covered by DEPARE/DRGARE;
  marine = remaining ENC coverage. Seam = intertidal, Florida Bay mudflats, mangrove, marsh/swamp and 200 m either
  side of the coast. land_clip = land and inland water inside Collier, Broward, Miami-Dade and Monroe (TIGERweb
  county polygons, server-side query of 4 features) + 200 m; marine_clip = marine + 200 m.
- greater-yellowstone: land = land_clip = region box; inland_water left for workstream D (NHD).
- Rules and numbers: docs/masks.md.

## Alternatives considered
- OSM land polygons (osmdata.openstreetmap.de): global split file ~800 MB download for one region, coastline
  generalised differently from the chart; the marine layer would then not line up with the mask. Not chosen.
- Census 1:500k cartographic counties as land: generalised; it counts mangrove islands and much of Florida Bay's
  keys as solid land (+7.6 % vs ENC inside the box). Used only as a cross-check.
- Single band (e.g. band 4 everywhere): simpler, but band 3 is the only band covering the Gulf side and band 5
  gives the harbour-scale coastline; mixing by coverage gives the best shoreline everywhere.

## Consequences
- The mask follows the chart coastline, so marine and land layers meet cleanly at the 200 m seam.
- A new ENC edition can move the coastline slightly; the mask is rebuilt with the marine cells (same cache).
- Interior Everglades land comes from band 3 (1:180k) and is coarse; that only affects clipping of land layers far
  from water, where land_clip includes everything inside the counties anyway.
- ENC land vs Census TIGER land area: -1.6 % for the whole four counties, about +2.4 % after removing the part of
  Collier outside the box.
