<!-- search: 2026-12-27 | small | Custer Gallatin motor vehicle use map 2025 2026 GalMad Absaroka-Beartooth MVUM, forest maps page and its web archive copies | the 2025 sheets of all four districts found; a 2026 Absaroka-Beartooth edition seems to exist, not reachable -->
# Printed vehicle maps of four Montana districts, read in: build 1b (Greater Yellowstone)

Date: 2026-12-27. Task #1184. Reader: the owner, and build 2 (#1176). A **work build**: no release.

PRINT READY: YES
Reason: all printed tables are read (twice, no difference) and are on the roads. No road was found open by mistake in 71 test places. The limit of 19 in 20 is
met at Hebgen Lake (31 of 32) and **narrowly missed** at Gardiner (31 of 33) and Bozeman (5 of 6); every miss says "closed" or "not known" where the print says open.

## In plain words

**Tap a forest road near Hebgen Lake, Gardiner, Cooke City or Big Sky** and the card now says open or closed today, the months, and which vehicles. Horse Butte Road:
"Open to cars today (1 Jul). Closes 2 Dec. Side-by-sides, ATVs: No." The card names the printed map and its edition (2025).

| Roads in the map's box, km | Known before | Known now | Not known before | Not known now |
|---|---|---|---|---|
| Hebgen Lake | 221 | **457** | 283 | 108 |
| Gardiner | 58 | **161** | 168 | 66 |
| Bozeman | 13 | **24** | 11 | 1 |
| Livingston (Yellowstone district) | 0 | 0 | 0 | 0 |

- **Livingston:** only its southern edge lies in the map's box, without a forest road. Its trails already said "no motors".
- **Motor trails** open in season, Hebgen Lake and Bozeman: 68 → 141 km. The forest's data called some closed all year and open in summer at once.
- **Still not known, and why the card says so:** "the printed map does not show this road" (112 km; such a road is closed to motors) or "the printed map draws a road here, but gives no dates that fit" (43 km).
- **E-bikes:** allowed on the motor roads and motor trails of the Gallatin/Madison map. The Absaroka-Beartooth map says nothing: "not known".
- **A warning printed on the map:** motor trails in the Hyalite Porcupine Buffalo Horn area are open under an interim order that can change at any time. The card of the motor trails says so.

Pictures before and after: `/data/runner/reports/gisnav-landuse/build-1b/`.

## The maps

Custer Gallatin National Forest, motor vehicle use maps, **2025 edition**, files of 1 April 2025. The live site refuses automatic reading (error 403); these are the web archive's copies of the official files.

