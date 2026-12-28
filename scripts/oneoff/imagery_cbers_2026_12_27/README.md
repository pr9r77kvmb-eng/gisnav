# CBERS-4A layer (#1178): spot check, fixed before the areas were seen

Written 2026-12-27, before any scene of the three areas had finished downloading. Seen until then: the trial's pictures (#1167, #1168)
and one 10 km block at south-east Grand Bahama used to test the program.
Pipeline: `src/gisnav/imagery/cbers.py`; its settings are the trial's and are not tuned on these areas.

| step | script |
|---|---|
| download rows of the scenes | `fetch.py` |
| draw the spots, make the readers' sheets | `spots.py` |

## Rule
1. **Areas:** `acklins-one` (Acklins water where only one of the two dates is clear), `grand-bahama`, `exuma`.
2. **40 spots per area,** drawn evenly over the water where the layer would be drawn (alpha over 0.5). Seed **20261227** plus 0, 1, 2 in the order above.
   The list is saved to `spots.json` before any sheet is made.
3. **A spot is a square of 200 m.** A reader sees the layer, the raw black-and-white picture, Sentinel-2 and today's composite.
4. **False head:** a distinct dark or pale mark in the layer, inside the square, that comes from a whitecap, waves, glare, a cloud or its shadow, not from the
   bottom. The reader answers false, unsure or good, with a few words.
5. **Two readers** judge alone. **An area is built only if each of them finds at most 2 false among its 40.** Unsure spots are reported, not counted.
6. **Controls:** 5 spots per area where the program itself refuses the picture (cloud, shadow, waves), drawn as if it had not, are mixed in under neutral
   numbers. The readers are told that some exist, not which. A reader who calls fewer than 8 of the 15 false or unsure is replaced.
7. **No repair and second draw.** If an area fails it is not built. Near miss (3 of 40) counts as failed.
8. Beside it, for the report only: how many dark patches of a one-date picture at Acklins the other date shows too.

## Changes after the first area
- 19:30, after Acklins was read (reader A 1 false of 40, reader B 2; controls caught 2 of 5 each) and before Grand Bahama and Exuma were drawn: three of the five
  Acklins controls turned out to hold no trouble at all (shoreline, even grain). For the other two areas a control must lie on the program's own cloud or shadow, or on
  strong detail over an even bottom, 150 m from shore. The rule for building (point 5) and the 8 of 15 are unchanged.
