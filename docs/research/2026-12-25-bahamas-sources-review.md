# Bahamas pack: review of the outside recommendations, what both sides missed, and a plan

Date: 2026-12-25. Task #1078. Research and plan only: nothing was built, changed or released.
Pack looked at: Bahamas 0.1.26. Test extracts and scripts: `data/work/bahamas/sources-review-1078/` (not committed).

## 1. For the owner

**In short.** The outside agent's list holds one source worth adding: the free 30 m depth set it calls "Andros". It is
better than it said (it covers most of the Great Bahama Bank) but it is a second opinion on our depths, not a
replacement. The rest we already have, or is coarser than what we have. The bigger gains came from things neither side
had listed: a tide that is hours wrong on the bank, one bad laser pass that hides 2,373 km2 of our own depths, a free
official list of about 200 lights where the pack draws 14, and boat soundings to check our depths against.

### What the outside agent recommended

| Recommendation | Verdict | Why |
|---|---|---|
| GEBCO for low zoom | Have it, not drawn | The 2026 grid is on disk and used for deep-water routing. The map shows no depth below zoom 10 and no contour past 30 ft outside the two NOAA chart areas. Worth drawing (step 5) |
| GMRT, ship sonar to 100 m | Not worth it | On the banks its "high resolution" is TCarta's satellite depth, three times less accurate than ours. Real sonar: 0 km2 in water under 18 m, and almost all the deep sonar is already in GEBCO |
| OpenDEM contours | Not worth it | Made from GEBCO 2021; we hold GEBCO 2026 and contour it ourselves in a second |
| "Caribbean" single-beam tracks | Wrong | The set stops at 17 N. It has no sounding in the Bahamas |
| TCarta 100 m, "commercial" | Already inside GEBCO and GMRT | Free there, and weaker than ours. TCarta's own 10 m tiles are all rights reserved |
| **Andros 30 m satellite depths** | **Add, as a second opinion** | Free (Apache 2.0). Covers 91,000 km2, not just Andros. Better than ours past 5 m, worse under 3 m. Together they cut our "more than 1 m too deep" readings from 3.0 % to 0.4 % (step 3) |
| Use Andros to train AI for the rest | Do not do it | It was itself fitted to the same laser depths we use. Copying it elsewhere adds sharpness, not information |
| AI gap filling | Do not do it | Same reason. Our model already is this idea, with real laser depths under it. A guessed depth must never look measured |
| OpenSeaMap / OSM seamarks | Have the data, do not draw most of it | Wrecks, rocks and reefs are drawn. The lights, beacons and buoys in the same file are not (step 4) |
| Open Waters Seamap and Seascape | Nothing new here | Seamap is OSM; Seascape in the Bahamas is only GEBCO. Its source list is a useful lead for other packs |
| Copernicus, SRTM, NASADEM land | Low value | Half of the land on Andros is under 1.5 m, less than the error of these grids. Shading would mostly show trees |
| Own contours at 1, 5, 10 m | Done better | We draw every foot to 12 ft where the 10 m depths exist |
| Mind the vertical datums | Right, done | Ours are referred to low water; the other sets are near mean sea level, about 0.4 m apart |

### The plan: one batch, one release

| Step | What you will see | Effort | My recommendation |
|---|---|---|---|
| 1. Tide on the bank | "Tide now" stops being hours early west of Andros. Today it is 4 to 5 h early there, shows up to twice the real range, and was up to 1.0 m wrong | Small | **Yes** |
| 2. Throw out laser passes that other passes contradict | Depths, contours and routes on the north of Little Bahama Bank (2,373 km2, blank today), and more reliable shallow routing north of Bimini | Small to medium | **Yes** (needs your word: you ruled on 2 December to leave some passes in) |
| 3. Second opinion from the 30 m set | Where it reads shallower than ours by more than 0.5 m, the map and router use the shallower. Depths appear west of Cat Island (682 km2) | Medium | **Yes** |
| 4. Lights, beacons and buoys | About 200 lights with colour, flash and range, against 14 now | Small | **Yes** |
| 5. Deep water and low zoom | Contours from 50 to 5,000 m from zoom 4, in water that is blank today. 0.6 MB | Small | **Yes** |
| 6. Boat soundings as a standing check | Nothing on the map. Every later depth change is tested against 22,450 real positions | Small | **Yes** |
| 7. Rocks from a British/US military map | 403 rocks where our map shows more than 2 m of water | Small | **Not yet**: the reuse licence is unclear. Kept out until cleared |
| 8. Lidar land shape, old charts, place names | Little for the effort | Medium to large | **No** for this batch |

