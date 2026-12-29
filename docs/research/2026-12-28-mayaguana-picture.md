<!-- search: 2026-12-28 | Earth Search Sentinel-2 catalogue 2024-01 to 2026-12 for 18QXK, 18QYK and five more squares, nothing else searched | Mayaguana seam, cloud rests, Sentinel-2 dates without sun glint, Bahamas 0.1.30 pictures | Mayaguana and two squares off Grand Bahama drawn again, three squares left as they were -->
# Bahamas satellite picture mended at Mayaguana and off north-west Grand Bahama (task #1259)

For #1252, which builds pack 0.1.30. The new pictures are finished and checked, but **not yet in the pack folder**: install them with the command in section 1.

- **Mayaguana:** the straight seam, the cloud rests and the grey squares are gone. A reader who did not know which picture was new chose the new one in all 19 pairs there.
- **North-west Grand Bahama** (squares 17RPK West End, 17RPL north of it): the grey blocks and their edges are gone. 7 of 7 pairs.
- **Cay Sal, Bimini and the bank at 77 W 22.4 N:** also drawn again and much better than today, but each missed one of the rules fixed beforehand. They stay exactly as in 0.1.29 (section 4, owner item).
- No depth, coral or routing file changed. Nothing in the live pack has been changed yet.

## 1. Install, right before `build --region bahamas --layers assemble`

**Replaced on 2026-12-29:** use the command in `docs/research/2026-12-29-bahamas-picture-second-levelling.md` instead. It brings these pictures and two more squares.

```
python scripts/oneoff/imagery_mayaguana_2026_12_28/install.py --check     # only checks the checksums
python scripts/oneoff/imagery_mayaguana_2026_12_28/install.py             # about 5 s
python scripts/oneoff/imagery_mayaguana_2026_12_28/install.py --back      # undo, before assemble
```

The task asked for the files to be put into the pack folder now. I did not do that: from that moment until assemble has run, `tests/test_packs.py` fails for the Bahamas
(tried on a copy: `manifest.json` still names the old sizes), and pg-run runs that test before every GISNAV merge, this one included. So the command belongs in #1252, directly before assemble.

It replaces the two shipped pictures, their two q90 originals, the changed rows of the picture store, four Sentinel-2 medians, the scene plan and two manifest parts (dates and areas for the source list).
The old files go to `data/work/bahamas/mayaguana-1259/before-2026-12-28/`, outside the pack, because everything inside the pack folder ships.
Rehearsed on a full copy: only the files named here changed, `compaction.verify` passed, and `--back` restored every file and every store row exactly.

Finished files in `data/work/bahamas/mayaguana-1259/ready/` (all twelve in `SHA256SUMS` there):

| File | Bytes, 0.1.29 | Bytes, new | sha256, new |
|---|---|---|---|
| imagery-s2.pmtiles (zoom 8 to 14) | 121,491,785 | 123,475,422 | `8c37b6f5fdb6355717d19921165babb39ffba45f608f79968ce91cb802c42737` |
| imagery-composite.pmtiles (zoom 15) | 297,890,447 | 294,752,976 | `e663156bceb6101e8b39e0504ef2bc948e3e4eafa1be246762539e7f3d8670a2` |

Old: `75acfc9114bb7f5d5e0833fb1c6788d3a78a764dd40c0c824280ded8548fa8e5` and `fbb087498e225b4549a122ee319fe8ed522f7560797a1eaade7c78c2792e05a0`.
Every other picture file stays that of 0.1.29. A phone with 0.1.29 fetches these two files again: 418 MB.

## 2. What was wrong and what was done
- **Cause:** sun glint. It lifts red, green and blue alike by 2 to 90 grey levels, and each square was the median of only 3 to 5 dates of its own. Neighbours therefore differ in one straight line, and one cloud among so few dates shows.
- **Remedy, same free source and same median:** only dates with little red in deep water. Mayaguana: the same 18 dates for both squares, 2024-01-11 to 2026-12-26, 17 clear in the middle pixel. The two other squares: 10 dates each.
  Each date is moved by one number per colour, and the cloud mask is grown by 4 pixels. At a border with an unchanged neighbour a slow offset is added that fades out over 9 km inside the square. No bottom detail is moved, mixed or made.
- No download failed. The scene names are in `ready/medians/*.json`.
- **The "empty corner"** is not a hole in the picture: the 0.23 km2 of 310.6 km2 that `mayaguana.py` reports are 1,879 slivers along the rim of the water mask, about one pixel wide. It is the same before and after.

## 3. Mayaguana against the rules
Rules and changeable area were committed before drawing (61497b2, `scripts/oneoff/imagery_mayaguana_2026_12_28/README.md`).

| Rule | 0.1.29 | New | Line | |
|---|---|---|---|---|
| 1. Step at 72.961 W, deep water, grey levels | 18.7 | 1.3 | 5 | pass |
| 2. Border pieces of 2 km | 15.0; 32.7; 3.7 | 1.3; 44.3; 2.2 | 7.3, or 1.5 x own control lines | pass, see below |
| 3. Cloud rests, share over 12, west and east | 0.132, 0.098 | 0.002, 0.002 | 0.030 | pass |
| 4. The same, over 6 | 0.206, 0.254 | 0.014, 0.013 | 0.100 | pass |
| 5. Old measure (counts the blue slope too) | 0.302, 0.184 | 0.198, 0.151 | none | |
| 6. Bottom detail; shift | | 0.90, 0.90; 0.05 pixel | 0.6; 0.5 pixel | pass |
| 7. Blind reader | | 19 of 19 | most pairs, no real new fault | pass |
| 8. Pixels outside the areas changed | | 0 | 0 | pass, see section 5 |

