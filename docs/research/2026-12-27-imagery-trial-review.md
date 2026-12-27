<!-- search: 2026-12-27 | none | imagery trial review, AI upscaling, Sentinel-2 stacking, CBERS-4A, combination, sealed sites, blurry zooms, Acklins, Exuma bank | no computing method fixes the blur; real free pictures do, on about 3 % of the banks -->
# Imagery trial, review: which method fixes the blurry zooms?

Date: 2026-12-27. Task #1168, last step. For the owner, who decides. Pictures, phone size: `/data/runner/reports/gisnav-sr/review/`.
The test: [test note](2026-12-27-imagery-trial-test.md). Methods: [A](2026-12-27-imagery-trial-A.md), [B](2026-12-27-imagery-trial-B.md), [C](2026-12-27-imagery-trial-C.md).

## 1. The answer

**No computing method is good enough. The small coral heads are not in the pictures we hold, so neither AI nor stacking can bring them out. All three methods fail the pass line, and so does every combination I tried.**

**What does work is a real sharper picture (method C), but a free one exists for only about 3 in 100 of the blurry banks.**

**Recommendation:**
1. **Acklins bight, the shallows by Grand Bahama and the Exuma bank: add the real pictures** (Brazilian satellite CBERS-4A, 2 m) as a small extra layer, about 0.1 GB. Acklins first.
2. **Everywhere else: leave the picture as it is.** No AI layer, no country-wide stacking.

## 2. The methods side by side

8 sealed places the makers never saw, 7,533 dark patches (coral heads, weed) that a sharp aerial or satellite picture shows. "Made up" = neither the sharp picture nor today's satellite picture shows it.

| picture | heads shown, sealed | same, open places | points over today | false heads (made up) | larger heads lost | verdict |
|---|---|---|---|---|---|---|
| today's map | 6.0 % | 7.5 % | | 124 (3) | 7 % | |
| A: AI upscaling | 6.5 % | 8.4 % | +0.5 (-0.3 to 1.1) | 49 (2) | 12 % | fail |
| B: many passes stacked, with Planet | 7.6 % | 9.2 % | +1.6 (0.4 to 2.9) | 65 (13) | 6 % | fail |
| C: real pictures, all 8 places | 6.3 % | 4.4 % | +0.3 (-2.8 to 5.0) | 110 (3) | 1 % | fail |
| best clean mix of A and B | 8.0 % | 11.0 % | +2.0 (1.6 to 2.2) | 34 (2) | 12 % | fail |
| same mix, 1.5 times stronger | 10.6 % | 13.7 % | +4.6 (3.8 to 5.2) | 67 (17) | 14 % | fail |
| needed | | | +10 | at most 77 (4) | 10 % | |
| **C, only where it has a clear picture** (2,020 heads, 4 places) | **19 %** | | **+11** (today: 8 %) | | | see below |

In brackets after the points: 90 % range when the places are drawn again.

- **C is the only one that looks sharper to the eye.** I viewed all pictures with the names hidden first: at one place one picture stood out, and it was C. The others differ in contrast, not in detail.
- **The last row rests on two places.** South-east Grand Bahama: 26 % against 11 % today. The reef south of Grand Bahama: 11 % against 5 %. The other two hold only 136 heads.

## 3. What I checked

- **The test is sound.** Checksums match, the scorer was not changed, and the makers' own scores came out the same. The line is fair: a real 5 m picture shows about 28 % (test note). Counting only heads of 8 m or more does not
  change the verdict: today 19 %, best clean mix 26 %. The stronger mix would then find enough (34 %), but it still makes up 17 heads.
- **Open against sealed.** Every gain shrank. Over today's map, A fell from +0.8 to +0.5 (its stronger setting from +2.1 to +0.8) and the clean mix from +3.4 to +2.0. B held best, +1.7 to +1.6.
- **My own count, with other code.** Chance that a real head looks darker than bare ground (50 % = guessing): plain 69 %, today 73 %, A 72 %, B 76 %, clean mix 76 %, C 72 % (78 % at its good place, today 69 %). So B and the mix lead here too, and A is level with today.
  A, B and today's map hold hardly any detail in waves under about 12 m.
