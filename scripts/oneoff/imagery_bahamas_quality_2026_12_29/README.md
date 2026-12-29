# Mended squares stored with finer compression, task #1265: written before the test tiles were encoded and before any pair was drawn

**Squares:** Mayaguana (18QXK, 18QYK), 17RPK, 17RPL of #1259; 17RPJ (Bimini) and 18QTK (bank at 77 W 22.4 N) as levelled by #1261. Same medians, checksums unchanged, no new levelling.
17QNG (Cay Sal) stays out: its border step fails.

**Changed: only how a tile is stored.** One WebP step at quality Q instead of two (90, then 87), and never as one flat colour (decision 0024 d does that to nearly even tiles).
Tiles that also hold unchanged pixels stay lossless, as before. Every other tile of the pack stays byte for byte.

## Rules
All rules of `../imagery_mayaguana_2026_12_28/README.md` (1 to 8 for Mayaguana, a to f and 8 for the others) stay as they are, with the programs of #1259 and #1261. One is added:

- **g. Flat tiles.** Share of flat one-colour tiles, not above that of the old picture (0.1.29) in the same square. Counted by `flat.py`: whole opaque tiles that lie inside the square, flat = no colour varies by more than 2 levels.
  Added before the new files were drawn: a flat tile that went through two WebP steps ripples by up to 8 levels, so tiles in which no colour's spread reaches 1 are counted too (17RPL in #1259: 13 by the first count, 21 by the second). Both counts must hold.
  Judged for each of the two files: imagery-s2 (zoom 8 to 14 together) and imagery-composite (zoom 15). Zoom 14 is shown as well.

A missed line is a miss. Bimini or the bank missing one: that square stays as in 0.1.29.
A square of #1259 that misses a rule it held in #1259, misses g while #1259's version does better, or in which a reader names a fault that #1259's version does not have: that square keeps #1259's version.

## Quality Q: chosen on test tiles before any pair is looked at
Test tiles (`quality.py`): the zoom 14 and zoom 15 tiles of one zoom 12 block of Bimini, the one with the most nearly even tiles, and of the block in the middle of the bank (76.94 W 22.42 N).
Tried: 87, 90, 92, 95, 97. Q is the **lowest** that on both blocks and both zooms has (1) no flat tile and (2) no visible block: block edges (`blocky.py`: mean jump across WebP's 16-pixel lines over the mean jump elsewhere)
not above those of the old picture in the same tiles. If none reaches (2), Q = 95, and that is said.

## Pairs for the readers
0.1.29 against new at the 12 places of #1261 (Bimini, bank). For the squares of #1259 the question is whether finer storage makes them worse, so #1259's version against new, at zoom 13, 14 and 15:
`mayaguana-west`, `mayaguana-seam-south`, `grand-bahama-nw`, `west-end`. Mixed in one random order; the readers get the numbered sheets and one question only: which is the better satellite picture, and what disturbs you in each?
A named fault is checked in the files: made by our work = counts; recorded sea or bottom = does not, and is said.
