# 0064 Coral heads found in pictures: marked where the method passed its test, hard bottom for the router
Status: PROPOSED
Date: 2026-12-26

## Context
Single coral heads on the Bahamas banks are mostly missing from the pack. Asked "Shall I queue a separate job to find the coral heads on the north Exuma bank, mark them, and route around them if the method passes its test?" (item 67), the owner answered on 2026-12-26: **"Yes, and corral heads should be addressed similarly for the whole chart. I think the Allen coral atlas was meant to be used for this?"**

The atlas's map of the bottom has only sand and seagrass on that bank, no better than chance at 355 heads drawn by scientists. A first method failed in north Exuma (28 % false marks, limit 25 %, task #1121). The second and last try (task #1140) passed there with 18 %, and by the same limits in five of the areas of the chart.

On the atlas's 2020 picture (CC BY-NC-SA 4.0, 0034) the owner answered (item 73, 2026-12-26): **"This doesn't matter as it's for verification of much larger dataset and is not primary source."**

## Decision
1. Marks are drawn from the Sentinel-2 median alone. The atlas's picture only confirms or rejects; no outline, place or value is taken from it. On that ground the marks may go in the normal pack.
2. Marks only in areas that passed: north Exuma north of 24.80 N, the south Exumas and Long Island east of 76.4 W, Cat Island, San Salvador with Rum Cay, Samana with the Plana Cays. An area that failed carries none.
3. Their own class: "Coral head, seen in a picture, depth not known. Not every head is found". Inferred, under the switch for inferred features (`gisnav.coralheads`, layer `coral-heads`).
4. The router treats a head as Coral/Algae hard bottom (0044), same costs. No depth changes.
5. The yellow warning (0061) stays as it is.
6. The limits stay: 25 % false marks, 60 % of the scientists' heads found, laser 3 times its control. No third version of the method without a new order.
7. The atlas's map of the bottom is not used as a sign of single heads. Its use for hard bottom (0035, 0049) is unchanged.

Open for the owner: keep off marked heads at any depth, as off the unverified rocks (0057); and draw the 14 big heads south of 24.80 N that the readers confirmed one by one.

## Alternatives considered
- Marks everywhere, with a warning: 25 to 58 % of them would be wrong in the areas that failed.
- One verdict for all of north Exuma: the wrong marks sit in its south, so it was judged in two parts.
- The atlas's picture as a source, or as a last yes / no: it adds almost nothing and brings its licence.
- The published network of Franceschini et al. (2023): needs pictures of 2 m or finer, which we do not hold.

## Consequences
- 54,047 marks wait as a work file; they reach the app with the next pack that takes the table over.
- Routes cross fewer marked heads and none with less than 2 m under the keel in the cases tried; in deeper water they still cross some.
- About one mark in seven is wrong, and water without a mark is not checked.
- Evidence: docs/research/2026-12-26-bahamas-coral-heads-2.md, before it 2026-12-26-bahamas-coral-heads.md.
