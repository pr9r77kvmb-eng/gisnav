# 0069 Where two owner lines join the same places, the route takes the one the owner prefers (amends 0047)
Status: PROPOSED (what: the owner, 2026-12-28, item 33, "Yes to all" to "route along your Bimini to Andros crossing"; how: ours)
Date: 2026-12-28

## Context
The owner's Bimini - Andros crossing (34.8 km) and their Bimini - Morgan's Bluff line join the same two places on the Great Bahama Bank. Both are known channels (0047) at the same cost, so the router took the shorter one, up to 3.2 km south of the crossing.
The owner also asked for the Morgan's Bluff line itself (2026-12-06), and its test case must keep passing.

## Decision
1. `curated/bahamas-route-preferences.json` says which owner line goes before which: `line` over `over`. The next build writes it into the manifest as `routing.prefer` (docs/pack-format.md).
2. The router searches as before. If the route it found passes within 520 m of both ends of the preferred line, it searches once more between those two points, inside the line's own corridor (about 200 m either side), and puts that stretch in.
3. Same open cells, same costs, same red marking: the line opens nothing. The stretch is used only if it has no more red than the one it replaces and is at most 1.1 times as long. If the line is closed at the slider, the route stays as it was.
4. A trip between the two ends of the other line (within 2 km of each) keeps the other line: Bimini - Morgan's Bluff runs as the owner drew it.

## Alternatives considered
- Take the Morgan's Bluff line out of the channel plane between the ends: the crossing wins, but the owner's own Bimini - Morgan's Bluff route then leaves the line they drew.
- A lower cost in the preferred line: every cost must stay at least 1 (the search's estimate relies on it), so all other water would have to become dearer, and routes elsewhere would change.
- A via point at the crossing: works for one leg typed by hand, not for routes that only pass there.

## Consequences
- Bench on pack 0.1.29, 197 runs (13 bench legs, 40 random legs at 2, 3, 4 and 6 ft, the owner's routes at 3, 4 and 5 ft): 191 identical to the last coordinate, 6 changed. No red in any of the six, checked cell by cell.

  | Route | 3 ft, km | 4 ft, km | Least depth |
  |---|---|---|---|
  | crossing, west to east | 33.56 -> 34.71 | 33.51 -> 34.70 | 3.9 -> 6.2 ft, 4.3 -> 6.6 ft |
  | crossing, east to west | 33.50 -> 34.76 | 33.51 -> 34.76 | 4.3 -> 5.6 ft |
  | Andros Town -> Bimini | 212.59 -> 213.83 | 213.47 -> 214.79 | 3.3 ft, 4.3 ft, both unchanged (elsewhere on the route) |

- Bimini -> Andros Town already followed the crossing. At 5 ft Andros Town -> Bimini is still "too long for this device", as before.
- Cost: one search of 0.06 to 0.2 s on the routes that change, nothing on the others.
- The rule jumps: a trip that starts just over 2 km from the end of the Morgan's Bluff line takes the crossing instead.
- A pack without the entry, and an older viewer, route as before. So it reaches the phone with the next Bahamas build, together with the viewer.
- Tests: tests/test_route_preferred_line.py; the owner's cases in tests/test_waterroute_owner_route_cases.py (the expected-failure mark is gone).
