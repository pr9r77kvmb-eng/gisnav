# 0040 Phase 5: salish-cascades, a land + marine mountain pack (US charts cut at the border, Canadian land kept)
Status: PROPOSED
Date: 2026-12-03

## Context
The owner chose option 3 of docs/phase3-options.md for Phase 5:
- salish-cascades, box W -124.80, S 46.70, E -120.60, N 49.00 (80,356 km2, 1.72 x GY);
- Puget Sound, the San Juans, the Olympic Peninsula, the North Cascades, Rainier and Baker;
- the brief is docs/archive/handoffs/handoff-phase5.md.

It is the first pack that is both mountain land and charted sea. The owner expects a v1 that applies every rule
learned so far. That checklist is docs/phase5-lessons.md; this record holds only the choices that are new.

What forces a choice:
- **Mask.** Code: mask.py:276-284, terrain/build.py:44-52, land/__init__.py:19.
  - There are three mask recipes: SF's ENC mask (bound to the id south-florida), the Bahamas OSM-coastline mask
    (one Geofabrik extract), and the box-only mask.
  - A template region with a coast silently gets box-only. Hillshade and contours would then draw over Puget Sound.
- **Canada.**
  - The box holds Canadian water: west Haro Strait, Boundary Pass, the Juan de Fuca north half, the Strait of
    Georgia south of 49 N.
  - It holds Canadian land: Victoria, Saanich, Sooke and the southern Gulf Islands.
  - NOAA ENC cells reach the boundary and a little past it. They are not clipped to it: US4WA1KH stair-steps across
    the line (source-finder, catalogue polygons).
- **Vegetation sources stop at the border.** On 2026-12-03 the TCC raster read no data (255) on 100 % of windows at
  Victoria and Salt Spring, and data on the US side (San Juan Island 0 % no data, Point Roberts 4 %). The 0030 style
  hides OSM forest pack-wide, so Canadian land would draw no woodland.
- **Region gating.** Tides, water routing and NWI run only for regions listed by id (`exact` steps), and the land OSM
  code builds state extract URLs under one US base URL (land/osm.py:90), so the BC extract needs its own pattern.

## Options

### Mask and Canadian waters

| # | Option | For | Against |
| --- | --- | --- | --- |
| M1 | SF ENC mask (0008): land = ENC LNDARE, marine = ENC M_COVR | charted shore; ENC land and depth areas agree | ENC says nothing inland or in Canadian water, so it needs a second land source; code bound to the id south-florida |
| M2 | 0023 coastline rings from the WA + BC extracts | reuses coastline.py | **does not work here** (red team): coastline.py builds land from closed rings only and reports open chains unused. The mainland coast never closes inside a state or province extract, so the Olympics, Seattle and the Cascades would come out as sea. Bahamas worked only because every island closes |
| M2b | OSM land polygons (osmdata.openstreetmap.de land-polygons-split-4326, 931,969,400 B by HEAD), cut to the box; marine = US side of the NOAA maritime boundary minus land; Canadian water is water with no chart data | the existing tool that closes the world coastline (osmcoastline); one coastline for both countries; same data as the extracts | a 0.93 GB world file for one box; its daily date differs from the extract date; ENC and OSM shores may disagree (criterion 2) |
| M2c | as M2b, but close the open chains along the box edge in our own code | no world file | it rebuilds what osmcoastline already does; mainland orientation errors are silent |
| M3 | as M2b, plus CHS NONNA depths in Canadian water | depths on both sides of Haro | NONNA licence clause 7 requires a navigation notice (against 0013); clause 2 forbids giving the data to third parties (against 0014 public release) |
| M4 | US-only pack: Canadian land and water both cut | simplest | Victoria and the Gulf Islands blank beside the San Juans, where the owner sails |

### Vegetation outside CONUS