- **Rule 2:** the piece at 22.406 N lies on the shore, where sand meets reef. It passes only through its own control lines (30.7, so the limit is 46.0) and is higher than before. No step is visible there.
- **Rule 7:** the first reader chose the new picture in all pairs here too, but had seen commit titles and could guess. So a second reader without any project context judged the final set: 26 of 26 in all.
  Both named two things on land, near 72.967 W 22.36 N: a brown stain and a black spot. They are ponds: brown or black on most of the single dates, dry and pale in the old picture. No false colour.
  Both also saw a wider white surf line. It is recorded surf and hides a little of the reef crest.

## 4. The five worst other squares
Three were not kept. "A missed line is a miss" was written down beforehand.

| Square | Border steps over 5, median | Sum over 5 falls | Cloud rests over 12, inside | Detail | Steepest correction (line 4.0) | |
|---|---|---|---|---|---|---|
| 17RPK West End | -16.5 to 0.9; 23.9 to 0.0 | 96 % | 0.056 to 0.001 | 0.86 | 3.66 | **kept** |
| 17RPL north of it | -39.7 to 0.0; 23.9 to 0.0 | 100 % | 0.012 to 0.000 | 0.64 | 2.42 | **kept** |
| 17RPJ Bimini | -13.3 to 0.0; 36.5 to -0.6 | 98 % | 0.009 to 0.000 | 0.72 | **4.21, missed** | left as it was |
| 17QNG Cay Sal | -40.3 to -0.4; **33.4 to -5.3, missed by 0.3** on 4 km | 99 % | 0.022 to 0.000 | 0.68 | 3.98 | left as it was |
| 18QTK 77 W 22.4 N | -9.3 to 0.7; -29.7 to -0.7; 18.3 to 0.0; 22.7 to -1.7 | 97 % | 0.000 to 0.000 | 0.80 | 3.38 | left as it was: **dark smudge in the middle** |

- 17QNG was levelled a second time after its first result had missed the same border (-7.9). The second result is the one shown.
- The smudge in 18QTK was named by the first reader and is made by the levelling: the middle is now about 10 grey levels darker than the edges; neither the old picture nor the unlevelled new one shows that.
- **Kept squares:** readers named ripples off West End. They are sand waves: two halves of the dates that share no scene agree at 0.95. They also found the far west very dark. That is the recorded water without glint; levelling only touches the strip along the east border.
  A little fine noise shows west of the old seam at zoom 15.
- The three finished medians are kept in `data/work/bahamas/mayaguana-1259/left-out/`, their pictures in `/data/runner/reports/gisnav-mayaguana/not-used/`.

## 5. Proof that nothing else changed
- **Pictures:** in imagery-s2 37,356 of 38,262 tiles are byte-equal, 906 differ; in imagery-composite 103,918 of 106,132, 2,214 differ. All differing tiles touch the areas. In them 0 of 5.4 million pixels outside the areas changed. No tile is gone or added.
- **`prove.py` still ends with "FAIL" for both files.** The only reason is an extra test of mine on the file header: it also compares `tile_contents_count`, the number of different tiles, which must change (37,234 to 37,221 and 100,838 to 100,705).
  Bounds, zooms, tile type and metadata are equal. I left the test as it is; it is not one of the committed rules.
- **Reproduction:** the old picture drawn again with the same code equals the store in all 152,833,295 pixels compared.
- **Depths and routing:** all 803 files of the live pack still have the checksums taken before the work. The install touches no file but those of section 1.

## 6. Seams and cloud rests that remain
Steps in grey levels, median over the border; the whole table is in `survey-after.json`, cloud rests per quarter degree in `clouds-after.json` (both in `data/work/bahamas/mayaguana-1259/`).

| Where | Step | Length |
|---|---|---|
| Cay Sal, 79.92 W, 23.50 to 24.13 N | 40 | 72 km |
| Bimini, 78.91 W, 25.22 to 26.05 N; and 25.30 N, 79.18 to 78.93 W | 13; 37 | 94 km; 28 km |
| 77.0 to 76.86 W at 22.60 N; and 77.02 W, 22.26 to 22.55 N | 30; 18 | 18 km; 34 km |
| Cay Sal south, 23.50 N, 79.91 to 78.95 W | 19 | 52 km |
| South of the Great Bank, 22.60 N, 76.84 to 75.89 W; and 75.88 W, 22.07 to 22.60 N | 13; 10 | 100 km; 60 km |
| Acklins east, 73.93 W, 22.36 to 22.60 N | 15 | 26 km |
| Plana Cays, 22.60 N, 73.86 to 73.45 W | 15 | 18 km |

Single pieces are stronger off Grand Bahama (77.88 W, up to 72) and at 24.37 N, 77.88 to 76.97 W (up to 78), where the median is under 6.

Cloud rests over 12, the largest areas: Cay Sal (80.25 to 79.75 W, 24.0 to 24.25 N) 23 and 14 km2; the bank at 75.75 W, 21.75 N 19 km2, and at 75.5 W, 22.0 N 14 km2.
As a share of the deep water, Acklins east (74.0 W, 22.25 N) is worst with 6.4 %, 6 km2.

## 7. Pictures
`/data/runner/reports/gisnav-mayaguana/`: `<place>-z<zoom>-pair.jpg` (left 0.1.29, right new) at phone size, zoom 8 to 15. `reader/` and `key.json` are the blind sheets, `first-round/` those of the first reader.

PICTURES READY: YES
