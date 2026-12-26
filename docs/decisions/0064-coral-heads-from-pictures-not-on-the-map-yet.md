# 0064 Coral heads found in pictures: not on the map until the method passes its test
Status: PROPOSED
Date: 2026-12-26

## Context
Single coral heads on the Exuma bank are mostly missing from the pack. Asked "Shall I queue a separate job to find the coral heads on the north Exuma bank, mark them, and route around them if the method passes its test?" (item 67), the owner answered on 2026-12-26: **"Yes, and corral heads should be addressed similarly for the whole chart. I think the Allen coral atlas was meant to be used for this?"**

The atlas's map of the bottom has only sand and seagrass on that bank, no better than chance at 355 heads drawn by scientists. Its 2020 picture does show the heads. A method on that picture and Sentinel-2 was tested in north Exuma, with five limits written down first. Four held. One failed: 28 % of the marks are false, the limit is 25 %.

## Decision
1. No mark of this method goes on the map or into the routing. The rest of the chart is not run.
2. The limits of the note's section 2 stay. A new try fixes its changes first, and is judged on marks and by readers not used before.
3. The atlas's benthic map is not used as a sign of coral heads on the Exuma bank. Its use for hard bottom (0035, 0049) is unchanged.
4. The yellow warning (0061) stays as it is.
5. If a later try passes: its own class "coral head, seen in a picture, depth not known", treated as hard bottom by the router, no depth changed, and a legend that says not every head is found.

## Alternatives considered
- Accept 28 %: the limit was fixed before the score.
- Raise the score line to 1 now (15 % false in the same readings): the line was chosen after seeing them.
- Marks from the atlas's benthic map: no better than chance here.
- The published network of Franceschini et al. (2023): needs pictures of 2 m or finer, which we do not hold.

## Consequences
- Routes on the bank still rest on the chart, our depths and the yellow warning.
- The marks lean on a picture under CC BY-NC-SA 4.0 (0034). Whether they may enter the free pack file is open.
- Evidence: docs/research/2026-12-26-bahamas-coral-heads.md.
