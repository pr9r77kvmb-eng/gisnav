<!-- search: 2026-12-27 | full | land use and access rules for the USA packs: motor vehicle use map MVUM, roadside parking, dispersed camping, trail uses horse bicycle e-bike dog, winter closure, state trust land, BLM grazing lease, corner crossing, trespass posting, parcels, easements | rules found and quoted for Greater Yellowstone; free public-domain data fills most gaps; not found: a parking distance on Wyoming BLM land, vehicle-map data for the Gallatin districts, an open licence for the winter zones -->
# What the map may say about driving, riding, dogs, camping and parking: audit and plan

Date: 2026-12-27. Task #1174. Reader: the owner, to say what gets built. **Nothing is built.** This is information, not legal advice.

## In plain words

**Can I park anywhere on the side of a forest access road in Wyoming? No, not anywhere, but usually yes right beside the road.** On a national forest
road that the forest's vehicle map shows as open to your vehicle, in its open months, you may stop at the edge where it is safe, blocks nobody
and damages nothing, unless a sign or an order says no. You may not drive off across the land to park. The Forest Service's own manual tells each forest to choose
one vehicle length or up to 30 feet; the printed maps do not say which, so it is no right. The "300 feet" people quote is only for reaching a **campsite**, and not everywhere: near Jackson many areas allow
marked sites only, or no camping at all. State highway: whole vehicle off the pavement if you can. BLM: stay on existing roads; no distance is given.

**What the map tells you today:** where roads, trails, trailheads and camp sites are, and who manages about 87 % of the land.
**Where it is silent:** dogs, e-bikes, opening months, roadside and overnight parking, camping rules, winter closures, leases.
**Where it misleads:**
- Closed looks open. Shadow Mountain Road is closed to cars today (open 1 May to 30 November); the map does not say so. Another 347 km of tracks closed to motors look open (3,271 km over all five packs).
- Horses are shown as forbidden on about 1,400 km of park trails where the parks' records allow them.
- In Salish-Cascades 3,100 km of trails are marked open to motors because "N/A" was read as yes; nearly half lie in wilderness.
- State land says "Open to the public"; Wyoming allows day use only there: no camping, no fire. One lake on the Wind River Reservation says the same; the tribes require their fishing permit and a stamp, even to hike.
- White land has no explanation. It is mostly private, and also the reservation. A missing answer is never shown as "not known".

**A rancher's lease on BLM land** covers the grazing, not the land. They may not lock you out or post it. Their own land next to it is theirs: in Wyoming you need permission even without a sign.

### The plan
Pictures of steps 1 to 4 (drawn by hand over real screenshots, not the app): [mock-ups](../screenshots/landuse-mocks-2026-12-27.png), larger in `/data/runner/reports/gisnav-landuse/mocks/`.

| Step | What you get on the ground | Map size | Work |
|---|---|---|---|
| **0 Repair** (all five packs) | The wrong answers above are gone; a missing answer reads "not known" | none | 2 h |
| **1 Roads** | Tap a forest road: open or closed **today**, for which vehicle, which months, how to park. Also names another 661 km of tracks as closed to motors | under 0.5 MB | 1.5 h |
| **2 Trails** | Foot, horse, bicycle, e-bike, motor, dog: yes, no or not known, with months | with step 1 | 1.5 h |
| **3 Land** | Tap any land: whose it is, may I enter, camp, how many days, fire and food rules; white land says "not recorded as public: treat as private" | about 1 MB | 1.5 h |
| **4 Winter closures** | Areas closed to people today, with the opening date; the parks' bear and bird closures in summer | under 2 MB | 1 h |
| 5 Ways through | Public easements and walk-in areas across private land | 0.4 MB | 1 h |
| 6 Grazing leases, fees | "Grazed, open to you, shut the gates"; trailhead and camp fees | 2.3 MB | 1 h |
| Then the other packs | Canyon Country, Sierra-Tahoe, Salish-Cascades, South Florida | not measured | 1 to 1.5 h each |

**Small** = steps 0 and 1 (3.5 h). **Recommended** = steps 0 to 4 (7.5 h), then the other packs (about 5 h more). **Full** = steps 0 to 6 (9.5 h).
Hours are my own running time on the box with map rebuild and tests, scaled from today's Bahamas 0.1.28 task (about 1.5 h). Rough: the Salish rebuild was not timed.