Order: 6, 2, 3 (depth), then 1, 4, 5 (no dependence), then one build, one check, one release.
What the release needs from you: a yes to the plan, and the ruling on laser passes in step 2.

## 2. What pack 0.1.26 shows today

Read from the pack manifest, the style and the layer files.

| Zoom | Depth | Seabed, hazards, aids | Imagery and land |
|---|---|---|---|
| 0-7 | NOAA chart cells at Cay Sal and Bimini only; elsewhere two water tints split at GEBCO 18 m | Chart cells only | Coast and land shapes from z4 |
| 8-9 | Same | Channels from z8 | Sentinel-2 from z8 |
| 10-13 | Our satellite depths, 20 m cells: bands, spot depths, contours at 3, 6, 9, 12, 18, 24, 30 ft; "15 m or more" at the cap | Hard bottom from z11 | Sentinel-2 to z14 |
| 10-14 | 10 m cells at Andros, Bimini, Berry Islands, Grand Bahama, Abacos; every foot to 12 ft from z14 | OSM: 12 wrecks, 11 rocks, 495 reefs | |
| 15-19 | Overzoomed from z13 or z14 | Same | Planet composite z15; OrbView-3 and NOAA 2019 aerials z15-19 where flown |

- Water to 18 m: 117,686 km2. NOAA charts cover 29,568; our depths are drawn on 107,454 (84,308 outside the charts).
- **No depth from either: 3,810 km2.** North of Little Bahama Bank (tile 17RQL) 2,373; south-east of it (17RPL) 924;
  Cat Island (18RVN) 738; 17RQK 123; 18QYK 91; 18RTR 74; three more under 50 each. Tile overlaps are counted twice.
- Lights: 14, all from the NOAA cells. The OSM extract we already ship from holds 21 lights, 18 beacons and 4 buoys
  that are not drawn (`src/gisnav/marine/osm.py` reads wrecks, rocks and reefs only).
- No land relief. Routing: 168 MB depth raster (charts, satellite depths less 1 ft, GEBCO deep water), connectors,
  channel network, tide table of 18 NOAA stations, all on ocean-side shores.
- Facts given at queueing: right, with one correction. The Thomas set was not unknown to us. Our research file of
  2026-11-30 lists it and rejects it as behind the IEEE paywall. The free copy at figshare was missed.

## 3. Evidence for the verdicts

"Truth" below is ICESat-2 laser depth that our model did not see in training (held out by track), 1 to 10 m deep,
unless stated. MAE is the median absolute error, p90 the error exceeded by one point in ten. Differences in datum
are left in unless stated: ours is mean low water, the others about mean sea level (ours + 0.4 m).

### 3.1 The "Andros" set (Thomas and others, figshare 22270591)
- Opened: 30 m, 91,357 km2, 79.32-74.82 W, 21.72-26.05 N: nearly all of the Great Bahama Bank. Nothing on Little
  Bahama Bank, Cay Sal or the far south-east. No value under 1 m. Landsat 8 fitted to ICESat-2. Apache 2.0 in the
  DataCite record (the figshare API leaves the field empty).
- **Not independent of us**: fitted to the same laser mission. The fairest test is laser passes from 2023 on, after
  its paper; these may still repeat ground tracks it used.

| 2023 on, 559,621 points | MAE | p90 | over 1 m too deep | over 1 m too shallow |
|---|---|---|---|---|
| Ours | 0.23 | 0.83 | 3.01 % | 3.62 % |
| Thomas | 0.21 | 0.65 | 0.62 % | 1.73 % |
| Shallower of the two, only where ours is over 0.5 m deeper | 0.23 | 0.76 | **0.38 %** | 4.53 % |
| Shallower of the two, always | 0.23 | 0.77 | 0.24 % | 4.76 % |

- By depth (MAE, Thomas / ours): 0-1 m 0.40 / 0.20; 1-2 m 0.16 / 0.12; 2-3 m 0.17 / 0.15; 3-5 m 0.17 / 0.19;
  5-8 m 0.24 / 0.25; 8-12 m 0.23 / 0.30. Ours is better where a keel touches, theirs is better deeper.
- Where the two differ by more than 2 m with ours deeper, the laser sides with Thomas 81 % of the time.
- On the depths we ship, ours is deeper than Thomas by over 1 m on 1,420 km2, of which 963 km2 is open to routing.
- Tile 18RVN (Cat Island) fails our gate alone. Taking the shallower of the two leaves no dangerous reading, on
  only 65 shoal samples. That is thin, so step 3 asks for more laser passes there first.

