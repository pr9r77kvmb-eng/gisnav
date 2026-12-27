<!-- search: 2026-12-27 | none | CBERS-4A WPM, INPE, misfiled strip 2020-11-19, Exumas, Acklins, Grand Bahama, Berry Islands, free 2 m picture, imagery trial C | real free pictures fix about 3 % of the blurry banks: shallow Exuma bank, Acklins bight, shallows by Grand Bahama; fails the trial's pass line -->
# Imagery trial, method C, part 2: how much of the blur can real pictures fix?

Date: 2026-12-27. Task #1167. For the reviewer (#1165) and the owner. Trial only: nothing went into a pack.
Part 1 (search): `2026-12-27-imagery-trial-C-sources.md`. Test and pass line: `2026-12-27-imagery-trial-test.md`. Scripts: `scripts/oneoff/imagery_trial_c2_2026_12_27/`.

## 1. Verdict

**Little: roughly 3 in 100 of the blurry banks.** The figure is my estimate from 13 places looked at, not a measurement.

- **Where the water is shallow and calm, it works.** In the Acklins bight and in the shallows by Grand Bahama, dark blobs split into single heads and the edges are crisp.
- **Elsewhere the free picture is clear of cloud but shows waves, not the bottom.** That is so west of Andros, west of the Berry Islands and at the Ragged Islands. The camera is black-and-white and sees mostly red and near-infrared light, which water swallows.
- **It fails the trial's pass line.** It covers only 2 of the 8 open sites, and one of those is mostly under thin cloud.

**Recommendation: do not make this the main fix.** Keep it as a patch for the Acklins bight and the Exuma bank, on top of whichever of A or B the reviewer picks.

## 2. What is new since part 1

**Part 1 set aside a CBERS-4A strip of 2020-11-19 as "placed wrongly, shows other land". It does show the Bahamas.** INPE filed it about 120 km too far east and 21 km too far south.
Moved to its true place, it runs from the Little Bahama Bank over Grand Bahama and the Berry Islands to the bank west of Andros. It is the only usable new free picture found over any trial area (D1, O4, O5).
It now lies within 0.4 to 0.5 m of Sentinel-2 there (median). Only Sentinel-2 was used to place it; the sharp truth pictures then agreed to about 1 m.

Other scenes checked: no CBERS-4A scene covers Cay Sal. The 5 m CBERS-4 pass of 2021-08-22 shows open ocean, so it is misfiled too. The one of 2020-11-11 is mostly cloud at D1, O1 and O2.

## 3. The common test (open sites)

| Site | Dark patches | Sentinel-2 | Today's composite | With CBERS-4A | Fine detail r: Sentinel-2, composite, CBERS-4A |
|---|---|---|---|---|---|
| gb-s-reef, clear | 860 | 11 found | 37 found | **80 found** | 0.18, 0.23, **0.26** |
| gb-s-heads, half under thin cloud | 486 | 14 found | 26 found | 15 found | 0.22, 0.27, 0.24 |
| the other six | 6,902 | not covered: today's picture | | | |

- **All 8 sites together: FAIL.** Heads found: +0.8 points of 100 over plain enlargement (10 needed), and 3.1 fewer than today's composite. Colour, seams, lost heads and made-up heads hold.
- **At the one clear site** it finds 9.3 % of the patches against 1.3 % and 4.3 %. It also adds 6 invented heads and 12 invented pale patches over plain enlargement; the limit is 3 of each at one site. Made up: 1 head and 3 pale patches.
- The setting was chosen on these same two sites, so these numbers flatter it a little. Stronger settings found up to 146 patches there, but made up 16 heads.
- Laid over today's composite instead of plain Sentinel-2, the detail rose to 0.30, but 11 made-up heads came with it. A combination needs its own tuning.

## 4. Outside the trial areas

**Acklins bight, two passes 5 days apart.** A layer made from the pass of 13 March was compared with the pass of 8 March, which it was not made from:

| Agreement with the other pass | Sentinel-2 | Today's composite | One CBERS-4A pass |
|---|---|---|---|
| waves of 10 to 20 m | 0.31 (0.18 to 0.37) | 0.37 (0.27 to 0.43) | **0.64** (0.41 to 0.75) |
| waves of 5 to 10 m | 0.12 | 0.15 | **0.45** |
| dark patches seen in a 1.6 km square | 71 | 147 | **313** |
| of these, also in the other pass (by chance) | 94 % (25 %) | 88 % (17 %) | 91 % (16 %) |

In brackets: lowest and highest of 7 parts of the 4 by 2 km sample. Both passes come from the same camera, so a fault they share would count as detail.

**Does the bottom show where the sky is clear?** Seven spots drawn at random in the southern scenes, one spot chosen in each of two parts of the 2020 strip, and the trial areas:

