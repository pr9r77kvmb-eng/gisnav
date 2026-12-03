# 0035 Bahamas: a hard-bottom layer from the Allen Coral Atlas benthic map
Status: ACCEPTED with an amendment (owner, 2026-12-02)
Date: 2026-12-02

## Context
0034 allows the Allen Coral Atlas benthic map (CC BY 4.0) in the packs. For a boat on the banks the bottom type
answers two questions the depth layer cannot: where coral and rock lie (keel and prop hazards, poor anchoring), and
where the bottom is sand (good anchoring). The map covers the Bahamas banks in five classes (atlas statistics,
"Bahamas gisnav" area): Sand 88,191 km2, Seagrass 33,953, Coral/Algae 1,902, Rock 1,334, Rubble 758. Its polygons
trace a 5 m mosaic of 2018-2020: median polygon 110-200 m2.

## Pilot (2026-12-02; `python scripts/benthic_pilot.py`, tile 17RRH, Andros east side with Fresh Creek)
17RRH has 223,758 non-sand polygons, 1,943 km2: Seagrass 1,640, Rock 168, Coral/Algae 84, Rubble 52. Sand is not
drawn in any option: it is the banks' default bottom and 90 % of the mapped area. Vector tiles are z11-14 (overzoomed
above), simplified 3 m; "national" scales the tile's bytes per km2 to the national area of the classes drawn, which
is rough (polygon density varies).

| option | polygons | tile MB | kB per km2 | national MB (rough) | area kept |
|---|---|---|---|---|---|
| vector, 4 classes, every polygon | 223,758 | 22.1 | 11.4 | 433 | 100 % |
| vector, 4 classes, polygons of 500 m2 and more | 68,623 | 16.8 | 8.7 | 330 | 99.2 % |
| vector, 4 classes, 2,000 m2 and more | 33,612 | 14.5 | 7.5 | 285 | 97.3 % |
| raster, palette PNG at z14 (about 9.5 m pixels), 4 classes | 1,050 tiles | 4.5 (z11-13 estimated) | 2.3 | 87 | |
| **vector, hard bottom only (coral/algae, rock, rubble), every polygon** | 40,954 | 4.0 | 13.4 | **53** | 100 % |
| vector, hard bottom only, 500 m2 and more | 13,764 | 3.1 | 10.1 | 41 | 99.0 % |

Screenshot at z13 with all four classes drawn (pilot pack packs/pilot-benthic, not shipped):
docs/screenshots/bs-z13-fresh-creek-benthic-pilot.png. Coral/algae follows the reef line and the cays; rock covers
the inner bank. Drawn as fills above the satellite depth bands, rock and seagrass muddy the band colours.

## Decision (proposed)
1. One vector layer `bottom-hard` in the Bahamas pack: Coral/Algae, Rock and Rubble polygons of the atlas benthic
   map, every polygon (the small ones are the isolated coral heads, the ones that matter most), simplified 3 m,
   z11-14, overzoomed above. About 53 MB for the pack (to be measured on the national build).
2. Seagrass and sand are not drawn: seagrass is 84 % of the bytes of the four-class layer, the imagery shows it, and
   it is no hazard.
3. Style: group "Bottom type", on in the Boating preset; coral/algae and rock as an outline with a light fill or a
   pattern (not a solid fill), so the depth bands under them stay readable; from z12. Attribution: "Allen Coral
   Atlas (2022), Benthic Map v2.0, (c) Allen Coral Atlas Partnership and Arizona State University, CC BY 4.0."
4. Display only: the layer does not change routing. 0032 "Error by bottom type": on the shipped surface no bottom
   type's false-open rate passes 0.32 % (gate: 2 %).

## Owner ruling (2026-12-02)
"Yes in a manner that functions with the composite layer": the layer is accepted, and its style must read over the
composite imagery layer of 0036 (as well as over imagery-s2 and the depth bands). The style is therefore chosen on
screenshots over the composite; the cheap ENC check of "Consequences" still comes before the national build.

## ENC check (2026-12-02; `python scripts/benthic_enc_check.py --random 1500`, benthic-enc-check/report.json)
Criteria set before the run: lift at 100 m of 2 or more, and charted hard bottom on atlas hard bottom clearly more
often than charted sand; near miss 1.5-2 builds and is recorded; a clear fail goes back to the owner.
- Charted hazards: the pack's ENC rocks (UWTROC, 79) and obstructions (OBSTRN, 49), Bimini and Cay Sal charts;
  103 lie in atlas-mapped water. Within d of an atlas hard-bottom polygon, hazards against 1,257 random points in the
  mapped water within 5 km of a hazard: 0 m 3.9 % / 0.6 % (lift 6.1); 50 m 11.7 / 1.0 (11.3); 100 m 14.6 / 1.2
  (12.2); 250 m 20.4 / 2.3 (8.8); 500 m 29.1 / 3.4 (8.5). Rocks alone 17.6 % within 100 m, obstructions 8.6 %.