| Sheet | Districts | sha256 begins |
|---|---|---|
| [Gallatin/Madison front](https://web.archive.org/web/20250926211647id_/https://www.fs.usda.gov/sites/nfs/files/r01/custergallatin/publication/GalMadMVUMFront2025.pdf) | Bozeman, part of Gardiner | 963154a0e58117dc |
| [Gallatin/Madison back](https://web.archive.org/web/20250926044005id_/https://www.fs.usda.gov/sites/nfs/files/r01/custergallatin/publication/GalMadMVUMBack2025.pdf) | Hebgen Lake | 5da25c7d29ba9e01 |
| [Absaroka-Beartooth west](https://web.archive.org/web/20250926035833id_/https://www.fs.usda.gov/sites/nfs/files/r01/custergallatin/publication/AB_MVUM_West_Front_2025.pdf) | Gardiner, Livingston | fe98449767951f63 |
| [Absaroka-Beartooth east](https://web.archive.org/web/20250926045446id_/https://www.fs.usda.gov/sites/nfs/files/r01/custergallatin/publication/AB_MVUM_East_Back_2025.pdf) | Gardiner (Cooke City) | 5bb07fd50953a3f5 |

**Edition:** on 13 May 2026 the forest's page still linked the same Gallatin/Madison files. The Absaroka-Beartooth links had changed since 9 April 2026, so **a 2026 edition probably exists**. Out of reach:
[west](https://www.fs.usda.gov/media/266822), [east](https://www.fs.usda.gov/media/266821). The card says "a newer edition may be out".

## How it was matched

- 485 table lines, two readers who did not see each other's work: **0 differences**. Roads go by number and milepost, trails by number and name; a stretch the map does not draw gets no dates.
- **Drawn on the map, missing in the data:** 198 pieces. Two readers read number, line and season band from 152 black-line cut-outs (46 are grey public roads); 16 known roads were mixed in, both got all 16 right. 78 pieces (40 km) fit the table and took its dates.
- **When sources differ**, the printed map wins for the same road, because it is the legal list: over the closed-road list (37 km now open in season) and over a bare "private" in OpenStreetMap (18 km). [Decision 0065](../decisions/0065-who-may-use-a-road-or-trail-today.md), item 12.

## Tests

| District | Readable places on roads we draw | Right | Misses |
|---|---|---|---|
| Gardiner | 33 | 31 | Ash Mountain, Darroch Creek: closed (OpenStreetMap: motors private) |
| Hebgen Lake | 32 | 31 | Romsett Road: not known |
| Bozeman | 6, all there are | 5 | Red Cliff campground: closed |

- Drawn at random in two draws, the first before the dates went in; the readers never saw the map's answer. **The repairs came after both draws were seen**: as first scored, 32 of 40 and 22 of 31 were right, none open wrongly. Hebgen Lake's 31st came with the last repair below.
- Not counted: 4 places where our map has no road (6915, 6778, 1680, 1734), 4 where the reader could not tell the number.

**A fresh checker** then compared the drawn sheets with the map every 10 m. First pass: no whole road wrongly open, but side roads took the dates of the road they leave (0.8 km). Repaired. Second pass:
**no stretch over 100 m is open to a vehicle the print does not allow there**; tails of 40 to 50 m remain at a few junctions (FS 6906-F, Bannock Trail, Fs 1780). A last step brought back 2.0 km of right answers;
it was compared by script only: 0.2 km of it lies more than 25 m from the printed line, in bits of up to 64 m.

**Two older faults, repaired:** where two district outlines overlap, the build used either district's rules by chance. Now both count, and 7 km of trails outside these districts show their winter closure.
Trails that OpenStreetMap marks "motor vehicles no, motorcycles yes" were closed to motorcycles too; this was found through the missed Red Cub Trail. Now the agency's list decides: 28 km more open in season,
20 km of it in these districts. Red Cub (16 July to 14 October), Oil Well Road and Lower Buck Ridge Trail then agree with the print.

**Left on the strict side:** Wapiti Creek Road 2522, 1.8 km, opens 1 July instead of perhaps 16 May (the data's mileposts jump); Crevice Road near Jardine, 170 m, closed 15 October to 1 December
though it is a public through road; Red Cliff and Lonesomehurst campground loops, closed.

## For build 2 (#1176)

- **Code and settings:** `src/gisnav/config/mvum_printed/`, `src/gisnav/config/landuse.yaml` (section `printed`, sources `gp` and `ap`, notes), `src/gisnav/land/printed.py`, `landuse.py`. They come with this merge.
- (Replaced by [build 1c](2026-12-27-land-use-build-1c.md): 2026 edition for Gardiner and Livingston, its own work root.)
- **Work root to start from**, instead of build 1's: `data/work/greater-yellowstone/landuse-build1b/root/` (`data/` and `packs/`). Same downloads as build 1; only `land.merge`, `land.tiles` and `assemble.pack` ran again. Land tiles: 37.0 MB.
- The other packs' files are not touched; the overlap repair reaches them with build 3.

Checks: `scripts/oneoff/landuse_b1b_*.py`, `tests/test_landuse_printed.py`. Readings, cut-outs, fresh check: `data/work/greater-yellowstone/landuse-build1b/`.