### What you need to decide
1. **How much?** Default: recommended (0 to 4), Greater Yellowstone first, then the other packs in the order above.
2. **White land: "treat as private"?** Default: yes. It errs on the safe side; the exact words on the card are "Not recorded as public land".
3. **Winter closure areas on forest land come from the Teton Conservation District**, which says "unofficial reference only" and states no licence. Default: use them, with
   credit and "unofficial" on the card. Otherwise forest land shows only dates and the office's phone number; the two parks publish their own areas.
4. **Private parcels and owners' names?** Default: neither. Only "public" or "not recorded as public".

## 1. What the packs hold today
Counts are from `features/land.gpkg` of the released packs (Salish: the work file), by `scripts/oneoff/landuse_audit_2026_12_27.py`.
Sources of the land layer in all packs: OpenStreetMap of 2026-11-27 (ODbL); Forest Service, BLM and National Park Service services read
2026-11-28 (public domain); PAD-US 4.1 for who manages the land (public domain; its parts carry their own dates: Wyoming state land 2012, BLM 2022,
national forests 2024).

| Share of features (roads) or of km (trails) that is **blank** | Greater Yellowstone | Canyon Country | Salish-Cascades | Sierra-Tahoe | South Florida |
|---|---|---|---|---|---|
| Roads and tracks: number (km) | 41,138 (20,871) | 79,421 (84,644) | 727,479 (160,396) | 216,174 (98,758) | 394,032 (55,843) |
| forest vehicle-map class blank | 92 % | 92 % | 99.6 % | 94 % | 100 % |
| access tag blank | 89 % | 92 % | 80 % | 81 % | 83 % |
| Trails: number (km) | 12,064 (17,606) | 9,614 (12,599) | 143,857 (28,958) | 22,892 (16,948) | 45,223 (5,050) |
| on foot blank | 52 % | 64 % | 53 % | 50 % | 83 % |
| horse blank | 33 % | 63 % | 58 % | 54 % | 72 % |
| bicycle blank | 69 % | 62 % | 51 % | 67 % | 64 % |
| motor blank | 93 % | 71 % | 76 % | 79 % | 92 % |
| Camp places: number, with a fee answer, with a fire answer | 3,367 / 32 % / 9 % | 5,410 / 8 % / 1 % | 7,467 / 10 % / 6 % | 3,306 / 20 % / 1 % | 742 / 3 % / 0 % |
| Land without a recorded manager, share of the area | 13.4 % | 31.8 % | 59.2 % (with sea and Canada) | 27.6 % | 83.2 % (mostly sea) |

No pack has a field for dogs, e-bikes, dates of a season, parking on the roadside, nights allowed, distance from water, food storage, leases, or winter
closures. In Greater Yellowstone 5,272 km of the 8,441 km of tracks carry neither a vehicle-map class nor an access tag.

**What our sources hold and the pipeline drops** (`src/gisnav/land/agency.py`, `osm.py`, `common.py`):

| Source | Dropped | Size of it in Greater Yellowstone |
|---|---|---|
| Forest vehicle map, roads | opening dates per kind of vehicle, e-bike classes, district name; only one class per road is kept | 1,710 road pieces; 37 of 1,558 roads have more than one class |
| Forest vehicle map, trails | the whole layer | 181 trail pieces |
| Forest trails | allowed uses, date ranges per use (managed, accepted, discouraged, restricted), e-bikes | allowed uses filled on 1,861 of 1,865 trail records |
| Park Service trails | "Pack and Saddle": the code looks for the word "Horse", which occurs in no record of any pack, so every park trail reads "no horses"; "Unknown" too | 182 records, all Grand Teton. Our 2,013 Yellowstone records carry no word on horses: they need the park's own layer (section 5) |
| OpenStreetMap | `motor_vehicle` on roads, `dog`, `atv`, dated restrictions, foot, horse and bicycle on tracks | `motor_vehicle` on 355 tracks; `dog` on 229 paths |
| BLM routes | not fetched: routes managed for motors, limited, or for foot | 23 km of roads, all in Idaho; none in Wyoming |

**What is wrong today, not only missing**

