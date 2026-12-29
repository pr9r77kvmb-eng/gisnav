<!-- search: 2026-12-29 | Earth Search Sentinel-2 single dates of 17RPJ (5 old, 5 new) in two 5 km windows, nothing else searched | Bimini, bank at 77 W 22.4 N, north-west Grand Bahama, flat tiles, WebP quality 95 | Bimini and the bank pass and join pack 0.1.30; Cay Sal stays out -->
# Bahamas satellite picture for pack 0.1.30: five places mended (tasks #1259, #1261, #1265)

For #1252, which builds pack 0.1.30, and for the owner. **Bimini (17RPJ) and the bank at 77 W 22.4 N (18QTK) now pass every rule and join the squares of #1259.** The combined files are finished and checked, but not installed.

- **The finer storage worked:** none of the four squares has a flat one-colour tile left. 17RPL, north of West End, had 21 of 167 at zoom 14 in #1259's version.
- **Mayaguana keeps the version of #1259.** Finer storage missed a border rule there by 1.5 grey levels. One flat tile stays: zoom 15 at 73.02 W 22.32 N, very dark deep water.
- **Cay Sal (17QNG) stays as in 0.1.29:** its border step fails.
- A phone with 0.1.29 fetches the two picture files once: **447 MB** (419 with #1259 alone).

## 1. Install, right before `build --region bahamas --layers assemble`
**Use this command instead of the one of #1259, not after it.**

```
python scripts/oneoff/imagery_bahamas_quality_2026_12_29/install.py --check     # only checks; run today: files as expected
python scripts/oneoff/imagery_bahamas_quality_2026_12_29/install.py             # a few seconds
python scripts/oneoff/imagery_bahamas_quality_2026_12_29/install.py --back      # undo, before assemble
```

- It does the same steps as #1259's and stops if a ready file or a file to be replaced is not the expected one. Everything replaced is kept in `data/work/bahamas/picture3-1265/before-install/`.
- Rehearsed on a full copy: 19 files and the rows of the picture store changed, `compaction.verify` passed, a second run was refused, and `--back` restored every file and every changed row.
- From the install until assemble has run, `tests/test_packs.py` fails for the Bahamas, as with #1259. The live pack is untouched: all 803 files have the checksums from before #1259.

Finished files in `data/work/bahamas/picture3-1265/ready/` (all in `SHA256SUMS` there):

| File | Bytes, 0.1.29 | Bytes, new | sha256, new |
|---|---|---|---|
| imagery-s2.pmtiles (zoom 8 to 14) | 121,491,785 | 132,439,860 | `781e893abf44e1fc034a81d2c9fd43ddc223ace286863acb434ecc94258adf3b` |
| imagery-composite.pmtiles (zoom 15) | 297,890,447 | 314,303,415 | `5e9dce847b27d101c06b96aaccbe31100f6245f2c8657cf819310174a1f9e73e` |

The pack of today with these two files is 1.52 GB (now 1.49; limit 2).

## 2. What was changed
- **Levelling: nothing new.** The medians are those of #1259 and #1261: about ten dates without sun glint, one even offset per square.
- **Storage:** whole tiles of the four squares are compressed once at WebP quality 95 instead of twice (90, then 87), and never replaced by one colour. Tiles that also hold unchanged pixels stay lossless.
- **Why 95:** tried at 87, 90, 92, 95 and 97 on one test block each of Bimini and the bank, before any picture was looked at. No quality left a flat tile.
  Block edges on the bank fall below the old picture from 92 up. At Bimini none does (2.00 at 95, old 1.50): the old picture is full of sea glitter, which hides them. For that case the rule written beforehand said 95. Figures: `quality.txt`.

## 3. Against the rules
Rules of #1259 unchanged; rule g was added and committed before the files were drawn (`scripts/oneoff/imagery_bahamas_quality_2026_12_29/README.md`). Steps in grey levels, old to new.

State after #1261: none of the three squares passed every rule (Cay Sal a border step, Bimini and the bank new faults from the tile compression).

PICTURES 2: STILL RUNNING. Task #1265 stores the mended squares with finer compression and rewrites this line. #1252: do your routing steps and checks first, then wait for it at most 60 minutes; after that install #1259 as it is.
| Rule | Bimini 17RPJ | Bank 18QTK | West End 17RPK | North of it 17RPL |
|---|---|---|---|---|
| a. Border steps, median, 5 or less | -13.3 to -0.7; 36.5 to 0.0 | -9.3 to 0.7; -29.7 to -0.3; 18.3 to -0.2; 22.7 to -1.2 | -16.5 to 0.9; 23.9 to 0.0 | -39.7 to 0.0; 23.9 to 0.0 |
| b. Sum over 5 falls by 70 % or more | 99 % | 96 % | 96 % | 100 % |
| c. Cloud rests over 12, inside | 0.0085 to 0.0001 | 0.0001 to 0.0000 | 0.0555 to 0.0001 | 0.0124 to 0.0000 |
| d. Bottom detail 0.6 or more; shift 0.5 pixel or less | 0.68; 0.0 | 0.82; 0.1 | 0.86; 0.1 | 0.64; 0.1 |
| e. Steepest correction, 4.0 or less per km | 3.88 | 3.29 | 3.66 | 2.42 |
| f. Readers name no new fault | pass, see below | pass | pass | pass |
| g. Flat tiles, zoom 14; zoom 15 | 1 of 580 to 0; 13 of 2,490 to 0 | 0 of 112 to 0; 3 of 473 to 0 | 0 of 176 to 0; 0 of 811 to 0 | 0 of 167 to 0; 0 of 719 to 0 |

- **Rule 8, outside the areas:** 0 of 19.1 million pixels compared changed; no tile gone or added. `prove.py` still ends with "FAIL" for imagery-composite, for the reason known from #1259: it also compares the number of different tiles, which must change.
- **Mayaguana, rule 2:** on the shore at 22.406 N the finer version stepped 46.0, with 44.5 allowed (1.5 times its own control lines, which moved too); #1259's version has 44.3, with 46.0 allowed. By the line written beforehand #1259's tiles went back in, byte for byte.
- **Bank:** the blocks that stopped it in #1261 are gone: block edges at zoom 15 are 2.17 (old 2.36, #1261 3.09), detail 0.98 (old 0.99). On the last 6 km of its east border a step of about 11 remains; today it is 9.5 the other way round.

**The readers.** Two readers who knew nothing of the task judged 24 numbered sheets; both said so when asked.
- **Finer storage against #1259's version** (12 sheets, Mayaguana still in its finer version): no real difference in 10 and 12 sheets, the new one better in the other two.
- **New against 0.1.29, bank:** 6 of 6 and 5 of 6 for the new one, the last no difference.
- **New against 0.1.29, Bimini: the readers disagree.** One chose the new picture in 6 of 6, the other the old one in 5 of 6: the new one has "almost no seabed detail".
  - Checked on single dates (`single.py`, two windows of 5 km): the old "detail" is the sea surface of one day, 17 August 2026. That date agrees with the old picture at 0.81 and with the other four old dates at 0.09 at most.
  - The faint marks in the new picture agree from date to date at 0.35 to 0.95, except on one date with much surface pattern. That is the bottom. So nothing real is lost, and this is no new fault; but the water there does look plainer than in 0.1.29.

**Independent check** by a fresh agent with its own code: every tile reads, nothing differs away from the five places, Mayaguana equals #1259, no flat tile in the four squares, and 60 of 60 sampled zoom 14 tiles match their median without a shift.
It found the flat Mayaguana tile named above, which `flat.py` skips because the tile is not wholly inside the counted area.

## 4. What remains
- **Cay Sal:** needs its southern neighbours 17QNF and 17QPF drawn anew as well, since those are the glinted ones. Kept for that: `data/work/bahamas/picture2-1261/`.
- About 1,500 flat tiles elsewhere in the pack, stored that way on purpose (decision 0024 d).
- The other seams and cloud rests: `docs/research/2026-12-28-mayaguana-picture.md`, section 6, less its two rows for Bimini and for the bank at 77 W.

Before/after pictures, readers' sheets and key: `/data/runner/reports/gisnav-bahamas-quality/`.

PICTURES 2 READY: YES
