<!-- search: 2026-12-29 | own packs, masks and pictures only; nothing downloaded | black rim, round patches, imagery_shelf_margin | -->
# Bahamas pictures: a natural outer edge (task #1292)

For the owner (sections 1 and 6) and the next session. Before/after pictures, readable on a phone: `/data/runner/reports/gisnav-edge/before-after.jpg`.

**The black rim and the round black patches are gone, and no pack is needed: the fix is in the app only.** With Imagery on, the pictures now fade
into a light blue sea. It also works with the packs already on the phone (tried with 0.1.29 and 0.1.30). Nothing is released or pushed.

## 1. What changes on the phone
- **A soft edge:** where a picture shows only dark deep water, the sea colour of the map covers it, fading in over roughly 200 to 500 m (100 m where bright bank reaches the cut).
- **Light blue sea with Imagery on** (`#c9dbeb`) instead of nearly white. With Imagery off the map is exactly as before.
- **Download:** the app update grows by 0.6 MB. The picture files (447 MB) stay as they are.
- Not checked on the iPhone itself; the pictures come from the same viewer in a desktop browser at iPhone size.

## 2. The cause: confirmed
- The pictures are cut 800 m outside the 18 m depth line (decision 0045, the owner's wish of 2026-12-03). At the cut 40 % of the picture is nearly black and the map
  beside it nearly white.
- **It was the same in 0.1.29:** at zoom 11 both packs have the same cut, 0 of 25.9 million picture pixels differ.
- The round patches are single shallow cells of the world depth grid (GEBCO), each with its 800 m circle.
- **South Florida has no black rim:** its pictures end at the charted 30 ft line in blue-green water (2 % nearly black in the Sentinel-2 layer, 0 % in the aerial
  one). They do end sharply. It was left alone.

## 3. What was tried
All on the real pack at iPhone size (393 x 852, scale 3).

| Way | Result |
|---|---|
| a. Dark sea, style only | The rim blends in, but most of the screen turns nearly black. Contours and route lines fall to 2.1 to 2.8 to 1 on it, so every line would need a second colour. |
| b. Fade only, sea stays nearly white | Rim and patches gone. The sea still looks like paper next to the picture. |
| **c. Fade and light blue sea (chosen)** | Looks like sea. Every line type stays readable: 3.9 to 1 or better (soundings 10, routes 6.6, deep contours 5.4). |
| d. Fade and medium blue sea | A little closer to the picture, but contours drop to 3.0 to 1 and the purple area lines to 2.4. |

## 4. What the patches show, and what is hidden
The depth line has 463 pieces; 439 are under 3 km². Every one was measured in the zoom 14 picture. Seabed, reef and sand have green well above red; deep water and
rests of cloud do not. Deeper ridges and walls have lost the green but stand out in blue.

| What the picture shows in the patch | Patches | Now |
|---|---|---|
| Nothing: dark water, sometimes a rest of cloud | 220 | 191 covered, 21 in part, 8 kept |
| Seabed, reef, beach or shore | 217 | 114 kept, 102 keep the part that shows it, 1 covered |
| White water or rock | 2 | kept |

- **The one covered patch** shows seabed only where it touches the bank next to it, and there the bank's own picture stays.
- **Listed dangers always keep their picture** within 200 m, whatever it shows. Of the 79 charted rocks, 49 obstructions, 29 wrecks, 54,061 coral heads, 467 unverified rocks
  and 518 OpenStreetMap reefs, rocks and wrecks, none is covered. The outlines of 4 large OpenStreetMap reef areas touch the fade at the cut.
- Charted water under 60 ft keeps its picture too. Four charted soundings of 37 to 45 ft lie right at the cut, inside the fade; their figures are drawn as before.
- Of 22.6 million cells (69 m) that show seabed, 975 are covered, all at the cut: the edge itself has to fade somewhere.

**An independent check broke an earlier version; the faults it found were fixed.** It read the pictures its own way (texture and colour at zoom 13).
- No listed danger was hidden, and the banks were clear.
- It found three places visible in the picture but covered: the shelf edge at 22.70 N 78.02 W, a reef-like band at 26.28 N 77.02 W, and a sunken ridge at
  22.02 N 76.14 W. All three show now.
- It found pale rims about 200 m wide round 14 holes inside bright bank. They are now about 100 m, only as wide as the edge needs.
- Its hazard and depth-figure scripts were run again on the final file; the counts above agree.
  Its search for hidden seabed was run again too: the 24 strongest hits, looked at by eye, are dark navy or a slope right at the fade, with no reef or ridge among them.

**Still covered, on purpose:** faint navy tones that take shape only when the picture is brightened, about 540 km² in all by the check's measure. The largest: 21.83 N 75.63 W (49 km²),
25.73 N 77.74 W east of the Berry Islands (33 km²), 23.51 N 75.49 W (33 km²), and three near 22.0 N 75.3 W (26, 26 and 12 km²). Some of it may be deep seabed.
A looser rule was tried and brought dark blobs back east of the Berry Islands.

## 5. How it works, and the proof that nothing else changed
- `src/gisnav/imagery/edge.py` makes the cover (`python -m gisnav.imagery.edge build`, about 1 minute): `viewer/edge/bahamas.pmtiles`, zoom 8 to 11.
  `viewer/edge.js` lays it right above the pictures and under every line, figure and mark. If the file cannot be read, the pictures show as before.
- **Same map, old viewer against new** (`same_map.py`): at two places, Imagery off and on, every drawn feature is identical (772 to 2,036 per view). With Imagery off no layer differs. With it on,
  the cover is added and three fill colours change (open sea, charted depth areas and dredged areas from 60 ft).
- No pack, depth, routing or figure file was changed, so routes are the same.
- The blue is close to the chart's 12-30 ft colour. That is why charted water changes only from 60 ft: the two never touch.
- The Symbols page has one new line for the light blue.
- Tests: `tests/test_edge.py` (14): rim covered, bank clear, reef, white water, listed rock and deep ridge kept, narrow rim at holes, older pack, missing file, offline from the phone's storage.

**Limits**
- After a build with new pictures or a new outline, run the build command again and stamp the app (`scripts/stamp_sw.py`). A changed outline without that would show old edges.
- A thin dark line stays along steep walls: that is the real drop-off in the picture.
- A lone ridge or an outer reef line now stands in the light blue as a dark strip (22.02 N 76.14 W, 23.9 N 75.1 W, off Great Harbour Cay): something shows there, so it stays.
- North-west of Cay Sal some charted areas stay nearly white: the chart says 30 to 300 or 600 ft, so they are not called deep.
- **Seen, not changed: satellite depth figures in black water.** 2,303 of the 56,877 satellite figures under 20 ft (4 %) stand where the picture is dark and now covered,
  so the water is probably deep and the figure wrong. They were hard to see on black and now stand out on light blue. Largest groups: 23.18 N 75.06 W (399),
  22.92 N 75.82 W (265), 22.11 N 75.21 W (220), 25.20 N 76.15 W (197), 25.56 N 76.60 W (146), 24.62 N 76.06 W (137); also 0, 3 and 14 to 17 ft east of the Berry Islands.
  They deserve a check of their own.

## 6. For the owner
Look at the before/after sheet. If you like it, the app update can go out without a pack release. If you prefer the white sea, it is one colour in two files plus a rebuild of the cover.

EDGE READY FOR THE OWNER: YES
