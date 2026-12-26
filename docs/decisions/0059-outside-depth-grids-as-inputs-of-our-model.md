# 0059 TCarta's and Thomas's depth grids become inputs of our own Bahamas depth model, never layers of their own
Status: ACCEPTED (owner, 2026-12-25, box chat: "yes" to the new layer with both sets in the next batch, the nine places closed; "yes" to drawing Bimini to Great Isaac; "no" to the letter)
Date: 2026-12-25

## Context
Our satellite depths (0032) are drawn and routed on. The owner, 2026-12-25: "Even navionics isn't super accurate and shallow water nav requires
seamanship. Let's use T-carta to verify our packs and build a more accurate layer, lets download what we need and repack it on our own layers but
not offer the full data as a separate layer." Two depth grids by others cover the Bahamas: TCarta 100 m (all of it) and Thomas 30 m (most of
the Great Bahama Bank). Both were made from satellite pictures and the same ICESat-2 laser as ours. The plan of #1078 wanted Thomas only as a
warning tint and TCarta not at all; the owner's order puts both to the test.

## Decision
1. **Input, not layer.** Each grid is one more number per pixel, beside the three reflectances, from which our model learns against the
   laser (`src/gisnav/sdb/extra.py`). Neither grid is copied into a pack, drawn or offered. No file of theirs enters the repo.
2. **Only in deeper water.** Up to 2 m below mean sea level (about 5 ft at low water) today's depth stands unchanged. From 4 m the new one counts, blended
   between. So no place under about 5 ft changes on an outside set's word.
3. **Not on steep ground.** Where TCarta changes by more than 3 m within 300 m (2.3 % of the water) today's model counts alone: a 100 m cell cannot see a narrow cut.
4. **Each pixel uses what is there**: both grids, TCarta alone, or today's model alone. A raster beside the depths says which, and what error to expect
   (`python -m gisnav.sdb confidence`).
5. **Every tile keeps to the limits of 0032**, unchanged, and to its routing gate. 17RPJ (Bimini) now passes both and is drawn; it leaves
   `route_only`. 17RPL (north-west Little Bahama Bank) stays blank: on laser dates that no fit has used it still fails. 18RUP (north
   Eleuthera) keeps today's model: the boat soundings there were matched worse.
6. **Published depths still win** (0026 and the hard rule): nothing charted is changed.
7. **Credit** both in the pack's sources like every other input (done in the manifest when the switch is on).
8. **Off until the owner has seen it.** To turn it on for the next batch, `regions.yaml`, bahamas `rules.sdb`:
   `extra_inputs: [tcarta, thomas]`, `extra_ramp_m: [2, 4]`, `extra_relief_m: 3`,
   `extra_keep: ["17RPL", "18RUP"]`, `route_only: []`, and 17RPJ out of `tiles_10m` (at 10 m it closes one passage by 0.3 ft).

## Evidence
Laser depths not used for fitting, tiles drawn today (middle error / 90 % of errors under, m / share over 1 m too deep, %):

| | Today | New |
|---|---|---|
| 0-5 m, 706,230 points | .19 / .63 / 1.57 | .16 / .56 / 1.05 |
| 1-10 m, 1,769,328 points | .26 / .84 / 1.83 | .18 / .60 / .93 |
| 1-10 m, 2022 on, over 2 km from older laser | .29 / .93 / 1.20 | .21 / .69 / .68 |

No depth band is worse against the laser, at 20 m or 10 m. Against the old NOAA chart at Cay Sal the new depths are over 1 m deeper in 17 % of soundings at 6-10 m (today 10 %);
the laser there sides with the new depths. Boat soundings no worse than the recorded baseline. Steps between tiles halve (0.32 to 0.16 m). All 37 owner routes stay, none with over
0.01 km more red. A fresh agent with its own code and another kind of model confirmed the gain. It also found that most of it is Thomas: on the Great Bahama Bank TCarta adds nothing on top.
Elsewhere, 0-5 m: .23 / .74 / 2.76 today, .22 / .69 / 1.77 with TCarta. Everything: docs/research/2026-12-25-bahamas-tcarta.md.

## Terms as they stand
- **TCarta**: "All rights in and to the Product not expressly granted to You are reserved by TCarta"; "Not for navigation purposes". Its layer package is
  offered for download to anyone. There is no licence to republish the grid, and none is given for work derived from it. The owner knows this and has
  decided (above). A short letter asking for permission is drafted in the research note; it was not sent.
- **Thomas and others**: Apache 2.0 (DataCite record); credit, and say that we changed it.

## Alternatives considered
- TCarta alone, recalibrated: worse in every band. Rejected.
- An average of the two weighted by local error: better from 1 m down, but over 1 m too deep in 5.0 % of 0-1 m water against 3.2 % today. Rejected.
- TCarta as the only extra input: fewer readings over 1 m too deep, but the middle and 90 % errors at 3-5 m get worse by 0.03 and 0.04 m. Fails the rule set beforehand.
- Both, in all depths: more too-deep readings under 2 m. Rejected.
- Thomas as the only extra input: as good on the Great Bahama Bank, and Bimini passes too. Little Bahama Bank and the south-east stay as today, over 1 m too deep in 2.8 % at 0-5 m instead
  of 1.8 %. The fallback if TCarta is to stay out.
- Thomas in place of our depth: closes South Bight routes the owner has vouched for (#1078). Rejected.

## Consequences
- Before it ships, nine small places (0.4 km2) that turn deep enough for a 5 or 6 ft boat against the laser's word are closed by hand (list in the note, section 6).
- One TCarta seam shows on Little Bahama Bank (0.44 m step at 77.878 W, 27.0 N, in 5-6 m of water).
- The three depth sets are no longer independent of each other. The warning tint of step 3 of the #1078 plan must compare Thomas with **today's** model, not
  with the new layer, or it goes blind.
- A new edition of either grid means a refit. If TCarta objects, taking it out is one word in `regions.yaml` and a rebuild.
- A build takes about half a day more.

## Owner's answers and what was switched on (2026-12-25, task #1111)
- Asked whether to use the new layer in the next batch, with both sets and the nine places closed: "yes". Draw Bimini to Great Isaac (17RPJ): "yes". Send TCarta the letter: "no". **The
  letter was not sent.** The wording of the TCarta source line is open and stays with the owner; nothing about it was written or changed.
- Item 8's switches are on in `regions.yaml`. 17RPJ is drawn, at 20 m only: `grid` now makes no 10 m raster for a tile that is not in `tiles_10m`. `route_only` is empty.
- The places the laser contradicts are closed by a tracked list, `curated/bahamas-depth-corrections.geojson` (`rules.sdb.depth_corrections`, `gisnav.sdb.corrections`). Every depth build
  applies it, so a rebuild keeps it. A fresh search with every laser date held, against today's layer and against the released pack, found more than the nine: all are in the
  list, each with position, reason and the laser passes, but 13 west of Andros that only one doubtful pass calls shallow (they stay open). The list only makes water shallower, except one blended tile step on Little Bahama Bank in 5-6 m of water.
- What was built and checked: docs/research/2026-12-25-bahamas-batch-new-layer.md.
