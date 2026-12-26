# 0063 Bahamas depth fixes after the whole-batch check: NOAA's lidar soundings in the fit, a blank rim, patches closed (amends 0032, 0058)
Status: ACCEPTED (owner, 2026-12-26, box chat, answers quoted below). The verdicts follow rules written down before the pictures, laser dates and scores were opened
Date: 2026-12-26

## Context
The check of the whole batch (#1085) failed on one condition: places open where the laser says too shallow. Five owner items hung on it. The owner's answers:
- **Items 61, 65, 69.** "Shall I check the picture from that day and, if it shows the pass was faulty, drop the pass west of Andros only, keep the 13 places open and look again at places 1 and 8?" "Yes".
- **Item 68.** "Shall I close all 42 places, including the one off Bimini, before any new Bahamas pack is built?" "Yes, unless there are other methods to close this uncertainty."
- **Item 66.** To the plain blank strip of 1 km: "Why can't we fit our measures to the NOAA shoals more tightly and also find more data to verify? The closer we are the better it is." Then, to "Shall I fit our depths to the NOAA
  soundings and the missing laser dates west of Cay Sal Bank, and leave blank only the stretches that still fail the test?": "Yes".
- **Item 64.** "Shall I try the NOAA fit on Cay Sal Bank east too, if it works on the west side, and draw only the parts that pass?" "Yes".
- **Item 63.** "Shall I give Orange Cay one more try with the corrected rule, and draw it only if it passes both the laser test and the charted shoals?" "Yes".

## Decision
1. **0032 is corrected on one fact and one choice.** It called the charted soundings on Cay Sal Bank "a 1950s survey on another datum" and kept them out of the fit. Most of them come from an airborne lidar survey (NGA Archive SF402442;
   CSR4338, flown 2016-2017), quality class B, low-water datum. Such soundings may calibrate a tile. Those of the old surveys and ship tracks may not.
2. **Tile 17QNG is fitted to laser and to these soundings** (`rules.sdb.charted_fit`, `gisnav.sdb.charted`), with all free laser dates of its six tracks but the test ones. On this tile the shared model counts only where it reads under 8 to 10 m.
3. **It is blank within 1 km of a charted shoal under 3 m and within 1 km of the bank's edge** (new kind `blank` in the list of corrections). On whole stretches held out, 25 of 46 charted shoals on the rim still read
   over 5 m, and 2 of 41 at the reef at 23.69 N; the limit is 2 %. The best form tried has 18 and 1. It was not built, because it draws false shoals on the open bank.
4. **No routing on it**: 70 shoal readings in the laser, 0032 asks for 300.
5. **Cay Sal Bank east (17QPG) is not tried**: the condition was a stretch on the west side that passes, and none did.
6. **Orange Cay (17RPH) stays blank**: 7 of 127 and 13 of 66 shoal readings over 5 m, and 8 of 33 charted shoals with nothing shallow near them.
7. **The open patches are closed**, at 3, 4, 5 and 6 ft and at every size, the place off Bimini among them, unless three other laser dates over a patch read deep enough. The dates fetched for that question more water; the same rule applies there. 544 places in all.
8. **On the new Bimini tile (17RPJ) our depth may fill a wide chart band only where the 100 m set confirms it within 1 m.** 0.20 of 2.98 km2 goes back to closed: the lagoon and creeks of Bimini, where our estimate reads up to 34 ft and the chart
   gives only a band. 0051 stays as it is on the other tiles; on none of them did such water open in this batch.
9. **The pass west of Andros (track 1315 of 2018-12-23) is dropped there** (item 70, "Drop the laser pass of 23 December 2018 west of Andros?"; owner, 2026-12-26: "Yes on west Andros"). By the rule as written it was not shown faulty; a second look
   at pictures not used before found it faulty at 308 of 308 places. It leaves the check of open places between 24.37 and 24.48 N and nowhere else, by the named list `rules.sdb.check_dropped_passes`. The 13 places stay open; places 1 and 8 stay closed as they are.
   Its small part in the model of tile 17RQH makes that tile too shallow, not too deep, and stays until the next build.

## Alternatives considered
- Soundings alone, without laser: they lie on two reefs and the rim; the open bank would have nothing.
- More weight on the soundings, or a cautious fit: finds a little more on the rim, spoils the open bank.
- Blank the whole tile: 2,490 km2 of bank that pass every test would be lost.
- Draw the reef at 23.69 N, where only 1 or 2 of 41 soundings are missed: the limit was fixed before. The chart shows these shoals, and the router uses the chart there.
- Drop the pass west of Andros on the second look: it was a new rule, made after the first result.

## Consequences
- The bank west of Cay Sal reads right in its open part (middle of map minus laser -0.09 m, was -0.26 m), and shows nothing where it cannot be trusted. The chart covers the shoals themselves.
- A tile near other lidar charts (Bimini) can use the same fit.
- The fit's inputs are not in the repo: `sdb/charted/` in the work folder.
- What would change items 3 and 5: the raw lidar survey, or laser dates that cross the rim.
- Evidence: docs/research/2026-12-26-bahamas-fixes.md.
