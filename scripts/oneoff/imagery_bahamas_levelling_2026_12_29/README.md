# Second levelling of Cay Sal (17QNG), Bimini (17RPJ) and the bank at 77 W 22.4 N (18QTK), task #1261: written before the run that counts

**Rules: unchanged**, those of `../imagery_mayaguana_2026_12_28/README.md` (a to f and line 8), same programs, same pack of today (0.1.29). One new try per square.
A square that misses any line stays as in 0.1.29. Pictures drawn again: the same ten dates per square as #1259 (an offset per date, median, no glint).

## Why the three missed
- **18QTK, dark smudge:** the new picture is about 30 grey levels darker than its brighter neighbours. The offset fell with the distance from the border (weight 0.7 in the middle), so the middle stayed darker: a hollow made by the levelling.
- **17RPJ, slope 4.21 (line 4.0), and 17QNG, 5.3 (line 5.0) on the 4 km south border:** the offsets of several borders were mixed first and made gentle afterwards.
  Where two neighbours disagree at a corner, each border took half of the misfit; that is much on 4 km of border and nothing on 72 km.

## What is changed: the levelling only (`level.py`)
1. **One surface over the whole square instead of a strip of 9 km (30 km in 18QTK).** At the borders it takes the difference to the neighbour, between them it is the most even surface possible.
   Such a surface has no hump or hollow of its own away from the borders, so it cannot make a smudge in the middle. It is also the longest and gentlest way from one border to the other.
2. **The slope is a condition of the fit**, 3.3 grey levels per km for each colour. The measure of rule (e) can then reach 4.0 at the very most.
   (Pilot: with 3.6 the measure showed 4.17 at a kink, because it takes the slopes east and north from different cells.)
3. **Corner misfits are shared by border, not by kilometre** (a short border counts up to 4 times per km).
4. Same settings for all three squares; no special value per square as in `feather.py`. Bimini is levelled to the mended West End of #1259, not to the old one.

**Dates:** looked at again for Bimini (30 clear dates). The bright tongue that the two southern neighbours show at the south-east corner is missing on the clear dates without glint: it is their spring water.
The dates stay; the darker pool there is recorded water, and the join to the tongue is made by the slow offset.

**Pilot (allowed by the rules, to find settings):** on 17RPL, a square of #1259 that is not judged here, with a known false offset added. It came out again to 0.4 to 1.2 grey levels at the borders.
None of the three squares was levelled or measured with the new program before this file was committed.

## Pictures for the blind reader
The places of #1259 (`cay-sal` 79.92 W 23.85 N, `bimini` 78.92 W 25.45 N, `south-bank` 76.94 W 22.42 N) at zoom 9, 11, 13 and 15, and per square one more place at zoom 11 and 13 where the first try was weakest:
`cay-sal-south` 79.94 W 23.51 N, `bimini-corner` 78.98 W 25.36 N, `south-bank-corner` 76.86 W 22.55 N. Old picture = 0.1.29. A new fault named by the reader is checked against the unlevelled picture and the single dates:
made by our work = the square is out; recorded sea or bottom = it stays, and is said.
