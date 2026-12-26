# 0032 Bahamas: satellite-derived depths from Sentinel-2, calibrated with ICESat-2 (amends 0021, 0027)
Status: ACCEPTED (owner, 2026-12-02)
Date: 2026-12-01

## Context
Owner, 2026-12-01: the Bahamas pack "drastically lacks imagery and depth detail"; the fix must be free and fit to
ship in the GitHub release packs. State before: charted depths only on Cay Sal Bank and Bimini (NOAA ENC, 0026);
elsewhere one GEBCO 2026 tint at 18 m (450 m cells); imagery is Sentinel-2 at 10 m, plus NOAA Dorian aerials on Abaco
and Grand Bahama. 0021 had left "own SDB" out of Phase 2 for want of free soundings; 0027's ruling asked whether
satellite imagery can show the deeper water of the Great Bahama Bank for routing.

Research of 2026-12-01 (two source searches, then direct tests):
- Depth, ready-made: nothing finer than GEBCO is free, redistributable and downloadable without an account. Allen
  Coral Atlas 10 m bathymetry is CC BY 4.0 but needs an account and an e-mailed package (owner not signed up; checked
  in the browser). TCarta and EOMAP 10 m grids are commercial. IHO crowdsourced bathymetry: 1 track.
- Depth, calibration: **NASA ICESat-2 ATL24 laser bathymetry downloads without an account** through NASA's
  OpenAltimetry API (docs/sources/icesat2-atl24.md). The earlier research had it behind an Earthdata login.
- Imagery sharper than Sentinel-2, free to redistribute: none with usable coverage.
  - CBERS-4 PAN5M (5 m, CC BY-SA 3.0, no account): the only Bahamas swath (2020-11-10, Berry Islands to Andros) is
    under cloud and cirrus (thumbnails viewed). Rejected.
  - USGS OrbView-3 (1 m pan / 4 m colour, public domain, 2003-2007): 197 scenes in 68 strips inside the box
    (EarthExplorer guest search), 8 km wide. Previews viewed for 110 scenes: most are cloud; usable are about a dozen
    (Andros east coast 1 m pan strip of 2005-10-10, parts of the northern Exumas, Cat Island, Fresh Creek). Download
    needs a free USGS account. Not a fix for the pack; optional owner item below.
  - Planet disaster data (CC BY-NC, no Bahamas), Wyvern, Satellogic, SPOT World Heritage: no Bahamas scenes found.

## Decision
1. Build our own depth layer for all imagery water (the `shallow` mask, GEBCO at most 18 m):
   - Input: Sentinel-2 L2A reflectance median at 20 m (bands B02, B03, B04, B08; the averaged overview level of the
     same scenes and blocks as the imagery composite; `gisnav.sdb.refl`).
   - Truth: ICESat-2 ATL24 bathymetry photons, confidence at least 0.6, as 20 m along-track medians; two passes per
     track and half-degree cell (`gisnav.sdb.atl24`). Used for calibration and checking only; none of it ships.
   - Model: gradient-boosted trees on ln(B-N), ln(G-N), ln(R-N), depth falling with green and red, one model per
     Sentinel-2 tile where the tile has at least 3 tracks and 3,000 samples, a pooled model elsewhere
     (`gisnav.sdb.model`). Pixels bright in the near infrared with low NDWI are "not water" (depth 0).
   - Datum: depth below mean sea surface from ICESat-2, moved to MLLW with the mean tide level of the pack's NOAA
     tide stations (about 0.4 m). Depths of 15 m or more read 15 m.
