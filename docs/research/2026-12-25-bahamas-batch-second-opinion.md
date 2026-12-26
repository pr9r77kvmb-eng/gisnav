# Bahamas batch, step 3: the 30 m set as a second opinion, and the check of the whole batch

Date: 2026-12-26. Task #1085. Built and tested only: no pack, no release. Plan: 2026-12-25-bahamas-sources-review.md, section 4. Newest layer: `newlayer-1111`. Work folder: `data/work/bahamas/secondop-1085`.

## 2. Rules written down before the runs that count

Known when this was written: the notes of the earlier steps, and one pilot on half of the laser tracks (picked by a hash of the track number; laser depths no fit had seen; single points, no map).

**What the pilot showed.** The newest layer has learned from the 30 m Thomas set. So the set has little left to object to. At 3-10 m, 848,587 points, 0.83 % of them over 1 m too deep:

| Warning where | Tints, % of points | Catches of the points over 1 m too deep | Of those tinted, over 1 m too deep |
|---|---|---|---|
| A. the newest depth is over 1 m deeper than Thomas | 0.19 | 11 % | 49 % |
| B. our model without the outside sets is over 1 m deeper than Thomas | 1.36 | 12 % | 7 % |
| A at 0.5 m instead of 1 m | 0.54 | 18 % | 28 % |

**Definition.** A, as the order says ("on the newest depths", "over 1 m shallower"). Decision 0059 asked for B, so that the comparison does not go blind; B is scored beside it, and is no better. Thomas is moved to our
low water with one number per tile, the middle difference to the laser at 1-10 m. Depths under 12 m only.

**Tests of the Thomas warning, all from the plan, none changed:**
1. it covers at most 3 % of the routed water;
2. it catches at least half of the held-out points between 3 and 10 m that are over 1 m too deep on the shipped depths. Counted on the other half of the tracks, and on all tracks with the finished rasters;
3. `OWNER_CASES` and Calabash Cay pass unchanged at 3 and 4 ft; any other lost route stops the step;
4. no depth changes.

**If test 2 fails** (the pilot says it will), the Thomas warning is reported as failed and left out. It is not rescued with another threshold. The code for it stays, off.

**The old-chart warning is judged by itself.** It does not come from Thomas, so test 2 says nothing about it. It must pass 1, 3 and 4. Where it goes, fixed here:
- north Exuma bank: the uncertain water of #1084 inside its box (verdict "contradicted"), and a circle of 841 m round each of the seven places;
- west of Cay Sal (17QNG): 1 km round each of the 35 charted shoals under 3 m that our layer shows over 5 m deep.
- Only on water where we draw our own depth, and never within 100 m of one of the owner's lines.

**Cat Island.** The plan wanted 18RVN drawn as inferred and not routed, because only 65 to 135 shoal samples were there to test it. Since #1082 it has 4,318, over the 300 that 0032 asks for, and passes both limits. So it stays as #1082 and
#1111 built it: inferred, drawn and routed.

**Whole batch.** The IMPROVEMENT rule is the conductor's of 2026-12-25, against the released pack 0.1.26, and is not restated or changed here.
