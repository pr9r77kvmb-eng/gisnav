# Bahamas research: verified point-of-interest set (2026-11-30)

Reader: the owner, deciding where imagery detail goes in the Bahamas pack.
File: `data/work/bahamas/research/poi-verified.geojson` (416 features, all properties present, loads in geopandas).
Coordinates are research-grade. They are not for navigation decisions.

## What was checked
- Merged five research files, then checked each feature against the OSM land mask (`mask.gpkg`, layer `land`) and the GEBCO 2026 grid.
- GEBCO cells are about 450 m. A depth at a point is an interpolation, not a sounding. 23 points have neighbouring cells on both sides of the 18 m line (`depth_uncertain`). 57 points sit on a GEBCO land cell and have no depth.
- Of the GEBCO cells under points, 252 are TID 16 ("optical": satellite-derived depths, not soundings) and 44 are land (TID 0). The rest are interpolated or predicted, so shallow depths there are weaker still.
- Land check: a point counts as `on_land` only if it is more than 200 m inside the OSM land polygon.

## Counts after merging (416 features)
| kind | north | central | south | caysal | crossing | total |
|---|---|---|---|---|---|---|
| dive_site | 17 | 43 | 15 | 21 | 0 | 96 |
| fishing_spot | 17 | 12 | 7 | 4 | 0 | 40 |
| flat (polygon) | 10 | 16 | 5 | 1 | 0 | 32 |
| harbour | 10 | 12 | 16 | 0 | 0 | 38 |
| marina | 16 | 23 | 5 | 0 | 0 | 44 |
| anchorage | 8 | 7 | 7 | 3 | 0 | 25 |
| cut | 10 | 16 | 0 | 0 | 5 | 31 |
| other (lights, channel labels) | 17 | 17 | 16 | 1 | 0 | 51 |
| protected_area (10 polygons, 15 points) | 10 | 10 | 4 | 1 | 0 | 25 |
| route (line) | 8 | 8 | 10 | 0 | 8 | 34 |
| total | 123 | 164 | 85 | 31 | 13 | 416 |

Duplicates merged: 0. No two features of the same kind (or dive_site against fishing_spot) share a name variant within 1 km, and no two points share coordinates. Near misses left as they are:
- "Grand Bahama Yacht Club (Bell Channel)" and "Bell Channel Club and Marina" are 360 m apart, both OSM, possibly one place.
- "Jewfish Cut Lighthouse" and "Jewfish Cut" are 3 m apart but have different kinds (light and cut).
- "Pelican Cays Land and Sea Park" appears as a dive site and as a protected-area point.
- Dive-site clusters (Bond Reef, Clifton Wall, Sand Chute, Nari Nari, Elbow Cays 1 to 7) are distinct OSM objects 300 to 1,000 m apart.

## Confidence after checking
| confidence | count | meaning here |
|---|---|---|
| high | 13 | two sources from different publishers, reported to agree within 300 m (agreement not re-checked) |
| med | 178 | OSM object with id, Wikidata item, or polygons and routes kept as researched |
| low | 225 | single non-authoritative source, placed from description, rough boxes, route waypoints |

Changes: 43 points went from med to low (Wikipedia-only coordinates, mostly lighthouses). 11 went from high to low and 3 from high to med (no independent second source). Nothing was raised. Each feature has `confidence_original` and `confidence_reason`.
By kind: 74 of 96 dive sites are med; fishing spots, flats, "other" points and routes are all low.

## Depth and imagery
- 54 points are deeper than 18 m by GEBCO (north 18, central 13, south 10, Cay Sal 8, crossing 5): 14 dive sites, 29 fishing spots, 7 cuts, 3 anchorages, 1 harbour.
- All 14 deep dive sites have `drives_imagery: false` (none has a known `depth_min_m` of 18 m or less). 12 offshore fishing spots are false too. 26 features in all.
- 17 deep fishing spots (reef and shelf edges, e.g. Tongue of the Ocean edge, 489 m) keep `drives_imagery: true` because their subkind is not "offshore". Owner may want them false.
- 11 more deep points also drive imagery: Great Inagua roadstead, Man of War Bay and Alfred Sound, Tilloo Cut, Fleeming Channel, Abraham's Bay anchorage, and 5 channel label points (not places to image).

