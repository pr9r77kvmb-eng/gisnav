# 0052 South Florida: satellite-inferred depths by the Bahamas method (builds 0032, 0049, 0050, 0051)
Status: ACCEPTED for part of Florida Bay, on the map only (owner, 2026-12-28); PROPOSED for everything else
Date: 2026-12-05

## Owner decision, 2026-12-28
Asked (owner item 91): Florida Bay on the map only, only the 267 km2 in the 5 km squares that the airborne laser checked and agreed
with; no routing there, nothing in any other area. Owner: **"Accept all."**
- Drawn: 48 squares, `curated/south-florida-sdb-squares.geojson` (`rules.sdb.draw_areas`), made by `scripts/sdb_sf_check.py squares`:
  flown (at least 0.25 km2 of seabed laser) and no worse than the near-miss lines of check C.
- Not routed: `rules.sdb.routing: false`. The router, the band fill (0049) and the merged raster never read these depths.
- Inside the squares the rules stay: no chart sounding or contour within 250 m, held to the chart's limits, under the "Include inferred
  features" switch.
- Still open, and blank: the other 353 km2 of Florida Bay, until a laser or a boat checks them, and all other waters, which failed.
- First pack: South Florida 0.1.31, docs/research/2026-12-28-sf-florida-bay-release.md.

## Context
Owner, box conductor session 2026-12-05: "Add a GISnav task to do the same inference process for depth and features on
the Florida pack as we did on the Bahamas pack."

South Florida has no satellite depth today (0049 table: "none"). It is charted everywhere: NOAA ENC bands 3-5 cover
71,679 km2 of the box and 55,321 km2 of charted water. Under 0049 an inferred depth may appear only where no published
sounding, contour or dredged area lies within 250 m, and inside a charted depth area only within its DRVAL1-DRVAL2.

Measured 2026-12-05 (`python -m gisnav.inferred report --region south-florida --no-sdb`, 100 m cells, 89,612
published readings; out/inferred/south-florida-extent.json):

| Water (charted depth areas, band 3+) | km2 | with no reading within 250 m |
|---|---|---|
| all charted water | 55,321 | 41,925 |
| shoal limit DRVAL1 under 18 m | 22,422 | 12,722 |
| wide bands (0049: DRVAL2 - DRVAL1 >= 3 m, DRVAL1 < 3 m) | 138.4 | 33.9 (all under 18 m) |
| narrow bands (every other depth area) | 55,183 | 41,891 |
| narrow bands, DRVAL1 under 18 m | | 12,688 |

Wide bands by limits (`depthconf.wide_bands`): 1.8-5.4 m 129.2 km2; 0-3.6, 0-5.4 and 0-9.1 m 5.4 km2 together;
0.9-5.4 m 2.9 km2; 1.8-9.1 m 0.4 km2.

So the visible result is orange contours, areas and spot depths in about 12,700 km2 of charted shallow water between
the readings, each held inside its band. The router changes far less (question c).

## Decision (proposed)
1. Same method as 0032, unchanged:
   - Sentinel-2 L2A 20 m reflectance median per MGRS tile;
   - ICESat-2 ATL24 bins as calibration and held-out truth;
   - gradient-boosted trees per tile where there are enough tracks, a pooled model elsewhere;
   - each pixel the lesser of the tile and pooled model;
   - the 0032 pass, near-miss and fail criteria and the routing gate.
   Also unchanged: 0049 A (250 m, `inferred.MISSING_M`) and figures kept inside DRVAL1-DRVAL2; the "Inferred
   features" switch (off by default, orange); 0050 (open at estimate - 1.0 ft, flagged under estimate - 1.5 ft); 0051
   items 2 and 3; 0038 (no commercial imagery as source or check); 0014 (the owner releases).
2. Not carried over:
   - the routing-only tiles (ROUTE_ONLY) and the owner-validated gate (OWNER_GATE): the owner validated those per
     Bahamas tile;
   - the Bahamas owner observations and the lift;
   - GEBCO deep water (0051 item 5).
   The South Florida lists are empty.
3. Per-region code: `gisnav.sdb`, `inferred` and `depthconf` take the region from `regions/regions.yaml` `rules.sdb`.
   That block holds: s2 scene plan, mask source, depth cap, GEBCO file, ATL24 folder, datum mode, 10 m tiles,
   routing-only and owner-gate lists, and the manifest wording. Every command takes `--region` (default bahamas).
   The Bahamas keep their paths, tile lists and constants (tests/test_sdb_regions.py). `sdb.layers` runs in both
   packs.
4. Defaults taken for the build until the owner answers (questions below; all reversible):
   - Shallow mask (question d): layer `shallow` of the South Florida mask.gpkg is the water whose charted depth
     area starts shallower than 18 m (ENC DEPARE and DRGARE, DRVAL1 < 18 m, best band, minus land, inside
     marine_clip): 22,343 km2, 99 polygons (`python -m gisnav.sdb mask --region south-florida`).
     - The charts cover the whole region, so no GEBCO grid is needed. None for Florida is on disk.
     - A 10-20 m band is included whole; the model caps at 15 m anyway.
   - Datum (question g): the MLLW shift per pixel from the nearest tide station (`rules.sdb.z0: pixel`). The
     Bahamas keep one value per MGRS tile (3 nearest stations at the tile centre).
   - Lidar (question b): an independent check only, never a source.
   - Tiles: 20 m only; no 10 m tiles, no routing-only exceptions (questions e, f).
