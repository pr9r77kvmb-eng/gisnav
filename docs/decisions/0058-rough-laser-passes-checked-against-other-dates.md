# 0058 A laser pass flown over rough sea is left out of a tile where another date contradicts it (changes 0032's ruling "all passes stay")
Status: ACCEPTED (owner, 2026-12-25, box chat: "Yes", to steps 1-6 of the #1078 plan "with the dropped rough-sea laser passes")
Date: 2026-12-25

## Context
0032 takes every ICESat-2 pass as truth. On 2026-12-02 the owner ruled to leave the suspect passes of 2018-12-27 in ("all
passes stay"). Tile 17RQL, north of Little Bahama Bank, then failed the 2 % rule (true under 3 m, shown over 5 m) and 2,373 km2
stayed blank. 128 of its 137 failing samples came from one pass, track 370 on 2024-10-10, flown while Hurricane Milton was about
200 km away. It reads 1.1 m where two other dates read about 5 m (research note 2026-12-25-bahamas-sources-review.md).

Sentinel-2 settles what it saw. The bank was milky from shore to shore on 2024-10-11, the day after, and
every bar and channel was back, unchanged, on 2024-10-26. At the 128 places 24 pictures before and 24 after give the same
depth (6.6 and 6.3 m; no place under 3 m after). The laser came back from stirred-up mud, not from a new shoal.
(Research note 2026-12-25-bahamas-batch-laser-passes.md; picture in the owner's report folder.)

## Decision
1. **Sea first, depth second.** A pass is judged first by the scatter of the sea surface in it (class 41 photons about the
   modelled surface). The limit is median + 3 x 1.4826 x MAD over all 165 passes held, fixed before any score was looked at:
   **0.3617 m**. Passes fetched later face the same limit.
2. **Only a rough pass can fall, and only where contradicted.** In one tile, its samples are compared with every other date within
   100 m. It falls as a whole within that tile when at least 20 samples differ by over 2 m from all other dates there and at most 10 %
   of the deciding samples agree with one (within 1 m). Elsewhere it stays.
3. **A calm pass is never dropped**, whatever other dates or our own model say. The passes of 2018-12-27 are calm
   (0.24 and 0.23 m) and stay, as ruled. So does the Bimini shoal pass of 2024-03-17 (0.19 m), which three other dates confirm.
4. **Before a pass falls for a false shoal, pictures from before and after are looked at.** If the bottom changed, or the pictures
   cannot tell, the pass stays and the place is marked as shoal.
5. **The list is written by hand** in `regions.yaml` (`rules.sdb.dropped_passes`); `python -m gisnav.sdb passes` only reports.
   Today: track 370 of 2024-10-10 in 17RQK and 17RQL. The same pass stays in eight other tiles. Item 8 adds one calm pass.
6. **Witness dates are kept apart** (`raw/icesat2-atl24/witness`): never fitted, never scored.
7. **Dates added for a tile with too few passes count in that tile only** (`bins-extra`, `rules.sdb.added_dates`), never in the shared
   model. They were fetched for 17RPL and 18RVN, not chosen by any score. 18RVN uses them and passes. 17RPL still fails with them, and
   its neighbour 17RPK, drawn today, would fail too, so there they are left out and reported.
   This was settled after the scores were seen, by the plan's test that no tile drawn today may fail.
8. **One calm pass falls by the owner's word, not by the rule** (amended 2026-12-25, task #1100). Asked about track 1376 of 2018-12-27 (item 52), the owner:
   "Yes, for this one pass, after the same picture check from before and after". 47 or 48 pictures a tile say 5-6 m before and after, no place under 3 m; the scene of the day shows
   milky water. It is left out of 17QPG and 17RPH only and stays in 17RPJ and in the shared model. Item 3 stands for every other calm pass.
9. **Both tiles stay blank all the same.** 17RPH fails the 2 % rule on a real shoal at Orange Cay. 17QPG passes only because no shoal is left in its laser; on dates no fit has used it shows
   11.6 % of true shoals over 5 m, and 21 of 23 charted ones. It is kept blank by `rules.sdb.hold_tiles`, a list of tiles that pass their own score but failed on other evidence.
   This list is the task's default, open to the owner. (Item 11: tried again with more dates, same outcome.)
10. **17RPK stays drawn and routed as today** (item 53, the owner: "Keep it"); the added dates are not used there.

11. **Both tiles were tried again with every laser date not yet held, and stay blank** (amended 2026-12-26, task #1113). To "Shall I fetch the missing laser dates for the two Cay Sal tiles, 17QPG and 17RPH, and try them
   again?" (item 59) the owner: "Yes". 164 passes came in, 40 of them kept for the test by their position in the list. They bring real shoals at two reefs and the south-east rim of Cay Sal Bank and at Orange Cay. The limits of 0032 are
   unchanged. On held-out tracks 17QPG shows 21 % of true shoals over 5 m and 17RPH 11 % (limit 2 %). The 11 % are false readings in ones and twos that the task's rule did not check; without them 17RPH shows none of 197 over 5 m, but
   its test dates then hold only 11 true shoals of the 30 needed. 20 of 23 charted soundings under 3 m in 17QPG still read over 5 m. As for 17RPL (item 7) the dates are not used in the build, and
   17QPG stays in `hold_tiles`. Three of the new and test dates are milky days at the same bank edge as item 8, and a fourth is unsettled; none of them entered the fit where it was found false or unsettled. (Research note, section 13.)

## Evidence for the rule
- Three of 165 passes are over the limit. Track 1132 of 2024-03-01 (0.507 m) and track 507 of 2024-07-20 (0.368 m) agree with
  other dates nearly everywhere and stay. Of 111 pass files added for 17RPL and 18RVN 13 are rough; none is contradicted.
- Track 370 of 2024-10-10 (0.419 m): 17RQL 198 samples contradicted, 2 agree; 17RQK 352 and 3. On the Great Bahama Bank the
  same pass agrees: 17RQJ 150 against 1, 17RQH 162 against 1.
- Refit: 17RQL 6.9 % -> 0.56 % of shoals shown deep, passes; 17RQK passes its routing gate (2.3 % -> 1.5 %); 18RVN 3.7 % -> 0.83 %,
  passes. The other 43 tiles are identical cell for cell. The owner's 37 route cases do not change.

## Alternatives considered
- Drop by name, or drop what our model disagrees with: the score would choose its own truth. Rejected.
- Agreement between dates alone, without the sea state: a calm pass over a real, new shoal could fall. Rejected.
- Drop every rough pass: two of three agree with other dates, so good truth would be lost. Rejected.
- Keep all passes (ruling of 2026-12-02): 17RQL stays blank for a depth that was never there. Changed here.

## Consequences
- The fit reads the recorded lists. The shared (pooled) model keeps every pass as before: taking 440 of its 1,078,425 samples out moved
  8,577 km2 of other tiles over 0.3 m deeper and failed the boat check by one place.
- 17RQL leaves `route_only`: it is drawn and routes on its own.
- A storm can stir a bank for days: any later pass that is rough needs the same look before it is trusted or dropped.
- The rule says nothing about calm milky water. Such a pass stays in and can blank a tile. Track 1376 of 2018-12-27 was one (item 8); track 606 of 2022-01-30,
  not held, is another at the same place, and so are track 431 of 2023-01-17 and track 1376 of 2023-12-18 (not held either). Any further one that is held goes to the owner with its pictures.
