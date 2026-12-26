# Bahamas pack: review of the outside recommendations, what both sides missed, and a plan

Date: 2026-12-25. Task #1078. Research and plan only: nothing was built, changed or released.
Pack looked at: Bahamas 0.1.26. Test extracts and scripts: `data/work/bahamas/sources-review-1078/` (not committed).

## 1. For the owner

**In short.** The outside agent's list holds one source worth adding: the free 30 m depth set it calls "Andros". It is
better than it said (it covers most of the Great Bahama Bank) but it is a second opinion on our depths, not a
replacement. The rest we already have, or is coarser than what we have. The bigger gains came from things neither side
had listed: a tide that is hours wrong on the bank; one bad laser pass, flown beside a hurricane, that hides 2,373 km2
of our own depths; a free official list of about 160 working lights where the pack draws 14; and boat soundings to
check our depths against.

### What the outside agent recommended

| Recommendation | Verdict | Why |
|---|---|---|
| GEBCO for low zoom | Have it, not drawn | The 2026 grid is on disk and used for deep-water routing. The map shows no depth below zoom 10 and no contour past 30 ft outside the two NOAA chart areas. Worth drawing (step 5) |
| GMRT, ship sonar to 100 m | Not worth it | On the banks its "high resolution" is TCarta's satellite depth, three times less accurate than ours. Real sonar: 0 km2 in water under 18 m, and almost all the deep sonar is already in GEBCO |
| OpenDEM contours | Not worth it | Made from GEBCO 2021; we hold GEBCO 2026 and contour it ourselves in a second |
| "Caribbean" single-beam tracks | Wrong | The set stops at 17 N. It has no sounding in the Bahamas |
| TCarta 100 m, "commercial" | Already inside GEBCO and GMRT | Free there, and weaker than ours. TCarta's own 10 m tiles are all rights reserved |
| **Andros 30 m satellite depths** | **Add, as a second opinion** | Free (Apache 2.0). Covers 91,000 km2, not just Andros. A little better than our model past 5 m, worse under 3 m. Best used to warn where the two disagree (step 3) |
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
| 1. Tide on the bank | "Tide now" stops being 4 to 5 h early on the inner bank north-west of Andros, where it shows up to twice the real range and was up to 1.0 m wrong. In a trial the usual error fell from about 0.4 m to under 0.1 m. On other inner banks the app says the figure is the ocean-side tide | Small | **Yes** |
| 2. Throw out laser passes flown over rough sea that other passes contradict | Depths and contours drawn on the north of Little Bahama Bank (2,373 km2, blank today; the router already uses estimates there, from the same faulty fit) | Medium | **Yes** (needs your word: you ruled on 2 December to leave some passes in) |
| 3. Second opinion from the 30 m set | A warning tint, and extra route cost, where it reads over 1 m shallower than ours: about 1,400 km2. Our depth itself stays. Depths drawn, not routed, north-west of Cat Island (682 km2) | Medium | **Yes, as a warning only.** Do not let it replace our depth: that would close parts of your South Bight routes |
| 4. Lights, beacons and buoys | About 160 working lights with colour, flash and range, against 14 now | Small | **Yes** |
| 5. Deep water and low zoom | Contours from 50 to 5,000 m from zoom 4, in water that is blank today. 0.6 MB. Where GEBCO is only predicted, the lines need "Include inferred features" switched on | Small | **Yes** |
| 6. Boat soundings as a standing check | Nothing on the map. Every later depth change is tested against real boat soundings at two places (22,450 and 1,427 cells). We pass well on the flat bank and less well on a steep ocean shore | Small | **Yes** |
| 7. Rocks from a British/US military map | 403 rocks where our map shows more than 2 m of water | Small | **Not yet**: the reuse licence is unclear. Kept out until cleared |
| 8. Lidar land shape, old charts, place names | Little for the effort | Medium to large | **No** for this batch |

