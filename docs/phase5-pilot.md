# Phase 5 pilot: salish-cascades (decision 0040)

Reader: the owner, and the session that runs the full build. This report gives the pilot measurements that fixed
0040's pass criteria (0040, "Pass criteria, fixed after the pilot"). Run on 2026-12-03, task phase5-pilot.
Measurement scripts and raw JSON: out/phase5/ (not committed). Sub-box outputs:
data/work/salish-cascades/pilot/<sub-box>/. Screenshots: docs/screenshots/phase5/.

## What was built
- **Step 0:** full-region mask, mask.build only, 487 s. Stats `mask: osm-land-polygons` (asserted).
  - Land 63,139.9 km2; inland water 1,002.6 km2; US marine 13,324.3 km2; nochart (Canadian salt water)
    2,912.5 km2; land_clip 65,149.9 km2; marine_clip 18,170.1 km2.
  - Border: 3 lines, 3 faces. Friday Harbor, Point Roberts and Boundary Bay are on the US side; Sidney is not.
- **Sub-boxes:** each built with `python -m gisnav build --region salish-cascades --bbox=...` (all groups except
  imagery; tiny runs never touch packs/).

| Sub-box | Build time | Land km2 | US marine km2 | Notes |
| --- | --- | --- | --- | --- |
| haro-pilot | 5 min 26 s | 763.8 | 947.1 | 29 ENC cells; 16 tide stations (9 harmonic), 0 failures |
| hoh-pilot | about 4 min | 720.3 | 0 | first run failed in marine.tiles (bug 2 below) |
| cascade-pass-pilot | 4 min 34 s | 714.4 | 0 | |

- The haro terrain was rebuilt after the MRDEM fill was added (bug 3).
- For the screenshots, one viewer pack per sub-box was assembled from the tiny outputs into out/phase5/packs/,
  without search, trail routing, depth or tides.

## Bugs found and fixed (with tests)
1. **Tiny caches ignored the bbox.**
   - Where: `marine/steps.ensure_cells` (cells-tiny.json), `land/osm.extract` (tiny/osm-land.osm.pbf),
     `inland/osm.extract` and `build` (tiny-osm-inland.osm.pbf, tiny-extract-*, tiny-osm.gpkg).
   - Effect: a second sub-box would silently reuse the first one's ENC cell list and OSM clip.
   - Fix: `pipeline.cache_ok` / `stamp_bbox`. A tiny run reuses only a file stamped with its own bbox; full runs are
     unchanged.
   - Tests: tests/test_tiny_cache.py.
2. **A land-only sub-box of a marine region failed.**
   - Where: hoh-pilot. Its marine_clip is empty, so marine.prepare writes no tiling.gpkg, and marine.tiles raised.
   - Fix: marine.tiles, manifest and depth now log "no chart features in this box" and write nothing.
   - Test: tests/test_tiny_cache.py.
3. **Canadian land had no relief (the D5 check).**
   - 3DEP n49w124 reads no data at Sidney, Victoria, Salt Spring and Pender.
   - MRDEM 30 m DTM is a COG and windowed reads work: EPSG:3979, float32, nodata -32767. At Friday Harbor it
     agrees with 3DEP (31.28 m against 31.22 m).
   - Implemented as D5 says:
     - config/terrain.yaml `dem_fill`;
     - terrain.build: the foreign land = land_clip on the foreign side of rules.border;
     - dem.fetch_fill warps the window onto the 3DEP grid, and dem.mask_to cuts it to land (MRDEM carries the sea
       surface, 0.1-0.3 m in Haro Strait, which drew a 0 ft contour and a hillshade halo around every island);
     - mosaic_vrt puts it under the 3DEP crops, so 3DEP wins where it has data;
     - the manifest cites nrcan-mrdem; the hillshade, contours and slope attribution adds "Canada: NRCan MRDEM,
       contains information licensed under the Open Government Licence - Canada".
   - Haro read 41.5 MB (data/raw/nrcan-mrdem/).
   - Tests: tests/test_dem_fill.py.
   - Not measured: the CGVD2013 against NAVD88 datum offset (stated as well under one 40 ft interval).

## Measurements against 0040's candidate criteria