2. Pass criteria, fixed after two pilots and before the national run. Per tile, on ICESat-2 tracks left out of the
   calibration (leave-one-track-out; leave-one-tile-out for the pooled model), samples 1-10 m deep:
   - pass: median absolute error at most 0.50 m, 90th percentile at most 1.50 m, bias within 0.30 m, and at most 2 %
     of the water truly under 3 m predicted deeper than 5 m;
   - near miss (0.60 m, 1.80 m, 0.40 m, same 2 %): ships, marked lower confidence;
   - fail or no ICESat-2 data: the tile gets no depth layer and no routing depths.
   - Routing gate (added after the red-team review, still before the run): routing cells come from a second
     model of the 10th percentile of depth; a tile's cells are used only if, on held-out tracks, at each of 1.0,
     1.5, 2.0, 2.5 and 3.0 m at most 2 % of the samples predicted that deep are more than 0.3 m shoaler, with at
     least 300 samples 0.5-3 m deep from 3 tracks. Pixels outside the model's training range or seen by one scene
     are never routed. Before coding, the routing band takes its 3 x 3 minimum.
3. Pack (format unchanged, additive):
   - `tiles/depth-sdb.pmtiles` (vector, z10-13): depth bands (the chart's 0-3-6-12-30 ft colours), contours at
     3, 6, 9, 12, 18, 24, 30 ft and spot depths in feet, group "Satellite depths", in the Boating preset. Teal
     ink and italic figures keep an estimated depth apart from a charted one. Bands and contours are shoal-biased
     (3 x 3 minimum, and smoothing may only make a place shoaler). Inside the ENC coverage the routing raster uses
     (band 3 and finer: Cay Sal, Bimini, western Great Bahama Bank) no SDB is drawn; the chart stands alone.
   - `routing/depth.pmtiles`: cells without ENC coverage (255) take the routing depth of gated tiles, whole feet
     rounded down, at most 45 ft; their CATZOC plane is 4 (pass) or 5 (near miss), so routes over them draw amber like any survey
     zone C, D or U. Cells with ENC coverage keep the chart value.
   - Manifest: layer entry with the validation summary; sources Sentinel-2 and ICESat-2 ATL24.
4. Imagery: no change to sources. Nothing free and redistributable beats Sentinel-2 outside Abaco and Grand Bahama.

## Results (run of 2026-12-01; data/work/bahamas/sdb/fit-report.json, check-report.json, heldout.csv.gz)
Inputs: 46 Sentinel-2 tiles (264 scenes, 9.67 GB read); ICESat-2: 111 half-degree cells, 170 passes, 2,330,884 bins
(13.2 GB transferred, pilot included).

Display criteria, by tile and by imagery-water area (119,222 km2):

| verdict | tiles | km2 | share |
|---|---|---|---|
| pass | 29 | 102,294 | 86 % |
| near miss (17RPK West End, 18QVK Ragged Islands) | 2 | 3,258 | 3 % |
| fail | 9 | 13,401 | 11 % |
| no ICESat-2 data (slivers) | 6 | 270 | 0.2 % |

- The 31 shipped tiles, held-out samples 1-10 m deep (1,668,110): median absolute error 0.23 m, mean absolute error
  0.34 m, 90 % of errors within 0.75 m, bias +0.01 m (sample-weighted means of the per-tile figures). GEBCO 2026 at
  the same samples: median error 0.78 m, bias -0.63 m (too shallow).
- One-sided: of 325,164 held-out samples 0.5-3 m deep, 6.2 % are predicted more than 0.5 m too deep and 2.2 % more
  than 1.0 m too deep (tile models alone; the shipped surface is the lesser of tile and pooled model, see below).
- Failed tiles: 17QPG, 17RPJ, 17RPH (Cay Sal east, Bimini, Orange Cay: 8,992 km2, all inside ENC coverage, where no
  SDB is drawn anyway); 17RQL and 17RPL (Little Bahama Bank north and north-west, 2,894 km2); 18RVN (Cat Island,
  757 km2); 18RTN (New Providence and Nassau, 636 km2); 18QYK, 18QYJ (Mayaguana east, 123 km2). These have no depths.
  - 18RTN fails on the 2 % rule with 3 of 38 shoal samples, all from one pass (track 1368, 2018-12-27). 17QPG fails
    on 290 of 291, all from track 1376 of the same date: returns 1.3 m under the surface along a straight 36 km
    line over 6-8 m water, which looks like a detector artefact, not a shoal. The sea-surface heights of both
    passes are normal. The verdicts stand as the rule gives them (owner question 1).
- Routing gate: 25 tiles, 84,658 km2 of imagery water (71 %). Largest held-out false-open rate per tile: median
  0.2 %, worst 1.7 %. The routing depth sits a median 0.6 m under the displayed estimate. Display only, no routing:
  17QQF, 18QUK, 18QTK, 18QTL, 17QNG (no ICESat-2 samples under 3 m to test with) and 17RQK (Grand Bahama, 2.3 %).
- Monotone constraint: 15 (median model) and 12 (routing model) of 20,000 test pixels read deeper when green was
  raised by 5 %; the loss functions used re-fit leaf values, so the constraint is not exact.

Checks that do not use the calibration data (`python -m gisnav.sdb check`):
- NOAA soundings, Cay Sal 1:12k cell (H08105, a 1950s survey, datum LAT). [Corrected 2026-12-26 by 0063: 6,570 of its 7,308 soundings, and all under
  3 m, are from an airborne lidar survey, NGA Archive SF402442; only the rest are H08105.] First grid, tile model alone: 6-14 m
  +0.70 m (raster deeper), but 0-3 m soundings +6.3 m: that tile's ICESat-2 samples start at 6 m, so its model could
  not show a shoal. Fix applied before the layers were built: every pixel takes the lesser of the tile model and the
  pooled model. After: 6-10 m +0.11 m (n 3,475), 10-14 m +0.10 m (n 2,297), spread 0.45-0.54 m; 3-6 m +1.02 m
  (n 219); 0-3 m +1.15 m (n 77), 56 % of those more than 1 m deeper than charted. Small charted shoals still read
  too deep.
- Tile overlaps (each side from its own scenes and model), water under 10 m, 22.6 million pixels: median
  difference 0.27 m, 90 % within 1.26 m. 9 of 48 pairs differ by more than 0.5 m (worst 1.3 m: 18QVK-18QVL,
  18QXJ-18QXK, 18QTK-18QUK); the product takes the shoaler side.

Truth filter (owner question 1, answered yes on 2026-12-01; tested 2026-12-02, NOT applied, no second run). The rule
fixed in the handoff before the test: within one pass and beam, drop bins whose depth under the pass's own sea surface
stays within 0.3 m of one value along more than 5 km of track while GEBCO there is over 4 m; stop if it touches more
than 5 % of all bins. Counted with `python scripts/sdb_truth_filter_count.py` (no model predictions involved):
- It touches 7.5-9.6 % of the 2,305,815 bins (173,029 to 221,059, in 49 to 96 of 170 passes, depending on whether a
  hole in the bins of 200 m, 1 km or any length ends a run). Over the 5 % limit, so the fit was not re-run.
- What it drops is real bank: the dropped bins sit a median 0.4 m deeper than GEBCO (5-11 m deep, flat for tens of
  km on the Great Bahama Bank).
- It drops none of the suspect returns: 0 of the 1,589 bins under 3 m of track 1376 (2018-12-27) and 0 of the 1,206
  of track 1368. Those returns are not flat (0.8-3.0 m, 5-95 % range 1.1-2.5 m on beam gt3r, a 190 km stretch with
  holes) and half of them lie over GEBCO water of 4 m or less.
- So the verdicts of 18RTN, 17QPG, 17RPJ, 17RQL, 17RPL and 18RVN are unchanged (first run, above). A rule that removes
  these returns is the owner's to choose; the two that need no model output: drop both passes of 2018-12-27 by name
  (56,224 bins, 2.4 %), or leave the data as it is.

10 m run for the priority tiles (owner request of 2026-12-01: Andros, Bimini, the Berry Islands, Grand Bahama and
Little Bahama Bank, the Abacos; run of 2026-12-02; fit-report-10m.json, check-report.json "hd", layers-report.json).
Same samples, model, validation, criteria and routing gate; only the pixel is 10 m (16.98 GB of Sentinel-2 read for
15 tiles; on the three tiles checked the 10 m medians averaged 2 x 2 match the 20 m ones, r 0.998-1.000).
- Verdicts are the same at 10 m as at 20 m in all 15 tiles:

  | tiles | 20 m | 10 m | drawn at 10 m |
  |---|---|---|---|
  | Andros 17RQH 17RRH 17QRG 17QRF | pass | pass | yes |
  | Berry Islands 17RQJ 17RRJ 18RTP | pass | pass | yes |
  | Abacos 18RTQ | pass | pass | yes |
  | Grand Bahama 17RQK | pass, no routing (2.3 %) | pass, no routing (2.2 %) | yes |
  | West End 17RPK | near miss | near miss | yes |
  | Bimini 17RPJ, Orange Cay 17RPH | fail | fail | no (inside ENC coverage anyway) |
  | Little Bahama Bank north 17RQL 17RPL | fail | fail | no |
  | Abacos north tip 18RTR | no data | no data | no |

- The ten tiles drawn at 10 m, held-out samples 1-10 m deep: 841,108 samples, median absolute error 0.22 m, 90 % of
  errors within 0.73 m, bias +0.01 m (20 m, same tiles: 793,064 samples, 0.21 m, 0.71 m, +0.01 m). The finer pixel
  does not make the depths more accurate, and not less: the laser data sets the limit. What it adds is detail.
- 10 m against 20 m, pixel by pixel (10 m averaged over each 20 m pixel): median difference per tile 0.03-0.11 m, no
  bias; in water under 3 m, 90 % within 0.07-0.23 m, and the 10 m raster is more than 0.5 m deeper in 0.03-0.7 % of
  it (17RQK, which has no routing: 5.9 %). Overlaps between 10 m tiles: median 0.24 m (20 m: 0.27 m).
- A fault found by that check and fixed before the layers were built: the pooled model of the 15 tiles alone read
  dark deep water as 2.9 m where the tile models and the national pooled model read 10.8 m (a fifth of 18RTQ's water
  came out at 8 ft). The 10 m rasters now take the national (46-tile, 20 m) pooled model as their shoal guard. The
  20 m product does not have the fault (20 km2 of its 23,428 km2 of routed water shown 8 m or deeper carries a
  routing depth of 2 m or less).
- Pack 0.1.10 (not bundled, not released): `tiles/depth-sdb-hd.pmtiles` 125.3 MB, z10-14, a contour every foot to
  12 ft from z14; `tiles/depth-sdb.pmtiles` 37.3 MB (was 59.8: cut away under the 10 m layer);
  `routing/depth.pmtiles` 55.6 MB, satellite depths in 64,004 km2 of cells (was 63,938). Pack 1,279.3 MB with the
  optional OrbView-3 layer of 0033, 1,075.2 MB without. Screenshots at z15: docs/screenshots/
  bs-z15-fresh-creek-sdb-boat.png, bs-z15-great-harbour-cay-sdb-boat.png, bs-z15-marsh-harbour-sdb-boat.png,
  bs-z15-west-end-sdb-boat.png.
- Routing raster: every cell takes the shoalest routing depth of the rasters of either resolution that have one
  (10 m rasters are min-resampled onto the routing grid). An independent agent compared it cell by cell with the
  0.1.9 raster (z14 tiles; docs/reports/2026-12-02-routing-raster-10m-check.md): no chart cell changed; no cell
  that had a depth is deeper; no blocked cell opened; no coverage lost; 66.5 km2 newly filled (cells the 20 m
  rasters left without a routing depth, most of them 4.6-10 m deep, south of Andros). The cost of taking the
  shoalest: 18,637 km2 read shoaler than in 0.1.9, by a median 0.3 m (one foot step), and 72.5 km2 went from a
  depth to blocked (dry or not-water pixels the 20 m pixel averaged away). Water that no longer passes: 352 km2
  at 1.5 m draft, 446 km2 at 2.0 m, 1,038 km2 at 3.0 m. Not checked by that agent: the z11 overview tiles.

Error by bottom type (2026-12-02; `python scripts/sdb_error_by_bottom.py [--res 10]`, bottom-type-report[-10m].json,
bottom-samples[-10m].csv.gz). Allen Coral Atlas benthic map (0034, 2018-2020 imagery) burnt onto each shipped tile's
raster grid; held-out samples 1-10 m deep of the 31 shipped tiles; "water" = raster pixels 1-10 m deep. Error =
held-out prediction minus truth (tile model alone, as in the check above). sh>1 = share of samples 0.5-3 m deep
shown more than 1 m too deep; false-open = the routing gate's rate on routed tiles, worst of 1.0-3.0 m.

| bottom (20 m) | samples | sample share | water share (km2) | median error | bias | p90 abs | p90 signed | sh>1 | false-open |
|---|---|---|---|---|---|---|---|---|---|
| Sand | 1,157,992 | 69.4 % | 64.7 % (66,950) | 0.22 | +0.01 | 0.74 | +0.52 | 1.8 % | 0.15 % |
| Seagrass | 439,721 | 26.4 % | 23.5 % (24,359) | 0.23 | +0.00 | 0.72 | +0.50 | 3.7 % | 0.05 % |
| Coral/Algae | 8,265 | 0.5 % | 0.5 % (510) | 0.46 | +0.17 | 1.96 | +1.74 | 6.4 % | 0.58 % |
| Rock | 15,515 | 0.9 % | 0.6 % (660) | 0.41 | +0.19 | 1.59 | +1.44 | 6.0 % | 0.88 % |
| Rubble | 5,308 | 0.3 % | 0.2 % (206) | 0.21 | +0.00 | 1.06 | +0.77 | 6.2 % | 4.31 % (see below) |
| not mapped by the atlas | 41,242 | 2.5 % | 10.4 % (10,782) | 0.21 | -0.02 | 0.91 | +0.56 | 2.0 % | 0.38 % |

- Seagrass, the dark bottom feared in "Weak points", is as accurate as sand in the median and is sampled in proportion
  to its water (26 % of samples, 24 % of water); its shallow water reads more than 1 m too deep twice as often as
  sand's (3.7 % against 1.8 %). Coral/algae and rock read deeper and scatter three times more (p90 signed +1.4 to
  +1.7 m), but cover 1.1 % of the water. The 10 m run, ten priority tiles, gives the same picture (seagrass 0.23 m,
  sh>1 4.2 %; coral/algae p90 signed +1.61 m; rock +1.23 m).