Order: 1, 4, 5 and 6 depend on nothing and can start first; then 2, then 3; then one build, one check, one release. If 2 or 3
fails its test, the rest still ships.
Steps 2 and 3 draw estimates, so they too show only with "Include inferred features" on (decision 0049).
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
- **No depth from either: 3,810 km2.** North of Little Bahama Bank (tile 17RQL) 2,373; its north-west edge (17RPL) 924;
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

- **The table scores our tile models alone, including tiles we do not draw** (drawn tiles only: 1.86 to 0.39 %). **The pack is
  safer still**: it already takes the shallower of two models
  and of overlapping tiles. On the shipped depths, over 1 m too deep is 0.68 %; the rule would bring it to 0.21 % (204,635
  points from 2023 on; partly the points the model was fitted to, so both figures flatter).
- **The rule would close known routes.** Along the 41 owner and curated lines on or near the set, sampled every 20 m, nothing changes at 3 or 4 ft
  except in the South Bight of Andros. There it closes 62 of 316 open places on the north exit, 48 of 217 on the south exit
  and 34 of 796 on the south-east branch, at 4 ft. Those are waters you have vouched for. So the set is a warning, not a depth.
- By depth (MAE, Thomas / ours): 0-1 m 0.40 / 0.20; 1-2 m 0.16 / 0.12; 2-3 m 0.17 / 0.15; 3-5 m 0.17 / 0.19;
  5-8 m 0.24 / 0.25; 8-12 m 0.23 / 0.30. Ours is better where a keel touches, theirs is better deeper.
- Where the two differ by more than 2 m with ours deeper, the laser sides with Thomas 81 % of the time.
- On the depths we ship, ours is deeper than Thomas by over 1 m on 1,420 km2, of which 963 km2 is open to routing.
  This counts only depths under 12 m and the smaller gap where tiles overlap; without those choices it is 2,255 and 1,269 km2.
- Tile 18RVN (Cat Island) fails our gate alone. Taking the shallower of the two leaves no dangerous reading, on
  65 shoal samples (the checker counts 135). That is thin, so step 3 asks for more laser passes there first.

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

| Gauge | Distance to Fresh Creek | Tide as a whole is later by | Real range / shown range | Error as shown, rms / worst |
|---|---|---|---|---|
| Joulters | 71 km | 0.1 h | 0.85 | 0.06 / 0.19 m |
| N Joulters | 73 km | -0.1 h | 0.97 | 0.02 / 0.07 m |
| NW Andros | 69 km | 4.0 h | 0.56 | 0.33 / 0.66 m |
| South of Triple Goose Creek | 43 km | 4.3 h | 0.68 | 0.38 / 0.73 m |
| Triple Goose Creek | 49 km | 4.9 h | 0.50 | 0.48 / 0.98 m |

  High water itself is 3.6, 4.2 and 4.3 h later at the inner three, low water 4.5, 5.2 and 5.9 h. The gauge files do not name a time zone. Read as UTC, the ocean-side gauges would run 4 h ahead of the ocean, so
  they are in local summer time (UTC-4). The paper agrees: 4.5 hours of lag and 45 % less amplitude between Joulter Cays
  and Triple Goose Creek (TGC). It also tested a global tide model (FES2014) there: it gave no lag at all, so the free
  global models (EOT20, FES, TPXO) do not repair this. The paper's lag and amplitude maps (100 m cells, 2,670 km2) are free; 52 % of that area lags by
  over 3 h. Records are 5 to 13 days long.
- **An independent witness for the tide.** The US Hydrographic Office's *Navigation of the Caribbean Sea*, vol. 1 (1877,
  public domain, archive.org `navigationofcari00unit`, read as OCR text) gives high water at full and change "nearly
  everywhere in the Bahama group" at 7h40, with one exception, the west side of Andros: 10h30 off the north end, 1h15 off
  the south end. East Andros is given as 8h00, so that is 2.5 and 5.3 hours later. The book also
  gives 10h15 in mid-bank on 25 N and 9h00 for the west side of Eleuthera. It supports the direction, not the exact size.