### 3.2 GMRT 4.5.1
- Its "high-resolution" mask covers 87 % of the bank water, through one contributed grid, "Bahamas (TCARTA)".
  MAE 0.78, p90 1.66, 0.73 m too shallow. GEBCO: 0.79, 1.78. Ours: 0.23, 0.80 (1.8 M points).
- Real ship surveys (22): 0 km2 under 18 m; 5 of 3,627 km2 at 18-50 m; 7 of 4,868 at 50-200 m; 8 % at 200-1,000 m;
  13 % deeper. Between 96 and 99 % of that is already measured data in GEBCO 2026. **It does not sharpen the shelf
  edge.** 39 of the 44 one-degree cells were checked.

### 3.3 Single-beam tracks
- Zenodo 10631903 covers 9-17 N, 68-57 W: no Bahamas. The US archive behind it holds 68 surveys that touch our box,
  but only 226 km of track on the banks, from 1962-1985. Not useful as truth.

### 3.4 Open Waters
- Seamap: 205 marks in Bahamas water. 166 are in our own OSM extract; 39 are marinas and towers made from ordinary
  OSM tags. Seascape in the Bahamas is GEBCO 2026 only; their notes say they shelved Allen Coral Atlas depths here as
  too noisy.

### 3.5 AI gap filling
- Decision 0032 already is a learned model with 10 m imagery and laser depths, tested by held-out tracks. The cells
  still blank are blank because the test failed there, not because no model exists. Drawing a guess in them would
  hide that. What adds information is better truth (steps 2, 3, 6). Super-resolution of GEBCO adds none: on the
  Andros bank GEBCO is a median 2.2 m too deep against boat soundings.

### 3.6 What we found that nobody had listed
- **Tide on the bank.** Five gauges off north-west Andros (PANGAEA 911249-911253, CC BY 4.0) against what the app
  shows there, NOAA's Fresh Creek station:

| Gauge | Distance to Fresh Creek | Real high water is later by | Real range / shown range | Error as shown, rms / worst |
|---|---|---|---|---|
| Joulters | 71 km | 0.1 h | 0.85 | 0.06 / 0.19 m |
| N Joulters | 73 km | -0.1 h | 0.97 | 0.02 / 0.07 m |
| NW Andros | 69 km | 4.0 h | 0.56 | 0.33 / 0.66 m |
| S_TGC | 43 km | 4.3 h | 0.68 | 0.38 / 0.73 m |
| TGC | 49 km | 4.9 h | 0.50 | 0.48 / 0.98 m |

  The gauge files do not name a time zone. Read as UTC, the ocean-side gauges would run 4 h ahead of the ocean, so
  they are in local summer time (UTC-4). The paper says the same in words: lags of about 4 hours and amplitudes of
  about 0.3 m west of Andros. Its lag and amplitude maps (100 m cells, 2,670 km2) are free; 52 % of that area lags by
  over 3 h. Records are 5 to 13 days long.
- **One bad laser pass blanks a tile.** 17RQL fails only on "dangerous" readings (6.9 %, limit 2 %). 128 of its 137 bad
  samples come from track 370 on 2024-10-10, which reads 1.4 m where three other dates read 5.3-5.5 m. Without it:
  MAE 0.46, p90 1.33, dangerous 0.52 % of 1,742. The tile passes. 17RQK's false-open rate at 3 ft falls from 2.30 % to
  1.46 %, inside its 2 % limit. The model was not refitted for this, only rescored. The same test keeps a pass at Bimini
  (2024-03-17) that looked as bad: three other dates confirm that shoal, and our depth there is wrong.
- **Boat soundings.** 239,962 echosounder readings off north-west Andros, 2017-2018 (PANGAEA 911254, CC BY 4.0,
  0.4-6.1 m). On 22,450 cells of 20 m: ours reads 0.41 m shallower, which is the datum step, with a spread (MAD) of
  0.21 m and 0.1 % over 1 m too deep. GEBCO is 2.17 m too deep and 62 % over 1 m. This is the first check of our depths
  against a boat, and it passes. It is one area, and the water-level reference of the file is not stated.
- **Lights.** NGA List of Lights, Pub. 110 (2024, public domain): about 201 Bahamas entries. 155 are more than 1 km
  from any chart light or OSM light. Positions are to 0.1 minute (185 m). Our parse is a first pass.
- **Rocks.** The MGCP map released for Hurricane Dorian has 5,651 rock points, 3,311 of them off OSM land. Of 2,856 with
  a drawn depth near, 62 % sit in under 1 m and 403 where we show over 2 m. Sources are images of 1975-2012. The item
  says "Public Release" and "UK MOD Crown copyright 2015"; many features in the cell files say "REL MGCP participating
  nations". That is not a licence to republish.

