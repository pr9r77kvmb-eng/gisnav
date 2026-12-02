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
