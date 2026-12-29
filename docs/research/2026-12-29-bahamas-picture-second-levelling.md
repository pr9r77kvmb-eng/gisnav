<!-- search: 2026-12-29 | Earth Search Sentinel-2 catalogue as listed by #1259 (2024-01 to 2026-12) for 17RPJ, nothing else searched | Cay Sal, Bimini, bank at 77 W 22.4 N, levelling to neighbours, tile compression faults | none of the three squares passes; pack 0.1.30 takes the pictures of #1259 -->
# Bahamas satellite picture: second levelling of Cay Sal, Bimini and the bank at 77 W 22.4 N (task #1261)

For #1252, which builds pack 0.1.30, and for the owner. **None of the three squares passes all the rules fixed before drawing, so all three stay as in 0.1.29.** There is no new combined file:
0.1.30 takes the pictures of #1259 (Mayaguana, West End and its neighbour), with the command of #1259.

- **Levelling:** solved for Bimini and the bank. The grey blocks are gone, the steepest correction is under the line, and there is no smudge.
- **What stopped those two** is the last step, the compression of the finished tiles. It draws nearly even water as one flat colour or in blocks.
- **Cay Sal** misses the same border as before: 5.8 grey levels on 4 km, line 5.0.

## 1. Install, right before `build --region bahamas --layers assemble`

```
python scripts/oneoff/imagery_mayaguana_2026_12_28/install.py --check     # run today: files as expected
python scripts/oneoff/imagery_mayaguana_2026_12_28/install.py
```

Undo and details: `docs/research/2026-12-28-mayaguana-picture.md`, section 1. Nothing was installed by this task; all 803 files of the live pack have the checksums from before #1259.

## 2. What was changed
Written and committed before the run (1bb7f12, `scripts/oneoff/imagery_bahamas_levelling_2026_12_29/README.md`); one run, same settings for all three squares.
- The offset is one surface over the whole square, the most even one that meets the neighbours at the borders, instead of a strip that fades out. It cannot make a hollow in the middle.
- The slope limit is a condition of the fit. A short border counts more per km than a long one.
- Same dates as #1259. For Bimini 30 clear dates were looked at again; none without glint shows the bright water of the southern neighbours.

## 3. Against the rules

| Rule | Cay Sal 17QNG | Bimini 17RPJ | Bank 18QTK |
|---|---|---|---|
| a. Border steps, median, 5 or less | -40.3 to -0.3; **33.4 to -5.8, missed** | -13.3 to -0.7; 36.5 to 0.0 | -9.3 to 0.7; -29.7 to -0.3; 18.3 to -0.2; 22.7 to -1.2 |
| b. Sum over 5 falls by 70 % or more | 99 % | 99 % | 96 % |
| c. Cloud rests over 12, inside | 0.022 to 0.000 | 0.009 to 0.001 | 0.000 to 0.000 |
| d. Bottom detail 0.6 or more; shift 0.5 pixel or less | 0.68; 0.1 | 0.68; 0.0 | 0.82; 0.1 |
| e. Steepest correction, 4.0 or less per km | 3.52 | 3.88 (was 4.21) | 3.29 |
| f. Reader names no new fault | not shown | **missed:** flat rectangle with straight edges | **missed:** blockier and softer in the closest view |
| Outcome | as in 0.1.29 | as in 0.1.29 | as in 0.1.29 |

Outside the areas: 0 of 19.1 million pixels compared changed (measured on the set without Cay Sal).

- **Cay Sal:** the neighbours south and east disagree where they meet, and that is on the 4 km border. The new way did not do better there than the old one (-5.3).
- **Bimini:** at zoom 13 both readers saw a flat rectangle. It is one map tile stored as a single colour because the water in it is nearly even (packing rule, decision 0024 d). 23 of 580 whole tiles at zoom 14 are like that, 1 in the old picture.
  The dark blue pool in the south-east corner is recorded water: it is in the picture before levelling too.
- **Bank:** both readers preferred the old picture at zoom 15, slightly. Measured over the square there: block edges 2.36 to 3.09, detail 0.99 to 0.80. The unchanged neighbours have 2.71 and 0.82, so it would look much like its surroundings.
  The dark smudge of the first try is gone: the offset rises evenly from 16 in the west to 26 in the east.
  On the last 6 km of the east border (22.51 to 22.56 N) a step of about 11 remains; today it is 9.5 the other way round. `survey.py` lists that piece a second time under 18QTL; as in #1259 it is not judged twice.

**The readers were not fully blind.** Two readers judged the same 12 sheets. Both had parts of this task's brief in their context and said so; neither knew which side was new.
They chose the new picture in 11 of 12 and 10 of 12 pairs. Those choices are weak evidence. The two faults above count, because I found both in the files by measurement.

## 4. What would bring all three in later
The compression, not the levelling. Test on the drawn tiles at zoom 14 (`blocky.py` measures it):

| | Flat tiles, Bimini sample of 194 | Block edges, bank | Detail, bank (uncompressed 1.22) | kB per tile |
|---|---|---|---|---|
| As shipped | 11 | 2.85 | 1.01 | 1.8 to 2.3 |
| Without the one-colour rule | 0 | 2.85 | 1.01 | 1.8 to 2.3 |
| The same, quality 95 | 0 | 2.23 | 1.15 | 4.8 to 5.5 |

- That is a change of the packing for mended squares and a new try, so it was not done here. Cay Sal needs its southern neighbour 17QNF (and best 17QPF) drawn anew as well: those are the glinted ones.
- **It also touches #1259:** the kept square 17RPL, north-west of Grand Bahama, has 21 such flat tiles of 167 at zoom 14 (17RPK 2 of 176, Mayaguana 0); in 0.1.29 there were none. Its reader named none.
  They go into 0.1.30 as decided; the pack of today has about 1,500 of them elsewhere.

Kept for a next try: unlevelled and levelled squares with checksums in `data/work/bahamas/picture2-1261/`; before/after pictures, readers' sheets and key in `/data/runner/reports/gisnav-bahamas-levelling-2/`.

State after #1261: none of the three squares passed every rule (Cay Sal a border step, Bimini and the bank new faults from the tile compression).

PICTURES 2: STILL RUNNING. Task #1265 stores the mended squares with finer compression and rewrites this line. #1252: do your routing steps and checks first, then wait for it at most 60 minutes; after that install #1259 as it is.