| # | Measured | Result |
| --- | --- | --- |
| 1 | Mask land against TIGER ALAND: San Juan -0.75 %, Kitsap -0.41 %, Whatcom +0.08 % (Whatcom has 25.7 km2 outside the box). All 15 must_contain places on land (Nominatim) | pass |
| 2 | haro: ENC COALNE of the finest band (4: 230 km, 5: 455.5 km, US side) to the OSM coast. Median 2.2 m, 95th percentile 11.9 m, 99th 25.0 m; 0.31 % of samples over 50 m | pass |
| 3 | Border points as above. NOAA line against the IBC line (Census TIGER 2024 international boundary, IBC-sourced): in the water up to the treaty terminus (-124.727, 48.493), median 0.13 m, 95th 1.09 m, max 1.63 m. West of the terminus no IBC line exists (TIGER stops at -124.763); the NOAA line is kept. marine_clip past the line: 0 km2. haro chart features reaching more than 1 m into nochart: 0 of 23,831. Screenshot: hatched Canadian water in Haro Strait | pass |
| 4 | haro pack, decoded z14 tiles. Contours (within 10 m), slope and hillshade at 2,000 points in marine minus seam: 0, 0 and 1 hit; the hillshade hit is 0.1 m from the land_clip edge. At 500 points in nochart: 0, 0 and 5 hits, at 0.5, 0.6, 4.2, 4.4 and 8.3 m from land: edge pixels, no MRDEM sea-surface halo | pass under the fixed bar |
| 6 | Quads: see "Vegetation" below. WorldCover calibration on the San Juans (-123.25, 48.42, -122.75, 48.78), 30 m grid, EVC water and developed cut from both: F1 0.962 (P 0.989, R 0.936), area -5.4 %. Wetland classes: marsh and wooded_marsh only, 0 mangrove | quads: Owl Mountain passes, Cascade Pass fails; calibration passes |
| 7 | haro land layer, scripts/land_coverage_check.check_layer: landcover and protected, 4 modes x 4,000 points, 100 % within 2 m, 0 misses. The 0030 MVT fix is not needed for land (D8) | pass |
| 10 | Largest tile in the pilot: 114.7 KB (marine z11, haro); land 101.4 KB (z13). 11 screenshots, 0 console errors | pass (full-build values below) |

ENC coverage of haro US water by best band: band 5 514.2 km2, band 4 338.6 km2, band 3 94.3 km2, uncovered 0.

- ENC: the full-region data/work/salish-cascades/marine/s57_all.gpkg was built during the pilot (the full build's
  marine.cells reuses it).
- US water under 20 ft: best-band DEPARE with DRVAL1 < 6.096 m, inside US marine: 2,139.2 km2.

Not measured in the pilot (full build): 5 hazards (slow tests), 8 tides, 9 routing, the D7 NAIP WA 2023 check.
The tiny tide table is January 2027 only.

## Vegetation: the quads
- Quads (HTMC, downloaded for the pilot to data/raw/usgs-htmc/):
  - Owl Mountain WA 1990 1:24,000: map area -124.0..-123.875, 47.75..47.875;
  - Cascade Pass WA 1999 1:24,000: -121.125..-121.0, 48.375..48.5, checked north of 48.40 (the sub-box edge).
- **The script's detector cannot read these scans.**
  - The WA quads print woodland as a very pale tint, about RGB (236, 251, 215), against paper (233, 226, 216).
  - quad_check.py requires g-b > 45, so it reads most of the tint as paper. Owl Mountain, a forested quad: quad
    green 0.349 and precision 0.357 as the script stands.
  - A WA-calibrated detector (out/phase5/quads.py) takes its thresholds from the colour clusters of the two scans,
    not from agreement with the map. The full rule is in 0040 criterion 6.
  - Check of the detector: a visual one, not blind. Its verdicts on 600 Cascade Pass windows were drawn over the
    scan (out/phase5/detector-cascade-pass.png). Green marks sit in the tinted zones and paper marks on white ground;
    a few windows at tint edges read paper.
  - It was calibrated on the same two scans it measures, and no held-out WA quad was used.
  - Owl Mountain is 98 % green, so its precision cannot tell a good map from an all-woodland one. Only Cascade Pass
    tests precision.