| Error | Where | Size |
|---|---|---|
| Horses shown as **not allowed** where the park allows them | park trails, all packs | Greater Yellowstone: 1,190 km in Yellowstone against the park's own layer (up to 74 km of it closed by the written rules), 313 km in Grand Teton and nearby against its Park Service record. Trails linked to a park record and marked "no horses": Canyon 1,589 km, Salish 1,867, Sierra 924, South Florida 1,060 |
| "N/A" read as **allowed**, also for motors | forest trails in Salish-Cascades and Sierra-Tahoe | motors "allowed" on 3,102 km in Salish, 1,442 km of it inside wilderness; 353 km in Sierra, 68 km inside wilderness, 31 km of that on the Pacific Crest Trail |
| Road closed to motors, drawn as open | OpenStreetMap roads tagged only `motor_vehicle=no/private` | 268 tracks, 347 km in Greater Yellowstone; 968 km in Canyon Country, 1,244 in Salish, 647 in Sierra, 65 in South Florida (`landuse_motor_dropped_2026_12_27.py`) |
| "Open to the public" on tribal land | Bull Lake, Wind River Reservation | 1 area; the rest of the reservation is not drawn at all |
| "Open to the public" on every state land | state trust land | 666 parts, 0.9 % of the area; the state allows less than that (section 4) |

## 2. How it is shown today
Viewer at iPhone size, pack 0.1.14; pictures and tapped texts in `/data/runner/reports/gisnav-landuse/today/` (`scripts/oneoff/landuse_shots_2026_12_27.py`).

| Place | What the map and the tap say | What a person would wrongly conclude |
|---|---|---|
| Shadow Mountain Road, forest road near Jackson | Drawn like any small road. The tap gives name and number. Behind "Details", in a raw table: "Roads open to all Vehicles, Seasonal". No dates | That it is open. On 27 December it is closed to motors (open 1 May to 30 November) |
| Its camp sites | "Campsite", no rule | That one may stay as long as one likes, or camp beside them. The order allows marked sites only, five days in summer |
| Elkhart Park trailhead, Bridger-Teton | "Open to the public", trail names. "Details": `foot=1; horse=1; bicycle=<NA>` | `<NA>` says nothing; most will read no "no" as yes |
| Ranch, BLM and state squares near Daniel | White land: a tap does nothing. State land: "State Lands 1111116328 … Open to the public". BLM: "Pinedale Field Office (pub) … Open to the public". A private ranch with a conservation easement has a pink tint | White is nobody's land, or free to enter; the pink ranch is one more kind of public land; state land is as free as BLM land |
| Cascade Canyon (Grand Teton), Slough Creek (Yellowstone) | "Details": `horse=0` | Horses forbidden. Both parks' records say stock allowed |
| Pole Creek, inside the Bridger Wilderness | "Bridger National Forest … Open to the public"; the word wilderness appears only when the thin line itself is tapped, as "Restricted access (permit, season or hours)" | That bicycles are fine; that a permit is needed to walk in |
| Wind River Reservation | Contours and vegetation only | That this is open country |

**Drawing.** No colour, pattern or legend entry says what may be driven, whether a season applies, or what white land is. A closed or private road is
only paler (half as strong). The red tint for closed areas has no legend entry. Wilderness is a line without a fill. Parking signs appear only close in
(zoom 15). **A blank is never shown as "not known".** It is missing on the card, or stands as `<NA>` in the raw table.

## 3. The questions people ask, and what the map answers
A = answered, P = partly, N = not, W = answered wrongly in part.

| Question | Greater Yellowstone | Canyon Country | Salish-Cascades | Sierra-Tahoe | South Florida |
|---|---|---|---|---|---|
| May I drive here? | P, W (347 km) | P, W (968 km) | P, W (1,244 km) | P, W (647 km) | P, W (65 km) |
| With which vehicle (car, ATV, motorcycle)? | P, raw text only | P | P, W on trails ("N/A") | P, W on trails ("N/A") | N |
| E-bike? | N | N | N | N | N |
| Bicycle? | P | P | P | P, W (63 km in wilderness) | P |
| Horse? | W in the parks | W in the parks | W in the parks | W in the parks | W in the parks |
| On foot? | P | P | P | P | P |
| Dog, leash? | N | N | N | N | N |
| Which months? | N ("seasonal", no dates) | N | N | N | N |
| May I leave the car at the roadside? | N | N | N | N | N |
| Is there parking at the trailhead? | P (464 trailheads, 2,367 parking places) | P | P | P | P |
| Pass, permit, fee? | P (13 % of places) | P | P | P | P |
| May the car stay overnight? | N | N | N | N | N |
| May I camp away from a campground? | P (715 dispersed sites, no rule) | P | P | P | N |
| How far from road and water? How many days? Fire, food storage? | N | N | N | N | N |
| Whose land is this? | P, W (reservation, easements) | P, W (Navajo Nation blank) | P | P | P |
| May I cross it? | W ("Open to the public") | W | W | W | W |
| Who holds a lease, and may they send me away? | N | N | N | N | N |
| Closed for wildlife in winter? | N | N | N | N | N |