| # | Option | For | Against |
| --- | --- | --- | --- |
| V1 | ESA WorldCover 2021 tree class (10 m, CC BY 4.0) where TCC has no data | "tree cover >= 10 %" is the 0030 woodland cut; 124.8 MB for two tiles | no closed-woodland tone, no dense brush; 10 m classes beside 30 m canopy may show a seam at 49 N |
| V2 | NRCan SCANFI crown closure 30 m (OGL-Canada) | a canopy %, like TCC, so both tones | one 3.6 GB national file; range reads untested |
| V3 | OSM forest/scrub where TCC has no data (coverage-limited override) | no download | OSM forest is patchy and mapper-dependent; it is the look 0030 replaced |
| V4 | Hansen GFC tree cover 2000 (30 m %, CC BY 4.0, 315 MB tile) | canopy % | 2000 baseline; needs the loss layers to be current |

## Decision

### D1. Region
- regions.yaml `salish-cascades`, as entered with this record:
  - template greater-yellowstone;
  - `enable_groups: [marine]`;
  - states [WA];
  - must_contain: 15 US places, including Point Roberts. The Nominatim check uses countrycodes=us, so the list has
    no Canadian names.
- Pilot sub-boxes:
  - **haro-pilot** (-123.45, 48.40, -122.75, 48.80): mask, border cut, ENC against OSM shore, tides, routing,
    shallow imagery;
  - **hoh-pilot** (-124.10, 47.75, -123.75, 48.00): Olympic rainforest vegetation;
  - **cascade-pass-pilot** (-121.30, 48.40, -120.95, 48.65): North Cascades vegetation and relief.
- The mask and code keys (D2-D8) are added with the code, not before. Until then, a build of this entry is
  box-masked and must not be released.

### D2. Mask (option M2b; amended after the red-team review)
- **Land.** `rules.mask: osm-land-polygons` is a new branch beside `osm-coastline` in mask.py:279, which already
  dispatches on `rules.mask`.
  - **land** = OSM land polygons cut to the box (both countries), minus OSM inland water. The water comes from the
    WA + BC Geofabrik extracts (edition 261127, WA 366.6 MB, BC 1,248.9 MB).
  - The extracts are still needed for the land layers. land.yaml `osm.states` can list
    `salish-cascades: [washington, british-columbia]` once the BC URL pattern (`canada/<name>/<name>-<edition>`) is
    allowed for; the files resolve by name.
- **Border.** US side = the box split by the US-Canada water boundary of the `noaa-maritime-boundaries` source
  (2.4 MB, a polyline).
  - Take the international-boundary features only, carried edge to edge across the box.
  - US side = the polygon holding Friday Harbor, Point Roberts and Boundary Bay; Sidney must fall outside it.
  - The pilot also measures the NOAA line against the International Boundary Commission line (free; to be sized). If
    they differ by more than 20 m anywhere in the water, use the IBC line.
- **marine** = US side minus land.
- **marine_clip** = marine + 200 m, cut at the line: it does not cross into Canada (coastmask.py:118 behaviour).
- **seam** = OSM tidal wetlands plus the 200 m coast band, computed on the whole box, so Canadian shores get one
  too.
- **land_clip** = land + 200 m, both countries.
- **nochart** (new mask layer) = box minus land, inland water and marine: Canadian salt water.
- **Drawing the water.**
  - Without ENC land in the tiles, nothing would separate Canadian water from land: the base fill is paper
    (style/__init__.py:92-99).
  - The coast layer (coast.py, mask.coast, today Bahamas only at mask.py:376) runs for `rules.mask` regions. Its
    `water` source-layer gets classes `marine` (drawn under the ENC fills) and `nochart`. `nochart` is drawn as
    water with a light hatch, no depth tint and no label.
- `metric_crs` is a local Albers: lat_1 47, lat_2 48.7, lat_0 47.85, lon_0 -122.7.
- **Code changes:**
  - the `osm-land-polygons` mask branch;
  - the border split and the `nochart` layer;
  - mask.coast for rules.mask regions;
  - terrain `land_clip()` (terrain/build.py:46) and land MASK_REGIONS (land/__init__.py:19) follow `rules.mask`
    instead of region ids;
  - the BC URL pattern in land/osm.py.