| Quad | Detector | Points | Quad green | Map woodland | Precision | Recall |
| --- | --- | --- | --- | --- | --- | --- |
| Owl Mountain | script | 4,683 | 0.349 | 0.974 | 0.357 | 0.997 |
| Owl Mountain | WA-calibrated | 4,762 | 0.980 | 0.975 | **0.989** | **0.984** |
| Cascade Pass | script | 4,343 | 0.066 | 0.554 | 0.112 | 0.944 |
| Cascade Pass | WA-calibrated | 3,722 | 0.314 | 0.584 | **0.510** | **0.947** |

- **Cascade Pass fails precision** (0.51 against 0.75), beyond 0030's near-miss band.
- **Canopy threshold sweep** (raw canopy raster, calibrated detector):

| TCC >= | 10 % | 20 % | 30 % | 40 % | 50 % | 60 % |
| --- | --- | --- | --- | --- | --- | --- |
| Cascade Pass precision / recall | 0.50 / 0.93 | 0.52 / 0.91 | 0.56 / 0.85 | 0.63 / 0.79 | 0.72 / 0.70 | 0.78 / 0.59 |
| Owl Mountain F1 | 0.984 | 0.983 | 0.981 | 0.980 | 0.979 | 0.974 |

- No threshold passes both bars at Cascade Pass, so 0030's remedy (change the threshold) does not apply.
- **A third source sides with the quad.**
  - WorldCover trees (share >= 0.5) cover 0.397 of the points, against TCC >= 10 % 0.583 and the quad 0.314.
  - WorldCover agrees with the quad on 0.82 of the points, and with TCC on 0.775.
  - At 11.9 % of points, both WorldCover and TCC show trees where the quad prints none.
- **Reading:** TCC >= 10 % over-reads subalpine parkland and avalanche slopes. The 1999 quad may also under-print
  them.
- About 25 % of Cascade Pass windows are skipped as ink-dense (steep slopes), which may bias the result.
- This is an owner question: 0040 owner question 6.

