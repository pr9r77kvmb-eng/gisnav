# 0067 Land rules of the other USA packs: one rules file per region, and the BLM's own list opens its roads
Status: PROPOSED
Date: 2026-12-28

## Context
The owner, 2026-12-27: "Add a GISNAV task to add information on land use to the greater Yellowstone area first, then the rest of the USA packs." To the
plan of #1174: "Accept all recs". Decisions 0065 (roads and trails) and 0066 (whose land) made the cards for Greater Yellowstone, with one rules file each.
Four more packs bring other states, about 20 national park units, reservations with their own law, and BLM offices with a published list of routes.

## Decision
1. **One pair of files per region:** `config/landrules-<region>.yaml` and `config/landuse-<region>.yaml`. They share with the first files only the names of
   national data and laws, the labels of the card and the rules without a place. No rule of Wyoming can appear in Utah by accident.
2. **The BLM's list of routes (GTLF) opens roads and trails on BLM land**, in Canyon Country and Sierra-Tahoe, as the vehicle map does in a forest. It
   counts only inside BLM land. "Limited" with words that can be read (single track, width, season) becomes that limit; without them the answer is "ask".
   A road for the office, the rancher or the miner is closed. **A road the list lacks is "not known", never "closed":** the list says what is managed
   for the public, not what is shut.
3. **An e-bike on a BLM trail closed to motors is "ask":** the BLM counts it as a motor vehicle unless the office has decided otherwise for that trail (43 CFR 8340.0-5).
4. **On a reservation a trail or a track reads "no" where the tribe's written rule asks for its permit, guide or booking**, and the note says how it becomes
   a yes; "not known" where no rule was found. Highways and streets there get no answer: no page read speaks of them. A park on tribal land keeps its own rules.
5. **Forest land has no closure outline, fires included.** Owner, 2026-12-27: "We won't reach out and use this method instead", that is dates and the office's
   phone number. The card and the named roads and trails say what is closed. Outlines come from parks, refuges, the sanctuary and the states. The Forest
   Service publishes outlines of its fire closures; whether to draw them is asked (owner item of #1177).
6. All other rules of 0065 and 0066 hold unchanged. Greater Yellowstone's pack stays the same, byte for byte (compared: all 785 files).

## Alternatives considered
- *One file for all regions:* the sources of 5 regions share two-letter codes and the match list goes by manager; an error in one region would reach another. Rejected.
- *Unlisted BLM roads "closed":* true after a finished travel plan, but the service does not say which area has one. Rejected: a blank is never a no.

## Consequences
- Each file needs a new reading when its orders end; the cards say so by themselves on the day.
- The list of routes has no edition date: the card shows the day it was asked for.
