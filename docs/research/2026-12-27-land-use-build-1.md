<!-- search: 2026-12-27 | small | motor vehicle use map printed tables Bridger-Teton Caribou-Targhee Custer Gallatin Shoshone, forest road foot traffic 36 CFR 261.54, ranger district phone, Grand Teton trail conditions stock closures 2027, trail pages by name | printed tables of 4 forests found and compared; trail pages by name for 8 of 20 trails -->
# Open and closed roads, and who may use a trail: build 1 of 3 (Greater Yellowstone)

Date: 2026-12-27. Task #1175. Reader: the owner. This is a **work build**: no release, no new version. Build 2 adds land and winter areas.

## In plain words

**What a tap says now.** Tap a road or a trail in Greater Yellowstone and a card says, for today's date:
- **open or closed to cars**, when that changes ("Closed to motor vehicles today (27 Dec). Opens 1 May."), and what holds for smaller vehicles;
- **on foot, horses, bicycles, e-bikes, dogs, motors**: yes, no or not known, with the months;
- **parking at the roadside** in words: "Right beside the road, clear of traffic and without damage to the ground. Not out across the land." No distance is
  promised. In the two parks: marked places only. On a highway: the state's rule;
- **whom to ask**, with the phone number, and the source and date of every line.

From zoom 11 the map colours the roads: **green** open to cars today, **orange** dashes only smaller vehicles, **red** dashes closed, **grey** dots not known.
The switch is Menu, "Open and closed roads". The phone works out "today" by itself, without a network.

**What is repaired:** closed roads no longer look open. No road or trail says "motors yes" inside a wilderness. State land, tribal land and the reservation
say whose rules hold. The repair is in the code for all five packs; the other four packs get it in build 3.

**What is still "not known":**
- **Four Montana districts** (Hebgen Lake, Gardiner, Bozeman, Livingston): the national data has no vehicle map for them, so their roads are grey unless they are
  on the closed list. The printed 2025 maps exist; reading them in would fill this gap.