- **One bad laser pass blanks a tile.** 17RQL fails only on "dangerous" readings (6.9 %, limit 2 %). 128 of its 137 bad
  samples come from track 370 on 2024-10-10, which reads 1.4 m. All 26 dates of that track were fetched for the spot. Two
  come within 100 m of the bad samples: 2021-10-16 reads 5.5 m (64 of the 128 places), 2022-10-14 reads 5.1 m (21 places).
  GMRT and GEBCO read 5.0-5.1 m there. We had fetched only two dates per track, so this could not show. Without the pass:
  MAE 0.46, p90 1.33, dangerous 0.52 % of 1,742. The tile passes. **Hurricane Milton was about 200 km away when that pass
  flew** (found by the checker). The sea surface in it is scattered by 0.42 m, against 0.16-0.19 m on four other dates. A false
  bottom from rough water is likely, not proven. 17RQK's false-open rate at a 3.0 m draft falls from 2.30 % to
  1.46 %, inside its 2 % limit; at 3 ft it is 0.04 % either way. The model was not refitted for this, only rescored. The same test keeps a pass at Bimini
  (2024-03-17) that looked as bad: three other dates confirm that shoal, and our depth there is wrong.
- **Boat soundings, first site.** 239,962 echosounder readings off north-west Andros, 2017-2018 (PANGAEA 911254,
  CC BY 4.0, 0.4-6.1 m). On 22,450 cells of 20 m ours reads 0.41 m shallower: partly
  the datum step, partly tide, since the soundings turn out not to be tide-corrected. With the median taken out the
  spread (MAD) is 0.21 m and 0.2 % reads over 1 m too deep. GEBCO is a median 2.17 m too deep.
- **Boat soundings, second site.** Glass Window, north Eleuthera, March 2016 (Zenodo 4010529, CC BY 4.0, 5,094 valid
  readings, 1,427 cells; no tide or wave correction). Down to 3 m: 0.78 m too shallow, none over 1 m too deep. At 3-6 m
  5 % is over 1 m too deep, at 6-12 m 16 %. It is a steep, broken ocean shore, so position error counts too. **Our depths
  hold on the flat bank and are weaker along steep ocean shores.** These are the first checks against a boat.
- **Lights.** NGA List of Lights, Pub. 110 (2024, public domain): 201 Bahamas entries, 39 of them marked
  extinguished. About 155 are more than 1 km from any chart or OSM light (the checker: 160, of which 130 lit). Positions are to 0.1 minute (185 m). Our parse is a first pass.
- **Rocks.** The MGCP map released for Hurricane Dorian has 5,651 rock points, 3,311 of them off OSM land. Of 2,856 with
  a drawn depth near, 62 % sit in under 1 m and 403 where we show over 2 m (238 to 1,126, depending on how far
  round each rock one looks). Sources are images of 1975-2012. The item
  says "Public Release" and "UK MOD Crown copyright 2015"; many features in the cell files say "REL MGCP participating
  nations". That is not a licence to republish.

## 4. The plan in detail

One batch, one build, one release (Bahamas 0.1.27). Machine: the box, CPU only, at most 4 processes. Compute times are
estimates from the file times of the builds of 1 and 4 December. Pack size today 1.55 GB; the batch adds under 30 MB.

### Step 1. Tide on the bank
- Gain: measured above. Without it the app's tide line is about in antiphase west of Andros, on the water where a
  foot of tide decides whether a boat floats. The error also goes into the tide stored with recorded tracks.
- Inputs: `phase.tif`, `amplitude.tif` (4.6 MB, PANGAEA 911256, CC BY 4.0), the five gauge files.
- Tried: shift NOAA's Fresh Creek tide by the map's lag and scale it by the map's range over 0.93 m (the paper's figure
  for Fresh Creek). Error (rms) at the three inner gauges falls from 0.33, 0.38, 0.48 m to **0.07, 0.07, 0.08 m**. At the two
  Joulters gauges on the edge it gets worse, 0.06 to 0.19 and 0.02 to 0.15 m: the map is too smooth at the edge.