- **Pilot step 0** is a full-region mask build. Tiny-bbox runs read the full mask.gpkg (mask.py:114,
  terrain/masks.py:14, marine/__init__.py:61). The pilot asserts that mask-stats `method` is the land-polygons
  method, not box-only.

### D3. Marine (NOAA ENC)
- Cells are selected by bbox, as in SF: 218 active cells by the 2026-11-28 catalogue. By band: 1 x1, 2 x1, 3 x8,
  4 x44, 5 x164. Zips total 35.4 MB.
- The 0003 band-per-zoom and finest-band hazard rules apply unchanged.
- `marine_clip: mask` cuts everything to US waters + 200 m.
- `marine_tile_exclude: [LNDARE, COALNE]`: OSM draws the shore once, for both countries, as in Bahamas and Tahoe.
  - ENC land stays in marine-full.gpkg.
  - The overscale hatch needs no change: marine/build.py:246-247 already cuts M_COVR by ENC land whatever
    `tile_exclude` says.
- The feet labels use the same rule as the other packs until the owner rules on the known 3.6 m = 11 ft snap.
- Attribution:
  - "Chart data: NOAA Office of Coast Survey ENC (copies are not official NOAA ENC)";
  - "US-Canada boundary: NOAA Office of Coast Survey".

### D4. Tides and water routing
- `marine.tides` uses NOAA CO-OPS stations, as in SF (0027 item 4 and owner rulings 2026-12-01):
  - every station in the box within 2 km of marine_clip;
  - harmonic stations carry hourly predictions with Catmull-Rom interpolation;
  - subordinate stations carry hi/lo with half-cosine;
  - MLLW, through 2031-12-31.
- `marine.depth` uses the 0027 rules and amendment 1 unchanged:
  - band 3 and finer;
  - a minimum charted depth, with no tide added;
  - the red least-shallow fallback.
- Canadian water and all land have no chart coverage (255). A leg there is a straight dashed "no chart depths" leg,
  and such a leg may cross Vancouver Island or a Gulf Island (as legs off-chart do in the other packs).
- salish-cascades goes into marine.REGIONS, tides.REGIONS and waterroute.REGIONS (all three; the steps are `exact`).
- Tidal currents are not in v1. No decision covers them, and they would be new work. See owner question 3.

### D5. Terrain
- USGS 3DEP 1/3 arc-second, as the template: 15 tiles, 5.63 GB if read whole (HEAD sizes). Reads are windowed and
  cut to land_clip.
- Contours at 40 ft with a 200 ft index; slope bands 27-29/30-34/35-45/46+; hillshade z8-14.
- Canadian land: the pilot checks whether 3DEP covers Victoria and the Gulf Islands (n49w124 is only 87 MB). If not,
  NRCan MRDEM 30 m (OGL-Canada) fills the Canadian land only.
- No topobathy in v1.

### D6. Vegetation (option V1)
- In the US, unchanged from 0030: TCC >= 10 % woodland, >= 50 % closed, LANDFIRE shrub >= 40 %, NWI wetlands.
  `nwi_states: salish-cascades: [WA]` (WA geodatabase 516.6 MB, Last-Modified 2026-10-01).
- **Outside TCC coverage** (TCC no data on land): woodland comes from ESA WorldCover 2021 class 10.
  - **Aggregation:** the share of class-10 pixels in each 30 m cell of the vegetation grid, averaged from the 10 m
    tiles. A cell is woodland where the share is >= 0.5.
  - **Built-up:** WorldCover class 50 is never woodland, standing in for the EVC developed exclusion (EVC is
    CONUS only).
  - **Geometry:** traced with the same blur, 0.5 contour, 1-acre sieve and 4 m simplification.
  - "Dominated by trees with a cover of 10 % or more" is a classifier label, not a canopy-cover cut. Fresh clearcuts
    will read as grass or shrub, as they would in TCC.
  - Outside CONUS there is no closed-woodland tone and no dense brush. The visible seam is tone (closed-woodland San
    Juans beside one-tone Gulf Islands), not position.
  - OSM wetland stays the wetland fallback (0030).
