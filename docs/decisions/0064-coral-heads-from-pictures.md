# 0064 Coral heads found in pictures: marked where the method passed its test, hard bottom for the router
Status: ACCEPTED (owner, 2026-12-26, box chat, answers quoted below) for: marks on the whole chart and routes round them where the method passes (item 67), marks in the normal pack (73), 1 ft more water at a marked head (74), the 14 big heads (75). PROPOSED: how a head is coded for the router (items 5 and 6), the limits of the test (8)
Date: 2026-12-26

## Context
Single coral heads on the Bahamas banks are mostly missing from the pack. The atlas's map of the bottom has only sand and seagrass on the north Exuma bank, no better than chance at 355 heads drawn by scientists. A first method failed there (28 % false marks, limit 25 %, task #1121). The second and last try (#1140) passed with 18 %, and by the same limits in five areas of the chart. The owner's answers, all of 2026-12-26:
- **Item 67.** "Shall I queue a separate job to find the coral heads on the north Exuma bank, mark them, and route around them if the method passes its test?" **"Yes, and corral heads should be addressed similarly for the whole chart. I think the Allen coral atlas was meant to be used for this?"**
- **Item 73**, on the atlas's 2020 picture (CC BY-NC-SA 4.0, 0034): **"This doesn't matter as it's for verification of much larger dataset and is not primary source."**
- **Item 74.** "Routes go round every marked coral head where there is room, at any depth?" **"No just increase the clearance a bit, 1ft?"**
- **Item 75.** "Draw the 14 confirmed big heads in the south part of north Exuma?" **"Yes"**.

## Decision
1. Marks are drawn from the Sentinel-2 median alone. The atlas's picture only confirms or rejects; no outline, place or value is taken from it. The marks go in the normal pack.
2. Marks only in areas that passed: north Exuma north of 24.80 N, the south Exumas and Long Island east of 76.4 W, Cat Island, San Salvador with Rum Cay, Samana with the Plana Cays.
3. **One exception by name:** 14 big heads south of 24.80 N, confirmed one by one by the readers, the one at 24.440 N 76.948 W among them (`curated/bahamas-coral-heads-confirmed.csv`). Same class and wording. The small marks of that part stay out, and the yellow warning (0061) stays.
4. Their own class: "Coral head, seen in a picture, depth not known. Not every head is found". Inferred, under the switch for inferred features (`gisnav.coralheads`, layer `coral-heads`).
5. The router treats a head as Coral/Algae hard bottom (0044): it matters only where the water is shallow for the boat's draft. **At a marked head it asks 1 ft (0.305 m) more water before it takes the place for deep enough** (`HEAD_EXTRA_FT` in `viewer/waterrouting.js`): the cost counts in full to draft + 2.3 m, not 2.0, and ends at draft + 4.3 m, not 4.0.
   Ordinary hard bottom, unverified rocks (0057), red lines and every drawn or printed depth stay as they are.
6. The routing file tells heads from other bottom in three bits of the bottom byte that were free (z14 plane 2, bits 5-7: cells to the nearest head). The coarse search, which only picks the corridor, does not tell them apart: its counts have no free place, and heads are far smaller than a corridor. An older viewer reads the file as before.
7. As for all hard bottom, the cost is off inside a known channel (0050 amendment): on the owner's own lines a head does not move the route.
8. The limits stay: 25 % false marks, 60 % of the scientists' heads found, laser 3 times its control. No third version of the method without a new order.
9. The atlas's map of the bottom is not used as a sign of single heads. Its use for hard bottom (0035, 0049) is unchanged.

## Alternatives considered
- Keep off marked heads at any depth, as off the unverified rocks: 20 to 220 m longer in four routes, no head crossed. Offered to the owner, who chose 1 ft more water instead.
- 1 ft more for all hard bottom: simpler, but it moves routes where nothing new is known.
- A plane of its own for the heads, or a second count in the coarse tiles: a new format for a shift of 0.3 m.
- Marks everywhere, with a warning: 25 to 58 % of them would be wrong in the areas that failed.
- The atlas's picture as a source, or as a last yes / no: it adds almost nothing and brings its licence.
- The published network of Franceschini et al. (2023): needs pictures of 2 m or finer, which we do not hold.

## Consequences
- 54,061 marks go into Bahamas 0.1.27.
- **What 1 ft does:** no route is lost, none gets more red, and the 37 owner cases do not move at all. Crossed heads go from 8 to 3 in the 17 bank crossings, from 67 to 50 in the four extra routes, and stay at 15 on the 71 lines; no crossed head has under 2.3 m under the keel. The largest detour is 406 m (George Town to Salt Pond at 5 ft).
- **What it does not do:** Nassau - Highborne at 5 ft still crosses four heads (it was five), in 4.3 to 6.4 m of water. All of them lie on the owner's own line, where item 7 holds. More feet do not help there either.
- About one mark in seven is wrong, and water without a mark is not checked.
- Evidence: docs/research/2026-12-26-bahamas-coral-heads-2.md, before it 2026-12-26-bahamas-coral-heads.md; the cases with 1 ft more: 2026-12-27-bahamas-0127-release.md.