- Do: apply lag and range only where the map's lag is 3 h or more (about 1,400 km2). In the strip between, and on every
  other inner bank, the line keeps the ocean-side station and says so ("ocean-side tide, may be hours later here"); it
  does not invent a figure. Data goes into `routing/tides.json` as an optional key.
- Code: `src/gisnav/tides.py`, `viewer/tides.js`, `viewer/plan.js`, `viewer/tracks.js` (the track export credits NOAA alone),
  `docs/pack-format.md`. Compute: minutes. Size: under 0.2 MB.
- Accept: at the three inner gauges, rms error at most 0.12 m (now 0.33-0.48; 0.07-0.08 in the trial); the two Joulters
  gauges unchanged; packs without the key read as before.
- Before building: fix which station is shifted (Fresh Creek, not "nearest"), scale the range about mean level, and draw
  "inner bank" as an area with its own test. The app reads the tide at point 1 only, so a route from Nassau onto the bank
  would get no word: show it for the shallowest leg too.
- Independent support: taking the mapped tide out of the boat soundings, which are not tide-corrected, cuts their spread
  against our depths from 0.173 to 0.129 m. Fresh Creek's tide unshifted raises it to 0.369 m.
- Blend the last kilometres: at the 3 h line the shown tide would otherwise jump by up to about 0.7 m.
- Risk: the trial compares the shape of the tide, not its height above low water, because the gauges have no known zero.
  The maps were made with these same gauges and soundings, so the trial is not an independent test; the 1877 pilot
  book is independent and agrees that the delay is long. Records are 5-13 days in June; wind and season may change the lag. The map covers one corner of one bank.
- Decide first: nothing. Test the UTC-4 reading against a second gauge set if one is found.

### Step 2. Laser passes checked against each other
- Gain: 17RQL's 2,373 km2 drawn, from a fit without the faulty pass. It is routed already (0051, `route_only`), from the
  fit that includes it. 17RQK is routed on the owner's word (`owner_gate`) and would pass on its own.
- Do: judge a pass first by something that is not depth: the scatter of the sea surface in it (0.42 m in the bad pass,
  0.16-0.19 m in others). Set the limit from all 164 passes before looking at any score. A rough pass is dropped where another
  date within 100 m differs by over 2 m and none agrees with it. A calm pass is never dropped. For the 128 bad samples here, 49
  have no other date within 100 m and only 7 have two, so a rule on agreement alone would not carry; the rough pass falls as a
  whole within the tile.
- Fetch all dates (about 25 per track exist, two are held), in small boxes, at the 8 passes with 20 or more bad samples and
  the 13 passes that another date contradicts, and for 17RPL (3 tracks, 924 km2 blank) and 18RVN.
- Reach of the rule: 164 passes held; 143,000 of 1.93 M bins have another date within 100 m; those agree to a median
  0.09 m, and 0.65 % of pairs differ by more than 2 m. So few passes can fall.
- Code: `src/gisnav/sdb/atl24.py` (separate file names for small boxes, or they pose as full passes), `model.py`, `regions.yaml`
  (17RQL leaves `route_only`), `tests/test_sdb.py`, `test_sdb_regions.py`, `test_depthconf.py`. Download: about 1 GB from NASA,
  no login. Compute: 3-6 h. The pooled model limits every tile, so all tiles are refitted, regridded and compared.
  Size: 5-10 MB.
- Accept: 17RQL and 17RQK pass the 0032 limits; **the same rule keeps the Bimini shoal pass 2024-03-17**; no tile that passes
  now fails; every place outside the two tiles that gets over 0.3 m deeper is listed and explained; step 6 no worse.
- Risk: **the dropped pass is newer (October 2024) than both passes that contradict it (2021, 2022), and a hurricane can
  move sand, so a new shoal is possible.** Look at Sentinel-2 pictures from before and after that date first (minutes). If the bottom changed, or the pictures cannot
  tell, keep the pass and mark the place as shoal. Dropping failing samples also makes passing easier, so the pictures decide, not the
  score.