## Sources
| publisher | URL | licence | supplied | features citing |
|---|---|---|---|---|
| OpenStreetMap contributors | openstreetmap.org (Overpass, Nominatim) | ODbL 1.0, attribution and share-alike | most coordinates (170 points), park polygons, marinas, harbours, dive sites | 271 |
| Wikipedia | en.wikipedia.org (lighthouse list, island pages) | CC BY-SA | lighthouse positions (55 points), cross-checks | 165 |
| Wikidata | wikidata.org | CC0 | park centroids (10) | 11 |
| NGA Sailing Directions Pub 147/140 | msi.nga.mil | US public domain | area names only | 26 |
| Bahamas Ministry of Tourism | bahamas.com | site terms, names only | site and place names | 24 |
| Bonefish and Tarpon Trust | btt.org | names only | flat names | 17 |
| ShoreDiving | shorediving.com | names only | dive-site names | 12 |
| Bahamas Protected / TNC MPA guidance (2018) | nature.org | not stated | MPA names | 6 |
| dive-the-world.com | dive-the-world.com | names and depths only | depth ranges | 5 |
| Bahamas National Trust | bnt.bs | not stated | park names | 4 |
| ScubaBoard forum | scubaboard.com | user posts, licence unclear | 3 dive-site coordinates | 3 |
| Others (Cape Eleuthera Institute, Yachtway, Sygic, CPAG, Bimini Shark Lab) | various | names only | 1 or 2 each | 6 |

Placed from description (110 points), approximate boxes (33 polygons) and route waypoints (34 lines) are the researchers' own work and rest on named sources only for place names. No paid chart data was used, as far as the files show. Every feature has at least one source URL (0 without).
Licence points: the 3 ScubaBoard coordinates and 1 Yachtway coordinate are low confidence and unclear in licence; drop them if the pack is shared. Any pack with OSM-derived points needs ODbL attribution.

## Items needing owner review (120 features have a non-empty `review` list)
| issue | count | by group |
|---|---|---|
| on_land (more than 200 m inside land) | 17 | north 4, central 6, south 7 |
| single-source low-confidence P1 points that drive imagery | 44 | north 21, central 22, south 1 |
| deep fishing spot still driving imagery | 17 | see above |
| route over land (more than 0.2 km) | 14 | north 5, central 5, south 4 |
| polygon over 2,000 km2 | 2 | caysal, central |
| flat drawn as rough rectangle | 32 | all flats |
| flat mostly on land (over 50 percent of box) | 4 | central 3, north 1 |

### on_land (not deleted)
Distances are metres inside the OSM land polygon. Protected-area centroids on land (4) are expected and not listed.
- north: Marsh Harbour 577, Great Harbour Cay (Bullocks Harbour) 371, Sweetings Cay Lighthouse 228, Ben's Cavern 208.
- central: Devil's Backbone (Eleuthera) 804, Fort Fincastle Lighthouse 607, Government House light 378, James Bond Wrecks 311, Spanish Wells harbour 249, Clifton Terminal light 213.
- south: Windsor Point Lighthouse 636, Man-O-War Hill Lighthouse 527, Cape Santa Maria bay anchorage 304, New Bight harbour 303, Dixon Hill Lighthouse 297, Port Nelson harbour 268, Stella Maris Marina 227.
Most are settlement or lighthouse positions used as harbour positions, so the harbour itself is probably nearby. Two dive sites (James Bond Wrecks, Devil's Backbone) are the real coordinate problems; both are P1.

### Single-source low-confidence P1 points that drive imagery (44)
Cuts dominate: north 6, central 10. Ten most important:
1. Nassau Harbour west entrance and east entrance (cuts)
2. Bimini harbour (Alice Town) and Bimini harbour entrance
3. Current Cut (cut and dive site, Eleuthera)
4. Harbour Island bar (Devil's Backbone)
5. Highborne Cut, Rudder Cut, Galliot Cut, Warderick Wells cut (Exumas)
6. Conch Cut (George Town) and Elizabeth Harbour anchorage
7. Gun Cay Cut and Cat Cay marina
8. Whale Cay Passage, North Bar Channel, Little Harbour Bar (Abacos)
9. Great Harbour Cay entrance and Royal Island harbour
10. Conception Island west anchorage (south group)
Many cuts are only placed from a description, so check them against imagery before spending detail there.

### Routes over land
Land lengths come from the OSM land polygon, so small cays and mangrove count as land. Largest: Great Sale Cay to Green Turtle Cay 7.4 km, George Town to Long Island 4.5, Marsh Harbour to Little Harbour 3.6, Mayaguana to Great Inagua 2.6, Long Island to Crooked 2.1, Exumas sound-side 1.9, West End to Great Sale 1.5, Great Exuma to Ragged Islands 1.2, Nassau to Highborne 1.1, Exumas bank-side 1.0. Four more are between 0.3 and 0.6 km. Waypoint lines are rough, so treat these as lines to redraw, not as proof of land.
All 34 routes have `land_km` and `deep_km`. Deep lengths are informative: the Gulf Stream and Cay Sal crossings have 76 to 200 km over deep water; 8 routes (Sea of Abaco and bank routes) have none.

### Oversized and rough polygons
- Cay Sal Land and Sea Park: 4,957 km2 (protected area). Do not use as an imagery footprint.
- West Andros flats (south): 2,030 km2.
- Other large boxes: West Andros middle 1,853, West Andros north 1,762, Abaco Marls NW 1,769, Bight of Acklins 1,709 km2. All flats are hand-drawn rectangles, so use them only as search areas.
- Mostly on land: South Bight 73 percent, Middle Bight 65, Grand Bahama tarpon creeks 67, West Andros middle 55.