| Place | Clear water that got real detail |
|---|---|
| Exuma bank, 4 random spots | 3, 64, 69 and 85 % |
| Ragged Islands, 2 random spots | 0 and 0 %: waves |
| Acklins, 1 random spot; the sample above | 5 %; over 90 % |
| West of the Berry Islands; bank west of Andros | 2 %; none: waves and camera stripes |
| D1; O5; O4 | 59; 39; 21 % |

- "Real detail" means the 20 to 60 m pattern agrees with Sentinel-2. For the Exumas there is only one date, so nothing confirms the finest detail there.
- One more Exuma sample, by the cays, lay under thin cloud. An eighth random spot fell outside its scene.
- Part 1 suggested a pass mark of clearly better than today's map at three places. I have two (Acklins, gb-s-reef). The check of 40 spots for whitecaps was not done.

## 5. Coverage by region

Share of the blurry banks (water to 18 m deep that has no NOAA or OrbView-3 picture today) under a clear free picture. **Clear of cloud is not the same as useful:** see the last column.

| Region | Banks, km2 | Sharp today | CBERS-4A 2020 strip | CBERS-4A 2024-25 | Other | Useful, as far as seen |
|---|---|---|---|---|---|---|
| Andros | 22,731 | 1.6 % | 20 % | 0 | 0 | close to none |
| Exumas | 11,306 | 0 | 0 | 31 % | 0 | about half of it |
| Abaco and Grand Bahama | 15,502 | 7.3 % | 14 % | 0 | 0 | the shallows, perhaps half |
| Eleuthera | 5,848 | 0 | 0 | 0 | 0 | nothing found |
| Berry Islands | 2,963 | 0 | 32 % | 0 | 0 | close to none |
| Cay Sal | 4,758 | 0 | 0 | 0 | 0 | nothing found |
| The south | 16,958 | 0 | 0 | 20 % | 2 % | Acklins bight yes, Ragged Islands no |
| Everywhere else | 37,480 | 0 | 4 % | 0.5 % | 0 | not looked at |
| **All banks** | **117,546** | **1.3 %** | **8 %** | **6 %** | **0.3 %** | **about 3 %** |

- All sources together: 14 % clear, 11 to 18 % depending on how strictly thin cloud is counted. The strict count also throws out some very shallow sand.
- "Other" is Maxar 0.8 m at Mayaguana (non-commercial licence, and the trial's answer picture) and the NASA photos at Acklins. Neither was built here.
- Part 1 gave 44 % for the Exumas. It counted cloud on small previews, which miss thin cloud.
- Map layer: `data/2026-12-27-imagery-trial-C-coverage.geojson` (simplified), full grid in `deliver/C/coverage.tif`, picture `/data/runner/reports/gisnav-sr/C-coverage.png`.

## 6. What a full run would cost

| | Everything clear (13 scenes) | Only where it helps (Exuma scene, 2 strip scenes, the Acklins pair) |
|---|---|---|
| Download | 29 GB, about 11 hours at the 0.77 MB/s INPE gives | about 11 GB, 4 hours |
| Computing | about 3 hours on 4 processes | under 1 hour |
| In the pack, zoom 16 only | about 0.4 GB | about 0.1 GB |

Pack size from D1: 25 kB per km2 at zoom 16, 59 more at zoom 17. The 2 m picture carries detail of about 10 m, so zoom 16 is enough.

## 7. Delivered

`data/work/bahamas/sr-trial/deliver/C/cbers-2020/`, all 12 areas in the README's format. **D1 (34 % of the water), O5 (23 %) and O4 (8 %) carry new detail. The other nine are today's picture unchanged**, because no usable picture exists there.
D4 (Mayaguana) has a free 0.8 m picture, but it is the answer picture, so it was not used.
Look at `C-acklins.jpg` first, then `C-D1-1.jpg`, `C-D1-2.jpg` and `C-gb-s-reef.jpg` in `/data/runner/reports/gisnav-sr/`.

**Licence:** CBERS-4A is CC BY 4.0 (INPE catalogue), so this result may be shown in the free public pack with credit to INPE/CBERS and Copernicus.

## 8. How far to trust it
1. The 3 % rests on few looks: 3 % means something like 2 to 5 %. The Little Bahama Bank north of Grand Bahama, 14 % of that region, was not looked at apart from D1.
2. One dated picture can carry a whitecap or a small cloud shadow in as a coral head. Only Acklins has two dates to check against.
3. Matching with Sentinel-2 at 20 to 60 m lets a place through; waves can still sit on top of a bottom that matches.
4. The deeper reef at Grand Bahama hardly looks better to the eye, although the count rose.
5. Placing the southern half of the strip to a few metres was not done (about 2 km off by the Berry Islands).
6. The French archives (SPOT 2.5 to 5 m) still did not answer today. They, and OrbView-3 behind a USGS account, stay the only leads for Andros, Eleuthera and Cay Sal: [geodes-portal.cnes.fr](https://geodes-portal.cnes.fr), [earthexplorer.usgs.gov](https://earthexplorer.usgs.gov).