- Decide first: the ruling of 2026-12-02 kept the 2018-12-27 passes in. The proposed rule drops one only if its sea was
  rough and another date contradicts it; it does change "all passes stay". A new decision record, PROPOSED.

### Step 3. The 30 m set as a second opinion
- Gain: the places where two methods disagree become visible: ours is over 1 m deeper on 1,420 km2, 963 of it routed. Where
  they disagree by over 2 m, the laser sides with the other set about 8 times in 10. 682 km2 near Cat Island drawn.
- Do: shift Thomas to low water per tile. Where ours is over 1 m deeper, keep our depth, tint the place and give the
  router the same extra cost and flag as its thin-margin cells. On the owner's own lines, no change. At Cat Island draw the
  shallower of the two sets, as inferred, **display only**: 65 to 135 shoal samples are far short of the 300 that 0032 asks for routing.
- Inputs: `med.tif` and `count.tif` (375 MB transferred by range request, already on disk). Apache 2.0: keep the
  notice and say we changed it.
- Code: `src/gisnav/sdb/grid.py`, `layers.py`, `depthconf.py`, `manifest.py`, `viewer/waterrouting.js`, `regions.yaml`. Compute: 2-4 h for
  layers, routing raster and connectors. Size: 5-10 MB.
- Accept: `OWNER_CASES` and Calabash Cay pass unchanged at 3 and 4 ft, and any other lost route stops the step; no depth on the map
  changes outside Cat Island; the tint covers at most 3 % of routed water and catches at least half of the held-out points
  between 3 and 10 m that are over 1 m too deep on the shipped depths.
- Limit: under 3 m the tint finds only about 16 % of the too-deep readings. No tint does not mean checked, and the legend must
  not suggest it.
- Risk: too much tint and people stop looking at it.
- Decide first: a decision record, PROPOSED (it touches 0050 and 0051).

### Step 4. Lights, beacons, buoys
- Gain: 14 lights to about 160 (201 entries less 39 marked extinguished), plus 22 beacons and buoys already on disk.
- Inputs: Pub. 110, US Government, no copyright claimed. NGA's site was down today (503); the 2024 edition was read from the
  web archive. Fetch the current edition first.
- Do: parse section by section, then check every entry by a second independent parse. Match a light to a chart or OSM
  light by name, characteristic and position together, never by distance alone: range pairs and pier heads lie close.
  Extinguished lights are left out. Show characteristic, height, range, edition year.
- Code: new `src/gisnav/marine/lightlist.py`, `marine/osm.py`, `marine/build.py`, `marine/__init__.py`, `marine/style.py`, `pipelines.yaml`.
  Compute: minutes. Size: under 0.5 MB.
- Accept: the two parses agree on every position and characteristic; 20 entries read by eye against the PDF; both lights of
  every range pair are present; every light over 0.3 km from land, reef or a chart mark is looked at, and dropped if unexplained.
- Risk: many Bahamas lights are reported unreliable; positions are good to 185 m, so symbols must not suggest more.
- Decide first: nothing.

### Step 5. Deep contours and low zoom
- Gain: the ocean between the banks stops being blank. Tried: 50, 100, 200, 500 and every 1,000 m to 5,000 give 1,365 lines;
  the 369 longer than 5 km make a 0.6 MB layer in seconds. Short ones are mostly shoals and pinnacles at 50 m (296 of 342 dropped), so
  keep those at 50 and 100 m.
- Do: contours from GEBCO 2026 at z4-10. Where its source grid says "predicted" (half of the marine cells) the line is
  an inferred feature, shown only with that switch on (0049). Start at 50 m: on the banks GEBCO is wrong by metres and must not show.
- Code: `src/gisnav/coast.py` or a new small layer step, style. Compute: minutes.
- Accept: no GEBCO line inside our depth layers or a chart cell; predicted cells are visibly different; size under 1 MB.
- Risk: small. Decide first: nothing.