- **Calibration, fixed now.** On the San Juan Islands (US, forested islands like the Gulf Islands), compare
  WorldCover-woodland with TCC >= 10 % on the same grid and masks.
  - Pass: F1 >= 0.80 and woodland area within +-15 %.
  - On a fail, use V2 (SCANFI crown closure, which also gives the closed tone) for Canada.
- **Estuarine woody NWI** (E2FO, E2SS) maps to wooded_marsh except where the region's rules say mangrove. Only
  south-florida keeps mangrove.
- Attribution adds: "Woodland in Canada: (c) ESA WorldCover project 2021 / Contains modified Copernicus Sentinel
  data (2021) processed by ESA WorldCover consortium".

### D7. Imagery (0017 scope unchanged)
- Template lakes: NAIP WA over lakes >= 0.5 km2, z18. WA 2023 0.6 m was seen at one point only; the pilot checks it.
- Coastal shallow water: NAIP over US DEPARE with DRVAL1 < 20 ft, z17, as SF. It goes in only if the pilot projects
  the pack under 2 GB with it.
- No gap-fill. No imagery in Canadian water. NAIP reads are capped at 60 GB (0028); raised to about 90 GB (cap 6,300
  blocks, 93.9 GB) for this pack by the owner on 2026-12-05 (0028 amendment 1).
- Compaction (0041) is not set: one aerial layer, nothing hidden under it.

### D8. Land layers
- OSM: the WA + BC cut extract.
- US agency layers through the template: USFS EDW, NPS, PAD-US, BLM, RIDB.
- Washington state agency layers (WDFW access, State Parks, DNR) are a follow-up, as 0028 left UT/AZ/CA/NV.
- Before the land layer is built, run the 0030 tiling-coverage check on it (STATE owner item 1). If it loses parts,
  apply the 0030 fix (OGC-oriented rings, BUFFER 0 for fills) in this pack. The rebuilds of other packs stay with
  the owner.

### D9. Size and downloads
- The pack target is under 2 GB. Estimate from GY scaled by land area and the SF marine size: 1.4-1.9 GB, +-40 %,
  not measured.
- Over 2 GB, follow the 0028 order:
  1. leave out shallow coastal imagery;
  2. q85;
  3. z17 cap on lakes;
  4. ship without imagery and say why.
- Downloads:

| Source | Size | Basis |
| --- | --- | --- |
| Geofabrik WA, BC | 1.62 GB | HEAD |
| OSM land polygons (split, 4326) | 0.93 GB | HEAD |
| NWI WA | 0.52 GB | HEAD |
| ENC | 0.04 GB | catalogue |
| WorldCover, two tiles | 0.12 GB | HEAD |
| Boundary | < 0.01 GB | HEAD |
| **Total, long jobs** | **3.2 GB** | |
| 3DEP reads | <= 5.6 GB | build-time |
| NAIP reads | <= 94 GB (0028 amendment 1; was 60 GB) | build-time |
| **All** | **<= 103 GB** (was 69 GB before 0028 amendment 1) | the 100 GB guard is for Phase 0 downloads; at the planned 89.7 GB of NAIP the sum is 98.5 GB (owner queue) |
| Fallbacks, if taken | SCANFI 3.6 GB; IBC line and MRDEM unsized | |

  - No single file is over 20 GB.
  - Free disk was 420 GB on 2026-12-03.
  - The long jobs are in docs/status/long_jobs.yaml, released (`held` not set). There is no build job until the code
    and the pilot exist.

## Implementation (2026-12-03, task phase5-code; the owner's defaults taken)
The D2-D8 code and the regions.yaml keys are in. Nothing was built; the pilot builds.

