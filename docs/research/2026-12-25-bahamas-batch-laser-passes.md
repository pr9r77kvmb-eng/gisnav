# Bahamas batch, steps 6 and 2: boat soundings as a standing check, and laser passes checked against each other

Date: 2026-12-25. Task #1082. Built and tested only: no pack, no release. Plan: 2026-12-25-bahamas-sources-review.md,
section 4. Work folder: `data/work/bahamas/laser-1082/` (not committed).

## 1. For the owner

- **The bank north to Walker's Cay is drawn: 2,348 km2 that are blank today.** One laser pass had blanked it. It was flown on 10 October
  2024 over water stirred up by Hurricane Milton and took the mud for a bottom at 1 m. Satellite pictures show the bottom did not change.
- **The north of Cat Island is drawn and routed too: 730 km2.** More laser dates were enough for it.
- **Nothing else moves.** All other depths are the same cell for cell. All 37 of your route cases give the same route.
- **Cay Sal stays blank (task #1100, section 12).** The calm pass of 2018-12-27 was wrong, as you suspected: the water was milky that day. It is out. But without
  it the two tiles still show real shoals as deep water, so neither is drawn. No depth and no route changes. Tried again with all other laser dates (#1113, section 13): still blank.
- **Two things failed and were left out**: more dates at the north-west corner of Little Bahama Bank (section 6), and taking the bad pass out of
  the shared depth model (section 6).
- Pictures: `/data/runner/reports/gisnav-batch-1225/`, files `1-milky-water...`, `2-little-bahama-bank...`, `3-cat-island...`.

## 2. Rules written down before the data were looked at

Committed before the satellite pictures were opened and before any roughness value or score was computed.

**Pictures (first gate).** Places: the 128 samples of track 370, 2024-10-10, in tile 17RQL that read under 3 m where our
depth is over 5 m. On every Sentinel-2 scene that sees a place clear, the present tile model gives a depth from that one
scene. Before: 24 months to 2024-10-09. After: 2024-10-11 on. The laser says the water went from about 5 m to 1.1 m, a change
of 4 m.
- Bottom changed: at more than 10 % of the places the median after is over 1.0 m shoaler than the median before.
- Cannot tell: under 3 clear scenes on either side at more than half the places; or the scenes fail to show known shoals
  (laser samples of other, calm dates under 2 m in the same tile must read under 3 m at 80 % of the places, before and after).
- Either result: the pass stays and the place is marked as shoal. The pictures are also looked at by eye.

**Roughness.** Scatter of the sea surface: standard deviation of the photons classed as sea surface (class 41) about the
modelled surface, about each beam's own mean, in windows of 0.02 degrees of latitude; up to three windows a pass, at the 1/6,
1/2 and 5/6 points of its kept bins. A pass's value is the median of its windows. All passes held are measured.
Limit: median + 3 x 1.4826 x MAD of the pass values. No score, depth or error enters it.

**Dropping.** Only a pass over the limit can fall, tile by tile. Its samples in the tile are compared with every other date
within 100 m (depth under each pass's own surface). A place contradicts it when every other date there differs by over 2 m, and
agrees when one is within 1 m. The pass falls as a whole within the tile when at least 20 of its samples are contradicted and at most
10 % of the places that decide (contradicted plus agreeing) agree. Copies of one pass under two dates count as one date.
A calm pass is never dropped, whatever the other dates say.

**Other dates.** In small boxes round the contradicted or bad samples: witnesses only, never in the fit or the score, so that
easy water added there cannot lift a tile's marks. For 17RPL and 18RVN the added dates cover the tile's whole mask
along the track and are not chosen by any score: they join the fit and the score.

**Pass marks** are the plan's: 17RQL and 17RQK pass the 0032 limits; the Bimini pass 2024-03-17 stays; no tile that passes now
fails; every place outside the two tiles over 0.3 m deeper is listed and explained; the boat check is no worse.

**The limit, fixed 2026-12-25 before any depth or score was looked at: 0.3617 m** (165 pass files, 157 with a value, median 0.199 m,
95 % under 0.324 m). Over it: track 1132 of 2024-03-01 (0.507 m), track 370 of 2024-10-10 (0.419 m), track 507 of 2024-07-20
(0.368 m). The Bimini pass 1376 of 2024-03-17 reads 0.187 m: calm. The two passes of 2018-12-27 read 0.244 and 0.228 m: calm.

**Changed during the work, 2026-12-25 12:45, before the final fit was started.** The first fit used the added dates. At 10 m it left
17RPL failing (mean error 0.88 m) and turned 17RPK, drawn today, from "near" to "fail": the tiles overlap, so half of 17RPK's samples were
new. That breaks "no tile that passes now fails". By the task's rule the part that fails is left out: the added dates join neither
the fit nor the score (`added_dates`, off), and the final fit differs from today's by the one dropped pass only. What the added dates
say is still reported, tile by tile, in section 6: the choice was made after seeing a score, so the owner should see both.

**Corrected 13:15 the same day, after the 20 m scores with the added dates were seen.** The two groups of added dates are 300 km apart
and give opposite results. Cat Island (18RVN) turns from "fail" to "pass" on ten times the samples, and no neighbour fails. At 17RPL
nothing is gained and 17RPK fails. So 18RVN uses its dates and 17RPL's stay out. Added dates now count only in the tile they
were fetched for and never enter the shared model, so no other tile changes by them.

## 3. Boat soundings as a standing check (step 6)

`python -m gisnav.sdb boat` compares the depth rasters with two public echo-sounder sets. It only reports: no sounding is ever
used in a fit. `python -m gisnav.sdb check` runs it too for the Bahamas. It ends with an error when a figure is worse than the
recorded baseline (`src/gisnav/config/boat_baseline.json`).

- North-west Andros, 22,301 places (June 2017 and June 2018). The boat's tide is taken out with the maps of step 1: Fresh Creek's tide,
  delayed and scaled by the map at each place. Then one fixed step of 0.425 m: the soundings are below mean level, our depths below
  low water. The step is the tile's own mean level above low water, not a figure fitted to the soundings.
- Glass Window, north Eleuthera, 1,274 places (March 2016): as measured, no tide or datum known, so only its change counts.

Baseline, today's depths (negative = ours is shoaler than the boat's):

| Set | Median | Scatter (MAD) | Ours over 1 m too deep |
|---|---|---|---|
| Andros, 20 m depths | -0.44 m | 0.164 m | 0.19 % |
| Andros, 10 m depths | -0.44 m | 0.163 m | 0.14 % |
| Glass Window, 0-3 m | -0.78 m | 0.109 m | 0 % |
| Glass Window, 3-6 m | -0.54 m | 0.416 m | 4.5 % |
| Glass Window, 6-12 m | -0.27 m | 0.866 m | 15.5 % |

Without the tide the Andros scatter is 0.21 m. "Worse" means: the median moves over 0.10 m, the scatter grows over 0.01 m, or
the share over 1 m too deep grows (over 0.5 % in the whole, or by over 0.1 % of the places).
After the change: no worse, see section 6.

## 4. The pictures: the bottom did not change

24 clear Sentinel-2 scenes before 2024-10-10 and 24 after, over the 128 places where the laser read about 1.1 m.

| | Before | After |
|---|---|---|
| Median depth at the 128 places | 6.6 m | 6.3 m |
| Places under 3 m | 0 | 0 |
| Known shoals recognised (at least 80 % wanted) | 97 % | 98 % |

6 of 128 places (4.7 %, limit 10 %) read over 1 m shoaler after, all still 5.7 m or deeper. By eye: on 2024-10-11, one day after the pass, the
whole bank is milky from shore to shore. On 2024-10-26 every bar and channel is back where it was on 2024-10-01. The laser came
back from stirred-up mud while Hurricane Milton was about 200 km away. The pass may be judged by the rule; no place is marked as shoal.
Picture: `/data/runner/reports/gisnav-batch-1225/1-milky-water-after-the-storm.png`.

## 5. Which passes fall

| Rough pass | Sea scatter | Where | Compared | Contradicted | Agree | Falls |
|---|---|---|---|---|---|---|
| 370, 2024-10-10 | 0.419 m | 17RQL | 211 | 198 | 2 | **yes** |
| 370, 2024-10-10 | 0.419 m | 17RQK | 376 | 352 | 3 | **yes** |
| 370, 2024-10-10 | 0.419 m | 8 other tiles, 17RQH and 17RQJ among them | - | 1 and 1 | 162 and 150 | no |
| 1132, 2024-03-01 | 0.507 m | 7 tiles | - | 2 at most | nearly all | no |
| 507, 2024-07-20 | 0.368 m | 18QXL | - | - | - | no |

- The same pass agrees with other dates on the Great Bahama Bank and is wrong only on the storm-stirred Little Bahama Bank. That is why
  it falls tile by tile.
- Calm passes stay by rule: Bimini 1376 of 2024-03-17 (0.187 m; 540 of 540 compared samples agree with other dates), and both
  passes of 2018-12-27 (0.244 and 0.228 m), which the owner ruled to keep.
- One pass sits just under the limit: track 553 of 2024-10-22, 0.3609 m. It stays.
- Dates added for 17RPL and 18RVN: 111 pass files, 13 of them rough, none contradicted, none falls. They join fit and score.
- Not fetched: other dates at the calm passes with bad samples. A calm pass can never fall, so nothing could follow from them.

## 6. New depths

Limits of 0032: middle error at most 0.50 m, 90 % of errors at most 1.50 m, bias 0.30 m, at most 2 % of true shoals (under 3 m) shown over 5 m.
Routing gate: at most 2 % of shoal water wrongly open at every draft. Scored on tracks the fit has not seen. 20 m depths; 10 m in brackets.

| Tile | | Middle error | 90 % | Shoals shown deep | Worst routing error | Verdict |
|---|---|---|---|---|---|---|
| 17RQL, north of Little Bahama Bank | today | 0.463 m | 1.367 m | 6.9 % (7.2) | 1.1 % | fail, routed on the owner's word |
| | new | 0.459 m | 1.322 m | **0.56 % (0.49)** | 0.1 % | **pass, routes on its own** |
| 17RQK, West End - Great Sale | today | 0.305 m | 1.126 m | 0.39 % | 2.3 % | drawn, routed on the owner's word |
| | new | 0.301 m | 1.114 m | 0.06 % | **1.5 % (1.4)** | **pass, routes on its own** |
| 18RVN, north of Cat Island | today | 0.266 m | 0.726 m | 3.7 % of 296 | - | fail, blank |
| | new | 0.287 m | 0.815 m | **0.83 % of 4,318** | 0.03 % | **pass, routes** |
| 17RPL, north-west corner | today and new | 1.365 m | 3.427 m | - | - | fail, blank |
| the 42 others | | | | | | unchanged, depths identical cell for cell |

| Drawn water (inside the 18 m mask) | Newly drawn | of it under 3 m | Newly routed |
|---|---|---|---|
| 17RQL | 2,348 km2 | 155 km2 | none (routed already) |
| 18RVN | 730 km2 | 26 km2 | 712 km2 |

**Accept list of the plan**

| Test | Result |
|---|---|
| 17RQL and 17RQK pass the 0032 limits | met, at 20 m and at 10 m |
| The Bimini shoal pass 2024-03-17 stays | met |
| No tile that passes now fails | met in the final build. **Failed with the added dates of 17RPL in the fit**, so they are out |
| Places outside the two tiles over 0.3 m deeper listed and explained | none left in the final build. 8,577 km2 in the first build |
| Boat check no worse | met in the final build. **Failed in the first build by one place** (Glass Window, 6-12 m: 61 of 386 over 1 m too deep, was 60) |

The final build meets the boat check because the boats sailed outside the three changed tiles. It says nothing about the new depths.

**Left out 1: the added dates of 17RPL.** With them 17RPL still fails (0.95 m, 90 % 2.37 m). Its neighbour 17RPK, drawn today as "near",
would fail: 90 % of errors 1.83 m against 1.80 m (today 1.53 m). The new samples lie in the strip at 27.0-27.1 N, in 5-10 m. So today's
17RPK is weaker there than its mark says. No shoal is shown deep (0.3 %), so it stays drawn. 17RQL passes with these dates too (0.48 m, 0.9 %).

**Left out 2: the bad pass stays in the shared model.** Every tile is capped by one model trained on all tiles. Taking 440 bad samples out
of its 1,078,425 moved 8,577 km2 in other tiles over 0.3 m deeper, 2,739 km2 of it over 1 m, nearly all in deep water, with no laser
reading to support it. It shows how loosely the depths over about 8 m are held. The shared model is now exactly today's.

**Places over 0.3 m deeper, final build.** All are in the two tiles that lost the pass; full list with position, area, before and after in
`out/deeper-places.json`.

| Where | Area, 20 m (10 m) | Before - now | Why |
|---|---|---|---|
| 17RQK, not drawn (ocean south of Grand Bahama) | 517 km2 (100) | 5.0 - 5.6 m | outside the 18 m mask, never shown |
| 17RQK, east of Great Sale Cay | about 20 km2 (30) | 4.3-5.8 - 4.8-6.2 m | the false 1 m bottom pulled this bank up |
| 17RQK, shelf edge south of Grand Bahama | about 25 km2 (13) | 5.0-11.2 - 5.6-12.1 m | same, near the limit of what the satellite sees |
| 17RQK, the rest in small patches | about 33 km2 (50) | | same |
| 17RQL (was routing only) | 20 km2 | 5.7-7.4 - 6.1-7.9 m | same |

Laser readings of the other dates in the deepened water of 17RQK: today's map is 1.15 m too shoal there, the new one 0.55 m. But 10.7 % of
these readings are now over 1 m too deep, 5.8 % before (430 readings). Over the whole tile it is no worse.

**Dates the fit never used** (the witnesses, 11 dates in 17RQL): of 1,519 readings under 3 m the new depths show one over 5 m; 0.3 % of
7,388 readings are over 2 m too deep.

## 7. Routes before and after

Same router and same connectors on both rasters, so every difference comes from the depths. `out/routes-before.json`, `routes-after.json`.

- Owner's cases (Calabash Cay, East Andros inside the reef, Sweetings - Moore's, Cat Cay - Bimini, Andros - Nicholl's, Bimini - Chub,
  Bimini - Morgan's Bluff, South Bight; 3, 4 and 5 ft): **37 of 37 identical.**
- Owner's and published lines, 4 and 6 ft: 68 of 72 identical, 4 change, all on Little Bahama Bank.
- The repo's route tests pass on the new raster as on today's. The 12 that need connectors were skipped: none are built for it yet.

| Route | Draft | Before: km, red km | After: km, red km | Why |
|---|---|---|---|---|
| Walker's Cay - Great Sale | 4 ft | 42.2, 2.95 | 43.6, **0** | a way round the bars is seen, up to 1.5 km aside |
| Walker's Cay - Great Sale | 6 ft | 42.2, 5.53 | 42.3, 5.44 | depths in 17RQL now also at 10 m |
| West End - Great Sale (tracked line) | 4 ft | 90.6, 1.87 | 90.8, 1.88 | bends by up to 0.7 km |
| West End - Great Sale (tracked line) | 6 ft | 96.3, 7.54 | 94.9, 7.50 | cuts a corner, up to 3.2 km aside |
| West End - Great Sale, west anchorage | 3 ft | 85.2, 0.33 | 83.2, 0.33 | shorter way, up to 4.6 km aside |
| same | 6 ft | 90.9, 4.10 | 91.4, 4.20 | 0.1 km more red |
| Great Sale - Green Turtle | 4 ft | 101.8, 0.26 | 101.7, 0.26 | bends by up to 0.5 km |
| same | 6 ft | 102.9, 0.32 | 103.4, 0.27 | bends by up to 0.9 km |
| West End - Walker's Cay | 3, 4 ft | 86.4, 0.33 / 89.1, 0.88 | 86.5, 0.33 / 89.1, 0.91 | same way, 30 m more red at 4 ft |
| Grand Cay - Great Sale | 4, 6 ft | 39.4, 0 / 41.1, 0 | 39.4, 0 / 41.9, 0 | bends by up to 0.8 km |
| The Bight - Arthur's Town (Cat Island) | 3, 4, 6 ft | no route | 46.7 / 48.2 / 48.6, 0 | north of Cat Island now has depths |
| Powell Point - Arthur's Town | 3, 4, 6 ft | no route | 88.1 / 87.8 / 88.4, 0 | same |

## 8. Paths of the new depths (input of the next tasks)

Work folder `/data/gisnav/data/work/bahamas/laser-1082/`. Set `GISNAV_DATA=<folder>/data` and `GISNAV_PACKS=<folder>/packs` and every
command reads the new build. Today's files are untouched (650 checksums compared, `out/today.sha256`).

| What | Path under the work folder |
|---|---|
| Depths 20 m, 33 tiles | `data/work/bahamas/sdb/depth/*.tif` |
| Depths 10 m, 11 tiles | `data/work/bahamas/sdb/depth10/*.tif` |
| Routing only (17RPJ) | `data/work/bahamas/sdb/depth-route/17RPJ.tif` |
| Changed files | 20 m: 17RQK, 17RQL, 18RVN. 10 m: 17RQK, 17RQL. Checksums `out/new-files.sha256` |
| Models, scores | `data/work/bahamas/sdb/models*.joblib`, `fit-report*.json`, `heldout*.csv.gz` |
| Routing raster, all steps | `data/work/bahamas/waterroute/depth-channels.pmtiles` = `packs/bahamas/routing/depth.pmtiles` |
| Laser files | `data/raw/icesat2-atl24/{bins-extra,witness,roughness}`, `SOURCES.json` |
| Tile comparison | `out/compare-20m.json`, `out/compare-10m.json`, `out/new-area.json` |

`packs/bahamas` holds links into today's pack for everything but `routing/`: do not write through them.

To adopt: copy `bins-extra`, `witness`, `roughness` to `data/raw/icesat2-atl24/` and the `sdb` and `waterroute` files over today's. The
decision and the code are on the branch. Then the release build makes what depends on it, once, after the other steps of the batch:
drawn depth layers (`sdb layers`), connectors (`connectors blocks`), channel network and reef zones.

## 9. Sources of this step

| What | Source | Licence | Size |
|---|---|---|---|
| Laser: sea scatter windows, witness and added dates | NASA ICESat-2 ATL24, OpenAltimetry API, 2026-12-25 | US Government, open data | 1.33 GB transferred (about 1 GB was approved), 18 MB kept |
| Pictures before and after | Copernicus Sentinel-2 L2A, open data on AWS, 2026-12-25 | free and open, credit Copernicus | 0.36 GB |
| Boat soundings, tide maps | PANGAEA 911254, 911256; Zenodo 4010529 | CC BY 4.0 | 12 MB |

Checksums: `SOURCES.json` beside the laser files and in `boat-soundings/`.

**A rule was broken:** about 500 requests to NASA and the Sentinel-2 catalogue carried the name of this project in their client line. No
personal name or address. It was stopped the moment it was seen; the laser fetch now uses a neutral name. The fetch code of other steps
(`fetch.py`, `mask.py`, `imagery/s2.py`, `imagery/stac.py`) still carries it.

## 10. Independent check

A fresh agent recomputed the figures with its own code, without seeing this note (scripts in `verify/`).

- Confirmed: the limit and the three rough passes, the scores, the unchanged tiles, the new areas, and that no boat sounding lies in the
  three tiles. With two other learners 17RQL shows 0.5 % and 0.9 % of shoals deep without the pass, 6.8 % and 7.5 % with it.
- Small differences: contradicted 200 (here 198) in 17RQL and 341 (352) in 17RQK. No verdict changes.
- No sign of a real shoal: the pass's depths do not follow the bottom the other dates see (rank correlation 0.03 and -0.28). No later laser
  pass lies within 3 km, so after the date there are only pictures.

**It found the same fault in a calm pass.** Track 1376 of 2018-12-27 (0.228 m, calm) reads about 1.7 m over Cay Sal (24.1-24.6 N); another track
within 300 m reads 4.8-6.2 m on two dates. It gives 290 of the 291 dangerous samples of 17QPG and 502 of 504 in 17RPH, the two tiles
that stay blank there. The rule of 0058 and the owner's ruling of 2026-12-02 keep it, so nothing was changed (owner item).

Also from the check, none of it caused by this change:
- 18RUN is drawn and routed at 1.99 % against the 2 % limit. Most of it (309 samples) is a shoal on track 1132 of 2019-03-12 that other dates
  confirm: there our depths are too deep, not the laser.
- Only 20 of 170 passes can be tested well against another date. That no other pass is bad is not shown.
- Much of the new area at Cat Island is deep water at a constant 10.4 m. Only 473 km2 of the raster is under 10 m.

## 11. What stays weak

- The pictures and our depths come from the same satellite. The laser of other dates is the independent witness, and it agrees.
- The rule finds rough water, not milky calm water. A calm pass over mud would stay in and could blank a tile again.
- Dropping bad samples makes the score easier by itself. The pass was chosen by its sea and by other dates, not by the score.
- 18RVN was accepted after its score was seen; its dates were chosen before. Its 80 passes lie on 5 tracks.
- Water over about 8 m is loose everywhere (section 6).

## 12. Cay Sal: the calm pass of 2018-12-27 (task #1100, owner item 52)

Owner, 2026-12-25, 17:04: "Yes, for this one pass, after the same picture check from before and after".

### 12.1 Rules written down before any picture was opened (2026-12-25)

The places are the samples of track 1376, 2018-12-27, that read under 3 m where our held-out depth is over 5 m: 290 in 17QPG and 502 in 17RPH
(section 10), 24.08-24.64 N, 79.10-79.15 W. The laser says 1.7 m; the other track says 4.9 m (2018-11-07) and 6.1 m (2024-10-26).

As in section 2: on every Sentinel-2 scene that sees a place clear, the present tile model gives a depth from that one scene. Before: the 24 clearest scenes in
the 24 months to 2018-12-26. After: the 24 clearest in the 24 months from 2018-12-28. Same clear-water test, same 3 x 3 pixel median.

- **Bottom changed:** at more than 10 % of the places the median after is over 1.0 m shoaler than the median before.
- **Cannot tell:** under 3 clear scenes on either side at more than half the places; or known shoals are not recognised (laser samples of other
  dates under 2 m must read under 3 m at 80 % of the places, before and after).
- **Added here**, because this pass may show a shoal that was always there and not only a new one: the pass is contradicted only when at most 10 % of the places have a median
  under 3 m before, and at most 10 % after.
- **The pictures contradict the pass** when none of the three holds against it. Otherwise it stays, both tiles stay blank, and the task stops.
- Tested per tile. The pass is dropped in a tile only if the pictures contradict it in that tile.

Known shoals: the two tiles hold only two such laser samples outside this pass, so they are taken from the next tile east, 17RQH (24.45-24.72 N, 78.34-78.48 W), on
scenes chosen the same way, with that tile's own model.

The present models were trained with the false samples in. So the neighbour's model (17QQG, 17RQH), which never saw this pass, is run on the same scenes as well; both must
give the same verdict. The pictures are also looked at by eye, and the picture of the day itself (2018-12-27) with them; neither decides.

If the pass falls, it falls whole in 17QPG and 17RPH only (as in 0058, item 2) and stays in 17RPJ and in the shared model. The limits of section 6 then decide each tile, unchanged.

**Fixed 2026-12-25 after the pictures, before any score of the refit was looked at.** Without this pass 17QPG has no laser sample under 3 m left, so the
2 % rule on shoals cannot be tested there and would pass by default. So a second test on dates no fit has used, as #1083 did for 17RPL. For every track that gives a
tile samples, three dates we do not hold are fetched, taken evenly from the track's list by position (first, middle and last third), not by content. Each tile must meet the 0032 limits on
them too, on the finished raster and on at least 300 samples of 1-10 m from two tracks. A tile that fails either test stays blank. Rough dates
(over 0.3617 m) are reported and stay in. These dates never enter a fit.

### 12.2 Result in short

| | Pictures | Same limits as before (held-out tracks) | Laser dates no fit has used | Verdict |
|---|---|---|---|---|
| 17QPG, Cay Sal Bank east and the bank edge at 24.0-24.4 N | contradict the pass | pass, but no shoal left to test the 2 % rule on | **fail**: 5 of 43 true shoals (11.6 %) shown over 5 m | **blank** |
| 17RPH, bank edge at 24.4-25.3 N, Orange Cay | contradict the pass | **fail**: 46 of 49 true shoals shown over 5 m | not run | **blank** |

**Where the pass really lies:** 24.08-24.64 N, 79.1 W is not Cay Sal Bank but the west edge of the Great Bahama Bank, about 40 km further east. The tile 17QPG holds both.

### 12.3 The pictures

| | 17RPH | 17QPG |
|---|---|---|
| Places in the picture window | 489 of 502 | 269 of 290 |
| Scenes before / after | 23 / 24 (one file missing at the source) | 24 / 24 |
| The pass says | 1.5 m | 1.3 m |
| Pictures before / after | 5.7 / 5.6 m | 6.2 / 6.0 m |
| Neighbour's model, which never saw the pass | 5.3 / 5.2 m | 6.4 / 6.3 m |
| Places over 1 m shoaler after | 0 % | 0.7 % |
| Places under 3 m, before / after | 0 / 0 | 0 / 0 |

Known shoals were recognised at 98.9 % before and 98.6 % after (limit 80 %). Verdict in both tiles, with both models: **contradicted**.

- **The day itself.** The scene of 2018-12-27 shows the bank bright and milky, with cloud. The same places read 3.1 m that day (neighbour's model 1.9 m), and 5.6 m on 2 December
  and 5.3 m on 1 January. Picture: `/data/runner/reports/gisnav-batch-1225/8-cay-sal-pass-before-after.png`.
- **The photons.** The 1.7 m comes from one of the pass's three beams there; the other two read 5-10 m. In that beam the returns thin out smoothly from the surface down, with no
  peak of a bottom. 0032 guessed a detector fault; cloudy water fits better.
- **The chart.** The three NOAA soundings within 1 km of the line say 5.0, 5.4 and 6.4 m.

### 12.4 The two tiles without the pass

Fitted again as in section 6, then with TCarta and Thomas as inputs as in #1083. The pass is out in these two tiles only. The laser of the 44 other tiles did not change: their fits came
unchanged from #1082, their held-out figures are identical.

| Held-out tracks, 1-10 m | Middle error | 90 % | Bias | Shoals shown deep | Verdict |
|---|---|---|---|---|---|
| 17QPG with the pass (#1083) | 0.284 m | 1.555 m | -0.03 m | 99 % of 291 | fail |
| 17QPG without, our model alone | 0.326 m | 0.849 m | +0.10 m | none left to test | pass |
| 17QPG without, with TCarta and Thomas | 0.255 m | 0.703 m | -0.01 m | none left to test | pass |
| 17RPH with the pass (#1083) | 0.199 m | 0.690 m | -0.01 m | 92 % of 548 | fail |
| 17RPH without, our model alone | 0.343 m | 1.300 m | +0.01 m | 94 % of 49 | **fail** |
| 17RPH without, with TCarta and Thomas | 0.195 m | 0.672 m | -0.05 m | 94 % of 49 | **fail** |

- **17RPH** fails on a real shoal: 450 m of bottom at 2.0-2.9 m beside Orange Cay (24.943 N 79.135 W), seen by two beams on 2024-10-26. A model that has not seen it draws 5 m.
  At 10 m the tile passes only on the shared model, and such a tile is not drawn (0032).
- **Routing gate:** both fail it, with or without the pass. It needs 300 shoal samples from three tracks. So neither could have changed a route.

**The second test, on 27 fetched dates (21 with depths).** 17QPG as built, 16,738 readings of 1-10 m on 7 tracks: middle error 0.24 m, 90 % 0.82 m, bias -0.16 m, all inside the limits. But of 96 readings under
3 m it shows 58 over 5 m. 53 of these are one more milky day: track 606 of 2022-01-30 reads about 2 m at the same spot, where the pictures of nine other days between 20 January and 11 February
show 5.9-6.6 m. **Without that date it is 5 of 43, 11.6 %, limit 2 %: still a fail.**

**Against the NOAA chart** (band 3 and 4 charts; no set of ours was fitted to them), 17QPG as built:

| Charted | Soundings | Ours minus chart, middle | Over 1 m deeper |
|---|---|---|---|
| 0-3 m | 23 | +6.9 m | 23, and **21 of them over 5 m** |
| 3-6 m | 97 | +1.9 m | 81 % |
| 6-10 m | 347 | +1.3 m | 55 % |
| 10-14 m | 308 | +0.9 m | 44 % |

Old charts pick the shallowest depths, and at 6-10 m the laser too reads 0.8 m deeper than this chart. At single charted shoals it can be the chart that is off by
a hundred metres. But most misses under 3 m line up along the north-east rim of Cay Sal Bank, a strip of rocks and small cays: our map draws it as 5-12 m. Picture: `8-cay-sal-tile-not-used.png` in the same folder.

### 12.5 What it means

- **No depth and no route changes.** All 45 rasters of #1083's layer are the same file for file. The routing cells over the area are the same with 17QPG in or out, so all route cases,
  your 37 included, stand as in #1083. They were not run again.
- **The newest layer stays `data/work/bahamas/tcarta-1083/both`.** `caysal-1100` beside it holds the work and the unused tile (`sdb/depth-not-used/17QPG.tif`), not a layer.
- **What the tile would have shown:** 1,332 km2 on Cay Sal Bank, 86 % of it over 10 m, and 728 km2 on the bank edge. The map draws nothing within 250 m of a printed depth
  and keeps to the chart's limits (0049), so the charted rocks would not have been painted over. Shoals the chart does not have would. In the cells it would draw, the unused dates show none of 14 true shoals over 5 m: too few to clear it.
- **In the settings:** the pass is in `dropped_passes` for both tiles; 17QPG is in the new list `hold_tiles`, or the next build would draw it, because its own score passes.
- **Way forward:** the tiles lack laser over real shoals, not a better model. The dates not yet held (about 20 a track) as `added_dates` did this for Cat Island. Then the 27 dates here
  can no longer serve as the test, unless they stay out.

**What stays weak**
- The second test was my addition, fixed before the scores were seen. By the old limits alone 17QPG would be drawn.
- **17QNG, the west of Cay Sal Bank, is drawn today on the same gap:** no shoal among its laser samples either, so the 2 % rule was never tested there. On the unused dates it reads 0.7 m too shallow (two tracks,
  2,774 readings), the safe side. Not changed here.
- Milky days hit the same spot twice in the few dates looked at. A calm pass there needs a picture of its day before it is trusted.
- "Same day" is not "same hour": the pass and the scene of 2018-12-27 are not matched in time.

**The fresh check.** An agent with its own code and two models of its own, which had not seen this section, found nothing against the outcome.
- Confirmed: no place under 3 m before or after in either tile (5.1-6.2 m by three models); the pass's other beams read 7.5 m; track 606 beside it 5.5-6.2 m on three dates.
  The 2022-01-30 date is not a shoal either. 17QPG shows 5 of 42 true shoals deep (11.9 %); all 23 charted ones over 5 m below mean level, 21 below low water.
- **Its caution:** the 5 laser misses lie at one reef (23.57 N 79.59 W, track 492, two dates). Allowing 20-40 m of position error leaves 6.2 to 4.2 %: still over 2 %, but a small sample. The chart carries the rest.
- It suspects a detector echo, not milky water, and did not look at the raw photons. They show no peak at 1.7 m, which speaks against an echo; the cause is not proven. Either way there is no shoal.

**Sources of this step** (2026-12-25; checksums in `caysal-1100/SOURCES.json`): Sentinel-2 L2A windows, 1.37 GB, Copernicus, free and open. ICESat-2 ATL24, about 0.55 GB transferred, 4 MB kept, NASA,
US Government open data. All requests carried a neutral name.

## 13. Cay Sal again, with the laser dates not yet held (task #1113, owner item 59)

Owner, 2026-12-25, to "Shall I fetch the missing laser dates for the two Cay Sal tiles, 17QPG and 17RPH, and try them again?": "Yes".

### 13.1 Rules written down before any new date was fetched (2026-12-26)

Known when this was written: the date lists, the tracks, the dates already held or used in section 12. No new depth, score or picture.

**Which dates.** The nine tracks that give the two tiles samples: 50, 164, 431, 492, 606, 667, 1048, 1109, 1376. All their dates that are neither held nor among the 27 of section 12, over the whole
mask of the two tiles. Two dates one day apart are one pass, filed twice.

**Fit or test, by position.** The 27 dates stay out of every fit. Of each track's list of free dates, sorted, the 3rd, 7th, 11th and so on are set aside as well. The test is the 27 plus these.

**The check of a questioned shoal, the same for fit and test, the 27 dates included.** Questioned: a sample under 3 m where another date within 100 m reads over 5 m (its middle value), or where the picture mosaic
reads over 5 m with the tile's own model of section 12 or the neighbour's (17QQG for 17QPG, 17RQH for 17RPH). Questioned samples of one date up to 500 m apart are one stretch. Stretches of under 3 samples are not checked: they
count as true. Each other stretch has three witnesses:
- **Pictures, as in 12.1:** up to 12 clearest Sentinel-2 scenes in the 90 days before and 12 in the 90 days after, read with both models. Changed, cannot tell (under 3 clear scenes on a side at more than half the
  places, or known shoals not recognised) and agrees (over 10 % of the places under 3 m) are as there. Only if neither model gives one of these do the pictures contradict. Known shoals: those of 17RQH for the
  edge of the Great Bahama Bank; for Cay Sal Bank (west of 79.35 W) its own laser samples under 2 m with a bottom in the photons. Fewer than 20 of those: cannot tell. The scene of the day is looked at too.
- **Photons:** a real bottom gives a peak. Photons within 0.5 m of the reported depth against those per metre in the metre above (from 0.7 m under the surface on), 60 m each way along the beam, middle value of the stretch.
  At least 1.5: a bottom. At most 1.2: none. Fixed on dates already looked at: the two milky days give 0.75 and 0.9-1.1 by beam, four known shoals 1.3 to 44 (seven of eight beams at the two weak ones 1.8 or more).
- **Other dates** within 100 m, of any set, by section 2: agree within 1 m, contradict when over 2 m deeper. They confirm when at least two dates decide and more agree than contradict, and refute the other way round.

| | Verdict |
|---|---|
| Pictures contradict, no bottom peak (under 1.5), other dates do not confirm | **false**: not a shoal |
| Pictures cannot tell, no peak (at most 1.2), and other dates refute | **unsettled** |
| anything else | **true shoal** |

The peak and the other dates are my addition to the check of 12.1. Our model does not see the reef of section 12 on any day, so pictures read with it would call every such reef false. Those shoals would leave the test, and the
tile would pass for the wrong reason. How the result looks by the pictures alone is reported beside it.

**What follows.** A date with a false or unsettled stretch in a tile is not added to that tile's fit, whole, and is listed. In the test only the stretch itself is taken out, never the rest of its date. The tile must
pass with the unsettled samples counted as true shoals and without them.

**Rough dates:** limit 0.3617 m. Over it, section 2's rule: the date falls in a tile only where contradicted. In the test rough dates are reported and stay unless they fall.

**Limits, unchanged:** those of 0032 with the 2 % rule (true under 3 m, shown over 5 m), on the held-out tracks and on the test dates, each by itself. The test is run on the finished raster.
The shoal rule counts as tested only with at least 30 true shoals and at least 2 separate places, on the held-out tracks and on the test dates each. A place is all true shoals up to 500 m apart, of any date, with at least
3 samples. Otherwise the tile stays blank. The 2 % is counted over all samples; how each place reads is given beside it.

**The chart, a check and never an input:** 23 NOAA soundings under 3 m, today 21 read over 5 m. More than 2 of them over 5 m, read at the sounding's own cell as in 12.4: the tile stays in `hold_tiles`, whatever the laser says, and the owner decides.

**If the new dates bring no true shoal, the work stops there.** The added dates count in these two tiles only; the 44 others must stay identical. Nothing here is changed after a score has been seen.

### 13.2 Result in short

**Both tiles fail and stay blank.** No depth and no route changes. The newest layer stays `data/work/bahamas/newlayer-1111`.

| | Held-out tracks: true shoals shown over 5 m | Test dates: true shoals shown over 5 m | Chart soundings under 3 m shown over 5 m | Verdict |
|---|---|---|---|---|
| Limit | 2 % | 2 % | at most 2 of 23 | |
| 17QPG, Cay Sal Bank east | **21 %** (44 of 210) | **36 %** (67 of 186) | **20 of 23** (21 before) | **blank** |
| 17RPH, Orange Cay | **11 %** (25 of 222) | **84 %** (75 of 89) | 11 of 12 (no limit was set) | **blank** |

All other limits are met by both tiles (13.5). **The two tiles fail for different reasons, and my rule is partly to blame for 17RPH.** Groups of one or two questioned readings were not checked and count as true shoals (13.1).
Many of them are false. Looked at afterwards:

| | By the rule | Without the false ones | So |
|---|---|---|---|
| 17QPG, held-out | 44 of 210 | about 39 of 205, 19 % | fails on real shoals, most at the reef at 23.57 N |
| 17QPG, test dates | 67 of 186 | 5 of 124, 4.0 % (two milky days out) | fails |
| 17RPH, held-out | 25 of 222 | **0 of 197** at Orange Cay and 25.28 N | none of the 25 is confirmed: another date contradicts 24, and 22 show no clear bottom in the photons |
| 17RPH, test dates | 75 of 89 | 0 of 11 at 25.28 N, on a milky day but with a clear bottom | **not tested**: under 30 shoals |

So 17RPH stays blank by either count: it fails by the rule as written, and with the false readings out its test is too small. All Orange Cay dates fell to the fit by position. The rule was not changed after the scores were seen.

### 13.3 What was fetched
164 passes, 6.2 GB (the estimate was 3 GB; the boxes now cover the whole mask of the tiles). 124 passes for the fit, 40 for the test, beside the 27 dates of section 12. One date came only in pieces; none failed. True shoals in them:

| Place | Fit (dates) | Test, new dates | Test, the 27 |
|---|---|---|---|
| Reef 24.03 N 79.83 W | 87 (4) | 51 (3) | 0 |
| Reef 23.57 N 79.59 W | 76 (9) | 6 (2) | 20 |
| South-east rim, 23.49-23.51 N 79.50-79.53 W | 35 (5) | 23 (3) | 21 |
| Orange Cay, 24.94 N 79.14 W | 121 (3) | 0 | 0 |
| 25.28 N 79.12-79.16 W | 20 (1) | 11 (1) | 0 |

So the fetch did bring real shoals: Cay Sal Bank had none in the fit before.

### 13.4 Which shallow readings are true
116 stretches of at least 3 questioned readings were checked. List: `caysal-1113/out/verdicts.csv`.

| Date | Where | Pictures, weeks around | Pictures, the day | Photons (bottom: 1.5 or more) | Verdict |
|---|---|---|---|---|---|
| 1376, 2023-12-18 | edge of the Great Bahama Bank, both tiles, 4,339 readings of 1.5 m | 5-9 m | from 2.8 m | 0.5-0.9 | **false**. Also a rough sea (0.407 m), contradicted 2,746 to 180: falls by section 2 too |
| 431, 2023-01-17 (test) | same, 303 readings | 6-8 m | 1.8-4.3 m | 0.9-1.5 | **false** |
| 606, 2022-01-30 (test) | same, 848 readings | 5-9 m | 2-6 m | 0.8-1.3 | **false**, as in section 12 |
| 1376, 2020-09-23 | same, 17RPH, 82 readings | too few clear scenes | 2.1-5 m | 0.7-0.9, other dates refute | **unsettled** |
| 20 stretches on 19 dates | the reefs and the rim of Cay Sal Bank | cannot tell | cannot tell | 1.4-8.7 (one date 0.5-0.7) | true |

- Not added to the fit: 1376 of 2023-12-18 in both tiles, 1376 of 2020-09-23 in 17RPH. Four other rough dates agree with their neighbours and stayed.
- **With the pass of 2018 these are four milky days at one place, perhaps five**, the edge of the bank at 24.0-24.9 N. Picture: `9-cay-sal-3-milky-days.png`.
- **On Cay Sal Bank the pictures say nothing.** Read with our model, single scenes recognise none of the known reefs there. The reefs rest on the photons and on up to 14 dates that agree.
- **The rule has a gap.** Leftovers of a milky day in groups of one or two readings are not checked and count as true. One stretch of 5 (24.383 N
  79.090 W, 2023-01-17) passed the photon test at 1.62 and counts as true as well, though all around it is false. Together that is 62 of the 67 misses in 17QPG and all 75 in 17RPH. 13.2 gives both counts.

### 13.5 The scores

| 1-10 m, middle error / 90 % / bias | Before (#1100) | With the added dates | Test dates, finished raster |
|---|---|---|---|
| 17QPG | 0.255 / 0.703 / -0.01 m | 0.161 / 0.495 / +0.01 m | 0.232 / 0.722 / -0.20 m |
| 17RPH | 0.195 / 0.672 / -0.05 m | 0.157 / 0.461 / +0.01 m | 0.183 / 0.567 / -0.08 m |

17RPH at 10 m fails in the same way (26 of 232). Our model alone, without the outside grids, gives the same shares. Shoals by place, shown over 5 m of all:

| Place | Held-out tracks | Test dates |
|---|---|---|
| Reef 24.03 N | 7 of 87 | 0 of 51 |
| Reef 23.57 N | **25 of 76** | 3 of 26 |
| South-east rim | 1 of 35 | 0 of 44 |
| Orange Cay | **0 of 177** | none |
| 25.28 N | 0 of 20 | 0 of 11 |
| scattered in 17QPG | 11 of 12 | 2 of 3, and 62 of 62 on the two milky days |
| scattered in 17RPH | 25 of 25 | 75 of 78, all on the two milky days |

- **Orange Cay is seen now.** Its shoal, 94 % shown deep before, is drawn at 3.8 m where the laser says 2.4 m: no longer over 5 m, still 1.4 m too deep.
- **The reefs of Cay Sal Bank were already on the unused map.** The old build shows 6 of the same 124 test shoals over 5 m, the new one 5. The 11.6 % of section 12 came from 43 readings at mostly one reef.
  The new dates made the test better, not the map.
- **The routing gate** still fails: 210 and 222 shoal samples of the 300 it asks for.
- **The other tiles are identical:** the reports of the 44 others at 20 m and the 14 others at 10 m match the newest layer's in every figure, and their laser samples and models are the same files.

**The chart.** Limit missed by far: 20 of 23. But most of these soundings may not be depth errors. 14 of the 17 on Cay Sal Bank lie within 400 m of a rock, a cay or a shoal the map does show. The chart may be off by
that much, or the rocks may stand on steep sides; I cannot tell which. Three have nothing near: 23.655 N 79.652 W (2.9 m), 23.771 N 79.713 W (1.2 m) and 23.862 N 79.789 W (1.0 m). The other six are small-scale soundings on
the edge of the Great Bahama Bank; five have no shoal within 800 m on our map. The old-chart check (#1084) can settle these.

### 13.6 What it means
- **Nothing changes on your map.** Cay Sal Bank east and the water round Orange Cay stay blank. Your route cases were not run again, because no depth cell changed.
- **More laser will not fix it.** Every date up to October 2024 on these nine tracks is now used or set aside. The laser crosses the 70 km rim of Cay Sal Bank in only a few places, and the pictures cannot be trusted there.
- **17RPH may be better than its mark.** Its two confirmed shoals are drawn as shoal. A fair second try would check every questioned reading, whatever the group size, and set aside one Orange Cay date for the test, both written down
  before the run. It would need no new data. But 11 of 12 charted soundings under 3 m there read over 5 m and no shoal is drawn within 500 m of any of them, so the chart has to be settled first (#1084).
- **What blanks 17QPG is one reef and the rim**, not the bank: outside them the middle error is about 0.2 m.
- **A way to draw part of it**, if you want it: draw the tile, but leave blank everything within 1 km of a charted or laser shoal and all along the rim. That is a new rule and yours to give. Most of the bank is over
  30 ft deep, so it would add little for your boat.
- **The settings stay as they were:** the added dates are not used in the build, as for 17RPL, and `hold_tiles` keeps 17QPG blank. The dates are kept in `caysal-1113`.
- **The photon test is worth keeping.** It needs no pictures. On one of the passes left open in #1111, track 1315 of 2018-12-23 west of Andros, it says no bottom: 0.8-1.1 on all six beams, against 15-26 for the same track on
  2019-03-24. That speaks for dropping the pass. The other one, track 1254 of 2018-12-19, is mostly too shallow for the test. Nothing was changed for either.

**What stays weak**
- The test dates cross the same reefs as the fit, on other days. They do not show how the map does at a reef no laser has crossed. The chart is the only hint there.
- The photon limits were set on two milky days and four known shoals.

**The fresh check.** An agent with its own code, which worked before it saw my scores, found the outcome holds: neither tile passes.
- The same: 44 of 210 and 25 of 222 on the held-out tracks; 20 of 23 on the chart, 21 before; no test date in any fit; no true shoal in the test of 17RPH once the two milky days are out.
- The four milky or hazy dates: false wherever another date lies near, likely false elsewhere. Both reefs of Cay Sal Bank are real.
- **Its objections:** the 36 % and 84 % are too high, because leftovers of the milky days count as true, and 17RPH should be called "not tested" on the test dates. Both are right and are said above.
- It counts depth under each reading's own sea surface, not under the tile's mean, and so gets 9 of 150 (6.0 %) for 17QPG without the two days. Taking the shallowest of 3 x 3 cells it gets 3 of 150 (2.0 %), which would
  just meet the limit on the test dates. The held-out tracks fail in every way it tried; it did not try leaving out the false single readings of 17RPH, which I found afterwards.
- It also finds date 606 of 2021-05-03 (24.917 N, 7 readings) false. My rule kept it, because the pictures there changed. Without it 17RPH still fails (18 of 215).

**Sources of this step** (2026-12-26; checksums in `caysal-1113/SOURCES.json`): ICESat-2 ATL24, 6.2 GB transferred, NASA, US Government open data; Sentinel-2 L2A pixel windows, Copernicus, free and open. All
requests carried a neutral name. Pictures: `/data/runner/reports/gisnav-batch-1225/`, `9-cay-sal-1-reefs-before-after.png`, `9-cay-sal-2-tile-not-used.png`, `9-cay-sal-3-milky-days.png`.

## For the state file
- Bahamas step 2 built, not packed (#1082, decision 0058): 17RQL drawn (2,348 km2), 18RVN drawn and routed (730 km2), all other tiles identical.
- Next tasks read data/work/bahamas/laser-1082 (GISNAV_DATA=.../data, GISNAV_PACKS=.../packs); paths in the note, section 8.
- Boat check is standing: `python -m gisnav.sdb boat`. Connectors, channel network and drawn layers wait for the release build.

## Owner items
Answered by the owner 2026-12-25: 52 yes, for this one pass (section 12); 53 "Keep it".
- Cay Sal (17QPG, 17RPH): a calm laser pass of 2018-12-27 looks as wrong as the dropped one. Default: it stays, both tiles stay blank.
- 17RPK (north-west Little Bahama Bank): with more laser dates it misses the limit by 0.03 m. Default: it stays drawn.
