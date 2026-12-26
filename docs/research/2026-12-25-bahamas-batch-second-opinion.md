# Bahamas batch, step 3: the 30 m set as a second opinion, and the check of the whole batch

Date: 2026-12-26. Task #1085. Built and tested only: no pack, no release. Plan: 2026-12-25-bahamas-sources-review.md, section 4. Newest layer: `newlayer-1111`. Work folder: `data/work/bahamas/secondop-1085`.

## 1. The owner's page

**The new Bahamas depths are clearly better than those in the released pack 0.1.26, but they are not ready to release.** Some small places still open where the laser says too shallow. Nothing is packed or released.

### What changed for you
- **Depths**: our model now also learns from two outside depth sets. Bimini to Great Isaac, 2,348 km2 north of Little Bahama Bank and Cat Island are drawn for the first time.
- **799 small places are held shallow** because the laser contradicts the new depths there (3.9 km2), your nine places among them.
- **New: a yellow tint where an old or new chart contradicts our depths.** Tap it for the reason. Routes there show yellow dashes, and the route panel says how far they run.
  - *North Exuma bank*, 729 km2: "Coral heads, not all shown, go by eye".
  - *West of Cay Sal Bank*, 11 km2: "Charted shoals our depths miss".
  - The legend says that water without the tint is not checked. The tint shows with "Inferred features" on; the dashes and the panel line show always.
- **Tide** on the inner bank north-west of Andros: error 0.07-0.08 m, was 0.34-0.48 m.
- **More on the map**: 155 lights, 27 beacons and buoys, deep contours, 467 unverified rocks from a military map.

### Errors before and after
Laser depths kept out of the fit. "Before" is the layer after step 2, on the same tiles as the released one.

| Water depth | 9 of 10 depths are within, before | after | Over 1 m too deep, before | after |
|---|---|---|---|---|
| 0-5 m | 0.63 m | **0.56 m** | 1.57 % | **1.05 %** |
| 1-10 m | 0.84 m | **0.60 m** | 1.83 % | **0.93 %** |

| Routes, 37 cases at 3, 4 and 5 ft | Released pack | New |
|---|---|---|
| Found | 37 | **37** |
| Red | 70.9 km | **70.5 km** |
| Length | 2,160 km | 2,165 km |

### Pictures
In `/data/runner/reports/gisnav-batch-1225/`:
- `11-warnings-1` to `-4`: the new warnings, before and after.
- `9-nine-places-closed-1` and `-2`; `2-little-bahama-bank-before-after`; `3-cat-island-before-after`.
- `1-tide`, `4-lights`, `5-deep-contours` and `7-rocks`, each with a before and an after.

### What failed or was left out
- **The 30 m set as a second opinion failed its test and is switched off.** It was to find half of the depths that are over 1 m too deep. It finds 10 to 18 %, because our new depths already learned from it.
- **Cay Sal Bank east, Orange Cay and the north-west corner of Little Bahama Bank stay blank.** Their depths failed on real or untested shoals.
- **South Eleuthera and Cat Island** could not be checked with old charts. They carry no tint, and that does not mean they are fine.
- **The TCarta source line** is not written. It waits for your lawyer, and so does any release.

### Defaults taken for you, which you can reverse
- North Exuma gets the coral-head warning (item 67). On the way from Highborne Cay to Warderick Wells 36 of 45 km are now dashed yellow.
- West of Cay Sal Bank stays drawn, with the warning (items 60 and 66). There the chart decides the routes and knows the shoals, so the warning is on the map only.
- Cat Island is drawn and used for routes. The plan wanted it drawn only, for lack of shoals to test. Since step 2 there are 4,318 test readings and it passes.

### Your question: build and release the pack?
**Not yet.** The release rule says that no place may open where the laser says too shallow. My last check of the finished routing file found places that do:

| Places that open to a 5 ft boat, but not in the released pack | How many | Area |
|---|---|---|
| Small patches, most on Little Bahama Bank. The laser reads 1.9 to 5.0 ft | 41 | 0.05 km2 |
| One place off Bimini (25.752 N 79.276 W): the map says 18 ft, five laser readings say 1.3 ft | 1 | 0.19 km2 |
| West of Andros, left open on purpose: one laser pass says 3-4 ft, but it probably did not see the bottom (items 61 and 65) | 13 | 0.46 km2, part of it newly open |

