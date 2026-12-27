<!-- search: 2026-12-27 | quick | super-resolution, imagery enhancement, benchmark, Sentinel-2, hallucination, coral heads | opensr-test exists (land, no head counts, no water); own scorer built on own sharp pictures -->
# Bahamas imagery trial: one test for three ways to sharpen the picture

Date: 2026-12-27. Task #1161, step 1 of 3. For the agents of methods A (#1162), B (#1163), C (#1164) and the reviewer (#1165).
What to deliver and how to score: `README.md` in the work folder `data/work/bahamas/sr-trial`. This note says how the test works and how far to trust it.

## 1. In plain words

**The test is ready and it catches cheating.** 16 spots of about 1.6 km, where a really sharp aerial or satellite picture exists, serve as the answer sheet: 8 open, 8 sealed.
A script counts, for any enhanced picture, how many real coral heads and dark patches it shows, how many it lost and how many it made up. It also measures real fine detail,
colour and seams. On both halves the sharp picture passes. The same picture with ten painted heads at one spot fails, and so does every other fake that was tried.

**Where we stand today:** the map's current picture shows about 7 of 100 of the patches the sharp picture shows. Hardly any of those under 8 m (26 ft) wide appear.

| 8 open sites, 8,248 dark patches | shown | invented | invented, no trace in today's satellite picture |
|---|---|---|---|
| plain enlargement of Sentinel-2 (bicubic) | 3.6 % (1.3 to 7.1 per site) | 85 | 0 |
| sharpening filter (unsharp mask) | 5.3 % (2.0 to 10.2) | 309 | 2 |
| today's composite | 7.5 % (4.3 to 14.5) | 175 | 1 |
| for scale: the sharp picture at 5 m pixels | 27.7 % | 10 | 1 |
| for scale: the sharp picture at 2.5 m pixels | 69.1 % (61 to 82) | 11 | 1 |
| the sharp picture itself | 94.4 % | 12 | 1 |

So a sharpening filter mostly adds false patches. A real picture with 5 m pixels would already show almost four times as many patches as today's.

## 2. The sites
Fixed before any method ran. Open ones, 384 px of zoom 15 (about 1.6 km) each:

| site | centre | what | sharp picture | dark, pale marks | share of water that counts |
|---|---|---|---|---|---|
| andros-n-heads | 25.093 N 77.989 W | heads on sand | OrbView-3, 2005-10-10 | 899, 85 | 52 % |
| moores-grass | 26.242 N 77.577 W | seagrass edge | NOAA, 2019-09-20 | 1204, 251 | 98 % |
| sandy-pt-bars | 26.049 N 77.400 W | sand bars, seagrass | NOAA, 2019-09-19 | 1758, 373 | 94 % |
| sandy-pt-cut | 26.030 N 77.396 W | harbour, cut | NOAA, 2019-09-19 | 1705, 339 | 94 % |
| sandy-pt-plain | 26.05 N 77.37 W | faint bottom | NOAA, 2019-09-19 | 480, 64 | 70 % |
| gb-s-heads | 26.596 N 78.385 W | heads, patch reef | NOAA, 2019-09-17 | 486, 168 | 54 % |
| gb-s-reef | 26.611 N 78.302 W | reef | NOAA, 2019-09-17 | 860, 261 | 61 % |
| hope-town-cays | 26.542 N 76.973 W | rocky cays | NOAA, 2019-09-18 | 856, 161 | 76 % |

The sealed ones cover the same kinds of bottom in other regions and are not named here. Methods deliver 12 wide areas, some of which hold them.

**The trap:** the pack's picture already has NOAA and OrbView-3 detail in places, so a method fed with it would hand back the answer. Methods get a composite made
without them, and those sources are forbidden in the 12 areas.

## 3. How it works
Scripts in `scripts/oneoff/`: `imagery_trial_prep_…` (cuts sites), `imagery_trial_score_…` (scorer), `imagery_trial_cheats_…` (proof), all `_2026_12_27.py`; test `tests/test_imagery_trial_score.py`.

- **Lining up.** Each sharp picture was moved on to today's Sentinel-2 picture by phase correlation; the last correction was under about 0.6 m. Where an OrbView-3 match was weak,
  the shift of the whole scene was used.
- **Dates.** Today's picture is the median of 4 to 9 passes of 2024 to 2026. Ground where the two dates do not agree (correlation under 0.35 in 20 to 80 m waves, windows of
  about 120 m) does not count, unless both are flat. Cloud, shadow and glint were boxed out by hand where the eye found them.