## Projected full pack (not measured)
Basis:
- **Terrain:** two methods.
  - Pilot density per km2 of land: lowland from haro; mountain from hoh and cascade-pass; 20,000-30,000 of the
    63,140 km2 of land taken as lowland. This gives up to 800 MB.
  - sierra-tahoe's shipped terrain: 322.5 MB over about 67,400 km2, 0.0048 MB/km2; about 0.0066 at this latitude
    (the red team's figure). This gives about 420 MB.
  - The sub-boxes are steep, small and edge-heavy, so the truth is probably between the two.
- **Lake imagery:** 0.93 MB per km2 of imaged water, as measured in canyon-country (803.6 km2, 747 MB) and
  sierra-tahoe (1,144 km2, 1,062 MB).
- **Shallow imagery:** south-florida's 1,027 MB over 8,153 km2 of aerial imagery is 0.126 MB/km2.

| Layer | Pilot density | Projection |
| --- | --- | --- |
| hillshade + contours + slope | 0.0059 (haro), 0.0136 (hoh), 0.0159 (cascade) MB/km2; sierra-tahoe 0.0048 | 420-800 MB |
| land | 0.004 (haro, towns), 0.0005-0.0007 (mountains) MB/km2 | 60-145 MB |
| inland-water | 0.0006-0.0012 MB/km2 | 40-75 MB |
| vegetation | 0.0002-0.0008 MB/km2 | 15-50 MB (bar 80) |
| marine | 5.71 MB per 947 km2 of US water | 50-110 MB |
| coast | 0.88 MB per haro box | 15-40 MB |
| routing/depth.pmtiles | 0.75 MB per 947 km2 | about 10.5 MB (bar 10 MB) |
| routing/trails.json and search | sierra-tahoe trails.json 37.6 MB | 20-60 MB |
| imagery-lakes (NAIP z18) | 786 km2 of inland water in parts >= 0.5 km2 (an upper bound: rivers included) | 560-730 MB |
| **Total without shallow imagery** | | **1.19-2.02 GB** |
| imagery-shallow (NAIP z17) | 2,139 km2 of US water under 20 ft | about 270 MB |
| **Total with it** | | **1.46-2.29 GB** |

- **D7 cannot be settled from the pilot:** the range with shallow imagery straddles 2 GB. The full build therefore
  measures before it decides:
  1. everything except imagery;
  2. imagery-lakes;
  3. shallow imagery only if the measured pack plus about 270 MB is under 2 GB.
- An earlier draft of this report took the shallow imagery as about 1 GB (south-florida's size, not scaled by area).
  The red team corrected it.
- The routing raster projects to the 10 MB limit of criterion 9.

## Red-team review of the pilot (fresh subagent, 2026-12-03)

| Finding | What was done |
| --- | --- |
| Size projection: shallow imagery copied from SF unscaled; terrain densities from small steep boxes; trails and search left out | measured shallow water (2,139 km2, about 270 MB); terrain range widened with the sierra-tahoe density; trails and search added; D7 decided on the measured full build |
| The criterion 6 detector was calibrated on the scans it tests, lives only in out/, and its full rule was not stated; owner question 6's default would let a fail ship | full rule written into 0040; visual check of 600 windows; Owl Mountain noted as uninformative for precision; owner question 6 now blocks release with no shipping default |
| Criterion 4 "nochart minus seam" removed the band where an MRDEM halo would show | nochart hits measured (all within 8.3 m of land); the bar is restored on all of nochart, as distance to land |
| The no-charts skip was silent in full builds too | it now raises on a full run (test) |
| One fill window spanned the 49 N sliver face (37,135 x 8,046 px) | one window per part of the foreign land, merged when overlapping: Vancouver Island and the Gulf Islands 19,462 x 8,046 px, the sliver 6,135 x 461 (test); haro re-run gives the same tiles |
| zoom_dems reuses any dem_z*.tif | data/work/salish-cascades/terrain/ is empty before the full build (checked) |
| Criterion 9's near-miss band and criterion 3's 1 m tolerance were set by the pilot | the criterion 9 band is removed (over 10 MB: ask); the criterion 3 tolerance is marked as a change |
| The PMTiles metadata of the terrain files still credits only 3DEP | not changed: the style and manifest carry the credit; a follow-up |

## Things to look at in the screenshots
- **sc-z11-haro-border(+boat):** Canadian water hatched, the US charts stop at the line.
- **sc-z12-sidney-gulf-islands:** WorldCover woodland and MRDEM relief on the Gulf Islands, no halo.
- **sc-z13-friday-harbor+boat, sc-z14-mosquito-pass+boat:** ENC over the OSM shore.
- **sc-z13-hoh-forest, sc-z13-cascade-pass:** against quad-owl-mountain-z13-hoh-forest.png and
  quad-cascade-pass-z13.png (same view).
- **The coast layer:** it draws land tan under the land layers in the Boating view. In the standard view the land
  reads as in the other mountain packs. The owner judges the look (0040 open item).
- **The panel:** the menu panel covers the left of every view (screenshots.py does not close it).

## Full build: commands, time and size
- Run from the main checkout after this branch is merged (Git Bash: `. scripts/env.sh`).
- Before starting, check that data/work/salish-cascades/terrain/ holds no dem_z*.tif: zoom_dems reuses those.
- The full mask (step 0) and marine/s57_all.gpkg already exist. mask.build has no full-run marker and reruns
  (8 min).

1. `python -m gisnav build --region salish-cascades`
   - All groups except imagery. It writes packs/salish-cascades.
   - Estimate: 2.5-3.5 h. Basis: sierra-tahoe's markers sum to 1.8 h for similar land; marine adds 218 cells and
     about 60 tide stations.
   - Reads: 3DEP <= 5.6 GB; the MRDEM windows about 0.6 GB.
   - Measure the pack here (criterion 10) before the imagery.
2. `python -c "from gisnav.imagery import water as W; from gisnav.regions import get; print(W.build_full('salish-cascades', get('salish-cascades').box.bbox, zmax=18, min_km2=0.5, workers=3))"`
   - Lake imagery store (NAIP), as the sierra-tahoe job.
   - Estimate: 2.5-4 h (sierra-tahoe: about 4.1 h for 1,144 km2).
   - Reads <= 94 GB (0028 amendment 1: owner raised the cap for salish-cascades to about 90 GB; plan 6,021 blocks, 89.7 GB).
3. `python -m gisnav build --region salish-cascades --layers imagery`, then
   `GISNAV_OPTIONAL_LAYERS=imagery-lakes python -m gisnav build --region salish-cascades --layers assemble`.
4. Shallow coastal imagery (D7) only if the pack from step 3 plus about 270 MB is under 2 GB. It needs new code:
   imagery.shallow is south-florida only.

Total: about 5-7.5 h of machine time. Projected pack: 1.19-2.02 GB (criterion 10: <= 2 GB).
