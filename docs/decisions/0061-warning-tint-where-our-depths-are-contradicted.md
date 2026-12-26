# 0061 Water where another source contradicts our satellite depths gets a tint, a routing caution and the reason
Status: ACCEPTED (owner, 2026-12-25, box chat: "Yes", to building and testing steps 1-6 of the #1078 plan; step 3 is this warning). What marks what (items 1-3) follows the tests; PROPOSED
Date: 2026-12-26

## Context
Step 3 of the plan (docs/research/2026-12-25-bahamas-sources-review.md, section 4) uses the 30 m Thomas grid as a second opinion: where it reads over 1 m shallower than
our depth, a tint and the router's thin-margin cost, our depth unchanged. The owner added on the same day: "Use old charts for verification in low certitude areas". That check (#1084)
found coral heads missing on the north Exuma bank and charted shoals missing west of Cay Sal Bank. Since decision 0059 our own model learns from the Thomas grid.

## Decision
1. **Listed places are marked.** `curated/bahamas-depth-warnings.geojson`: the uncertain water of the north Exuma bank ("coral heads, not all shown, go by eye") and 1 km round each of 35 charted shoals
   west of Cay Sal Bank. The tap card gives the reason, and so does the route panel where a route crosses such water on satellite depths.
2. **The Thomas comparison is built and off** (`rules.sdb.second_opinion: false`). It failed the test set for it: it finds 18 % of the depths that are over 1 m too deep, where half was asked.
   No other threshold was tried to rescue it.
3. **Only where we draw our own depth**, and never within 100 m of the owner's own lines, observations and tracks (ids `own-`, `obs-`, `ais-` in the channel list). Lines taken from guides
   (`rt-`) and lines we drew (`cut-`) keep the tint and the caution: a clear lane through a tinted bank would look like checked water.
4. **A caution, never a closure.** An open cell in marked water whose depth is inferred costs the router as much as a thin-margin cell (0050) and is drawn with the same yellow dashes. No depth changes.
5. **The map must not suggest that the rest was checked.** The legend and the symbols page say: "Water without the tint is not checked".
6. **A file of its own** (`routing/depth-warnings.json`, layer `depth-warnings`, `gisnav.depthwarn`), so the routing raster and its connectors stay byte for byte the same.
7. **The tint is under "Inferred features"** like the depths it speaks of (0049). The dashes and the line in the route panel show always.

## Alternatives considered
- Compare Thomas with our model as it was before 0059, as the state file asked: tints 1.9 % of the test points, finds 20 %, and is right in 10 %. No better.
- The warning as a plane of the routing raster: every connector would have to be traced again, and "no depth changed" could not be shown by a checksum.
- Close the marked water, or lower its depths: not backed by a depth. The plan and the owner's lines speak against it.
- Blank 17QNG or a strip round its rim: the owner's choice (owner items 60 and 66); the default keeps it drawn.
- Tint all water of low certainty: 21 % of the uncertain route length is south Eleuthera, which could not be checked. A tint everywhere warns of nothing.

## Consequences
- Routes along the north Exumas show long yellow stretches: 36 of 45 km from Highborne Cay to Warderick Wells.
- West of Cay Sal Bank the warning is on the map only: the router uses the chart there, which holds the shoals. [2026-12-26, 0063: that water is blank now, so its tint is gone; the entries stay in the list.] No tint lies on the shoals themselves, since our depth is not drawn within 250 m of a charted figure.
- No owner line comes nearer than 65 km to marked water today, so item 3 has not been put to use yet.
- A new contradicted place is one more entry in the list and one build of 1.5 minutes.
- The rule for turning the second opinion on is the plan's test 2, on held-out laser depths, with a model that has not learned from that grid.
- Evidence: docs/research/2026-12-25-bahamas-batch-second-opinion.md.