- **C's detail is real.** At Acklins a picture taken 5 days earlier confirms it: agreement at 8 to 12 m waves 0.43, today's map 0.06, moved 150 m on purpose 0.00.
- **Every false dark patch of A, B, the clean mix, and C at its good sealed place, by eye.** B has a real fault: 41 of its 65 lie in one harbour (Green Turtle Cay area), as dark dots and rings round docks and bright roofs. None of the open
  places showed that. Nearly all of A's and C's lie on dark patches that today's picture shows too, mostly where the 2019 aerial shows waves and glare instead of the bottom. Of C's 62, three are made up and faint.
- **Lost heads.** I looked at the larger ones each lost (A 30, B 16, clean mix 30): mostly paler, a few gone. The missed ones, over 6,900, I did not look at one by one: 5,245 are under 8 m,
  and no method shows more than about 1 % of those.
- Not looked at by eye: the false pale patches (shoals). They are counted: B 58, made up 10, again mostly in the harbour.

## 4. Combinations tried
Points over today's map, sealed places. The clean mix (table above) weighs Sentinel-2, Planet, stack and A's network, set on the open places only. 14 more were scored; the telling ones:

| combination | points | made up | why not |
|---|---|---|---|
| A on top of B, full strength | +3.9 | 38 | invents |
| A's network fed with the stack instead of today's picture | +3.3 | 10 | 15 % of larger heads lost |
| C where it exists, the clean mix elsewhere | +3.9 | 5 | best if the mix were worth its cost; it is not |

## 5. Cost and licence

| | download, box | computing | pack, phone download | licence |
|---|---|---|---|---|
| **C, the three areas (recommended)** | about 11 GB, 4 h | under 1 h | about +0.1 GB, one small file | CC BY 4.0, free pack, credit INPE/CBERS |
| A for the country | none | 16 h graphics card | in place of the composite: none at zoom 15; about +0.6 GB if zoom 16 is added | non-commercial layer (Planet) |
| B for the country | 215 GB, over the 100 GB limit | 17 h | none | non-commercial with Planet; free without |
| clean mix of A and B | 215 GB | both of the above | as A | non-commercial layer (Planet) |

The costs come from the makers' notes. I checked C's size on area D1 (14 kB per km2 at zoom 16, its note says 25) and its share of the banks (same figures). All files stay far under 2 GB.

## 6. Build plan (not started)
1. **Acklins bight.** Fetch both passes (8 and 13 March 2025) and place them on Sentinel-2. Where both are clear (about 260 of 1,360 km2), use only detail that both show.
2. **Water with one date only** (the rest of Acklins, the Grand Bahama shallows of 19 November 2020, the Exuma bank of 5 November 2025): per area, look at 40 random spots for whitecaps and cloud
   shadow. Build an area only if at most 2 of its 40 spots have a false head. For the Exumas nothing else can confirm the finest detail.
3. **Own layer `imagery-cbers`,** zoom 16, above the composite and below NOAA and OrbView-3, only where the 20 to 60 m pattern agrees with Sentinel-2. Colour from Sentinel-2. Soft edges of about 50 m.
4. **Credit** INPE/CBERS (CC BY 4.0) and Copernicus. The layer stays out of depths, coral marks and routing; a test guards that.
5. **Look at it on the phone** at five places in each area before it goes into a release.

Beside this, a fault I met in today's map: at Mayaguana there are cloud leftovers, a straight seam and an empty corner. We already hold the passes to redo that spot. It needs no decision.

## 7. What would change my mind
- **More free sharp pictures.** OrbView-3 (1 m, public domain) has 87 previews nobody has looked at. They need a USGS login, which only the owner may use. One clear scene is worth more than all the computing here.
- **The raw Sentinel-2 files** (before the 10 m grid): method B's note names the grid as the likely limit. They need an account too.
- **Against C:** whitecaps in the 40 spots. Its proof so far is thin: one sample at Acklins with two dates, and two places by Grand Bahama.
- The owner may simply like the crisper look. Then the clean mix is the one to build: it makes up almost nothing. But the gain is hard to see on the phone (pictures 2 and 3).

Scripts: `scripts/oneoff/imagery_trial_review_*_2026_12_27.py`. Scores and sheets: `/data/runner/scratch/sr/review/`. The sealed places are used up as a blind test.