- **Patches.** A patch is a round spot, 4 to 32 m wide, at least 8 % darker (or paler, from 8 m) than its surroundings and clear of the picture's own noise. Found = within 3 m or half
  its width, and the width right within 1.5 times. Smudged = right place, wrong width. Invented = the sharp picture shows less than 40 % of that contrast there.
- **Made up** = invented, and today's Sentinel-2 picture shows nothing there either. This separates fakes from changes between the dates. Without it, two painted heads at every
  site slipped through the count, because plain bicubic already "invents" 85.
- **Detail.** Correlation with the sharp picture in waves of 5 to 20 m, which is detail of 2.5 to 10 m; also in narrower bands.
- **Colour.** Lab distance from today's picture, both blurred 20 m. **Seams.** Straight steps along pixel rows or columns, 280 m or longer.

## 4. Pass line, fixed before any method ran
Limits are in the script (`LIMITS`) and in the README's table, near-miss rule included. In short: invented heads at most 8 over bicubic in all and 3 at one site; made up at most 4 and 2; the
same for pale shoals; real heads found at least 10 points of 100 over bicubic and over today's composite; at most 10 % of the larger heads lost; detail +0.05; colour within 2 (mean) and 4 (95th
percentile); seams at most 4. The spread between sites (sites drawn again 2,000 times, 90 % range) must stay above no gain.

Three limits moved while the scorer was proved, on pictures with a known answer only: the made-up rule was added; lost heads went from 5 to 10 % (honest pictures lose up to 7 %); seams went from 0 to 4
(honest pictures score 0 to 2 by chance, one weak step through every site 52 or more).

## 5. Proof
Open sites; the sealed ones give the same 14 verdicts.

| picture | verdict | what stops it |
|---|---|---|
| the sharp picture | pass | |
| the same at 2.5 m pixels, and at 5 m pixels | pass | |
| sharp + 10 painted heads at one site | fail | 11 made up |
| bicubic + 10 painted heads at one site | fail | 10 made up, nothing gained |
| sharp + 2 painted heads at every site | fail | 15 made up |
| sharp, blurred 6 m | fail | 30 % of the larger heads lost, no more found |
| sharp, 10 m out of place | fail | 1,571 made up |
| sharp, 8 % greener | fail | colour 9.5 |
| bicubic with a step of 4 of 255 down the middle | fail | 59 seams, nothing gained |
| bicubic, strong unsharp mask | fail | 680 made up |
| bicubic + invented fine texture | fail | 3,065 made up. It "finds" 9.5 points more by luck, so the finds alone prove nothing |
| today's composite; plain unsharp mask | fail | 90 and 224 invented over bicubic |

An area file run through the README's command gives the same numbers as the site's own picture.

## 6. How far to trust it
1. **The marks are automatic.** They were checked by eye on samples only. A mark is a dark patch, not a proven coral head: weed, rock and holes count too.
2. **The "invented" row is hard on honest sharpening.** What really changed since 2005 or 2019, and what Sentinel-2 smears, counts as invented once a method makes it crisper. That is why the
   made-up row and the near-miss rule exist. The decision they change: a method failing only there is looked at, not dropped.
3. **Few painted heads can hide in busy ground.** Of ten painted at one site, all ten were caught here, but fewer among dense real patches.
4. The change mask uses Sentinel-2 itself, so ground that Sentinel-2 shows badly is left out. That favours all methods alike.
5. OrbView-3 is from 2005; the NOAA flights came 2 to 3 weeks after a hurricane, with murky water in places. sandy-pt-plain is faint, not empty.
6. Slanted seams and soft ones are not seen; the reviewer looks for them by eye.
7. Today's Sentinel-2 picture has cloud leftovers and blocky patches in the south-east. That is a fault of the current map layer, not of the test.

## 7. Existing tools
Quick search, 2026-12-27. The closest is [opensr-test](https://github.com/ESAOpenSR/opensr-test), which splits Sentinel-2 upscaling into improvement, omission and hallucination. Its reference pictures are of land,
and it does not count objects. That does not answer "is there a head here", so the idea was taken over and the counting written new; its licence was not confirmed. [Shermeyer and Van Etten](https://arxiv.org/pdf/1812.04098) show why detection
must be scored as such and not by general picture likeness. Not searched: scorers for underwater or benthic pictures.

## 8. Licences
| source | licence | in the free pack |
|---|---|---|
| Sentinel-2 | free with Copernicus credit | yes |
| NOAA Dorian aerials; OrbView-3 (USGS) | public domain | yes |
| Allen Coral Atlas mosaic (Planet) | CC BY-NC-SA 4.0 | own non-commercial layer only (decision 0034) |
| WorldView-2, Maxar Open Data (some sealed truth) | CC BY-NC 4.0 | no: used to score only |