### Step 6. Boat soundings as a standing check
- Do: keep both sites (22,450 and 1,427 cells) outside the repo and add a check to `sdb/check.py`. Never used for fitting.
- Accept: take the tide out of the Andros soundings with the step 1 maps, and fix the datum step once. Then: median within
  0.10 m of today's, spread (MAD) no worse than today's, at most 0.5 % over 1 m too deep. At Glass Window, no worse than today in each depth
  band. Without the fixed step, a uniform shift of all depths would pass unseen.
- Limit: both sites are on the Great Bahama Bank and Eleuthera. Nothing tests Little Bahama Bank or Cat Island, where steps 2 and 3
  draw new water.
- Compute: seconds. Size: none. Decide first: nothing.

### Step 7 (added 2026-12-25 by #1083 on the owner's order). TCarta's and Thomas's depths inside our own model
- Changes this plan: step 3 as written keeps Thomas out of the depths, and "What not to do" says no to TCarta and to refitting on Thomas. The owner ordered
  the test ("Let's use T-carta to verify our packs and build a more accurate layer"); it was run and passed. Note: 2026-12-25-bahamas-tcarta.md; decision 0059, PROPOSED.
- What: both grids become extra inputs of our own model in water from about 5 ft down. Neither is drawn, packed or offered.
- Measured gain, laser not used for fitting, 0-5 m of water: 90 % of errors under 0.56 m (today 0.63), over 1 m too deep 1.05 % (1.57). At 1-10 m: 0.60 m (0.84)
  and 0.93 % (1.83). Under 5 ft nothing changes. Most of the gain is Thomas; TCarta helps where Thomas has nothing.
- New on the map: the Bimini tile (17RPJ), at 20 m. Left blank: 17RPL, fails on later laser dates. Left as today: 18RUP, north Eleuthera.
- Built and checked, not packed: `data/work/bahamas/tcarta-1083/both/`. Pack size: about 80 MB less (routing raster 136 against 171 MB; the fine
  depth layer about a third smaller on a sample; the 20 m layer about the same).
- Left for the next batch, once the owner has seen the pictures: five lines in `regions.yaml` (0059 item 8), copy the finished rasters, rebuild the depth layers, the
  routing raster and the connectors (built against today's depths), the credits in the manifest, one release. First close by hand the nine places where the laser contradicts a newly opened one.
- Step 3 changes with it: the warning tint must compare Thomas with **today's** model, because the new layer has already learned from Thomas. Cat Island (18RVN) is drawn
  by step 2 already.

### Which steps carry over to other packs

| Step | South Florida | Salish and inland |
|---|---|---|
| 1 Tide | Florida Bay may have the same problem; NOAA has many more stations there. Not checked | No |
| 2 Pass check | Yes, same code. The code is shared, so refit is optional | No satellite depths |
| 3 Second opinion | No: the set does not reach Florida | No |
| 4 Lights | Already has the US Light List | Canada's own list, not checked |
| 5 Deep contours | Yes, once a GEBCO cut is on disk | Yes |
| 6 Field check | Yes in principle: 1,925 crowd-sourced boat tracks near Miami (CC0) | Same source, not counted |

### What not to do
- Do not add GMRT, TCarta, OpenDEM or Seascape as depth sources: each is weaker than what is on disk. (TCarta: still true of the set by itself;
  as an input of our own model it helps, step 7.)
- Do not fill blank cells with a model that failed its test, however smooth it looks.
- Do not let the 30 m set replace our depths or close water on the owner's lines (section 3.1).
- Do not refit our model on Thomas's depths: that would hide the disagreement that makes it useful. (Overtaken by step 7: the gain was larger than
  what the warning gives; the warning keeps today's model to compare with.)
- Do not put non-commercial or unlicensed layers in the release: TNC habitat maps and blue holes (NC), Living Oceans
  reef polygons, National Trust park areas, TCarta 10 m, Maxar 2025 scenes (NC), MGCP until cleared.
- Do not redo Canadian depths for the Salish pack: Open Waters ships them with the notice our rules exclude; the
  licence we rejected in December has not changed.

### What the fresh check corrected

An agent that had not done the work recomputed the plan's numbers with its own code and opened the licences and links.
- Corrected here: lights (200 to about 160 working); the cause of the 0.41 m step; 17RQK's rate is at 3.0 m, not 3 ft; tide
  delay of high water apart from the whole curve; the 1877 book's second exception and its smaller delay; the 3.0 % figure
  includes tiles not drawn; short contours left out; 8 passes, not 12; the choices behind 1,420 km2; the spread of the rock count.
- Confirmed: gauge errors before and after; 17RQL's scores; the table in 3.1; coverage (91,346 km2 by its count); both sounding
  sites; 201 entries; 0.6 MB. Licences: figshare set Apache 2.0, PANGAEA and Zenodo CC BY 4.0, Pub. 110 no US copyright claimed.
  Links work, except NGA (503) and the tide paper's publisher, which refuses scripts (the authors' copy works).