- Rubble's 4.3 % false-open is one shoal: 82 of 91 cases at 2.5 m lie on track 370 in 17QRE (22.30-22.37 N,
  77.85-77.94 W), truth 0.9-2.2 m, held-out routing 3.15 m (one plateau of the tile model, which with that track left
  out has no shallow water there). Without that shoal rubble's false-open is about 0.4 %. The shipped raster reads
  the shoal right (display 0.4-2.0 m, routing 0.1-1.1 m or not routed), but its tile model was trained on track 370,
  so that is no evidence for rubble flats no track crosses.
- The surface that ships takes the lesser of tile and pooled model. Measured for it with both held out
  (`python scripts/sdb_route_guard_by_bottom.py`, route-guard-by-bottom.json: the tile model without the sample's
  track, the pooled model rebuilt as fit validates it, without the tile), on the 25 routed tiles, worst false-open
  of 1.0-3.0 m: Sand 0.10 %, Seagrass 0.03 %, Coral/Algae 0.29 %, Rock 0.32 %, Rubble 0.31 %, not mapped 0.10 %.
  Rubble opened at 2.5 m: 3 of 2,275 samples more than 0.3 m shoaler. Pessimistic: the feature-range rule, the
  one-scene rule and the 3 x 3 minimum are not applied. So no bottom type needs a routing rule of its own.