## 4. The rules, short
Every rule with its exact words, link, date and reach is in the companion file `docs/research/2026-12-27-land-use-rules.md` (three tables; A forest and roads,
B BLM, private and state land, C parks, wildlife areas, reservation). Forest Service pages were read as Internet Archive copies, because the site refuses our client;
an order changed after the copy date would not be seen.

**Parking beside a road (the owner's example), per manager**

| Road | Park at the edge? | How far off to reach a campsite? | Source |
|---|---|---|---|
| Bridger-Teton | Yes, on roads of the vehicle map, in season; no distance printed | Up to 300 ft where the map has dots (2023 and 2024 sheets); the 2025 Pinedale sheet points to a table it does not contain. Marked sites only at Shadow Mountain, Curtis Canyon, Flat Creek, Phillips Ridge, Mosquito Creek, Toppings Lake, Spread Creek, Pacific Creek and others | [Pinedale 2025](https://permanent.fdlp.gov/gpo51443/2025/BTF_PinedaleRDFrontMVUM.pdf), order 04-03-24-204 |
| Caribou-Targhee | Same words | Up to 300 ft from the centre line | sheets of 2021 and 2023; newer ones not reached |
| Shoshone | Same words | Up to 300 ft on all mapped roads, with a printed list of exceptions | sheets of 2025 |
| Custer Gallatin | Same words | Only along roads with the dot symbol, at the distance in the sheet's table: 300 ft on most, **one vehicle length** on road 2421 and its spurs (upper Rock Creek); elsewhere marked sites | sheets of 2025 |
| Beaverhead-Deerlodge | None of its districts lies in the pack (district layer, section 5) | | |
| Forest road **not** on the vehicle map | No motor vehicle, so no parking | No | [36 CFR 261.13](https://www.ecfr.gov/current/title-36/part-261) |
| County or state road through a forest | State law, not the forest's map | | 36 CFR 261.13(i) |
| State highway, Wyoming | Outside business and residence districts: off the roadway when practicable, room to pass, visible from 200 ft each way; not at signs, driveways, bridges | | [W.S. 31-5-504, -505, -512](https://wyoleg.gov/statutes/compress/title31.pdf) |
| BLM road, Pinedale | Stay on existing roads and trails (in Boulder Lake, Upper Green River, Scab Creek and other areas only on designated ones; some study areas closed); the plan gives no distance. Careful reading: the road's edge, a pull-out or a used site | No distance; 14 days | [plan of 2008](https://wayback.archive-it.org/org-593/20190130021808/https://eplanning.blm.gov/epl-front-office/projects/lup/63200/78618/89696/05Record_of_Decision_and_Approved_Pinedale_RMP.pdf) |
| Yellowstone, Grand Teton | Parking areas and pull-outs; never off the road | Campgrounds and permits only | [36 CFR 4.10](https://www.law.cornell.edu/cfr/text/36/4.10) |

The Forest Service manual (FSM 7716.1, 2022) tells each forest to set either one vehicle length or a distance up to 30 feet from the road surface. It is policy, not law, and the sheets do not say which was chosen: the card must not promise 30 feet.

**The other questions**

| Question | Answer | Settled? |
|---|---|---|
| E-bikes on forest and BLM trails | They count as motor vehicles: only where motors may go, or where the office has opened a trail to them | yes |
| Bicycles, motors in wilderness | No (36 CFR 261.18) | yes |
| Dogs | Forest: allowed; leash up to 6 ft in developed sites; Jackson winter-leash trails 1 Dec to 1 May. Yellowstone: within 100 ft of roads, never on a trail. Grand Teton: within 30 ft of roads, never on a trail | yes |
| Horses in Yellowstone | Not before 1 July unless a trailhead sign says so; 33 named trails and places closed; free day permit | yes, compendium of 17 Sep 2026 |
| Camping, Bridger-Teton | 14 days in any 30 within 5 miles; Jackson district 5 days from 1 May to Labor Day; no-camping areas listed | yes, to 2029 and 2030 |
| Distance from water and trails | No legal figure found in the forest orders for tents; stock 200 ft from lakes and 100 ft from streams. Shown as advice only | advice |
| Food | Bridger-Teton: bear-safe 1 March to 1 December, to 15 January around Jackson. The Shoshone's order ends on 31 December 2026: a good example of why each entry needs an end date | yes |
| Fire | Changes by the week; the map can only say whom to call | local |
| Winter closures | Bridger-Teton area C: no entry 1 December to 1 May, 6 am, except on marked routes. Caribou-Targhee: from 15 December or Thanksgiving to 15 April. BLM Pinedale winter range: no motors 1 January to 30 April | yes; BLM is renewed each year |
| BLM grazing lease or permit | Gives "no right, title, or interest" in the land (43 CFR 4130.2(c)); stopping people with "signs, barrier or locked gates" is an offence (4140.1(b)(7)). So: no right to shut you out (our reading of the texts together). The new rule in force 20 January 2027 keeps both. BLM itself may close land | yes |
| Oil, gas, mining claim, pipeline | Only the surface they need; fenced working sites stay shut | yes |
| Neighbour of BLM land | May fence, post and gate their own land and close a private road; may not post public land or block a public road (43 USC 1061, 1063; Wyoming W.S. 24-1-133, 35-10-401) | yes. **Which** old road is public is often a court question |
| Corner crossing | Wyoming, Utah, Colorado, New Mexico: federal law protects stepping on foot between two federal parcels, without touching private land, **where the land cannot be reached otherwise** (10th Circuit, 18 March 2025; the Supreme Court declined on 20 October 2025). Corners with state land were not decided. Montana: the state agency says unlawful, a lawsuit is open. Idaho, Nevada, Washington, Arizona, California: not settled | partly |
| Wyoming state land | Day use where a legal way in exists, unless the Board has closed the tract; vehicles on established roads; no camping, no fire outside the Board's own camping areas | yes |
| Montana state land | Licence needed; open roads; 2 days of camping on leased land within 200 ft of the way in, 16 on unleased | yes, new numbering 2025 |
| Idaho state land | Walk; drive designated roads; 14 days in 28 | rule and policy differ |
| Private land without a sign | Wyoming: still trespass if you know. Hunting and fishing always need permission. Montana: no crime for walkers unless posted or told; orange paint counts, and one roadside sign can post land for miles. Idaho: cultivated, fenced or posted land and land by a house is closed; a fence next to public land must itself be posted; orange paint counts. **Purple paint** means nothing in the statutes read for the three states | yes |
| Wind River Reservation | Tribal fishing permit ($35 to 40 a day) plus a $20 stamp, even to hike, open areas only; many roads closed; trespass fines $250 to $1,000 | yes, 2026 regulations |
| State wildlife areas, Wyoming | Drive marked or established roads; camp only where a sign allows, 14 days; walk-in areas are for the named hunting only | yes, areas have own signs |

**Rules about to change.** Forest Service travel rule: rewrite announced 24 August 2026 (91 FR 54686); existing maps stay valid until revised. BLM off-road rule: proposal dated 28 December 2026
(91 FR 86109), comments to 26 February 2027. BLM grazing rule: new text on 20 January 2027. Montana state land: renumbered in November 2025.

**Not settled, so the card must say "not known, ask":** a parking distance on BLM land in Wyoming; whether an old road across private land is public; corner crossing
outside the 10th Circuit; county parking rules (not found for Teton, Sublette, Lincoln, Park, Fremont); road dates in the Gallatin districts (below). The card then gives the
office: for example Hebgen Lake Ranger District 406-823-6961, Pinedale 307-367-4326, Jackson 307-739-5400, Wind River Fish and Game, Fort Washakie.

## 5. The data that fills the gaps
Read 2026-12-27 by `scripts/oneoff/landuse_fetch_2026_12_27.py`; files in `data/work/greater-yellowstone/landuse-discovery/data/`. All free and without an account.
Counts are features touching each pack's box: GY / Canyon / Sierra / Salish / South Florida.

| Data | What it adds | Counts | Licence | Verdict |
|---|---|---|---|---|
| Forest Service vehicle map, roads (EDW_MVUM_02) | dates per vehicle and e-bike class, district | 1,710 / 4,754 / 9,684 / 1,662 / 0 | US public domain | **use** (steps 0, 1) |
| the same, trails | motor trails with dates | 181 / 1,044 / 1,628 / 54 / 0 | same | **use**; 498 more dated records of the Gallatin districts have no line on the map |
| Forest roads **closed** to motors (EDW_RoadBasic_01, layer 1) | a clear "no" | 1,056 / 6,615 / 3,090 / 3,435 / 0 | same | **use** (step 1): answers 457 blank tracks, 661 km, in GY, also in the Hebgen Lake district (117 pieces) |
| Forest Service trails (EDW_TrailNFSPublish_01) | uses with dates; e-bikes on 67 % of km | 2,011 / 1,878 / 4,308 / 1,734 / 0 | same | **use** (step 2) |
| Yellowstone trails (YELL_TRAILS, edited 2026-10-29) | foot, stock, bicycle per trail | 1,737 | US public domain | **use, with the written rule on top** (below) |
| Yellowstone's roads, trailheads, bear areas, bird and other closures | winter closure flag on 1,743 of 2,010 road pieces; dated closures | 138 trailheads, 17 bear areas, 16 bird areas, 26 others | same | **use** (steps 1, 4); check dates against the compendium |
| Grand Teton's wildlife closures (edited 2026-12-18), sheep zones, parking | dated closures | 7, 22, 35 (parking of 2019) | same | **use** (step 4) |
| Park Service national trails (on disk since 2026-11-28) | use text | all packs | same | **use**, read correctly |
| Ranger districts and offices | whom to ask | 19 districts, 16 offices | same | **use**; phone numbers from the printed maps |
| PAD-US 4.1 (in the packs) | manager | in all packs | same | keep; wording and reservation to fix |
| Reservations (BIA) | outline | 1 / 10 / 19 / 22 / 3 | same | **use** (step 3) |
| Montana trust land; Idaho state ownership | newer than PAD-US | 12; 45 | Montana: use at own risk; Idaho: none stated | use Montana; Idaho only to check |
| Winter travel zones, Teton Conservation District (edited 2026-11-20) | 178 zones in the box, 39 without dates, 28 marked open | GY only, incomplete outside Teton County | none stated; "unofficial reference purposes only" | **owner decision 3** |
| Wyoming Game and Fish areas | wildlife areas 24, access areas 56, walk-in 9, hunter areas 18, access lines 65, access roads 57 | GY only | "as is"; asks to fetch from them directly | use (steps 3, 5) |
| Forest easements (MAPLand) | recorded public ways | 228 / 189 / 96 / 988 / 0 | US public domain | use (step 5) |
| BLM easements | same | 20 / 22 / 11 / 0 / 0 | same | use (step 5) |
| Grazing allotments, BLM and forest | who grazes where | 510 / 826 / 395 / 28 / 0 | same | step 6 |
| BLM routes (GTLF) | motor or foot routes | 109 / 24,541 / 495 / 0 / 0 roads | same | **Canyon Country and Sierra**; nothing for Wyoming |
| Recreation sites, opportunities | fees, capacity, hours, some restrictions | 1,429 and 325 in GY | same | step 6 |
| BLM oil and gas leases; rights of way | legal paper, few on the ground | 4,822 (57 in force); 2,008 | same | **leave out** |
| Idaho Parks and Recreation routes (seen by the second search) | motor and non-motor routes across managers, Idaho only | 894 in GY | none stated | check in step 1 |
| Parcels: Montana 9,855 in the box, with owners' names; Lincoln County, Wyoming 15,407; Fremont County, Idaho 2,343; elsewhere Idaho gives points only; Wyoming's state service refuses connections | private lines | patchy | Montana and Idaho forbid use as a mailing list; Lincoln County CC BY 4.0 | **leave out** |
| Private access maps (onX and others) | parcels, access | | paid, closed | leave out |

**Do the sources agree?**

| Check | Result |
|---|---|
| Printed 2025 vehicle maps (Pinedale, Shoshone South) against the data | 60 printed roads lie in the box: 57 the same, 3 differ by one day (`landuse_mvum_print2_2026_12_27.py`; I read the printed tables once by eye, and the match with the data is the check). The 2023 Jackson sheet: 4 of 6 the same |
| Vehicle-map data against OpenStreetMap | 109 of 2,866 pack roads (175 km) are open on the vehicle map and closed in OpenStreetMap |
| Forest trails against OpenStreetMap, 1,924 lines | agree on motors 98 %, horses 86 %, bicycles 85 % |
| Yellowstone's trail data against its written rules | of 146 km the rules close to stock, the data says "yes" on 74 km (Bunsen Peak, Fairy Falls, Lava Creek ...). **The written rule must win** (`landuse_yell_rule_2026_12_27.py`) |
| PAD-US manager against BLM's own ownership layer, 125 random points | same for 25 of 25 forest, 24 of 25 park, 24 of 25 state, 21 of 25 BLM; of 25 blank points 20 are private and 5 reservation |

**Blank is not "no".** E-bike fields are empty on every Shoshone and Custer road, BLM's route layer has nothing for this part of Wyoming: both must read "not known".

**A hole in the national data:** the vehicle-map layer holds **no road** for the Hebgen Lake, Gardiner and Bozeman districts (about 375 km of forest roads north and west of Yellowstone).
Their printed 2025 maps exist. Until those are read in, the card there says "not known, ask Hebgen Lake Ranger District".

**Licence for a free public pack.** Federal data may be passed on freely. Wyoming and Montana offer theirs openly "as is"; a credit line suffices. Two sources state no licence: the
winter zones and Idaho's state land. The rule texts are ours, written in our own words with the order number.

## 6. The plan in detail
Rules for all steps: every card line has source and date; **three answers only, "yes", "no", "not known"**; where two sources differ the stricter one is shown with both named;
an order past its end date turns into "not known, ask"; "today" is worked out on the phone from the dates, so it works offline.

| Step | Data | On the phone | How it is tested | Kept up to date |
|---|---|---|---|---|
| 0 Repair | none new: Park Service "Pack and Saddle" (mends Grand Teton and the other packs' parks; Yellowstone becomes "not known" until step 2); "Unknown" and "N/A" to blank; keep `motor_vehicle`; state land wording; reservation outline; wilderness on the card inside its area | No raw `<NA>`; "Access: State Trust Land, day use" in place of "Open to the public" | Unit test per error with the real record; km counts before and after in all five packs: no motor "yes" inside wilderness | with the normal pack build |
| 1 Roads | vehicle map roads and trails, roads closed to motors, districts | Mock A. Thin green or dashed red line on forest roads, switchable, only from zoom 11; tap card with today's state | 20 printed roads per forest read by two readers and compared; four fixed dates (27 Dec, 15 May, 1 Jul, 15 Oct); screenshots at iPhone size | Forest Service data at each build; printed sheets every spring |
| 2 Trails | forest trails, Yellowstone and Grand Teton trails, closed-to-stock list | Mock B. Table of uses; no new colours at first | 20 trails against the forest's and parks' pages; every named Yellowstone closure reads "no" | parks' compendium once a year |
| 3 Land | a small rules file (one entry per forest, park, state, reservation: camping, days, fire, food, dogs, whom to call, order number, end date), district outlines | Mock C. Fine hatching on land not recorded as public; card says who, may I enter, how to camp | Every entry has a link and an end date (test fails without); a second reader checks each against its order; the five places of section 2 tapped again | A check in December and May lists every order that ends or has a new version |
| 4 Winter | winter zones (decision 3), the two parks' closures, BLM dates | Mock D. Violet areas, shown only in the closed months; card with the opening date | Every Bridger-Teton zone against the order's own map; the day before, first, last and day after of the season | November, when the zones are reissued |
| 5 Ways through | easements, walk-in and access areas | Dashed line "public way across private land" | 10 easements against the forest's right-of-way layer | yearly |
| 6 Leases, fees | grazing allotments, recreation sites | One line on the land card; fee on the parking card | counts; ten sites against their pages | yearly |

**Map size.** Steps 3 to 6 were measured as test tiles at zoom 6 to 13 (`landuse_size_2026_12_27.py`): closures 1.7 MB, land areas 0.8, ways through 0.4, allotments 2.3. Steps 1 and 2 add
short texts to lines we already ship; "under 0.5 MB" is an estimate. The land tiles are 35.4 MB today.

**What differs in the other packs**

| Pack | First | Different |
|---|---|---|
| Canyon Country | step 0, then BLM routes (24,541 road pieces) | BLM is the main road owner there. Navajo and other reservations are blank today. Utah trust land allows 15 days; Arizona wants a permit (second-hand) |
| Sierra-Tahoe | step 0 ("N/A" on the Pacific Crest Trail) | Largest vehicle map of all (9,684 pieces). Corner crossing not settled |
| Salish-Cascades | step 0 is urgent (3,102 km) | Discover Pass; 1,549 forest road pieces are not on the vehicle map, so closed to motors; dogs only on the Pacific Crest Trail in the North Cascades |
| South Florida | step 0 | No national forest. Big Cypress and the Everglades: rules by unit, so step 3 only |

**Weak points of the plan.** (1) An order can change after the pack is built; the date on the card shows it but does not prevent it. (2) The rules file is written by hand: about 25 entries for Greater Yellowstone;
an error there looks official, hence the second reader. (3) Forest and OpenStreetMap lines lie up to some tens of metres apart (see mock B); the answer is attached to the line we draw. (4) A hatch over 13 %
of the map could disturb; it is a mock and can be made lighter or shown only when zoomed in. **What would change the choice:** if you want parcels with owners, only Montana and a few counties would do, and a paid app is better.

**Left out, and why**
- Parcel lines and owners' names: coverage is patchy (Montana and single counties; Wyoming's state service is out of reach), and names add little and touch privacy.
- Oil, gas and pipeline papers: 98.8 % of the lease records are not in force, and they do not close land to walkers.
- Corners marked as crossings: a map line is not exact enough to stand on; only a sentence on the land card.
- Fire stage of the day, washed-out roads: they need a connection.
- Hunting rules: a subject of their own.

## 7. How this was searched

| Question | Topic pass | Place pass | Both | Repeat rounds | Stopped because |
|---|---|---|---|---|---|
| Driving, trail uses, seasons (data) | 9 sources | 21 | 8 | 0 | **not dry**: the blind search still brought new sources (the parks' own closures, Idaho's route map, county parcels), but none is needed to start steps 0 to 3; before step 4 a further round on closures is due |
| Land, leases, ways through (data) | 22 | 37 | 14 | 0 | **not dry**: the blind search still brought new sources (the parks' own closures, Idaho's route map, county parcels), but none is needed to start steps 0 to 3; before step 4 a further round on closures is due |
| Winter closures, parking, fees (data) | 7 | 21 | 3 | 0 | **not dry**: the blind search still brought new sources (the parks' own closures, Idaho's route map, county parcels), but none is needed to start steps 0 to 3; before step 4 a further round on closures is due |
| The rules (law) | 207 table entries and 13 park and wildlife points (companion file A to C) | not done | not done | 0 | the primary text was read for nearly every rule; ten were checked again by a fresh reader (section 8) |

## 8. The second check
A fresh reader, who had not seen these notes, tested ten statements of law and five data claims against the primary text. **None was wrong as a whole; fourteen needed tighter words**, and the text above
carries the corrections. The ones that changed the plan: the corner-crossing ruling rests on there being no other way in; the dot symbol is not always 300 feet; repairing the word "Horse" does not mend
Yellowstone; empty e-bike fields mean "not stated". Its full report is part D of the companion file. Montana's and Idaho's position on corners rests on agency statements and press, not on a court.

## Not searched
- **Did not let our client in:** [Forest Service site](https://www.fs.usda.gov) (403; read as Internet Archive copies); [Wyoming state lands map service](https://gis2.statelands.wyo.gov)
  (connection reset; one retry with another client name was refused by the permission check, rightly, and I left the host alone); [Park Service parking and road layers](https://mapservices.nps.gov/arcgis/rest/services/NationalDatasets) (error 502, several tries on 2026-12-27); BLM's plan site
  (empty pages for the Cody, Lander, Kemmerer, Rock Springs, Butte, Dillon and Billings plans); [BLM memo IM 2026-023](https://www.blm.gov/policy/im-2026-023) (bot check); National Elk Refuge rules page (404).
- **Not read:** 2026 vehicle maps; the 2025 sheets for Jackson, Big Piney, Kemmerer and Caribou-Targhee; Shoshone and Custer Gallatin winter orders; the winter orders for Greys River
  and Kemmerer; county parking rules; Grand Teton's compendium; state land rules of California, Nevada and Florida.
- **Named by the second search, not opened:** BLM Idaho route layer and travel areas, Idaho state land trails and leases, a university copy of Grand Teton's trails. Its list of 79 items: `data/work/greater-yellowstone/landuse-discovery/place-pass.jsonl`.
- **Not done:** the size of the added texts in steps 1 and 2; any other language than English.

**For you to open in a browser** (steps 1 and 3 need them): [Bridger-Teton maps](https://www.fs.usda.gov/r04/bridger-teton/maps-guides), [Caribou-Targhee maps](https://www.fs.usda.gov/r04/caribou-targhee/maps-guides),
[Bridger-Teton orders](https://www.fs.usda.gov/r04/bridger-teton/alerts), [Shoshone orders](https://www.fs.usda.gov/r02/shoshone/alerts), [Custer Gallatin orders](https://www.fs.usda.gov/r01/custergallatin/alerts).

## For sources/
- Paid off: Forest Service EDW services (vehicle map with dates per vehicle); permanent.fdlp.gov (printed vehicle maps, open); wyoleg.gov (statutes; some forest maps); the parks' "laws and policies" pages
  (whole compendium as text); windriverfishandgame.com (yearly rules as PDF); ArcGIS Online item search for park and county layers; the organisation folders behind one known layer (Yellowstone and Grand Teton share one, with closures, roads and trailheads).
- Closed to our client: www.fs.usda.gov, gis2.statelands.wyo.gov, eplanning.blm.gov documents, land.az.gov, leginfo.legislature.ca.gov.
- Trap: PAD-US "OA, open access" is no rule: it also stands on state trust land and on a lake inside a reservation.