5. Sizing (2026-12-05, STAC search and COG header reads only):
   - Sentinel-2 scene plan s2-plan-south-florida-sdb.json: 11 MGRS tiles (16RHN, 17RKH, 17RLH, 17RLJ, 17RLK,
     17RMH, 17RMJ, 17RMK, 17RNH, 17RNJ, 17RNK), 5-7 scenes each, 361 blocks. 588 scenes under 3 % cloud since
     2024-01-01.
   - Reflectance reads at 20 m: 2.04 GB in total; the largest tile is 17RMJ at 0.46 GB.
   - ATL24: 22 cells of 0.5 deg. The Bahamas run moved 735 MB per square degree of request box, 100 MB per cell
     (median) and 335 MB at most. For Florida that gives about 2.2-2.3 GB, 7.4 GB if every cell were the Bahamas
     worst. Requests are per pass; the zips are reduced to bins and not kept.
   - No single download comes near the 20 GB guard. The 10 m run (question e) would read about 4 x the 20 m bytes
     per tile.
6. Jobs: sf-sdb-refl, sf-sdb-atl24, sf-sdb-fit, sf-sdb-check and sf-sdb-grid are queued in docs/status/long_jobs.yaml.
   sf-sdb-layers, sf-depthconf, sf-channels, sf-pack and sf-bundle are held until two things have happened: the
   per-tile verdict table below is written from the fit report, and the owner has answered a-c. A verification task
   (model Fable, read-only, in the form of out/verify-0117) runs on the built pack before the owner is asked to
   release.

### Per-tile verdicts (run of 2026-12-28, pg-run #1221)
Tables, checks and pictures: docs/research/2026-12-28-sf-satellite-depths-check.md.
- 0032 gate: 17RNH and 17RNJ pass; 17RLH, 17RMH, 17RMJ fail; 17RKH, 17RLJ, 17RLK, 17RMK, 17RNK, 16RHN have too few tracks.
- Airborne laser test (independent, per water): only Florida Bay (17RNH) passes. Biscayne and the Keys ocean side fail it.
- Which areas go into a pack: the owner decision at the top.

## Questions for the owner (default taken if unanswered; docs/status/owner_queue.yaml items 19-25)
- a. Scope of "features". Default: the satellite depth layers only (depth areas, contours, spot depths). Nothing
  else in the Bahamas pack is an inference.
- b. Lidar topobathy (NCEI CUDEM, already the pack's topobathy layer, much of the region). Default: an independent
  check only, the same method as the Bahamas. Other: lidar as the depth source where it exists. That would be a new
  method and decision (NAVD88 to MLLW; surveys of 2014-2022).
- c. Router. Default: rules unchanged. Narrow bands keep the chart's shoal limit. The router can change only in wide
  bands: at most 33.9 km2 (no reading within 250 m) plus the 5.4 km2 charted from 0 ft (0051 item 3), about 39 km2,
  and only on tiles through their routing gate. Other: the router may use inferred depth inside narrow bands (up to
  12,688 km2 under 18 m).
- d. Shallow mask and depth cap. Default: water the charts show at most 18 m deep (DRVAL1 < 18 m), as 0021 / 0032.
- e. 10 m run. Default: 20 m everywhere; 10 m only for tiles the owner names (suggested: Biscayne Bay 17RNJ, upper
  Keys 17RNH).
- f. Tiles that fail the gate. They are likely in turbid water: Florida Bay, Ten Thousand Islands, the Gulf side.
  Default: no depths there and no routing-only exceptions.
- g. Datum. MTL - MLLW over the 229 South Florida tide stations (routing tides.json, mean of predicted highs and
  lows) runs 0.07-0.68 m: median 0.25 m, 10-90 % 0.13-0.44 m. The lowest are Keys channels and Florida Bay, the
  highest the Gulf coast. That spread is over 0.1 m, so the default is the nearest station's value (per pixel).

## Alternatives considered
- Lidar (CUDEM) as the depth source where it exists: better than satellite where it was flown, but a new method.
  It needs a datum chain (NAVD88 to MLLW), and the surveys are 2014-2022. Question b; not chosen by default.
- A GEBCO 18 m mask as in the Bahamas: needs a Florida GEBCO download. The charts are better here and already local.
- Doing nothing: Florida is charted everywhere. But 12,700 km2 of charted shallow water has no reading within 250 m,
  which is the owner's "missing, not just sparse".

## Weak points; what would change this
- Turbid and dark-bottom water (Florida Bay, the Gulf side, seagrass) may fail the 0032 criteria. Then the visible
  gain shrinks to the clear Atlantic side of the Keys and Biscayne Bay. The fit report decides this; question f.
- ATL24 tracks over Florida Bay and the Ten Thousand Islands may be few or absent. Tiles with fewer than 3 tracks use
  the pooled model, and the pool is Florida only.
- The datum default (nearest station per pixel) jumps at the midline between stations. Typically 0.1-0.3 m; at most the
  0.61 m spread, which shows as a step in contours and routing depths (the reason for question g). The Bahamas per-tile value would be wrong by up to 0.3 m over a whole tile here.
- The ENC mask includes whole bands that start under 18 m. Depths beyond 15 m read as 15 m (grid.CAP_CM) and are
  drawn only where the 0049 rule allows.

## Consequences
- New code paths: `python -m gisnav.sdb mask --region south-florida` and `--region` on every sdb command. Inferred
  and depthconf take satellite candidates in any region with depth rasters (`inferred.has_sdb`).
- A South Florida pack rebuild after the fit: sdb layers, depthconf routing, channels, pack, bundle. The release is
  the owner's (0014).