- Not rechecked: GMRT, GEBCO and Open Waters figures, the areas in section 2, the 682 km2, the South Bight closures.
A second agent attacked the plan itself. That turned step 3 from a replacement into a warning, and rewrote most acceptance tests.

## 5. Why we missed it (input for the shared research rule)

The search of 2026-11-30 used web search and agency sites. Its notes name no data repository (figshare, Zenodo, PANGAEA,
DataCite, ArcGIS Online). That one gap explains four of the seven rows.

| What we missed | Could the search have found it? | Rule that would have caught it |
|---|---|---|
| Free copy of the Thomas depths | Yes. The query "Bahamas bathymetry" at DataCite returns the figshare record. We had the set, saw a paywall and stopped | **Never reject for access before looking the title and authors up in DataCite and two repositories.** A paywall is a fact about a copy, not about the data |
| Boat soundings, NW Andros | Yes. PANGAEA, "Andros" or "echosounder Bahamas" | Ask for the measurement, not the product: "depth" with instrument words (echosounder, lead line, gauge), in every repository that has an API |
| Tide on the bank | Yes, same PANGAEA series | For every number the app shows, ask what would make it wrong and look for a field measurement of it. Open the sibling sets of every find |
| List of Lights | Yes. We took Pub. 147 from a mirror that also holds Pub. 110 | When one volume of a series is used, list the whole series |
| Lights and beacons in our own OSM file | No search needed | **List what is on disk and not used, before searching outside** |
| Bad laser pass in 17RQL | No search needed: 26 dates exist, we fetched 2 | A cap set for budget is an open item. Before calling a gap real, use all of the source already in hand |
| MGCP rocks | Yes. ArcGIS Online, "Bahamas" with "ferry" or "MGCP"; posted for Hurricane Dorian | Search the disaster-response portals of every storm that hit the place |

Two rules about method:
- **State a negative with its search.** "Nothing free exists" stood in decision 0032 and in the research notes without
  the queries behind it. Write "not found with these queries in these places on this date".
- **Two blind passes, then compare.** The overlap figure in section 6 shows how much one pass alone leaves behind.

Older statements now known to be wrong: 0032 "nothing finer than GEBCO is free, redistributable and downloadable
without an account" (Thomas, 30 m, Apache 2.0); depth-sources.md row 7b "Reject (paywall)"; free-charts.md "OSM is the
only clean source for aids" (Pub. 110) and "not found: public Bahamas lidar" (NASA G-LiHT, Andros 2015, land only).
Still true: no free chart data at routing scale outside Cay Sal and Bimini.

### What the outside agent got wrong for lack of our data
- It saw a national 30 m set as the best free depth. We hold 10-20 m depths fitted to the same laser, better under 3 m.
- It read the set's title and not its extent: "Andros" is most of the Great Bahama Bank.
- It proposed the single-beam tracks and GMRT from their descriptions. Opening them shows no Bahamas data and no sonar on
  the banks.
- It treated the 30 m set as truth to train on. It is a model of the same laser we use.
- It looked for more sources of the same kind (depth grids) and not for checks, tide or lights, where the gains are.
- It was right that the set was worth having, and we had wrongly thrown it out.

## 6. How the search was done, and how far to trust it