| Item | Where | Note |
| --- | --- | --- |
| Mask `osm-land-polygons` | gisnav/landpolymask.py; mask.py dispatch | land read from a frame 0.02 deg past the box, so the box edge is never a shore; stats `mask: osm-land-polygons` (pilot step 0 asserts it) |
| Border | landpolymask.us_side; rules.border | the box cut by the boundary lines (FEAT_TYPE Maritime Boundary and Land Boundary) into faces; US side = the faces holding the named US points; fails if Sidney is on it |
| `nochart` | mask layer; coast.py chart mode; coast.json | its own coast source-layer `nochart` (not a `water` class as D2 says): style layers marked `gisnav:only-with-source-layer` are left out of packs without it, so the other packs' styles do not change. Fill #e3edf6 plus the inland hatch at 0.45, legend "Canadian water: no chart data (hatched). Blank is not deep." Water classes are `marine` and `inland` |
| Clips by rules | Region.coastal_mask; terrain land_clip; land merge | SF and every rules.mask region; slope now takes the land_clip mask too (None, so unchanged, for land-only packs) |
| marine_clip and lakes | landpolymask.layers | **reading of D2:** marine_clip = (marine + US inland water) + 200 m, cut at the line. OSM land polygons count lakes as land, but NOAA charts Lake Washington, Lake Union and the Ship Canal; "marine + 200 m" alone would cut those charts out. Elsewhere it holds no chart. The mask layer `marine` stays salt water. Owner may overrule |
| Edge lakes | landpolymask.layers | a lake is inland water when the part of it inside the box has its interior point on land (Lake Chelan crosses the east edge) |
| BC extract | land.yaml `base_urls`; land/osm.extract_url | canada/british-columbia/british-columbia-261127.osm.pbf; inland.yaml lists both extracts |
| Marine, tides, routing | marine/tides/waterroute REGIONS; rules marine_clip, marine_tile_exclude | ENC cells by bbox (no marine_cells) |
| Vegetation | vegetation.yaml `nwi_states`, `worldcover`, `mangrove_regions`; vegetation/build.py | WorldCover only where TCC reads 255, whatever LANDFIRE EVC returns outside CONUS (unread there); never the closed tone; built-up: a cell with a class-50 share >= 0.2 is never woodland (NLCD developed starts at 20 % impervious; unverified as an analogue). E2FO/E2SS are mangrove in south-florida only |
| Attribution | rules.attribution coast, marine, vegetation | |

Checked against the downloaded files (2026-12-03, read only):
- NOAA line: 3 lines in the box, 3 faces (US, Canada, a 49th-parallel sliver); Friday Harbor, Point Roberts,
  Boundary Bay US; Sidney, Victoria, Saturna and the north half of Juan de Fuca not. Foreign part 8,964 km2 of
  80,379 km2.
- Land polygons on haro-pilot: 776 km2 of land; Friday Harbor and Sidney on land, Haro Strait water; read in 5 s.
- WorldCover vs TCC >= 10 % on the San Juans (-123.25, 48.42, -122.75, 48.78), no EVC or water cut: F1 0.957,
  precision 0.987, recall 0.929, WorldCover area -5.9 %. A preview only; the pilot's calibration (D6) counts.
- Gating and composed day styles of the five other packs are identical to main (04dc201); test fixture
  tests/fixtures/phase5-gating-pinned.json. No built wetlands layer outside south-florida holds mangrove.

Red-team review of the code (2026-12-03, fresh subagent): six findings. Fixed: charted lakes cut out of
marine_clip, edge lakes counted as land, slope not clipped, the fallback depending on EVC outside CONUS, the osmium
clip stamp; tiny runs' done-markers now hold their bbox (pipeline.py).