- **Most BLM roads** (the BLM's own route data comes with build 2) and roads on private land: grey.
- **Forest land in winter, on foot:** parts of the Jackson, Pinedale, Big Piney, Greys River, Palisades and Teton Basin districts are closed to everyone. The card says so
  and gives the phone number, but not which parts, as you ordered (item 79).
- **White land** still says nothing. That is build 2.

**What failed:**
- **Shoshone forest, against its printed 2025 map: 15 of 19 roads right, the limit was 19 of 20.** The national data keeps many campground roads open longer than the
  printed map. I read all the printed tables in (every line read twice) and the map now follows them for 32 road numbers. What is left is under "The second check".
- **Agency pages for the 20 test trails: only 8 have a page of their own**, and few of those name the uses. The other 12 are not confirmed by a second source.
- Three of the 35 stock closures Yellowstone names have no line of their own on the map (see Tests).

Pictures at iPhone size: `/data/runner/reports/gisnav-landuse/build-1/` ([how they were made](../../scripts/oneoff/landuse_b1_shots.py)).

**A fresh checker then tried to break the map** and found faults my own tests had missed. All of these are repaired in this build: pieces of US and state highways shown closed (up to 14 km)
because a closed side road touches them; about 1.5 km of closed spurs shown open under the number of the road they leave; 126 km of Grand Teton roads shown closed where the park only
bans ATVs; "Motorcycles: no" on roads where one with plates is as legal as a car. See "The second check".

## The places of the discovery note, tapped again

| Place | Before | Now |
|---|---|---|
| Shadow Mountain Road, 27 Dec | a road like any other | "Closed to motor vehicles today. Opens 1 May"; 15 May, 1 Jul, 15 Oct: "Open to cars today. Closes 1 Dec" |
| Elkhart Park trailhead, Pole Creek Trail | name only | foot, horses, bicycles with months; e-bikes and motors no |
| Pole Creek Trail at the wilderness edge | bicycles unclear | outside and inside: no bicycles; the wilderness is named on the card, also away from its edge |
| Cascade Canyon Trail | horses "no" | horses yes; bicycles, e-bikes, dogs, motors no |
| Pelican Valley, 15 May | nothing | "Closed today, on foot too. Opens 4 Jul", day use only |
| Slough Creek | horses "no" | horses yes, bicycles and motors no; e-bikes and dogs not known (the line is a road in the data) |
| State section near Daniel | "Open to the public" | "State trust land, day use only: no camping, no fire, vehicles on established roads" |
| Wind River Reservation | white, one lake "open" | outline, name, "Tribal land. The tribes set the rules: ask them before you enter" |
| Horse Butte Road, Hebgen Lake | a road like any other | "Not known whether it is open", why, and the district's number |
| White land near Daniel | nothing | nothing (build 2) |

## Kilometres before and after

Same input files, old and new code; Greater Yellowstone from the finished build with the new layers. Command: `scripts/oneoff/landuse_km_2026_12_27.py`.

| | Greater Yellowstone | South Florida | Canyon Country | Sierra-Tahoe | Salish-Cascades |
|---|---|---|---|---|---|
| Trails in all, km | 17,606 | 5,051 | 12,599 | 16,948 | 28,971 |
| Motors yes | 807 → 997 | 340 → 6 | 832 → 1,252 | 1,464 → 1,607 | 3,651 → 514 |
| Motors no | 469 → 13,620 | 86 → 589 | 2,854 → 3,509 | 2,139 → 8,003 | 3,424 → 9,473 |
| **Motors yes inside wilderness** | 0 → 0 | 0 → 0 | 0 → 0 | **68 → 0** | **1,457 → 0** |
| Horses yes | 9,751 → 11,751 | 307 → 92 | 2,222 → 2,158 | 6,493 → 6,296 | 7,577 → 5,127 |
| Horses no | 2,060 → 636 | 1,093 → 974 | 2,392 → 2,432 | 1,264 → 1,238 | 4,725 → 5,195 |
| Bicycles yes | 1,137 → 5,731 | 937 → 574 | 2,189 → 2,141 | 2,503 → 2,263 | 7,043 → 4,778 |
| State areas called open to the public | 678 → 0 | 2 → 0 | 1,411 → 0 | 392 → 0 | 0 → 0 |
| Raw "&lt;NA&gt;" words in the data | 8,783 → 0 | 0 → 0 | 9,956 → 0 | 16,893 → 0 | 5,385 → 0 |

- "Inside wilderness" means more than 25 m inside the line. Greater Yellowstone has 5 km of roads and motor trails that run along the edge, within those 25 m.
- "Yes" goes down in Salish-Cascades because "N/A" was read as yes. It goes up in Greater Yellowstone because the forests' and Yellowstone's own trail data are now read in full.
- **To check in build 3:** South Florida. The Park Service lists 736 km in Big Cypress for hikers only, where OpenStreetMap says motors are allowed. The stricter answer
  now counts; if these are the preserve's off-road-vehicle trails, it is wrong.

Greater Yellowstone's 20,871 km of roads: open to cars or smaller vehicles on some days 4,446, never open to motors 2,463, not known 4,768. The rest are public highways, streets and drives, drawn as before.

Size: land tiles 35.4 → 37.0 MB; the whole pack 1,499 → 1,506 MB.

## Tests

Limits were set before the results were seen.

| Test | Limit | Result |
|---|---|---|
| Printed vehicle maps, two readers who did not see each other's work | equal | 80 of 80 roads read the same |
| Bridger-Teton (Pinedale 2025, Jackson 2023) | 19 of 20 | 19 of 20. FS 31019 Coburn Creek: print to 30 Nov, data to 14 Dec; the print is the older edition |
| Caribou-Targhee (2021, 2023) | 19 of 20 | **not reached: only 7 of 20** stand in a printed table (roads open all year are drawn, not listed); all 7 agree |
| Custer Gallatin (Beartooth 2025) | 19 of 20 | **not reached: only 12 of 20** in a table; all 12 agree |
| Shoshone (2025) | 19 of 20 | **failed: 15 of 19**. Then 215 table lines were read twice and compared: 32 road numbers were open too long; now they follow the print |
| Shadow Mountain, day before, first, last, day after its season | all right | right; in the test suite, as are 27 Dec, 15 May, 1 Jul, 15 Oct |
| 35 stock closures Yellowstone names | all "no" | 29 "no" on every line. Dunanda Falls spur: "no", its line has no name in the data. Lost Lake: "no"; the separate horse path stays open. Union Falls: the closed overlook and north fork are "no", the main trail is open. Washburn Hot Springs: "not known, part of it is closed", for the overlook has no line of its own. Firehole swimming area and Upper Terrace: no trail of that name in any data; Upper Terrace Drive is "no" |
| 20 trails against the agencies' pages | no wrong "yes" | no wrong "yes". Found by name 8. Teepee Creek: the old travel plan allows bicycles, the present data does not; the map says no. For 4 more only the park's general rules were found, and they agree; for 8 forest trails, nothing |

The search for the trail pages found two closures the map did not have, now in: **Taggart Lake trailhead and trail, 1 May to 15 November 2027**, and **the Death Canyon trailhead until
19 June 2027**. The park's road works page adds **Moose-Wilson Road between the Rockefeller Preserve and Moose, 1 May to 19 June 2027**.

## The second check

An independent reader compared the finished map with the raw records by a method of its own (random draws, seed 1175; then every line). After the repair the same scripts ran again:

| What | Result |
|---|---|
| 60 vehicle-map roads, 4 days of the year | 57 of 58 equal, 1 stricter because OpenStreetMap says private; 2 have no line on the map |
| 60 motor trails | cars 51 equal, 5 stricter; motorcycles 35 equal, 21 stricter (the winter orders); 4 have no line |
| 60 roads of the closed list | 40 closed, **none open**, 1 not known (a path beside it was nearest), 19 are not drawn |
| US and state highways shown closed to cars | 88 pieces before, **0** now |
| Closed spurs shown open to cars, whole region | 16 before; now one stretch of 60 m, at the join of North Fork Dry Beaver Road (FS 10142) |
| Motors inside wilderness, more than 25 m in | 0. Bicycles: 40 m in all, on 4 trails |

Left as they are, each undecided on the facts:
- **Morrison Jeep Trail, FS 120 (6.6 km):** printed 16 July to 31 March; the map says open all year, for the data calls the same line 119. Ask Clarks Fork, 307-527-6921.
- **Long Creek Road, FS 513, miles 9.25 to 10.9:** printed closed 31 March to 30 June; the data has two records there and the open one wins.
- **Five Shoshone roads** (103.2C, 114, 118.1E, 136, 474.1U) are on the closed list but have a season in print. The map says closed.
- **44 roads** the vehicle map opens are closed on our map because OpenStreetMap calls them private.
- **Winter closing of highways** such as the Beartooth (US 212) is not on the map: no state road data yet.

## Known limits

- **Dates of a year.** Yellowstone's 2027 road dates are the park's plan. After an order's or a plan's last day its answer turns to "not known, ask".
- **Holidays.** Where a printed map says Memorial Day or Labor Day, the map takes the shortest season these can give.
- **Dogs on groomed ski trails:** two Caribou-Targhee orders ban them in winter (04-15-25-218 Teton Basin, Palisades; 04-15-23-214 Ashton). Not on the lines yet.
- **Winter closures of the Custer Gallatin and the Shoshone** were not looked up; the card says so. The BLM's Pinedale closure (1 January to 30 April) comes with build 2.
- **Greys River winter orders** (04-03-304, 04-03-305): the titles are known, the texts were out of reach. The card says "not known" there in winter.
- **Grand Teton's gravel roads** (Mormon Row, RKO, Bar BC, East Boundary) are closed "when signs are up"; the park gives no dates, so they read "not known".
- **Two slow tests did not pass today:** the end-to-end builds of a tiny South Florida box need the Park Service's map server, which answered error 502 on every try. The code before this
  task asks the same server. All other tests pass.
- While building, the program also rewrote its own outline file of the region in the project's data folder. It is the same outline (46,822 km²). The released pack is unchanged.

## Out of reach

| What | Link | Why |
|---|---|---|
| Grand Teton horse page | https://www.nps.gov/grte/planyourvisit/horserides-stock.htm | server error 500; the compendium and the trail conditions page were used |
| Park Service road service | NPS_Public_Roads_Geographic | error 502; Yellowstone's own road data was used |
| Grand Teton compendium as PDF | https://www.nps.gov/grte/learn/management/compendium.htm | the PDF is gone (404); the web text was used |
| Vehicle maps of 2026 | the four forests' pages | none found; the newest are 2025 |
| Forest trail pages | https://www.fs.usda.gov | refused automatic reading; archive copies were used where there were any |

## Sources

Rules and their dates: `src/gisnav/config/landuse.yaml`; data layers: [usfs-edw](../sources/usfs-edw.md), [nps-arcgis](../sources/nps-arcgis.md), [bia-lar](../sources/bia-lar.md). Fields: [land-schema](../land-schema.md).
Reasons: [decision 0065](../decisions/0065-who-may-use-a-road-or-trail-today.md). New since the discovery note:
- [36 CFR 261 subpart B](https://www.ecfr.gov/current/title-36/chapter-II/part-261/subpart-B/section-261.50): forest roads are open to walkers, riders and bicycles until an order says no
- [Travel management rule, 9 Nov 2005](https://www.govinfo.gov/content/pkg/FR-2005-11-09/html/05-22024.htm)
- [Grand Teton trail conditions](https://www.nps.gov/grte/planyourvisit/backcountry-trail-conditions.htm), updated 10 Nov 2026, and [road works](https://www.nps.gov/grte/planyourvisit/road-construction.htm), updated 10 Dec 2026
- [Forest roads closed to motors, data description](https://catalog.data.gov/dataset/national-forest-system-roads-closed-to-motorized-uses-feature-layer)
- Offices: [Palisades](https://www.fs.usda.gov/r04/caribou-targhee/offices/palisades-ranger-office), [Shoshone](https://www.fs.usda.gov/organization/Shoshone%20National%20Forest), [Wind River](https://www.fs.usda.gov/r02/shoshone/offices/wind-river-ranger-district), [BLM Pinedale](https://blm.gov/office/pinedale-field-office)

Printed maps and the two readings: `data/work/greater-yellowstone/landuse-build1/print/` on the box. Checks: `scripts/oneoff/landuse_b1_*.py`.