Two blind passes by four agents: pass 1 by layer (depth, imagery, relief, tide; then aids, hazards, reefs, routes,
places), pass 2 by place (data repositories; then hydrographic offices, governments, NGOs, map portals, archives). Pass 2
was not shown pass 1's finds. A third search then took the topics neither had covered or where they agreed least.
Every query is in the logs in `search/` of the work folder.

- **Overlap: pass 1 found 46 separate sources, pass 2 found 57, and 29 are in both** (74 in all). Pass 1 alone missed 28 of
  them, pass 2 alone 17. By the usual capture-recapture estimate about 16 more of the same kind are still unfound. The
  matching was done by hand from the lists. None of the 28 that only pass 2 found changes the plan.
- By topic: depth and aids agree well. Tide, imagery, land relief and places agree poorly. The third search repeated tide,
  depth, aids and routes; it found the 1877 pilot book and no new data set. Land relief and places were not repeated,
  because nothing there makes the plan.
- Four of the six plan inputs (boat soundings, tide maps, List of Lights, the 30 m set) were found by both passes. The
  second sounding site was too. The pilot book came only from the third search, lidar only from pass 1.
- Followed from the best finds: works citing Geyman and Maloof (2019, 2020) and Thomas (2022), 132 in all, by title. No
  further open depth data for the Bahamas.

**Not searched:** university theses, OSF, Mendeley Data directly, Harvard Dataverse (refused), OpenAlex (daily limit),
NASA SeaBASS, SHOM, Global Fishing Watch, mean-sea-surface grids, wave and wind climate, declassified satellite photos
(login), seismic cruise soundings, individual journal supplements, EMODnet, ESA and cloud registries, university repositories, the NCEI gap-analysis layer, Cape Eleuthera and Perry Institute pages.

**Out of reach today** (for you to fetch if you want them):

| What | Link | Why |
|---|---|---|
| Current List of Lights and notices | https://msi.nga.mil/Publications/NGALOL | Site down (503) |
| Andros field data, Geyman and others | https://datacommons.princeton.edu/discovery/doi/10.34770/27zb-m284 and https://dataspace.princeton.edu/handle/88435/dsp01v405sd44w | Bot check |
| Great Bahama Bank water depths, 5,723 readings (Harris and others) | SEPM DVD 61056, about US$34 | Paid; not recommended, the boat soundings above are free |
| Bahamas government GIS | https://bngis.gov.bs/ | Refused (403) |
| Living Oceans reef maps and depths | https://livingoceansfoundation.org/maps | On request only |

### Found, real, and left out of the batch

| Source | Why not now |
|---|---|
| NASA G-LiHT lidar, Andros 2015, 1 m, 31 strips, 249 MB, no login | Land only, strips only |
| DeltaDTM bare-earth land, CC BY 4.0, 6.85 GB for North America | Relief adds little on land this low. Needs a storage yes |
| US and British charts of the banks, 1851-1889, no known restrictions | Thousands of lead-line depths at about 1:300,000. Weeks of georeferencing; seabed has moved since |
| NOAA soundings H08105 and H08733, west of Cay Sal | Footprints seen, files not opened. NOAA's own chart cells cover that bank already |
| InVEST shoreline, mangrove and seagrass sets (Zenodo 3387713, CC BY 4.0) | Zip listing read only. Coast type is not a boating need today |
| US pilot book 1877 | Tide intervals used as a witness here. Bank tracks and anchorages worth a separate look |
| Ship sonar MSM20/4 and M95 (PANGAEA 905518, 942459, CC BY 4.0) | Deep slopes west of the bank; not a boating depth |
| GeoNames Bahamas, 2,487 names, CC BY 4.0 | Mostly in OSM already; not compared |
| Maxar scenes after Hurricane Melissa, Mayaguana, 2025 | CC BY-NC: separate optional layer only |
| 56 drone scenes, Abaco and Freeport, OpenAerialMap | Mixed licences, small areas |
| Joulters Cays and north Abaco, old aerials (Zenodo 24744378, CC BY 4.0) | Two small sites |