- Checked by an independent agent that did not see these scripts (point-in-polygon instead of rasterising): shares,
  errors and the rubble cluster agree within 0.02 m and 0.5 points (coral/algae sh>1: 6.8 % against 6.4 %).

Known flats (2026-12-02; `python scripts/sdb_flats_check.py`, flats-check.json). Pass mark set before the run: a
mask rule if more than 2 % of the drawn water on known flats reads deeper than 1.5 m. Drawn = the 10 m raster where
a tile has one, else the 20 m raster, per tile (overlaps take the shoaler side, so the shares can only be lower).
- OSM `wetland=tidalflat` and `natural=mud`: 6.9 km2 mapped, 1.1 km2 of it drawn as water; 0.05 % deeper than
  1.5 m. Pass.
- Andros west flats: neither OSM nor the atlas maps them as flats (atlas "Terrestrial Reef Flat" there: 0.1 km2).
  Not checked.
- Atlas "Terrestrial Reef Flat" (flats attached to land, 1,685 km2; 93 km2 drawn as water): 21 % reads deeper than
  1.5 m, 5 % deeper than 3 m. But the class is a landform, not a depth: the 1,663 ICESat-2 samples inside it have
  a median depth of 1.63 m, 57 % deeper than 1.5 m, 6 % deeper than 3 m; held-out error there median +0.05 m. Of
  its samples truly under 1 m (281), 14 % are drawn deeper than 1.5 m (all tiles: 12 % of 17,685) and 1.1 % routed
  deeper than 1.5 m (all tiles: 5.3 %). The flats read like the rest of the shallow water.