- Charted bottom (SBDARE): rock, coral, boulder or stone within 100 m of atlas hard bottom 12.8 % (47 mapped; the
  atlas calls 30 of them Sand, 11 Seagrass, 1 Coral/Algae); charted sand 0 % (32).
- Both criteria pass. What the atlas draws as hard bottom is real (charted rocks sit next to it 12 times more often
  than chance), but it misses most of what the charts show: 85 % of charted rocks and obstructions have no atlas hard
  bottom within 100 m, 71 % none within 500 m. Likely causes: single heads under the 5 m mosaic's reach, chart
  positions from old surveys (CATZOC C), and flat rock pavement the atlas classes as sand. The layer adds warnings;
  where it draws nothing, nothing is shown about the bottom. It stays display-only (decision 4).
- Not given to a separate reviewer: the margin over the criterion is a factor of six; the null (random mapped water
  within 5 km of a hazard) is the weakest part and could only lower the lift if hazards were drawn to hard bottom
  for reasons the null misses, which is what the layer is for.

## National build (2026-12-02; `python -m gisnav.bottom build`, bottom/build-report.json)
- Atlas Coral/Algae, Rock and Rubble within about 1 km of the Bahamas imagery-water mask (0021): 309,221 polygons;
  touching polygons of one class joined (the atlas cuts its polygons along its processing grid, and outlines showed
  the cuts as long straight lines; Fresh Creek: 730 straight edges over 200 m, 38 left, all seams between classes):
  296,705 polygons. Coral/Algae 687.5 km2, Rock 833.3, Rubble 204.6. Simplified 3 m, z11-14: 28.6 MB (estimate 53).
  Pack 0.1.13 with the layer: 1,704.1 MB.
- The atlas's own total for the "Bahamas gisnav" box (3,994 km2) includes Cuba's northern cays (about 1,520 km2) and
  Florida (about 500 km2); the mask leaves both out (Cuban cays 16-27 km from it). The 1 km reach adds 4,773 polygons
  (13 km2) at reef edges and shores just outside the 18 m mask, all on Bahamian banks.
- Style (src/gisnav/style/fragments/bottom.json), order 300: over imagery (200) and the depth bands, under contours
  and labels; from z12; outline per class (coral/algae red-orange, rock amber, fainter at z12-13; rubble a tan dashed
  line from z13) and a fill of 12-22 % opacity. Group "Bottom type" is in the Boating and the Imagery presets.
  Screenshots over the composite and the bands: docs/screenshots/bs-z13-fresh-creek-bottom-{imgp,boat}.png,
  bs-z15-staniel-cay-bottom-imgp.png, bs-z15-bimini-reef-bottom-imgp.png, bs-z13-cay-sal-bottom-boat.png.
- North of North Bimini (bs-z15-bimini-reef-bottom-imgp.png) the imagery shows dark patch reefs and the ENC charts
  rocks, but the atlas classes the whole view Sand and Seagrass: the layer draws nothing there. The ENC check's miss,
  seen on screen; drawing seagrass too (decision 2) would mark those patches, at 84 % of the four-class bytes.

## Alternatives considered
- All four classes as vector: 285-433 MB nationally, a third of the pack again, mostly seagrass.
- Raster classes at z14: 87 MB for all four classes, but 9.5 m pixels lose the single coral heads and blur at z15-17,
  where a boat reads the bottom.
- Dropping small polygons: saves a quarter of the bytes and drops the coral heads.
- Leave it out: the imagery shows dark bottoms but cannot tell coral from seagrass or rock.

## Consequences
- The pack grows by about 53 MB (estimate) and carries a CC BY 4.0 attribution.
- The map is 2018-2020; coral cover and rubble change after storms (Dorian 2019 on Abaco and Grand Bahama).
- Weak points: the national size is scaled from one tile; the atlas's own class accuracy for the Bahamas is not
  checked here; small polygons may be misclassified shadow or noise. A cheap check before the national build: the
  hard-bottom polygons against the ENC's charted rocks and reefs on Cay Sal and Bimini.
