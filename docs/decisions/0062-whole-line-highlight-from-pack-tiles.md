# 0062 A picked trail, road or track is drawn whole from the pack's own tiles; roads enter the search index
Status: ACCEPTED (owner, 2026-12-25, box chat: "GISnav 58 yes")
Date: 2026-12-25

## Context
Owner, 2026-12-25: "We need to add a feature to GISnav that allows us to highlight the full trail, road or track when
searching those." Find knew trails only, and drew a pin. The packs on the phone already hold every road and trail in
`tiles/land.pmtiles` (z13); only 13 to 60 % of the pieces carry a name or number.

## Decision
1. **Geometry from the pack's tiles.** The viewer reads the z13 tiles a line runs through, keeps the pieces with the
   line's key, cuts off the tile buffer, joins them and draws one line (`viewer/highlight.js`).
2. **The index names the tiles, not the shape.** Each road, track and trail is one row with its tile list
   (`gisnav.lineindex`; pack format 0.2.3). Future packs carry the rows in `search/names.json`; packs already out get
   them from a file of the viewer's site named after their land archive, kept on the phone with the pack.
3. **One line** is all pieces with the same number (however written: FS 82 = FR 082 = Forest Road 082) or the same
   name, whatever their class, trail and road together, within a gap: Interstates and US highways the whole pack;
   state routes 25 km; county, forest and other numbers 5 km; trails 5 km (25 km for a designated route: "... Heritage
   Trail", "... National Recreation Trail"); other names 2 km. Two long parts of a name also join over a gap of a
   quarter of the shorter one, at most 25 km. Ramps (`*_link`) and railways are left out.
4. **Nothing is guessed.** Pieces without the name or number stay a gap. Two roads of one name are two rows, told apart
   by the nearest town.
5. **Length** counts a divided road, a one-way pair, or a trail two agencies surveyed (within 100 m) once.

## Alternatives considered
Measured on the packs of 2026-12:

| way | Greater Yellowstone | South Florida | Sierra-Tahoe | |
| --- | --- | --- | --- | --- |
| rows with tile lists (chosen), zipped | 0.19 MB | 0.36 MB | 0.62 MB | Salish 1.45, Canyon 0.32, Bahamas 0.05 MB |
| lines themselves, 5 m accuracy, zipped | 0.84 MB | 1.13 MB | 1.83 MB | names and boxes come on top; coarser than the map |

- *A geometry file per pack*: 2 to 4 times larger, a second copy that can differ from the map. Reading the tiles takes
  0.05 to 0.6 s for the longest lines (I 75 47 tiles, US 89 83, Pacific Crest Trail 137; Chromium and WebKit on the box).
- *queryRenderedFeatures*: sees the screen only.
- *All tiles in the line's box*: US 89's box in Greater Yellowstone holds 25 times the tiles it uses. Kept only for a
  trail of an old index whose lines file is not on the phone.
- *Building the index on the phone by reading every tile*: no download, but 2 to 10 s of work per pack on the box, more on
  the phone, and the grouping of 100,000 names on top.
- *Feature ids per row*: names and numbers already identify the pieces; ids would add about 6 bytes for each of the
  18,000 to 200,000 pieces of a pack.

## Consequences
- Checked on all six packs: the pieces found in the tiles add up to the length in the source data
  within 0.4 %. 92 of about 169,000 names differ by more than 2 %: mostly short lines the tiles smooth.
- A trail whose pieces carry only local names shows as the named parts. OSM route relations would close those gaps; the
  land step does not read them. It would be a pack rebuild.
- The rules live twice (Python and JavaScript); `tests/fixtures/line-keys.json` holds both to the same answers.
- After a land rebuild a pack carries the rows itself; until then `python -m gisnav.search --lines <region>` must run for
  a new land archive (tests/test_line_index.py fails otherwise). The six files add 11 MB (3 MB zipped) to the repo.
- Memory on the phone: the index of the open pack, 25 MB for Salish-Cascades (8 MB South Florida), and under 5 MB for a
  line (it stops at 300,000 points; the longest here has 33,000).