- So no mask rule. What the check does show is the general one-sided error of the display layer in water under
  1 m (12 % drawn deeper than 1.5 m; see the one-sided figures under Results).

Tile overlaps (2026-12-02; `python scripts/sdb_overlap_sides.py`, overlap-sides.json): the 9 pairs whose 20 m
rasters differ by more than 0.5 m (median signed or absolute). A laser bin inside an overlap is a sample of both
tiles, each with a held-out prediction and its own truth (depth under that tile's median sea surface S0). At the
shared bins 1-10 m deep, held-out error and, not held out (the raster's model trained on the bin), the raster's error:

| pair (raster gap) | bins, tracks | wrong side | held-out bias | raster bias | why |
|---|---|---|---|---|---|
| 18QTK-18QUK (-1.06) | 1,465, 2 | 18QTK too shallow | +0.06 | -0.88 | its model is right; the raster is pulled shoal, most likely by the pooled shoal guard (3-track tile) |
| 18QTK-18QTL (-1.03) | 1,378, 2 | 18QTK too shallow | +0.03 | -0.93 | the same |
| 18QUL-18QVK (+0.41) | 809, 2 | 18QUL too deep | +0.90 | +0.78 | a local bias near the tile edge; 18QVK right (+0.04) |
| 18RTP-18RUN (-0.29) | 692, 2 | 18RUN too deep | +0.92 | +0.80 | pooled-model tile; 18RTP close (+0.04 raster) |
| 18QVK-18QVL, 18QVL-18QWL, 18RUN-18RUP, 18QUM-18RUN | 296-1,710, 1-5 | neither at the bins | -0.15 to +0.37 | -0.16 to +0.15 | the gap lies where no track runs; cannot tell |
| 18QXJ-18QXK | 0 | cannot tell | | | no shared bins |

- Where a side is wrong, the product is safe in the overlap: it takes the shoaler side, so 18QTK's too-shallow
  depths are drawn (18QTK has no routing) and the too-deep sides of 18QUL and 18RUN are not.
- New: the per-tile S0 makes a datum step between neighbours: 0.40 m (18QUL-18QVK), 0.25 m (18QTK-18QTL), 0.21 m
  (18RTP-18RUN), at most 0.16 m elsewhere. One S0 for the region (or per half-degree cell, from all passes) would
  remove it; that is a refit of every tile, not done.

Allen Coral Atlas bathymetry at the same samples (0034 "Bathymetry check"): median error 1.16 m against our 0.23 m;
not used. At the 2018-12-27 returns it splits owner question 1's two passes: on track 1376 (17QPG, 17RPH) the atlas,
which never saw ICESat-2, reads 6.0-6.1 m where ICESat-2 reads 1.3-1.5 m, as does our own model (5.4-6.0 m): two
optical estimates against one laser track, so an artefact is likely (both tiles lie inside ENC coverage, where no SDB
is drawn). In 18RTN it reads 0.8-0.9 m where ICESat-2 reads 2.2-2.6 m (tracks 1368 and 1193, 36 samples) and our
model 4.1-4.6 m, so those shoals look real and 18RTN's fail right. Dropping both passes by name would open 18RTN.

Red-team review (independent agent, before the run): checks were symmetric while the harm is one-sided; routing used
the median. Adopted: the routing model and gate, shoal-first overlaps, bands and contours, no SDB inside ENC
coverage, 300-sample minimum, leak fix in the pooled check. Error by bottom type and known flats: done (above).

Pack: see the manifest entry of `depth-sdb` and data/work/bahamas/sdb/layers-report.json for sizes.

## Owner rulings (2026-12-02)
"Yes to 0032", as it stands, with the three defaults put to the owner:
- Truth filter: leave the 2018-12-27 passes in (track 1376 is not dropped); the verdicts stand as the rule gives them.
  Changed by 0058 (owner, 2026-12-25): a pass over rough sea falls where another date contradicts it. The 2018-12-27 passes stay.
- 17QQF, 18QUK, 18QTK, 18QTL (no ICESat-2 samples under 3 m): depths displayed, no routing.
- One sea-surface datum per tile stays for now (steps up to 0.40 m at tile edges); a regional datum is not scheduled.

## Alternatives considered
- Keep GEBCO only, contoured: no new data, but 450 m cells; against ICESat-2 it reads 0.7-0.8 m too shallow with a
  median error of 0.8-0.9 m (Cay Sal, Exumas). Rejected.
- Allen Coral Atlas bathymetry (10 m, CC BY 4.0): ready-made, but needs the owner's account and an e-mailed
  download, 2018-2019 imagery, published error 1.2-1.9 m RMSE. Worth a comparison if the owner signs up.
- Calibrate on GEBCO or on ENC soundings instead of ICESat-2: tried first. GEBCO passes its own shallow bias on; the
  Cay Sal soundings are a 1950s survey on another datum (SDB reads 0.9 m deeper, scatter 0.45 m). Rejected.
  Amended 2026-12-26 by 0063: the lidar soundings may calibrate a tile, beside the laser. GEBCO and the old surveys may not.
- Simple band-ratio (Stumpf) or linear (Lyzenga) models: Cay Sal held-out tracks, median error 0.58 m and 0.45 m;
  Exumas 0.47 m (linear) against 0.26 m for the boosted trees. Not chosen.
- 10 m instead of 20 m: four bands at 10 m are about 40 GB of reads (over the 20 GB guard) for pixels twice as noisy.
- SDB over ENC cells too (shoalest of the two): the chart stays the authority where it exists. Owner question.

## Consequences
- Depths everywhere the pack has water imagery, and depth-limited routing across the banks (0027 ruling).
- Downloads: about 10 GB of Sentinel-2 block reads and about 7 GB of ICESat-2 photons (reduced to bins on disk).
- The layer adds its size to the pack (see Results). Rebuilds need no network once the rasters exist
  (`sdb.layers` step); `python -m gisnav.sdb refl|atl24|fit|grid|check` rebuild them.

## Weak points; what would change this
- ICESat-2 has no returns in turbid or very dark water, so those conditions are in neither the calibration nor the
  check. Dark bottoms read deeper in shallow water: seagrass 3.7 % of 0.5-3 m samples more than 1 m too deep (sand
  1.8 %), coral/algae and rock about 6 % ("Error by bottom type"); 20 m pixels miss coral heads and narrow cuts.
- The imagery is a 2024-2026 median: sand bores move.
- MLLW comes from mean tide level at 18 tide stations, not from a tidal model; expect about 0.1-0.2 m of datum error.
- No hazards, aids or wrecks come with this layer; outside the two ENC areas the pack still has none.
- A tile whose check fails ships nothing: a visible gap. If owner checks on the water show errors beyond the
  figures in Results, drop the routing fill first and keep the display layer.
- Optional owner sign-ups: USGS EarthExplorer (OrbView-3 strips, about a dozen clear scenes); Allen Coral Atlas
  (bathymetry for a cross-check).