- None of the routes we test comes within 50 m of any of them.
- Most of the 41 are water that went from just under to just over the limit for a 5 ft boat, by about 4 inches.
- **Recommended: close the 41 and the Bimini place in one more step, then build.** Your lawyer's answer is needed before a release anyway, so this should cost no time.
- For the 13 west of Andros I recommend not counting that one pass.

**IMPROVEMENT: NO**, for this one condition. All others are met; the TCarta wording is open. (Since then settled: YES, 2026-12-26, see 2026-12-26-bahamas-fixes.md section 1.)

## 2. Rules written down before the runs that count

Known when this was written: the notes of the earlier steps, and one pilot on half of the laser tracks (picked by a hash of the track number; laser depths no fit had seen; single points, no map).

**What the pilot showed.** The newest layer has learned from the 30 m Thomas set. So the set has little left to object to. At 3-10 m, 848,587 points, 0.83 % of them over 1 m too deep:

| Warning where | Tints, % of points | Catches of the points over 1 m too deep | Of those tinted, over 1 m too deep |
|---|---|---|---|
| A. the newest depth is over 1 m deeper than Thomas | 0.19 | 11 % | 49 % |
| B. our model without the outside sets is over 1 m deeper than Thomas | 1.36 | 12 % | 7 % |
| A at 0.5 m instead of 1 m | 0.54 | 18 % | 28 % |

**Definition.** A, as the order says ("on the newest depths", "over 1 m shallower"). Decision 0059 asked for B, so that the comparison does not go blind; B is scored beside it, and is no better. Thomas is moved to our
low water with one number per tile, the middle difference to the laser at 1-10 m. Depths under 12 m only.

**Tests of the Thomas warning, all from the plan, none changed:**
1. it covers at most 3 % of the routed water;
2. it catches at least half of the held-out points between 3 and 10 m that are over 1 m too deep on the shipped depths. Counted on the other half of the tracks, and on all tracks with the finished rasters;
3. `OWNER_CASES` and Calabash Cay pass unchanged at 3 and 4 ft; any other lost route stops the step;
4. no depth changes.

**If test 2 fails** (the pilot says it will), the Thomas warning is reported as failed and left out. It is not rescued with another threshold. The code for it stays, off.

**The old-chart warning is judged by itself.** It does not come from Thomas, so test 2 says nothing about it. It must pass 1, 3 and 4. Where it goes, fixed here:
- north Exuma bank: the uncertain water of #1084 inside its box (verdict "contradicted"), and a circle of 841 m round each of the seven places;
- west of Cay Sal (17QNG): 1 km round each of the 35 charted shoals under 3 m that our layer shows over 5 m deep.
- Only on water where we draw our own depth, and never within 100 m of one of the owner's lines.

**Cat Island.** The plan wanted 18RVN drawn as inferred and not routed, because only 65 to 135 shoal samples were there to test it. Since #1082 it has 4,318, over the 300 that 0032 asks for, and passes both limits. So it stays as #1082 and
#1111 built it: inferred, drawn and routed.

**Whole batch.** The IMPROVEMENT rule is the conductor's of 2026-12-25, against the released pack 0.1.26, and is not restated or changed here.

**Clarified before the first build, not after a result.** "The owner's lines" are the features with ids `own-`, `obs-` and `ais-` in the channel list. Lines taken from guides (`rt-`) and lines we drew (`cut-`) keep the warning: a clear lane through
marked water would look checked.

## 3. The 30 m set as a second opinion: failed, off

**Where it disagrees with the newest layer.** 582 km2 of our drawn water under 12 m is over 1 m deeper than Thomas (patches under 0.35 ha dropped). The 1,420 km2 of #1078 belonged to the old layer.