Open for the pilot:
- Tiny runs of different sub-boxes: markers are now per bbox, but some steps keep their own tiny caches (e.g.
  land/tiny/osm-land.osm.pbf is reused if present). Clear data/work/salish-cascades/*/tiny* between sub-boxes.
- Does the LANDFIRE EVC export answer for windows over Canada (no data, not an error)? hoh-pilot is US only; the
  full vegetation run is the first to ask.
- The coast layer draws land tan (#efe4c4), as in Bahamas, over the whole box, under the land and terrain layers.
  The other mountain packs show paper. Its shoreline line also strokes the box's S, E and N edges and every lake
  outline. Look at both in the screenshots.
- The 3DEP Canada check (D5), the IBC line check (D2), criterion 2.

## Pilot (2026-12-03, task phase5-pilot)
The report is docs/phase5-pilot.md. It holds the numbers, the method of each measure and the size projection.
- Step 0 built the full mask (`mask: osm-land-polygons`, asserted). The three sub-boxes were built with `--bbox`.
- The pilot found and fixed three bugs, each with tests:
  - tiny-run caches ignored the bbox (ENC cell list, land and inland OSM clips);
  - a land-only sub-box of a marine region failed in marine.tiles;
  - Canadian land had no relief.
- **D5 resolved:** 3DEP has no data on Canadian land. NRCan MRDEM 30 m DTM (COG, OGL-Canada) now fills it:
  - read only over land on the foreign side of the border, one window per part;
  - cut to land, because MRDEM carries the sea surface;
  - mosaicked under 3DEP;
  - credited in the manifest and the terrain attribution;
  - config/terrain.yaml `dem_fill`.
- **D2 IBC check resolved:** the NOAA line is within 1.63 m of the IBC line (Census TIGER 2024, IBC-sourced) in the
  water up to the treaty terminus (-124.727, 48.493). No IBC line exists west of the terminus. The NOAA line is
  kept.
- **D6 calibration passed:** F1 0.962, WorldCover area -5.4 %. V1 stands.
- **D7 not settled by the pilot:** the projection is 1.19-2.02 GB without shallow coastal imagery. The imagery
  (2,139 km2 of US water under 20 ft) would add about 270 MB, which straddles 2 GB. The full build measures the
  pack without it first; shallow imagery goes in only if the measured pack plus about 270 MB is under 2 GB.
- A red-team review of the pilot was taken in: docs/phase5-pilot.md, its last section.
- **D8:** the land layer tiles without loss (100 % within 2 m). The 0030 MVT fix is not needed.

## Pass criteria (fixed after the pilot, 2026-12-03; they count for the full build)
"Pilot" is what the pilot measured. A bar in **bold** differs from the candidate bar; the reason is in its row.
The quad check uses the WA-calibrated detector (below).

| # | What | Pilot | Bar for the full build | Near miss |
| --- | --- | --- | --- | --- |
| 1 | Land | measured on the full mask: San Juan -0.75 %, Kitsap -0.41 %, Whatcom +0.08 %; 15/15 must_contain on land | all 15 must_contain points in `land`; San Juan, Kitsap and Whatcom land within +-5 % of TIGER ALAND. Re-measured only if the mask is rebuilt | 5-8 %: ship with a note; beyond: investigate. Any must_contain point outside land blocks |
| 2 | Shore agreement | haro: median 2.2 m, 95th percentile 11.9 m (687 km of band 4-5 COALNE) | ENC COALNE of the finest band (4 or 5) to the OSM coast, **on every US shore in the box**: median <= 15 m, 95th percentile <= 50 m | median over 15 m: reconsider M1 for US shores |
| 3 | Border | named points right; NOAA to IBC max 1.63 m; 0 of 23,831 chart features past the line; hatched water in the screenshot | named points as stated; NOAA within 20 m of the IBC line **in the water up to the treaty terminus** (west of it no IBC line exists); 0 marine features **more than 1 m** past the line; Haro Strait screenshot shows hatched Canadian water | none: any failure blocks |
| 4 | Clips | marine minus seam: 1 of 2,000 hillshade hits, 0.1 m from the land_clip edge; nochart: 5 of 500, 0.5-8.3 m from land | at 2,000 points in marine minus seam: no contour within 10 m, no slope pixel, no hillshade pixel **farther than 10 m from land_clip**. At 500 points in nochart: the same, **farther than 10 m from land**. This guards the MRDEM land cut: its sea surface would draw a halo. 10 m is about 1.5 pixels at z14 | none |
| 5 | Hazards | not measured (needs the full build) | the slow test_marine hazards and one-band tests pass for salish-cascades (100 % at z4-14) | none |
| 6 | Vegetation | Owl Mountain P 0.989, R 0.984; **Cascade Pass P 0.51, R 0.947 (fail)**; calibration F1 0.962, area -5.4 %; 0 mangrove; projected 15-50 MB | 0030 criteria 1-3 on Owl Mountain 1990 and Cascade Pass 1999 (recall >= 0.70, precision >= 0.75; fidelity >= 0.93; wetlands >= 99 %), with the **WA-calibrated detector**. It is quad_check.py's 9 x 9 window, >= 15 counted pixels and green-against-paper majority, with green g-b >= 22, g-r >= 3, g > 200 and paper r > 215, g > 215, b > 195, g-b < 15. Thresholds come from the scans' colour clusters; checked visually, not blind. Owl Mountain (98 % green) tests recall only. Calibration as D6. 0 mangrove polygons. vegetation.pmtiles <= 80 MB | as 0030. Cascade Pass is already beyond it and no TCC threshold passes (sweep 10-60 %), so 0030's remedy does not apply: owner question 6. It blocks the release (no shipping default), not the build |
| 7 | Tiling | land: 100 % within 2 m | decoded-tile coverage of built fills >= 99.5 % (land, coast water, vegetation, marine areas), misses within 2 m | 99.0-99.5 % with a note |
| 8 | Tides | not measured (the tiny table is one month) | as the candidate: the stored table equals a fresh CO-OPS request; hourly Catmull-Rom within 0.10 m of NOAA 6-minute values at Seattle 9447130, Friday Harbor 9449880 and Olympia or Tacoma | 0.10-0.15 m with a note; over 0.15 m: hi/lo + half-cosine for that station |
| 9 | Routing | depth raster 0.75 MB for haro; projected about 10.5 MB | depth.pmtiles < 10 MB; 95 % of legs < 3 s; independent 3,000-point check, 0 cells deeper than the chart | 0027 sets no near-miss band: over 10 MB, report and ask the owner (the projection is about 10.5 MB) |
| 10 | Size and look | largest pilot tile 114.7 KB; 11 screenshots, 0 console errors; projected 1.19-2.02 GB without shallow imagery, 1.46-2.29 GB with it | pack <= 2 GB, measured; shallow coastal imagery only if it fits (D7, above); largest tile < 500 KB; screenshots with 0 console errors | over 2 GB: the D9 order |

What the full build re-measures: 2 (whole box), 3 (features), 4 (on the full tiles), 5-10. Criterion 1 holds
unless the mask is rebuilt. The pilot scripts are in out/phase5/ (not committed).

## Weakest points, and what would change the choice
- **ENC and OSM shores.** The chart's depth areas end at NOAA's shoreline, while OSM draws the land. A mismatch
  leaves slivers of white or puts soundings on land. Criterion 2 measures it. If it fails, M1 for US shores (ENC
  land in the US, OSM in Canada) is the change.
- **The boundary file.** It is from 2020, and its metadata calls it "not the official depiction". Haro Strait's line
  has not moved since 1872, but the file itself is unchecked. The pilot overlays it on the ENC cells.
- **Blank Canadian water.** It is honest, but less useful in Haro Strait and Boundary Pass. A CHS answer that
  attribution alone is enough would make M3 viable (owner question 1).
- **WorldCover beside TCC.** 10 m classes against a 30 m canopy % may show a seam at 49 N, and Canada has no
  closed-woodland tone. V2 (SCANFI) would fix both if a range read works.
- **Size.** Rainier and the Cascades make the 40 ft contours dense, and WA has many lakes over 0.5 km2. Both are
  estimates until the pilot.
- **Currents.** They are left out, although they matter more than tide height in the San Juans.
- **New code.** The land-polygons mask, the border split, the `nochart` water and the ids-to-rules clip gating are
  new; existing regions must gate as
  before (tests/test_template_regions.py).

## Owner questions (batched; default taken if not answered, all reversible)

| # | Question | Default |
| --- | --- | --- |
| 1 | Canadian depths from CHS NONNA? Its licence requires a navigation notice and forbids passing the data on | no: Canadian water stays chart-free |
| 2 | Keep Canadian land (OSM, WorldCover woodland, terrain) in the pack? | yes |
| 3 | Tidal current predictions (NOAA current stations) as a new feature? | not in v1; a follow-up decision |
| 4 | Shallow coastal imagery? | yes, if the measured full pack plus about 270 MB is under 2 GB (the pilot projection straddles 2 GB) |
| 5 | Feet-label rule for soundings? | as the other packs, until the owner rules |
| 6 | North Cascades woodland (pilot, criterion 6): TCC >= 10 % maps 58 % woodland on the Cascade Pass 1999 quad, which prints 31 % (WorldCover 40 %). No TCC threshold reaches both bars (best F1 0.71 at 50 %). Options: (a) build at 10 % as every other pack and ship with a note; (b) a subalpine rule for this pack (for example TCC >= 40-50 % above a set elevation), a follow-up decision; (c) WorldCover trees instead of TCC for the open tone in this pack | The build runs at 10 % (a); the release waits for the owner's answer (no shipping default, because the result is beyond 0030's near-miss band). Recommended: (b), as a follow-up decision. Reversible: rerun vegetation.cover and vegetation.tiles |

## Red-team review (2026-12-03) and what changed
A red-team subagent read this record, the code and the jobs.

| Finding | Change |
| --- | --- |
| The 0023 coastline code uses closed rings only, so the mainland would be sea (coastline.py:3-5, 59-61) | M2 rejected; M2b (OSM land polygons) is the decision; 0.93 GB job added; criterion 1 checks mainland counties and every must_contain point |
| Nothing would draw Canadian water: the base fill is paper and the coast layer runs for Bahamas only | `nochart` mask layer; mask.coast for rules.mask regions; Haro screenshot in criterion 3 |
| The border cut was unspecified, the clip text contradicted coastmask.py:118, and criterion 3 tested the line against itself | US side defined by named points; marine_clip stops at the line; seam on the whole box; NOAA line checked against the IBC line |
| The WorldCover aggregation was open, its bar could not fail, and Canada had no built-up exclusion | 30 m share >= 0.5; class 50 excluded; San Juans calibration with a fixed bar and V2 as the action |
| Tiny-bbox pilot runs read the full mask, so a stale box-only mask would pass silently | pilot step 0: full mask, method asserted |
| Weak criteria: tides was a copy check, COALNE band unset, clips tested in US water only | criteria 2, 4 and 8 tightened |
| The hatch cut was already in the code | D3 text corrected |
| Long-job commands and file names | checked as correct; dated Geofabrik URLs HEAD 200 on 2026-12-03 |

## Alternatives considered
- **M1**: kept as the fallback for US shores if criterion 2 fails.
- **M2, M2c**: M2 cannot close the mainland. M2c rebuilds osmcoastline.
- **M3**: blocked by the NONNA licence (docs/sources/chs-nonna.md). It is an owner question, not a default.
- **M4**: rejected; it throws away land the owner sails beside.
- **CHS S-57 ENC**: sold; out under the free-only rule.
- **V2**: kept as the upgrade if the seam shows. V3 is the look 0030 replaced. V4 is the 2000 baseline.
- **A fixed ENC cell list** (Bahamas, Tahoe): not needed. The bbox selection holds no foreign producer's cells, and
  the border is cut by the mask.

## Consequences
- **Code:**
  - the osm-land-polygons mask branch, the border split and the `nochart` layer;
  - the coast layer for rules.mask regions;
  - terrain and land clips by rules;
  - the BC extract URL pattern;
  - WorldCover fallback;
  - per-region estuarine rule;
  - salish-cascades in marine, tides and waterroute REGIONS;
  - vegetation `nwi_states`;
  - land.yaml and inland.yaml region lists;
  - tests: template gating unchanged, marine hazards parametrized, routing.
- **New sources:** noaa-maritime-boundaries, esa-worldcover, nrcan-mrdem (conditional); chs-nonna (not used).
- **Phase 6:** the multi-extract and border-cut code serves Phase 6 (arrowhead-quetico, Ontario) directly.
- **Release:** the pack joins the next release (0031) after the owner's review.

## Owner answers (2026-12-04, chat): "Accept all defaults"
Every open question here takes its stated default (including question 6).
