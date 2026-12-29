# Mending the Bahamas satellite picture at Mayaguana (task #1259): rules, written before any new picture was drawn

Everything is measured on the shipped picture files (imagery-s2 z13 for the measures) with `survey.py` and `areas.py`. Grey level = mean of R, G, B (0-255).

## Area that may change
- **Mayaguana:** 73.20 to 72.60 W, 22.20 to 22.52 N, water of the picture only. The picture there touches no other picture (200 m of nothing or more all round), so no outer
  margin is needed; the feather is inside, across the line where the squares 18QXK and 18QYK meet.
- **At most five other squares**, chosen by the sum of steps over 5 grey levels along their borders in `survey.py` on the pack of today:
  17QNG (Cay Sal, east border median -40), 17RPL (west of Grand Bahama north, -40), 17RPJ (Bimini, -13 east and +37 south), 17RPK (West End, -17 east, +24 north), 18QTK (77.0 W, 22.4 N, -30 north, +18 west).
  Only the pixels drawn from the square itself change; the feather lies inside it, the neighbours stay.

## How it is judged
| | Today at Mayaguana | Good areas today | Pass line |
|---|---|---|---|
| 1. Seam at 72.961 W, `mayaguana.py` (deep water west against east) | 15.3 and 34.0: 18.7 | lines 0.6 and 1.2 km beside all borders: 2.8 (3 in 4), 7.3 (19 in 20) | 5 or less |
| 2. Seam, border pieces of 2 km (`survey.py`) | 15.0 | as above | every piece 7.3 or less, or no more than 1.5 times its own control lines |
| 3. Cloud rests: red more than 12 off its own 1.5 km median, share of deep water | west 0.132, east 0.098 | 9 neighbours: 0.003 to 0.065, middle 0.009 | 0.030 or less in both halves |
| 4. The same, more than 6 off | 0.206, 0.254 | 0.025 to 0.175, middle 0.050 | 0.100 or less |
| 5. Old measure, over the median + 12 (also counts the blue slope) | 0.302, 0.184 | 0.137 to 0.264, middle 0.201 | reported, no line |
| 6. Bottom detail over the bank, old against new where the old is clear (10 to 60 m detail, correlation; shift) | | | 0.6 or more; 0.5 pixel (5 m) or less |
| 7. A fresh reader, pairs in random order, not told which is which | | | the new one is chosen at Mayaguana in most pairs, and no new fault (edge, blur, false colour, hole) is named that is really there |
| 8. Outside the changed areas | | | every tile byte-equal; in tiles that hold both, every outside pixel equal |

Another square is kept only if (a) the median step of each of its borders over 5 today falls to 5 or less, (b) the sum of steps over 5 falls by 70 % or more, (c) measures 3 and 4 inside it are no worse
than today, (d) line 6 holds, (e) the added correction changes by no more than 4 grey levels per km, (f) the reader names no new fault. If not, that square stays exactly as it is.

**Near miss:** a missed line is a miss. Mayaguana missing 1, 3, 7 or 8 = "PICTURES READY: NO", the old files stay. Missing 2, 4 or 6 narrowly is reported and decided by the reader's view. One pilot
run is allowed to find the settings (number of dates, feather width); lines do not move after it.
