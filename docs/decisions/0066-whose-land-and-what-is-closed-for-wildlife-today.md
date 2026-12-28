# 0066 Whose land, may I enter, what is closed for wildlife today: one rules file, areas without gaps, closures by date
Status: PROPOSED
Date: 2026-12-27

## Context
The owner, 2026-12-27: "Add a GISNAV task to add information on land use to the greater Yellowstone area first, then the rest of the USA packs. I want
to know what is allowed on trails (motors, pets, horses, etc) the rights of landowners specifically adjacent to blm leases, parkings etc." To the plan of
#1174, owner items 77 to 80: "Accept all recs". To item 79, final: "We won't reach out and use this method instead."

Decision 0065 answers for roads and trails. This one covers steps 3 and 4 of the plan: a tap on any land, and the closures for wildlife. Before it, a tap
on private land beside BLM land did nothing, and blank land looked free to enter.

## Decision
1. **One rules file** (`config/landrules.yaml`), an entry per forest district, park, state, BLM office and reservation: enter, camp, length of stay, fire, food,
   dogs, horses, driving, whom to call. Every row names its order or statute with a link, a date and an end date or "none stated"; a test fails otherwise.
2. **Every place of the box has one entry.** Land without a public owner in the record says: "Not recorded as public land. Treat as private: ask the owner
   before you enter", under a fine hatch (item 78). Where two records overlap, the stricter entry counts and the other is named.
3. **BLM land says in its own row** that a grazing lease does not let its holder shut the public out, and that the neighbour's own land needs permission.
4. **Closures are drawn only on the days they hold:** those of the two parks, of the state wildlife areas (Wyoming 15, Montana 3) and of two BLM areas. Outline
   from the office's data (three from its map or text), dates from its written rule; where the two differ the written rule or the stricter one wins and the card
   names the other date. Violet: closed to everyone. Light violet: a limit, such as "stay on the trail".
5. **Forest land gives the closure dates and the office's phone number, without outlines** (item 79, final). The Teton Conservation District's zones are used
   nowhere. This replaces the words "until the district has answered" in decision 0065.
6. **An order past its end date answers nothing:** "ended on ..., ask whether it was renewed", with the office. The phone works out the day, offline.
7. **A trail inside an area closed today is closed on its own card too.** A road only gets a line that points to the closure: the parks keep roads open there.
8. **No parcel lines, no owners' names** (item 80), no crossing point marked at a corner: the map is not exact enough.
9. **No distance for roadside parking** anywhere on the card.
10. One switch, "Private land, wildlife closures", on at first; a pack without rules hides it.

## Alternatives considered
- *Attributes on the PAD-US areas instead of a layer of their own:* blank land has no feature to tap, and overlapping records give two answers. Rejected.
- *Rules in the tiles:* the same sentence thousands of times; a corrected order would need new tiles. Rejected: tiles hold a key, the style holds the words.
- *A plain tint instead of the hatch:* cannot be told from the tints of public land. Rejected.
- *The conservation district's winter zones:* ready-made and detailed, but unofficial and without a licence. Rejected by the owner.
- *Tracing the forest orders' exhibit maps:* pictures without a scale to trust; a wrong line would look official. Rejected.

## Consequences
- An error in the rules file looks official. So a second reader checks every entry against its source before a build (record: docs/research/2026-12-27-land-use-build-2.md).
- Orders change after the build. The card shows the date; the file needs a new reading each autumn, before the closures begin.
- Older viewers show the pack as before with the hatch; older packs show no switch in the new viewer.