| Test | Limit | Result | |
|---|---|---|---|
| 1. Share of the routed satellite water (92,776 km2) | at most 3 % | 0.82 % | pass |
| 2. Finds of the held-out points at 3-10 m over 1 m too deep, other half of the tracks (665,945 points) | at least 50 % | **18 %** (26 % where Thomas has data) | **fail** |
| 2. The same with the finished map, all tracks (1,514,532 points, 0.89 % of them too deep) | at least 50 % | **10 %** | **fail** |
| 3. Lost routes | none | not run: the step is out | |
| 4. Depths changed | none | none | pass |

- Of the points in the finished tint 34 % are over 1 m too deep. So the tint is right far more often than chance, but it misses nine of ten.
- The comparison with our model as it was before (definition B, as decision 0059 asked) finds 20 % on the other half, tints 1.9 % and is right in 10 %.
- The code stays, off: `rules.sdb.second_opinion: false`. No threshold was tuned after the test.

## 4. The old-chart warnings: passed, on

| Test | Limit | Result |
|---|---|---|
| 1. Share of the routed satellite water | at most 3 % | 0.80 % (743 km2 in the router's 35 m cells) |
| 3. Owner cases, Calabash Cay, any lost route | unchanged, none | 133 cases with the warnings on and off: the same ones found, the same red. No owner case moves, but none of them crosses marked water either |
| 4. Depths changed | none | the routing raster is byte for byte #1111's (sha256 `3b8ff0f3...`) |

- The caution hardly steers: from Highborne Cay to Warderick Wells marked water is all round. Its use is the dashes and the reason.
- The nearest of the owner's lines is 65 km from marked water, so the 100 m rule has had nothing to do yet.
- Ten line cases in the Exumas shift a little (by 8 to 395 m, length by at most 34 m) to stay out of marked water where that is cheap.
- Laser readings kept out of the fit say the marked Exuma water deserves it: 6 % of the points there are over 1 m too deep, 0.9 % overall.
- The bank side of the north Exumas reads 4-6 ft deeper than in the released pack. 26,000 laser readings of six passes support it: middle error 0.30 m, was 0.72 m, none over 1 m too deep. That is the general level. A laser track does not see each coral head.
- West of Cay Sal Bank only 11 of the 62 km2 are tinted. Within 250 m of a charted figure the chart is drawn and not our depth. So no tint lies on the 35 shoals themselves (nearest 283 m). The router uses the chart there and already knows
  them; its caution counts only on satellite depths and does nothing here.
- Built from `curated/bahamas-depth-warnings.geojson` by `python -m gisnav.depthwarn build`, 1.5 minutes. Decision 0061.

## 5. The whole batch against the released pack

| Condition (conductor, 2026-12-25) | Result | |
|---|---|---|
| Held-out laser: 9-of-10 error and share over 1 m too deep both lower at 1-10 m, neither worse at 0-5 m | .84 to .60 m and 1.83 to .93 %; .63 to .56 m and 1.57 to 1.05 % | met |
| Every owner case works at 3, 4 and 5 ft, red not up by more than 8 m | 37 of 37; no case over 8 m; 70.9 to 70.5 km in all | met |
| Boat soundings no worse than the baseline | "no worse" at Andros and Glass Window, run again | met |
| None of the nine places, and no newly found place, open where the laser says too shallow | the nine are closed; **42 other patches of 400 m2 and more open to a 5 ft boat**, and the 13 west of Andros | **not met** |
| TCarta and Thomas in the source list and the credits | Thomas is in the map credit; the wording for TCarta waits for the lawyer | OPEN |
| Tests pass | section 6 | met |

**The released raster and the new one at the same laser readings**, my own code, 1.84 million readings on satellite cells of both. Both layers were fitted on laser like this, so it is a check of the finished files, not a held-out test.
Middle error / 9 of 10 within (m) / over 1 m too deep (%):

| Depth | Released | New |
|---|---|---|
| 0-5 m | .20 / .65 / .82 | .15 / .55 / .46 |
| 1-10 m | .28 / .95 / .78 | .18 / .66 / .44 |
| 0-5 m, 2022 on | .21 / .73 / .75 | .16 / .64 / .38 |
| 1-10 m, 2022 on | .31 / 1.04 / .72 | .20 / .74 / .35 |

**Hard bottom.** The owner cases run 14.6 km over coral or rock, 12.4 km before (#1111 has the cases).

**Not better in every tile** (held-out laser, 9 of 10 within / over 1 m too deep, before and after):
- 18QXL, 1-10 m: 1.39 to 1.44 m, 6.1 to 11.8 % (only 1,123 readings).
- 18QVM, 1-10 m: 0.66 to 0.74 m, 1.0 to 0.8 %.
- 18RVN (Cat Island), 0-5 m: 0.65 to 0.72 m, 2.7 to 2.2 %. 17RQL, 0-5 m: 0.82 to 0.81 m, 2.9 to 3.1 %.

**Other route sets.** Guide and tracked lines at 4 and 6 ft: 71 of 72 found, 69 before. Bank crossings: 17 of 24, 11 before. More red than before, none of them owner cases at 3-5 ft:
- Bimini to Chub Cay at 6 ft, 1.6 km for 0.3;
- two branches of the owner's South Bight lines at 6 ft, 0.12 and 0.15 km more;
- West End to Walker's Cay at 4 ft and three others, under 0.06 km each.

**Places that open over shallow laser: how they were found.** An independent agent with its own code saw a few near misses on the finished file. I then scanned all of it (`tools/openscan.py`, list in `out/openscan.csv`) with #1111's closing rule:
a connected patch that is newly open against the released pack, at least five laser readings within 60 m, their middle shallower than the boat. #1111 ran that rule on the single depth tiles. Why the finished file shows more was not looked into.

| Boat | Patches | of 400 m2 and more | Area of those, km2 |
|---|---|---|---|
| 3 ft | 4 | 0 | 0 |
| 4 ft | 24 | 10 | 0.014 |
| 5 ft | 61 | 41 | 0.052 |
| 6 ft | 79 | 62 | 0.101 |

- The table leaves out the water west of Andros and the place off Bimini, which also opens to 3 and 4 ft.
- At 5 ft 55 of the 61 rest on a single laser pass. In 10 the laser is more than 1 ft under the draft.
- The ones to look at first are at 26.633-26.636 N 78.656 W: about 7,000 m2 open to a 4 ft boat where the laser reads 2.3 ft (track 1315 of 2018-12-23, five readings). That pass is wrong west of Andros, but nothing shows it wrong here.
- The place off Bimini rests on pass 1376 of 2018-12-27, already dropped in two other tiles because of milky water. It may be wrong here too. Not checked.
- A stricter test, with the readings on the open cells themselves, finds no group of five anywhere, the 13 places included (the agent's check). So the shallow readings lie beside the open water, not in the middle of it.

**The 13 places.** Against the released raster, 7 of them hold newly open cells for a 5 ft boat (448 cells, about 0.03 km2) and one also for a 6 ft boat (1,895 cells, 0.14 km2). None opens for 3 or 4 ft. Of the two places without a second date
one (24.4651 N 78.4223 W) opens in five cells, about 400 m2, the other (24.4647 N 78.4214 W) in none. Six of the 13 have no newly open cell at all. The photons of the pass show no bottom on any of its six beams (#1113), and its error against
other passes grows steadily southward, from 1.9 ft at 24.48 N to 9.7 ft at 24.40 N (the agent's check).

## 6. Tests
- **Fast suite on the final code**, main data folder and packs: 1,076 passed, none failed.
- **The same suite on a scratch pack with this batch's files:** 1,051 passed, 7 failed. One was a real fault of mine: the new layer's tiles began at zoom 3, not 10 as declared. Fixed, and the pack tests pass. The other six could not find
  files that my scratch data folder does not have; they pass on the main one.
- **Slow and timing tests** of routes, reef, owner lines, marine and mask: 62 passed (15 on the scratch pack, 47 on the packs as they are), none failed. The Miami to Florida Bay timing test passes too. The slow terrain, inland, tide and
  end-to-end tests were not run; nothing of theirs changed here.

## 7. For the conductor: build and release
**Updated 2026-12-26 by #1120** (docs/research/2026-12-26-bahamas-fixes.md). The new layer is `fixes-1120`; it replaces `newlayer-1111` in every step. **Not before** the owner has answered on the pass west of Andros and the lawyer's wording is in.
A yes to dropping the pass changes no file now (it leaves the fit of 17RQH at the next build). Region `bahamas`, version 0.1.26 to **0.1.27** (assemble raises it by itself).
Expected size: about **1.473 GB** of files, one bundle volume (0.1.26: 1.547 GB).

1. Wording: `CREDITS` in `src/gisnav/sdb/extra.py`, `attribution` of the two depth layers in `regions/regions.yaml`, the licence list in `docs/release-packs.md`. New since #1085: tile 17QNG is also fitted to NOAA chart soundings; whether that needs a line is part of the same question. Commit.
2. Keep the old work: copy `sdb` (without `refl*`), `waterroute`, `connectors`, `channelnet`, `reef`, `map-rocks`, `deep-contours`, `depth-warnings` of `/data/gisnav/data/work/bahamas`, and `packs/bahamas`, to `data/work/bahamas/packs-prev/`.
3. Put the new work in place with `cp -aL`: the file times matter, the build picks the newest routing file. From `fixes-1120/data/work/bahamas/` into `/data/gisnav/data/work/bahamas/`:
   - `sdb/`: `depth depth10 depth-route confidence confidence10 depth-sdb*.gpkg depth-sdb*.conf.json fit-report*.json heldout*.csv.gz models*.joblib extra charted` (`charted` is new: inputs and model of the 17QNG fit; without it a later grid build of that tile stops)
   - whole folders: `waterroute connectors channelnet reef map-rocks deep-contours depth-warnings`
   - `marine-lights` and `tides/bank.json` are in place already. Not `fixes-1120/prev`, `scratch` or `blocks`.
4. Copy `depth-sdb.pmtiles` and `depth-sdb-hd.pmtiles` from `fixes-1120/packs/bahamas/tiles/` to `packs/bahamas/tiles/`.
5. Write the depth layers' manifest part without building them again:
   `python -c "from gisnav import paths; from gisnav.sdb import use, layers as L; use('bahamas'); L.manifest_part({p: paths.pack('bahamas')/'tiles'/f'{p.layer}.pmtiles' for p in L.PRODUCTS})"`
6. `GISNAV_OPTIONAL_LAYERS=imagery-s2,imagery-noaa,imagery-noaa-detail,imagery-orbview3,imagery-composite python -m gisnav build --region bahamas --layers assemble`
7. Check: `routing/depth.pmtiles` has sha256 `19a2f4e6...799d`; the manifest's `routing` has `rocks`, `warnings` and `tides.bank`; `pytest tests/test_packs.py`; the 37 owner cases; `fixes-1120/tools/openscan.py` on the packed routing file (`SCAN=`, `ADDED=fixes-1120/out/added.pkl`)
   lists nothing but water west of Andros at 24.40-24.50 N.
8. `python -m gisnav bundle --region bahamas`, then `release-index`, upload and `packs.json`, as in `docs/release-packs.md`.

The steps were read from the code and not run, since neither task may assemble a pack.

## 8. Files
- Independent check: `verify/` in the work folder. It confirmed the error table, the routes, the shares and the distances, and led to the scan in section 5.
- Work folder: `tools/` (all scripts), `out/routes-{released,batch-nowarn,batch}.json`, `log/`, `packs/bahamas` (scratch pack for pictures and tests, never to ship), `second/` (the 30 m comparison as built).
- Source new in this step: the US chart 26b was fetched by #1084 (Leventhal Map Center, "no known restrictions on use"; checksum in its folder). Nothing was downloaded here.

## For the state file
- Bahamas batch checked as a whole (#1085): IMPROVEMENT NO. Depths better, 37 of 37 routes, but 42 patches open to a 5 ft boat over shallow laser.
- Next: close them (`secondop-1085/out/openscan.csv`), settle the 13 places, then build 0.1.27 (note, section 7).
- Depth warnings on: north Exuma, west of Cay Sal (0061). Thomas warning failed, off.

## Owner items
See the task report (pg-run puts them in the queue).
