<!-- search: 2026-12-27 | none (the two PDFs were given) | Custer Gallatin Absaroka-Beartooth motor vehicle use map 2026 against 2025 | same tables, same routes; only edition, texts and labels differ -->
# The 2026 vehicle maps of Gardiner, Cooke City and Livingston: build 1c (Greater Yellowstone)

Date: 2026-12-27. Task #1186. Reader: the owner, and build 2 (#1176). A **work build**: no release.

PRINT READY: YES
Reason: both sheets are the 2026 edition, and their route tables and drawn routes are the same as in 2025. No road or trail changed its answer, so the tests of
[build 1b](2026-12-27-land-use-build-1b.md) still hold, with its two narrow misses (Gardiner 31 of 33, Bozeman 5 of 6; none open wrongly).

## In plain words

**The forest printed the same rules again for 2026.** Around Gardiner and Cooke City the same roads are open, in the same months, to the same vehicles. What changes on the card: it names the
**2026 edition** (24 March 2026) and no longer says that a newer map may be out. Hebgen Lake and Bozeman stay on their 2025 map.

| Roads in the map's box, km | Open all year | Open in season | Closed all year | Not known |
|---|---|---|---|---|
| Gardiner, before and after | 11.5 | 100.5 | 48.8 | 65.9 |
| Livingston, before and after | 0 | 0 | 0 | 0 |

Livingston: only its southern edge lies in the box, without a forest road.

## The sheets

| Sheet | Edition on its face | File made | sha256 begins |
|---|---|---|---|
| [West, front](https://www.fs.usda.gov/media/266822) | cover "2026" | 24 March 2026 | 1a29b51edd5202ec |
| [East, back](https://www.fs.usda.gov/media/266821) | "Absaroka Beartooth East MVUM 2026" | 22 December 2025 | 5b006f1a84ece0d3 |

Validity, printed on the cover sheet: from the date on the cover until the next map replaces it. Which link gave which file is inferred from the file names; the sheets' own titles confirm west and east.

## 2026 against 2025

| | West | East |
|---|---|---|
| Table lines | 48 | 92 |
| Added, removed, changed | 0, 0, 0 | 0, 0, 0 |
| Designated roads and trails added, removed, moved | 0, 0, 0 | 0, 0, 0 |

- **Tables:** each is one picture in the PDF, and both years hold the same picture (largest difference 42 and 2 of 255; two cells with different text differ by at least 90).
- **Drawing:** every point of a road or trail line of 2025 lies within 9 m of a 2026 line, the season bands within 8 m both ways. The black ink was compared as well (51 m tolerance; it also covers
  the motorcycle trails, drawn as dots). As a control, 680 m of line was rubbed out at 40 places per sheet: all 80 were reported.
- **What did change:** typing errors, the web address, signs such as "To Big Timber", a few names moved, and six roadside-camping dots fewer on the west sheet (our map does not show those dots).
- With no changed line there was nothing to read twice and no road to draw for the test. Instead a script compared all 43,330 road and 14,791 trail pieces of the two builds: **every answer and shape is the same**.

## The two Gardiner misses: left as they are

Ash Mountain and Darroch Creek are closed on our map because someone marked the **last few hundred metres** "motor vehicles private" in OpenStreetMap. The print shows them open. In these districts only four
such pieces exist (2.2 km; the others are the end of Palmer Creek Road and a spur at Darroch Creek), all road ends near Jardine; the main part of Ash Mountain Road is right. That is not a general fault, and
[decision 0065](../decisions/0065-who-may-use-a-road-or-trail-today.md), item 12, says that such a motor tag still closes; there may be a gate. The error is on the strict side.

## For build 2 (#1176)

- **Work root to start from**, instead of 1b's: `data/work/greater-yellowstone/landuse-build1c/root/` (`data/` and `packs/`). Keep `landuse-build1/root/data/raw/` too: the downloads are read from there. 1b's root is unchanged.
- **Settings**, with this merge: `src/gisnav/config/landuse.yaml` (source `ap`, notes `noprint` and `shown`); the tables are now `mvum_printed/custer-gallatin.tsv` and `custer-gallatin-shapes.geojson`,
  without a year in the name. No program code changed.
- Against 1b only the card texts differ (`landuse.json`, `styles/day.json`, `features/land.gpkg`, `manifest.json`); `land.pmtiles` is the same file.

Checks: `scripts/oneoff/landuse_b1c_editions.py`, `landuse_b1c_same.py`, `tests/test_landuse_printed.py`. Outputs: `data/work/greater-yellowstone/landuse-build1c/` (`editions.txt`, `same.txt`; line comparison `inframe.py`, `stray.py`).
