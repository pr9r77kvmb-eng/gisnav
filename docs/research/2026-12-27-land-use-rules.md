# Land-use rules with their exact words (Greater Yellowstone first)

Companion of `2026-12-27-land-use-discovery.md` (#1174). Reader: whoever writes the rules file of step 3, and whoever checks it. Read 2026-12-27.
Paths `dl/...` are under `data/work/greater-yellowstone/landuse-discovery/` (not in git). **Part D is a second, independent check: where it differs from A to C, part D is right.**

## A. Forest and public roads: driving, parking, camping, riding (Greater Yellowstone)

Researched 2026-12-27. Information, not legal advice. Box W -111.30, S 42.70, E -109.20, N 45.20.

**How the Forest Service documents were reached.** www.fs.usda.gov refuses automated clients ("The request is blocked", 403). It was not retried with
another client. Forest maps and orders were read as captures in the Internet Archive (web.archive.org/web/<capture>/<original address>), on the federal
depository archive (permanent.fdlp.gov) and on wyoleg.gov. So "read in primary" means: the agency's own document, as of the capture date. An order issued
or cancelled after that capture would not be seen here. Local copies: `../dl/lawA/`.

Confidence: **P** = operative words read in the primary document; **S** = secondary or search excerpt only; **N** = not found.

---
### 1. Can one park anywhere on the side of a forest access road in Wyoming?

**Short answer: no, not anywhere, but usually yes beside the road.** On a national forest road that the forest's motor vehicle use map (MVUM) shows as open
to your vehicle, in its open season, you may park alongside it when it is safe, does not block the road and does not damage the ground, unless a sign, an
order or state law forbids it. You may not drive off across the land to park. On a road the MVUM does not show, no motor vehicle at all, so no parking.

**The distance is the weak point.** None of the four forests' sheets read here prints a distance for ordinary parking. The Forest Service's own manual
(FSM 7716.1) says every road designation "must specify" either one vehicle length or up to 30 feet from the edge of the road surface. The sheets do not.
So "one vehicle length / 30 ft" is agency policy (the manual states it lacks the force of law), not a rule printed on these maps.
**The 300 ft figure is for reaching a dispersed CAMPSITE only**, never for ordinary parking.

Safe wording for a card: "Park right beside the road, clear of traffic, on ground you will not damage. Do not drive off the road to park."

#### Per forest

| Forest | Ordinary roadside parking (as printed) | Off-road to a dispersed campsite | Sheet read | Conf. |
|---|---|---|---|---|
| Bridger-Teton | Yes, "along designated routes ... when it is safe to do so and when not causing damage". No distance printed | Up to 300 ft from centerline where the map shows the dots, in the road's open season, **not** in marked-designated-site areas. **The 2025 Pinedale sheet no longer prints the 300 ft**: it refers to a "Dispersed Camping/Game Retrieval Table" that is on neither side of the sheet | Jackson + Blackrock **2023**; Pinedale **2024** front and **2025** both sides | P |
| Caribou-Targhee | Same words, no distance | Up to 300 ft from centerline of designated roads (box on the sheet, no exceptions listed) | Teton Basin **2023**, Palisades **2021**, Ashton/Island Park **2021**. Newer editions exist (listed 2024 and 2026), not reached | P for those years |
| Shoshone | Same words, no distance | Up to 300 ft from centerline on **all** roads on the map, same vehicles and season as the road, no resource damage, **except** listed roads (below) | North and South halves **2025**, both sides | P |
| Custer Gallatin | Same words, no distance | Within 300 ft, **only** along routes carrying the dot symbol; elsewhere only marked designated sites | Gallatin/Madison **2025** both sides, Absaroka-Beartooth west and east **2025** (the east side read for the 300 ft only) | P |
| Beaverhead-Deerlodge | Probably does not reach the box: its nearest district (Madison) lies west of -111.30. **Not checked against a boundary file** | not extracted | South Gravelly 2017 fetched, not relied on | N |

Shoshone North exceptions, as printed: all developed campground roads; 101 from Sulphur Creek confluence to the end; 119 inside the Clarks Fork Wild River
boundary beyond 0.5 mile; entire routes 408.1B, 408.1C, 409, 410, 415, 415.1A, 421, 427, 433, 435.1D, 436, 438.1C, 438.3, 444, 451, 446, 446.1A, 457, 461,
463, 469, 470, 477, 489, 491, 496; first 0.5 mile of 108, 101.3I, 414, 423, 424, 435, 448; 165 and 178.1B inside the Wild River boundary.
Shoshone South exceptions: developed campground roads only. (List read by eye from the sheet once: transcribe twice before any use as data.)

#### Rules

| Rule | Exact words | Source | Link | Date | Scope | Conf. |
|---|---|---|---|---|---|---|
| Parking on the MVUM | "Motor vehicle designations include parking along designated routes and at facilities associated with designated routes when it is safe to do so and when not causing damage to National Forest System resources." | MVUM sheet, "Purpose and contents of this map" | [Pinedale 2025](https://permanent.fdlp.gov/gpo51443/2025/BTF_PinedaleRDFrontMVUM.pdf); [Jackson 2023](https://wyoleg.gov/InterimCommittee/2023/SFR-2023061403-05JacksonandBlackrockRangerDistrictsMap.pdf); others by capture below | 2021-2025 | each sheet | P |
| Parking distance (policy) | "The designation also includes parking a motor vehicle on the side of the road when it is safe to do so without causing damage to NFS resources or facilities, unless prohibited by State law, a traffic sign, or an order (36 CFR 261.54). Road designations must specify either that they include parking within one vehicle length, or within a specified distance of up to 30 feet, from the edge of the road surface." | FSM 7716.1 para 1, amendment 7700-2022-2 | https://web.archive.org/web/20260911090315/https://www.usda.gov/sites/default/files/guidance-documents/ForestService.Manual%207700%207710%20Travel%20Planning.pdf (live host refused) | effective 2022-03-31 | national policy; page footer: guidance documents "lack the force and effect of law" | P |
| Same, 2008 wording | "...up to 30 feet from the centerline of the road" | 73 FR 74689 at 74696-97 | [FR](https://www.federalregister.gov/documents/2008/12/09/E8-29041/) | 2008-12-09 | superseded on the measuring point (now edge of road surface) | P |
| Why parking is allowed | "The travel management rule does not regulate parking of motor vehicles along NFS roads and NFS trails. NFS roads are subject to State traffic laws, which allow parking along the shoulder of public roads when it is safe to do so." | same, response to comments | same | 2008 | agency's own reading | P |
| Off designated routes | "it is prohibited to possess or operate a motor vehicle on National Forest System lands ... other than in accordance with those designations" | 36 CFR 261.13 | [eCFR 261](https://www.ecfr.gov/current/title-36/part-261) | eCFR 2026-12-01 | NFS lands with an MVUM | P |
| Exception that matters | "Use of a road or trail that is authorized by a legally documented right-of-way held by a State, county, or other local public road authority" | 36 CFR 261.13(i) | same | same | county and state roads crossing the forest are outside the MVUM rule | P |
| What the 300 ft is | "limited use of motor vehicles within a specified distance of certain forest roads or trails ... solely for the purposes of dispersed camping or retrieval of a downed big game animal" | 36 CFR 212.51(b) | [eCFR 212](https://www.ecfr.gov/current/title-36/part-212) | same | only where the forest designated it | P |
| Purpose | "Motor vehicle use off designated roads and trails and outside designated areas is prohibited by 36 CFR 261.13." | 36 CFR 212.50(a) | same | same | | P |
| Do not block | "Blocking, restricting, or otherwise interfering with the use of a road, trail, or gate" | 36 CFR 261.12(d) | eCFR 261 | same | all NFS roads and trails | P |
| Do not be a hazard | "Placing a vehicle or other object in such a manner that it is an impediment or hazard to the safety or convenience of any person" | 36 CFR 261.10(f) | same | same | NFS lands | P |
| Unattended | "Leaving personal property unattended for longer than 72 hours, except in locations where longer periods have been designated" | 36 CFR 261.10(e) | same | same | NFS lands. Whether a legally parked car at a trailhead counts is not settled in the text | P |
| Resource damage | operating a vehicle off roads "in a manner which damages or unreasonably disturbs the land, wildlife, or vegetative resources" | 36 CFR 261.15(h) | same | same | | P |
| Signs | "Operating a motor vehicle in violation of a posted sign or traffic control device" | 36 CFR 261.12(i) | same | added 2024-11-25 (89 FR 92816) | | P |
| Parking orders | "Parking or leaving a vehicle in violation of posted instructions" | 36 CFR 261.58(g) | same | same | **only where an order exists** | P |
| Developed sites | "Operating or parking a motor vehicle or trailer except in places developed or designated for this purpose" | 36 CFR 261.16(m) | same | same | campgrounds, picnic sites | P |
| BT 300 ft | "Motor vehicle use off of designated roads only for accessing dispersed campsites is permitted for up to 300 feet from the centerline of the road for the period of allowed use as shown on this map except in areas where there are Marked Designated Dispersed Sites." | MVUM Jackson/Blackrock 2023, Pinedale 2024 | links above; [Pinedale 2024](https://permanent.fdlp.gov/gpo51443/2024/2024_Front_fseprd1174581.pdf) | 2023, 2024 | those districts | P |
| BT 2025 wording | "limited cross-country motor vehicle use within a specific distance of that route, solely for the purpose of dispersed camping and/or game retrieval. The dots indicate where this activity is permitted ... Refer to the Dispersed Camping/Game Retrieval Table for specifics." | MVUM Pinedale 2025 | [front](https://permanent.fdlp.gov/gpo51443/2025/BTF_PinedaleRDFrontMVUM.pdf), [back](https://permanent.fdlp.gov/gpo51443/2025/BTF_PinedaleRDBackMVUM.pdf) | 2025 | Pinedale RD; table absent | P |
| BT marked sites | "the access road to the site and the site itself are only open to motor vehicles for the purpose of camping during the same season of use indicated for the adjacent road. Currently ... Toppings Lake, Flat Creek, Mosquito Creek, Phillips Ridge, Curtis Canyon, Shadow Mountain, Spread Creek, Buffalo Valley and Pacific Creek areas." | MVUM Pinedale 2025 | same | 2025 (2023 sheet omits Toppings, Flat Creek, Mosquito Creek) | Bridger-Teton | P |
| Caribou-Targhee | "Motor vehicle use off of designated roads for the purpose of Dispersed Camping is permitted for up to 300 feet from the centerline of the road." | MVUM | https://web.archive.org/web/20230705095717/https://www.fs.usda.gov/detail/ctnf/maps-pubs/?cid=fseprd1023682 lists them (fseprd742009 Teton Basin, 742005 Palisades, 741997 Ashton/IP) | 2023, 2021, 2021 | per district | P |
| Shoshone | "Motor vehicle use off designated roads for the purpose of dispersed camping is permitted for up to 300 feet from the centerline of the road, allowing the same vehicles the road allows and the same season as the road is open and resource damage does not occur. This applies to all roads on this map with the exception of those listed below." | MVUM North and South, back side | https://web.archive.org/web/20260408210652/https://www.fs.usda.gov/sites/nfs/files/r02/shoshone/publication/2025MVUM_NZBackSide.pdf; https://web.archive.org/web/20250925220106/.../2025MVUM_SZBackSide.pdf | 2025 | forest-wide | P |
| Custer Gallatin | "limited cross-country motor vehicle use is allowed within 300 feet of that route, solely for the purpose of dispersed camping" | MVUM legend | https://web.archive.org/web/20250926211647/https://www.fs.usda.gov/sites/nfs/files/r01/custergallatin/publication/GalMadMVUMFront2025.pdf | 2025 | routes with the symbol | P |

**Where map, CFR and manual differ.** CFR: no parking distance, and no federal 300 ft; each forest decides. Manual: a distance must be specified. Maps: none
is specified for parking. Bridger-Teton 2025 (Pinedale): points to a table that is not on the sheet, so the 300 ft rests on the 2023/2024 sheets.

#### Winter
- Bridger-Teton: "Most Forest roads close to wheeled motor vehicle travel Dec. 1, except for short spurs accessing winter trailheads"; Spread Creek Road and
  Fall Creek Road stay open to Dec 15 (forest release 2025-11-25, P). Exact dates are per road in the MVUM season table (typically 05/01-11/30 or 06/01-11/30).
  A road closed to wheels is closed to parking on it.
- Order 04-03-316 (2019-10-18 to 2029-04-30; Kemmerer, Big Piney, Greys River, Pinedale): no wheeled motor vehicles on restricted trails "December 1st through May 1st or as posted" (P).
- 36 CFR 261.14: over-snow vehicles only as on the over-snow map, once one is published (P).
- An order that sets winter overnight parking on plowed forest lots: N (Teton Pass summit: search excerpt says overnight parking is prohibited in winter; it is a highway matter, S).

---
### 2. Parking on other roads

**Short answer.** State highway in open country: get the whole vehicle off the travelled roadway when that is practicable, stay visible, leave room, obey signs.
"Shoulder parking is always fine" is wrong; so is "never". County roads: the same state law applies; local rules were not found. Private road: consent needed.
BLM: the area's designation decides; the Pinedale distance was not found.

| Rule | Exact words | Source | Link | Date | Scope | Conf. |
|---|---|---|---|---|---|---|
| WY, open country | "no person shall stop, park or leave standing any vehicle ... upon the roadway when it is practicable to stop, park or so leave the vehicle off the roadway, but in every event an unobstructed width of the highway opposite a standing vehicle shall be left ... and a clear view of the stopped vehicles shall be available for a distance of two hundred (200) feet in each direction" | **W.S. 31-5-505(a)** (not 504) | [Title 31](https://wyoleg.gov/statutes/compress/title31.pdf) | file dated 2026-05-08 | outside business or residence districts | P |
| WY, forbidden places | on a bridge, in an intersection, on railroad tracks, on a controlled-access highway, in a divided-highway median, in front of a public or private driveway, where signs prohibit | W.S. 31-5-504(a) (summary) | same | same | all highways; exception for disabled vehicles, 505(b) | P |
| WY, how to park | "as close as practicable to the right edge of the right-hand shoulder" | W.S. 31-5-512(a) | same | same | two-way roads | P |
| WY, state signs | the department may prohibit or restrict parking on its highways by signs; parking against them is an offence | W.S. 31-5-512(d) (summary) | same | same | state highways | P |
| WY, 31-5-511 | concerns railroad crossings for buses and placarded loads, **not** parking | W.S. 31-5-511 | same | same | - | P |
| WY, leaving a car | "No person shall abandon a vehicle upon any highway"; not on public or private property "without the express consent of the owner" | W.S. 31-13-104(a),(b) | same | same | one test of "abandoned" is 5 days after a police notice is put on the car (31-13-101(a)(x)(B)) | P |
| MT | off "the paved or main-traveled part of the highway when it is practical"; visible 500 ft | MCA 61-8-353 | [MCA](https://mca.legmt.gov/bills/mca/title_0610/chapter_0080/part_0030/section_0530/0610-0080-0030-0530.html) | MCA 2025 | outside business/residence districts | P |
| ID | as Wyoming, clear view "from a distance of two hundred (200) feet in each direction" | Idaho Code 49-659 | [Idaho](https://legislature.idaho.gov/statutesrules/idstat/Title49/T49CH6/SECT49-659/) | read 2026-12-27 | same | P |
| BLM, general | "The authorized officer shall designate all public lands as either open, limited, or closed to off-road vehicles." On limited areas a driver "shall conform to all terms and conditions of the applicable designation orders." | 43 CFR 8342.1, 8341.1(b) | [eCFR 8340](https://www.ecfr.gov/current/title-43/part-8340) | eCFR 2026-12-01 | BLM land | P |
| BLM, damage | not "in a manner causing, or likely to cause significant, undue damage to or disturbance of the soil, wildlife, wildlife habitat ..." | 43 CFR 8341.1(f)(4) | same | same | | P |
| BLM, stay | no camping "longer than the period of time permitted by the authorized officer"; property unattended at most 10 days | 43 CFR 8365.1-2 | [eCFR 8360](https://www.ecfr.gov/current/title-43/part-8360) | same | | P |
| BLM, WY stay limit | 14 days in 28 consecutive days, then beyond a 5-mile radius | BLM High Desert District release | https://www.blm.gov/press-release/blm-offers-summer-camping-tips-visitors | about 10 years old | High Desert District | S |
| BLM Pinedale, distance off road | - | Pinedale RMP, signed 2008-11-26/27 | plan text not reached | - | **do not borrow** the Casper handout's 300 ft or BLM's general "150 feet" advice | N |
| Teton, Sublette, Lincoln, Park, Fremont county road parking rules | - | - | - | - | county resolutions not found | N |
| Town of Jackson (not the county) | overnight street parking barred about 1 Nov-15 Apr, 3-7 a.m. | press | jhnewsandguide.com, buckrail.com | older articles | town streets only | S |

---
### 3. Dispersed camping, food, fire

#### Bridger-Teton

| Rule | Words / dates | Source | Link (capture) | Conf. |
|---|---|---|---|---|
| 14-day limit | "Camping within the same five-mile radius for more than fourteen (14) days in any thirty (30) consecutive day period"; no return within 30 days | Order 04-03-328, 2020-07-07 to 2030-07-01, forest-wide | https://web.archive.org/web/20250718163715/https://www.fs.usda.gov/r04/bridger-teton/alerts/occupancy-use-stay-limit-forest-wide | P |
| 5-day limit | "for more than five days within a 30-day period from May 1st to Labor Day, except in a developed campground or within the Gros Ventre Wilderness" | Order **04-03-24-204**, 2024-07-10 to 2029-07-10, Area A: whole Jackson Ranger District, plus Toppings, Spread Creek, Pacific Creek, Colter Dump (Blackrock) | https://web.archive.org/web/20250925173433/https://www.fs.usda.gov/r04/bridger-teton/alerts/camping-5-day-stay-limit-jackson-blackrock-big-piney-greys-river-ranger | P |
| No camping 1 May-Labor Day | Area B: within 1/2 mile of Game Creek Trail (first 1.2 mi); of the Snake River, South Park to Sheep Gulch and Bailey Creek to Sheep Gulch; of the Hoback River, Snake confluence to Granite Creek | same | same | P |
| No camping at any time | Area C: Section 29 T41N R117W west of Wilson incl. Trail Creek Trailhead; north and west side of Snow King; sections around Teton Village; 1/2 mile of Cache Creek road to Game Creek Trail 4025 incl. Nelson Drive; 1/4 mile of Curtis Canyon Campground and overlook; 1/4 mile of Gros Ventre Road 30400 from Grizzly Lake Trailhead to 1/3 mile east of Crystal Creek Campground; 1/4 mile of the Wedding Tree; south side of Lower Slide Lake outlet; 1/4 mile of road 30500 north of Granite Creek Campground (falls, hot springs) | same | same | P |
| Designated sites only | Area D: Shadow Mountain, Flat Creek, Curtis Canyon, Phillips Ridge, Mosquito Creek | same | same | P |
| Overlap | Older order 04-03-313 (2019 to 2029-04-30) was still posted 2026-04-09 with a shorter list. Use the 2024 order; whether 313 was formally cancelled was not established | Order 04-03-313 | https://web.archive.org/web/20260409100939/.../alerts/camping-restrictions-jackson-blackrock-ranger-districts | P |
| Food | 1 Mar-1 Dec (Area A: forest except south of the Snake and Hoback canyons); **1 Mar-15 Jan** (Area B: Jackson north to US 26/287, east to Hatchet and Leidy Creek roads, south to Cache Creek). Attended within 100 ft and in sight; or hung 10 ft up and 4 ft out; or IGBC-approved container; or closed hard-sided vehicle or building | Order 04-03-23-201, 2023-06-14 to 2029-01-15 | https://web.archive.org/web/20250613080821/.../alerts/food-storage-blackrock-jackson-pinedale-greys-river-big-piney-ranger | P |

#### Caribou-Targhee

| Rule | Words / dates | Source | Conf. |
|---|---|---|---|
| 14-day limit, and no camping close to a campground | 14 days in 30 within 5 miles; "Camping within [1/4 or 1/2] mile of any developed campground" (the page text is garbled, "% mile": the fraction must be read on the signed PDF; the forest's camping page says stay at least 1/2 mile away) | Order 04-15-23-200, 2023-03-30 to 2028-03-30, forest-wide | P, fraction unsettled |
| 5-day limit | 5 days in 14, 1 May-1 Sep: Palisades Reservoir shore (dam to McCoy Creek) and 1/4 mile of roads 268, 262, 271, 281 (Area A); roads 217, 218, 206 and part of 077 (Area B). **Year-round**: 1/4 mile of roads 239 and 276, and of the highway from the top of Teton Pass west to the forest boundary (Area C) | Order 04-15-25-219, 2025-05-23 to 2030-03-30 | P |
| Food | 1 Mar-1 Dec, same storage rules as Bridger-Teton | Order 04-15-23-217, from 2023-06-14, no end date; Teton Basin, Ashton/Island Park, Dubois districts. **Not** Palisades | P |

Captures: https://web.archive.org/web/20250926052739, https://web.archive.org/web/20250926071416, https://web.archive.org/web/20250926051610 of www.fs.usda.gov/r04/caribou-targhee/alerts/...

#### Custer Gallatin

| Rule | Words / dates | Source | Conf. |
|---|---|---|---|
| Vehicle camping | "only allowed within 300' of those routes designated for dispersed camping on the ... Motor Vehicle Use Maps published June 1, 2008 ... for camping, and no other reason"; "Camping with motor vehicles at any other location must be at designated sites only." | Order 08-11-00-02, from 2008-06-24, no end date, former Gallatin forest; https://web.archive.org/web/20250926030859/https://www.fs.usda.gov/r01/custergallatin/alerts/dispersed-camping-parking-order | P |
| Hyalite Canyon | camping only at signed designated sites, fires only in the installed rings, within 1/2 mile of roads 62, 620, 6280 | Order 12-11-06-04, from 2012-07-16; https://web.archive.org/web/20250926025350/.../alerts/hyalite-area-occupancy-order | P |
| Food | 1 Mar-1 Dec, same storage rules as Bridger-Teton; Beartooth, Bozeman, Gardiner, Hebgen Lake, Yellowstone districts | Order 01-11-00-23-02; https://web.archive.org/web/20250523052243/.../alerts/food-storage-order. A 2026 number, 01-11-00-26-02, turned up in a search excerpt; that number also appears on the Hyalite Porcupine travel order, so do not print it | P for 2025 |
| Stay limit | 16 days, from GYCC-6 below; no separate forest order was read | GYCC-6 | P |
| Hebgen-specific camping limits | - | - | N |

#### Shoshone (order titles and dates read; order texts not reached)

| Order | Title, dates | Conf. |
|---|---|---|
| SHO-98-001 | "Single Location Occupancy Limited to Sixteen (16) Days", from 1998-03-12, no end date | title P, text N |
| SHO-23-002 | Food and attractant storage, "March 1 - December 1, Annually", 2023-06-05 to **2026-12-31: expires in four days, a successor is to be expected** | title P, text N |
| SHO-24-002 | Hard-sided camping equipment required, Wapiti district, 2024-04-19 to 2027-12-31; exact area not read | title P, text N |
| SHO-97-004 | No camping where signed closed, from 1997 | title P, text N |
| SHO-12-003 | Occupancy and use restrictions, North Fork Highway US 14-16-20, from 2012; content not read, **may bear on roadside parking** | title P, text N |
| SHO-10-005 | "Prohibited Activities on Roads, Trails, and Other Areas", from 2010; content not read, **may bear on parking** | title P, text N |

#### All Greater Yellowstone forests
Order GYCC-6 (2009-04-15, no end date, still posted 2026-04-09): max **16** consecutive days in a 5-mile radius, then 7 days away, "More restrictive stay limits may
apply"; weed-free forage required; no hitching or picketing stock "within 200 feet of a lake or 100 feet of a stream"; no loose trailing of stock; no cutting switchbacks (P).

#### Water, trail and road setbacks
No order read here sets a legal distance from water or trail for ordinary dispersed camping. Published advice conflicts (Caribou-Targhee pages: 200 ft and 100 ft). Show as advice, not law.

#### Fire
Restrictions are temporary orders. Example, Stage 1, Bridger-Teton 04-03-25-304 (2025-08-12 to 2025-11-01): fires only in agency-installed rings at listed sites;
gas or liquid stoves with a shut-off allowed (P). A fixed offline map cannot know today's stage: say so and give the phone number.

---
### 4. Who may use a trail or road

| Point | Words | Source | Conf. |
|---|---|---|---|
| Highway legal only | "open only to motor vehicles licensed under State law for general operation on all public roads within the state" | MVUM legend, Pinedale 2025 | P |
| All vehicles | "including smaller off-highway vehicles that may not be licensed for highway use" | same | P |
| 50 inches | "open only to motor vehicles less than 50 inches in width at the widest point"; a separate class is wheeled vehicles only | same | P |
| Motorcycles only | "Sidecars are not permitted" | same | P |
| Special designation | other classes, see the table (e.g. trails 2146, 2147 on the 2023 Jackson sheet: 64 inches or less) | MVUM tables | P |
| Season | dates are when use is **allowed**, not closed | FSM 7716.12; MVUM tables | P |
| E-bikes, forests | "The Forest Service manages e-bikes as a motor vehicle." Allowed on roads for all vehicle classes and mixed use, on trails open to all motor classes including motorcycles, and on trails designated for e-bikes. **Not** on an ordinary non-motorized trail | MVUM Pinedale 2025; FSM 7705 (classes 1-3), effective 2022-03-31 | P |
| E-bikes, BLM | a motor vehicle unless the authorized officer has "expressly determined" otherwise in a decision | 43 CFR 8340.0-5(a)(5) | P |
| Wilderness | no "motor vehicle, motorboat or motorized equipment", no "hang glider or bicycle" | 36 CFR 261.18(a),(b). 16 USC 1133(c) not opened | P for CFR |
| Dogs, default | no general leash rule on forest trails. Leash up to 6 ft in developed recreation sites | 36 CFR 261.16(j) | P |
| 36 CFR 261.8(d) | "Possessing a dog not on a leash", but only "to the extent Federal or State law is violated" | 36 CFR 261.8 | P |
| Dogs, Jackson winter | 6 ft leash 1 Dec-1 May (6 am): Putt Putt 4038/4038E, Woods Canyon 4041/4041A, Crystal Butte 4030, Teton Pass parking areas, Game Creek trailhead and trails 4025 (1.2 mi) and 4025B | Order 04-03-334, 2024-12-19 to 2028-04-24; https://web.archive.org/web/20251128183249/.../alerts/dog-leash-order-jackson-ranger-district | P |
| Dogs, groomed ski trails | no dogs on or within 200 yards: 1 Dec-15 Apr South Valley (Teton Basin); 15 Dec-15 Apr Kelly Canyon (Palisades) | Order 04-15-25-218, 2025-01-01 to 2030-01-01 | P |
| Horses | weed-free feed; hitching distances | GYCC-6 above | P |
| Bicycles, former Gallatin | year-round ban on listed trails (order 07-11-00-10); no wheels on ski trails 1 Dec-15 Apr (01-11-00-21-02); Rendezvous trails 15 Oct-15 Jun (01-11-07-13-02) | web captures of www.fs.usda.gov/r01/custergallatin/alerts/ | P |
| Wilderness study area, Montana | Hyalite Porcupine Buffalo Horn: no motor vehicle **or bicycle** all year except on routes named open | Order 01-11-00-26-02, 2026-05-01 to 2027-05-01, renewed yearly | P |
| Wilderness group size | people: 15 in Lee Metcalf, Absaroka-Beartooth, Bridger, Gros Ventre; 20 in Teton, Winegar Hole, Jedediah Smith, North Absaroka, Washakie, Fitzpatrick, Popo Agie. Stock: 15, 20, 25 or 30 by wilderness (25 in Bridger, Gros Ventre, Teton) | Order GYCC-7, 2009-04-16, no end date; https://web.archive.org/web/20250926053255/.../custergallatin/alerts/greater-yellowstone-area-wilderness-restrictions-order | P |
| Walkers on motor roads | the MVUM "does not display nonmotorized uses"; it does not forbid walking, riding or cycling | MVUM | P |

---
### 5. Winter wildlife closures

| Area | Rule and dates | Order | Conf. |
|---|---|---|---|
| Bridger-Teton: Jackson, Blackrock, Big Piney, Pinedale | Area C **closed to all entry** 1 Dec-1 May 6 am except signed routes: Gros Ventre valley, east of the Elk Refuge, Snake and Hoback corridors south of Jackson, Bacon Ridge, feedgrounds, Monument Ridge. Snowmobiles on marked routes only: Area B 1 Dec-1 May, Area D (Spread Creek, Toppings, Uhl Hill) 15 Dec-1 May | 04-03-24-205, 2024-12-02 to 2029-05-01; https://web.archive.org/web/20260211155417/.../alerts/winter-travel-restrictions-jackson-blackrock-big-piney-pinedale-ranger | P |
| Caribou-Targhee: Teton Basin | Area B closed to people Thanksgiving-15 Apr; Area A no off-route snowmobiles | 04-15-23-215c, from 2023-03-30 | P |
| Caribou-Targhee: Palisades | Area B closed to people 15 Dec-15 Apr | 04-15-23-215d, from 2023-03-30 | P |

The areas are drawn on exhibit maps (pictures). No open polygon was found in this research; they would have to be digitised.

---
### 6. MVUM practicalities
- **Legal force:** designations "are effective as of the date on the front cover of this MVUM; and will remain in effect until superseded by next year's MVUM" (P). It exists "for the purpose of enforcing the prohibition at 36 CFR 261.13" (P).
- **Signs:** the prohibition "applies regardless of the presence or absence of signs" (P). Fine up to 5,000 dollars, up to 6 months, or both (sheet, P).
- **Reissue:** made to be yearly; the sheet makes it the user's duty "to acquire the current MVUM" (P). In practice some years go by unchanged.
- **Not on the map:** closed to motor vehicles, not to walkers. State, county and other public roads are shown "for information and navigation purposes only" and are not designated by it (P).
- **Temporary orders override it** (sheet, citing 36 CFR 212.52(b)) (P).

| District | Phone | Read on |
|---|---|---|
| Bridger-Teton: Supervisor / Jackson | 307-739-5500 / 307-739-5400 | MVUM 2025 |
| Blackrock | 307-543-3900 (2023 sheet: 543-2386) | MVUM 2025, order 2024 |
| Big Piney | 307-276-3375 (one 2024 order prints 276-5800) | MVUM 2025 |
| Pinedale | 307-367-4326 | MVUM 2025 |
| Greys River / Kemmerer | 307-886-5300 / 307-828-5100 | MVUM 2025 |
| Shoshone: Supervisor / Wapiti | 307-527-6241 / 307-527-6921 | MVUM 2025 |
| Custer Gallatin: Bozeman / Yellowstone | 406-522-2520 / 406-222-1892 | MVUM 2025 |
| Gardiner / Hebgen Lake / Beartooth | 406-848-7375 / 406-823-6961 / 406-446-2103 | MVUM 2025 |
| Caribou-Targhee: Supervisor | 208-524-7500 (2023 order: 557-5900) | MVUM 2023 |
| Teton Basin / Palisades | 208-354-2312 / 208-523-1412 | MVUM 2023 / 2021 |
| Ashton-Island Park / Soda Springs / Montpelier | 208-652-7442 / 208-547-4356 / 208-847-0375 | forest page, 2025 |
| Shoshone: Wind River (Dubois), Washakie (Lander) | phone not found: the 2025 sheet prints addresses only | MVUM 2025 |

---
### 7. Unsettled or local
1. **Ordinary parking distance.** The manual requires one; no sheet read here prints one. Do not show "30 ft" or "one vehicle length" as law.
2. **Bridger-Teton 300 ft in 2025.** The Pinedale 2025 sheet dropped the figure and points to a missing table. Whether the Jackson/Blackrock and other 2025 sheets did the same was not seen.
3. **2026 sheets.** None read. Bridger-Teton listed 2025 editions, Caribou-Targhee is reported to have 2026 ones, and a Shoshone South 2026 sheet exists.
4. Two Bridger-Teton camping orders overlap (04-03-313 and 04-03-24-204).
5. Stay limits overlap: 14 in 30 (forest orders) and 16 days (GYCC-6). Show the stricter one.
6. The Caribou-Targhee distance from a developed campground (fraction garbled in the page text).
7. Whether the 72-hour rule (261.10(e)) is applied to a parked car.
8. Food-order dates end 2026-12-31 on the Shoshone.

### 8. Not reached or not looked at
| Item | Why | Link for the owner |
|---|---|---|
| Live Forest Service pages, any order newer than the captures | site refuses automated clients | https://www.fs.usda.gov/r04/bridger-teton/alerts , .../r04/caribou-targhee/alerts , .../r02/shoshone/alerts , .../r01/custergallatin/alerts |
| 2025/2026 MVUM: Jackson-Blackrock, Big Piney-Greys River, Kemmerer; Caribou-Targhee; Shoshone South 2026 | same | https://www.fs.usda.gov/r04/bridger-teton/maps-guides ; https://www.fs.usda.gov/sites/nfs/files/publication/2026_S_Half_MVUM_front_size_d_Washaskie_0.pdf |
| MVUM Soda Springs and Montpelier districts | not fetched | https://www.fs.usda.gov/r04/caribou-targhee/maps-guides |
| Shoshone order texts | pages link to a media host, not captured | https://www.fs.usda.gov/r02/shoshone/alerts |
| BLM Pinedale RMP text (off-road distance, camping) | not found in open copies tried | https://eplanning.blm.gov/Project-Home/?id=d7a2958f-a7f2-f011-8407-001dd803d7d3 |
| County parking and overnight rules, all five counties | two searches, 2026-12-27, no resolution text found | county clerks |
| Weed-free feed orders (04-00-097; R2-2005-01; Montana 1997) | cited in GYCC-6, not opened; newer versions possible | - |
| Continental Divide Trail bicycle rules; Palisades and other Wyoming study areas; Wyoming Range | not researched | - |
| Big Piney, Kemmerer, Greys River winter closures (Hams Fork 04-03-302, Alpine and Forest Park 04-03-304, Star Valley Front 04-03-305, Fremont Lake 04-03-23-202) | titles known, texts not read | web.archive.org captures of 2026-04-09 |
| Custer Gallatin and Shoshone winter wildlife closures; FSH 7709.55 on parking | not researched | - |
| GPO catalogue, USDA guidance site | both refused automated access; the manual was read from an archive capture | - |

## B. BLM, private land and state trust land: access law

Read 2026-12-27. Information, not legal advice. "Primary" = I read the operative text in the statute, rule, opinion, plan or agency page. "Secondary" = only a summary, search extract or another party's description. Raw copies: `dl/lawB/`.

### Read first: three things that are changing now

1. **BLM grazing rule rewritten.** Final rule 91 FR 84382, published 2026-12-21, **in force 2027-01-20** ([2026-25904](https://www.federalregister.gov/documents/2026/12/21/2026-25904/regulations-for-grazing-administration-exclusive-of-alaska)). The public-access clause stays (43 CFR 4140.1(b)(7)). The "failing to reclose any gate" clause, (b)(11), is removed. Section numbers on a card need re-checking after 20 January.
2. **BLM off-road vehicle rule proposed for rewrite.** 91 FR 86109, dated 2026-12-28, comments to 2027-02-26 ([2026-26242](https://www.federalregister.gov/documents/2026/12/28/2026-26242/off-highway-vehicles)). A proposal only: 43 CFR 8340 as quoted below is still the law. It would say an open or limited road "may encompass existing features ... such as pull offs, dispersed camping sites, and turnouts" (proposed 8342.1(f)).
3. **Montana state trust land rules renumbered.** ARM 36.25.143 to .167 are repealed; ARM 36.25.1201 to .1212 are in force since 2025-11-08. DNRC is reviewing them again (camping is one topic).

---

### 1. BLM: driving, parking, camping

**Card text.** "BLM land. Motor vehicles stay on existing roads and trails, or only on signed/designated ones in some areas. Not a free-for-all." Pinedale has no area open to driving off road. Camping without facilities is allowed for up to 14 days (Wyoming), 16 days (Montana). **Parking distance off the road: the Pinedale plan gives none.** Do not print "300 feet" for Wyoming BLM.

| Rule | Exact words | Source | Date | Scope | Confidence |
|---|---|---|---|---|---|
| All BLM land is open, limited or closed | "shall designate all public lands as either open, limited, or closed to off-road vehicles" | [43 CFR 8342.1](https://www.ecfr.gov/current/title-43/part-8340) | eCFR 2026-12-01 | US | Primary |
| Meaning of "limited" | "restricted at certain times, in certain areas, and/or to certain vehicular use"; may include "use on existing roads and trails; use on designated roads and trails" | 43 CFR 8340.0-5(g) | same | US | Primary |
| Breaking a limit is an offence | "shall conform to all terms and conditions of the applicable designation orders" | 43 CFR 8341.1(b); penalty 8340.0-7 | same | US | Primary |
| E-bikes count as motor vehicles unless BLM has decided otherwise for that place | excluded only "Where the authorized officer has expressly determined ... that e-bikes should be treated the same as non-motorized bicycles" | 43 CFR 8340.0-5(a)(5) | same | US | Primary |
| Pinedale: general rule | "Motorized vehicle use, except for over-the-snow equipment, is limited to existing roads and trails unless otherwise specified." "No open OHV use areas are designated." | Pinedale ROD/RMP 2.3.10 Obj. 3 b, c ([archived plan](https://wayback.archive-it.org/org-593/20190130021808/https://eplanning.blm.gov/epl-front-office/projects/lup/63200/78618/89696/05Record_of_Decision_and_Approved_Pinedale_RMP.pdf), pp. 2-35 to 2-37) | Nov 2008 | Pinedale FO: 754,480 acres existing; 139,000 designated; 26,320 closed; 0 open (Table 2-28) | Primary; later amendments not checked |
| Pinedale: designated routes only | listed areas include Boulder Lake, Upper Green River, Scab Creek and CCC Ponds SRMAs, Trapper's Point ACEC, Miller Mountain, Ross Butte, Wyoming Front, Hoback, Soap Holes | same, 3 e and Table 2-28 | 2008 | those areas | Primary |
| Pinedale: closed to motors | Lake Mountain WSA, Scab Creek WSA, Rock Creek ACEC, East Fork WSR unit, Pinedale Pathway and small sites | same, 3 d | 2008 | those areas | Primary |
| Pinedale: leaving the road | "vehicle travel off roads is permitted only to accomplish necessary tasks and only if such travel would not result in resource damage"; examples are "picking up big game kills, repairing range improvements, managing livestock" | RMP Glossary G-11, G-13 | 2008 | Pinedale FO | Primary. Camping and parking are not among the examples; the plan names no distance |
| Pinedale: camping | "A 14-day campsite occupancy limit applies throughout the planning area ... to a 5-mile radius of the campsite". Within 200 ft of streams: "allowed but could be restricted" | same, recreation actions g, i | 2008 | Pinedale FO | Primary |
| Wyoming BLM: camping | "not more than 14 days within any period of 28 consecutive days"; then "move outside of a 5-mile radius"; property unattended at most 72 hours | [64 FR, Doc. 99-30723](https://www.govinfo.gov/content/pkg/FR-1999-11-26/pdf/99-30723.pdf) | 1999-11-26 | all BLM in WY, except places closed or with own limits | Primary; no repeal found, not exhaustively checked |
| Montana BLM: off-road, and the 300 ft exception | "Motorized wheeled cross-country travel to a campsite is permissible within 300 feet of roads and trails. Site selection must be completed by nonmotorized means ... Existing local rules take precedence" | [2003 OHV Record of Decision](https://www.webharvest.gov/peth04/20041015150554/http://www.mt.blm.gov/ea/ohv/BLMROD.pdf) | June 2003 | BLM in MT, ND, SD | Primary for 2003. **Not checked** whether the Dillon (2006), Butte (2009) and Billings (2015) plans kept it |
| Montana BLM: camping | not in one place "more than 16 days within any period of 30 consecutive days"; then at least half a mile away for 30 days | [Doc. 2010-13227](https://www.govinfo.gov/content/pkg/FR-2010-06-02/pdf/2010-13227.pdf) | 2010-06-02 | BLM in MT, ND, SD | Primary |
| Idaho, Snake River corridor | "subject to a 5-day camping limit within any period of 19 consecutive days"; then 20 miles away; camp only where a BLM sign or map allows | [Doc. 2011-14198](https://www.govinfo.gov/content/pkg/FR-2011-06-08/pdf/2011-14198.pdf) | 2011-06-08 | **Snake River planning area only**, Upper Snake FO | Primary |
| Idaho BLM elsewhere | up to 14 days, then move at least 25 miles | BLM Idaho camping guidelines | 2022 | ID | Secondary |
| Any BLM order can close land for a time | officer "may issue an order to temporarily close or restrict the use of designated public lands, including roads, trails, and waterways" | 43 CFR 8364.1(a) | amended 2024 | US | Primary |

**Winter closures (dates to compute for today)**

| Area | Closed to | Dates | Source | Confidence |
|---|---|---|---|---|
| Pinedale and Kemmerer big game winter range (includes the Mesa; the 2017 notice also lists Ryegrass, Bench Corral, Deer Hills, Calpet, Miller Mountain) | all motor vehicles incl. snowmobiles; foot, horse, ski and mountain bike allowed; highways and county roads not affected | 1 Jan to 30 Apr | [BLM notice for 2026](https://www.blm.gov/announcement/blm-pinedale-and-kemmerer-field-offices-announce-big-game-winter-range-closures-0) | Primary for 2026. No 2027 notice found; it is an annual closure |
| Pinedale crucial winter range and elk feedgrounds | over-snow recreation machines | 15 Nov to 30 Apr | RMP 3 g | Primary |
| Stinking Springs, Idaho | motor vehicles **and people on foot** | 15 Dec to 1 May | [BLM Idaho](https://www.blm.gov/idaho/advisories-and-closures) | Primary |
| Egin-Hamer, Idaho | human entry | 1 Jan to 1 Apr south of the road, to 1 May north | same | Primary |
| Lander: Green Mountain, Lander Slope | motor vehicles | 1 Dec to 15 Jun | [BLM Lander](https://www.blm.gov/press-release/blm-lander-reminds-public-seasonal-closures) | Primary, archived notice; current year not checked |

**Other field offices**

| Office | What I have | Confidence |
|---|---|---|
| Kemmerer | rest of year "always limited to existing roads and two-track trails" (2026 closure notice, which covers Kemmerer and Pinedale) | Primary for the notice; 2010 plan not read |
| Lander | 2014 plan has closed areas and designated-route areas; supplementary rules were *proposed* in 2016, no final rule found | Proposal read; plan not read |
| Rock Springs | plan of 20 Dec 2024 replaced the 1997 plan; an amendment was started 2 Oct 2025. Reported as moving from "existing" to "designated" roads | Status from BLM project page; vehicle wording secondary |
| Cody, Billings, Butte, Dillon, Upper Snake (outside the corridor) | plan vehicle text **not read** | Not reached |

**Consequence for the map:** in the Wyoming BLM areas, an "existing" road needs no sign or map listing to be legal, so our route data cannot prove a two-track is or is not lawful. Say "BLM: stay on existing roads" and not "open".

---

### 2. What a holder on public land may forbid the public

**Card text for a grazing allotment.** "Grazed public land. The rancher holds a permit for livestock, not for the land. You may cross and use it. They may not lock you out or post it. Leave gates as you find them, keep dogs off livestock."

What a BLM grazing permit or lease **does** give: the right to graze livestock, with legal protection for that livestock and for range improvements. What it does **not** give: ownership, exclusive use, or a power to refuse entry, charge for entry, post the land or lock a gate. If land is really closed, the closure is BLM's (43 CFR 8364.1), not the rancher's. Limit: adjoining *private* land owned by the same rancher is private, and the permit gives the public no way across it.

| Holder | Exact words | Source | Scope | Confidence |
|---|---|---|---|---|
| Grazing: no estate in land | issuing a permit "shall not create any right, title, interest, or estate in or to the lands" | [43 USC 315b](https://www.law.cornell.edu/uscode/text/43/315b) | grazing districts | Primary |
| Grazing: same in the rule | "Grazing permits or leases convey no right, title, or interest held by the United States in any lands or resources." | 43 CFR 4130.2(c) | BLM | Primary |
| Grazing: fences, tanks | improvement work "does not confer the exclusive right to use the improvement or the land affected" | 43 CFR 4120.3-2(d) | BLM | Primary |
| **Nobody may obstruct** | prohibited: "Interfering with lawful uses or users including obstructing free transit through or over public lands by force, threat, intimidation, signs, barrier or locked gates" | 43 CFR 4140.1(b)(7); kept in the 2027 text | BLM. Applies to "Persons", not only permittees | Primary |
| What the visitor may not do | "Molesting, harassing, injuring ... livestock"; until 2027-01-19 also "Failing to reclose any gate or other entry during periods of livestock use" | 43 CFR 4140.1(b)(5), (11) | BLM | Primary |
| Grazing, national forest | "convey no right, title, or interest"; range work "shall not confer the exclusive right to use the improvement or the land influenced" | [36 CFR 222.3, 222.9](https://www.ecfr.gov/current/title-36/part-222) | FS. FS grazing rule proposed 2026-11-12, 91 FR 73034 | Primary |
| Blocking, national forest | prohibited: "Blocking, restricting, or otherwise interfering with the use of a road, trail, or gate" | 36 CFR 261.12(d) | FS | Primary |
| Oil and gas lease | "the right to use only so much of the leased lands as is necessary to explore for, drill for, mine, extract, remove and dispose of" the resource | 43 CFR 3101.12 (formerly 3101.1-2) | federal leases | Primary. Fenced pads and active sites may still be off limits for safety |
| Mining claim | subject to the right of the US, "its permittees, and licensees, to use so much of the surface thereof as may be necessary ... for access to adjacent land" | [30 USC 612(b)](https://www.law.cornell.edu/uscode/text/30/612) | unpatented claims located after July 1955 | Primary for text |
| Mining claim: gates and signs | prohibited: "enclosures, gates, or fences, or signs intended to exclude the general public, without BLM's concurrence" | 43 CFR 3715.6(g); also (f) | BLM. So an *approved* mine site may exclude people | Primary |
| Road, pipe or power right of way | the grant "conveys to you only those rights which it expressly contains"; US may "Require common use of your right-of-way" and "authorize use ... for compatible uses" | 43 CFR 2805.14, 2805.15(b) | BLM | Primary. No clause says the public may always drive it: **BLM may close a right-of-way road; the holder may not on their own claim** (my reading) |
| Special use permit, national forest | holder may "use and occupy only the land and structures and conduct only the activities specified"; US keeps "continuing rights of access" and "the right to require common use" | 36 CFR 251.55(a), (b) | FS, incl. cabins and ski areas | Primary |
| Ski areas | permits carry a "Non-Exclusive Use" section | Jackson Hole, Solitude and Brighton permits | FS | Secondary only. Local uphill rules and closures still bind; check per resort |
| Patented mining claim | is private land; not covered by any of the above | n/a | | General knowledge, not sourced |

**Unlawful Inclosures Act (1885), still in force** ([43 USC 1061](https://www.law.cornell.edu/uscode/text/43/1061), [1063](https://www.law.cornell.edu/uscode/text/43/1063)). 1061: "the assertion of a right to the exclusive use and occupancy of any part of the public lands of the United States ... without claim, color of title" is unlawful. 1063: "No person, by force, threats, intimidation, or by any fencing or inclosing, or any other unlawful means, shall ... prevent or obstruct free passage or transit over or through the public lands". Federal land only. It does **not** create a road across private land (Leo Sheep, section 4).

---

### 3. The adjoining private owner; is this road public?

**Card text.** "The owner may fence, gate and post their own land, and may close a private road. They may not post public land or block a public road. A road on the map that crosses private land is not proof that you may use it."

| Point | Exact words | Source | Scope | Confidence |
|---|---|---|---|---|
| No false signs on public land, WY | no person shall "Knowingly and without authorization post or maintain in place signs that restrict access to or use of state or federal land" where hunting or fishing is permitted | W.S. 23-3-405(a)(iii) ([Title 23](https://wyoleg.gov/statutes/compress/title23.pdf)) | WY. Only with intent to hinder hunting/fishing, and "knowingly" needs prior notice from a peace officer | Primary |
| Same, MT | offence if "without authorization, the person knowingly posts land that is under the ownership or control of the state or federal government" | [MCA 45-8-115](https://archive.legmt.gov/bills/mca/title_0450/chapter_0080/part_0010/section_0150/0450-0080-0010-0150.html) | MT, MCA 2025 | Primary |
| Same, ID | "No person shall post, sign, or indicate that any public lands within this state, not held under an exclusive control lease, are privately owned lands." | [Idaho Code 36-1603(b)](https://legislature.idaho.gov/statutesrules/idstat/Title36/T36CH16/SECT36-1603/) | ID | Primary |
| Blocking a county road, MT | county "shall immediately remove the encroachment"; "$100 for each day the encroachment continues" | [MCA 7-14-2134(2), 7-14-2136](https://archive.legmt.gov/bills/mca/title_0070/chapter_0140/part_0210/section_0360/0070-0140-0210-0360.html) | county roads; MCA 2025 | Primary |
| Blocking a county road, ID | county "shall immediately cause the encroachment to be removed"; up to $150 a day | [Idaho Code 40-2319](https://legislature.idaho.gov/statutesrules/idstat/Title40/T40CH23/SECT40-2319/) | highways and public rights of way | Primary |
| Blocking a public road, WY | "Whoever, in any manner, wrongfully obstructs any public highway ... shall be fined ... not more than one hundred dollars ($100.00), to which may be added imprisonment in the county jail not more than three (3) months"; court may order the sheriff to remove it | W.S. 35-10-401(a), (b) ([Title 35](https://wyoleg.gov/statutes/compress/title35.pdf)) | public highways; current 2026 file | Primary |
| False sign on a public road, WY | "No person shall post a notice purporting to restrict access over a public road unless the restriction has been approved by the governing body having jurisdiction"; up to $600 a day | W.S. 24-1-133 | only roads with a recorded or acquired unrestricted public right | Primary |
| What is a county road, WY | "all roads recorded as aforesaid, shall be highways. No other roads ... shall be highways unless and until lawfully established as such by official authority" (exceptions follow; prescription is preserved) | W.S. 24-1-101(a) ([Title 24](https://wyoleg.gov/statutes/compress/title24.pdf)) | WY | Primary |
| Records can be wrong, WY | roads exist which are "not identified as or believed by the public to be county roads but are, in fact, county roads" | W.S. 24-3-201 | WY | Primary |
| What is a county road, MT | petitioned, dedicated, condemned, exchanged or court-recognised roads, approved by the county | MCA 7-14-2101(4)(b) | MT | Primary |
| Official map, ID | counties and highway districts must publish a map of public rights of way; but inclusion or exclusion "does not, in itself, constitute a legal determination of the public status" | [Idaho Code 40-202(6), (8)](https://legislature.idaho.gov/statutesrules/idstat/Title40/T40CH2/SECT40-202/) | ID | Primary |
| Public use can make a road, ID | highway if used five years "provided they shall have been worked and kept up at the expense of the public" | Idaho Code 40-202(3) | ID | Primary |
| Prescription, MT | "open, notorious, exclusive, adverse, continuous, and uninterrupted use over the five-year statutory period", by clear and convincing evidence | [Public Lands Access Ass'n v. Madison County, 2014 MT 10](https://cases.justia.com/montana/supreme-court/da-12-0312.pdf) | MT | Primary (phrase found by search in the opinion; not the full opinion read) |
| Prescription, WY | ten years, adverse; use is presumed permissive | Wyoming cases (Powder River Ranch v. Michelena 2005 and others) | WY | Secondary |
| R.S. 2477 (old public-land highways) | repealed 1976 | [43 USC 932 note](https://www.law.cornell.edu/uscode/text/43/932) | federal land; older rights may survive, proven case by case | Repeal primary; survival general knowledge |

**How a person can tell:** a county road number sign, the county's road map or road record, the forest's motor vehicle use map, or a recorded easement. A claimed old (prescriptive or R.S. 2477) right is not settled until the county or a court says so, so the map should never tell a person to rely on one or to open a locked gate. If a gate looks unlawful: note it, turn round, report it to the BLM office, the forest or the county.

Forest Service easements and cost-share roads: **not reached** (handbook refused the download). Public rights depend on each easement's own words.

---

### 4. Corner crossing

**Card text.**
- *Wyoming (also CO, NM, UT, KS, OK):* "Stepping corner to corner between two federal parcels, on foot, without touching private land, is lawful under a 2025 federal appeals ruling. Find the survey marker; map lines are not exact enough."
- *Montana:* "State agency says corner crossing is unlawful and wardens refer cases. A lawsuit is open. Ask the owner."
- *Idaho (and NV, WA, AZ, CA):* "Not settled. Ask the owner."

| Point | Exact words | Source | Date | Confidence |
|---|---|---|---|---|
| Holding | "the Hunters could corner-cross as long as they did not physically touch Iron Bar's land" | [Iron Bar Holdings v. Cape, 131 F.4th 1153 (10th Cir.), No. 23-8043](https://www.govinfo.gov/content/pkg/USCOURTS-ca10-23-08043/pdf/USCOURTS-ca10-23-08043-0.pdf), p. 49 | 2025-03-18 | Primary |
| Below, affirmed | "corner-crossing on foot in the checkerboard pattern of land ownership without physically contacting private land and without causing damage to private property does not constitute an unlawful trespass" | quoted in the opinion; 674 F. Supp. 3d 1059 | 2023 | Primary for the quote |
| Reason | a barrier, "even a civil trespass action, becomes an abatable federal nuisance in the checkerboard when its effect is to inclose public lands by completely preventing access for a lawful purpose" | 131 F.4th at 1174 | 2025 | Primary |
| Supreme Court | "Petition DENIED." | [No. 25-64](https://www.supremecourt.gov/docket/docketfiles/html/public/25-64.html) | 2025-10-20 | Primary. A denial is not a ruling and binds nobody outside the 10th Circuit |
| Wyoming statute | game-and-fish trespass "requires physically touching or driving on the surface of the private property" | W.S. 23-3-305(b) (2023) | current May 2026 | Primary |
| Wyoming bill to write the ruling into law | HB0019 (2026) passed the House 32-28, **failed in the Senate 4-27** | [Legislature record](https://lsoservice.wyoleg.gov/api/BillInformation/2026/HB0019) | 2026-03-02 | Primary |
| Montana agency | "Corner crossing remains unlawful in Montana ... Wardens will continue to report corner crossing cases to local county attorneys" | [FWP](https://fwp.mt.gov/homepage/news/2025/nov/1103-fwp-reaffirms-position-on-corner-crossing-in-montana) | Nov 2025; memo 2026-01-21; Lt. Governor to EQC 2026-05-13 | Primary. An agency position, not a court ruling or attorney-general opinion |
| Montana lawsuit | Backcountry Hunters & Anglers and PLWA v. FWP, Lewis and Clark County, asks to void the memo | [complaint](https://ewscripps.brightspotcdn.com/03/d7/54b4e60c43babe10aa2438b4f8fd/corner-crossing-complaint-final-5-14-2026.pdf) | filed 2026-05-14 | Primary for filing. No ruling found to 2026-12-27 (searched news twice; docket not checked) |
| Idaho | agency quoted as saying it "is not a settled legal issue in Idaho" | news report | | Secondary. No Idaho bill or ruling found (one search) |
| No road by implication | the government has no "implied easement to build a road across land that was originally granted to the Union Pacific Railroad" | [Leo Sheep v. US, 440 U.S. 668 (1979)](https://www.law.cornell.edu/supremecourt/text/440/668) | 1979 | Primary, as quoted in Iron Bar |

**What Iron Bar does not settle**
- *Liability and care:* it "leaves open questions ... including who might be liable during a corner-crossing incident, and what duty of care each party owes the other" (p. 48).
- *Heavy or new public use:* note 35 says it does not address how the takings analysis might change with "far greater public usage".
- *Anything but walking:* vehicles, bicycles and horses were not at issue. Do not extend it.
- *Touching private ground,* or damage. Not covered.
- *State trust parcels at the corner.* The Act protects "public lands of the United States". The opinion says the ranch enclosed "federal and state public parcels", but its reasoning rests on the federal Act. Whether it helps where one corner is state land is open; no State Lands office position found.
- *Parcels that have another lawful way in.* The reasoning rests on access being completely prevented. Montana's lieutenant governor reads it as not applying there.
- *Finding the corner.* A GPS or map line does not prove where it is. Our map must not draw a corner as a usable crossing point.
- *Ninth Circuit:* not bound by it. Montana cites Potts v. US, 114 F. 52 (9th Cir. 1902), against it (secondary; I did not read Potts).

---

### 5. State trust land

It is not federal public land: each state sets its own terms.

| | Wyoming | Montana | Idaho |
|---|---|---|---|
| **Walk** | Yes, day use, where legally accessible; not cultivated cropland for hunting/fishing, and the Office says such land is "not open to public use" | Yes, where legally accessible, age 12+ needs a **conservation licence** | Yes by policy, no fee; follow postings |
| **Drive** | Only "established roads": graded, or "well defined tracks" | Only "open roads": public roads or ones DNRC has designated | Only on "department designated roads, trails, and cross-country travel areas" |
| **Park** | no distance found | on open roads, and within **50 ft** of a customary access point; do not block gates | no distance found; do not block gates or roads |
| **Camp** | **No** | Leased land: 2 consecutive days, within **200 ft** of a customary access point or public water. Unleased: 16 days in 30 | 14 days in 28, then move 5 miles; not where posted |
| **Fire** | **No**, incl. charcoal | **No** on leased land outside a designated campground | Ring no wider than 3 ft; obey fire stages |
| **Dogs** | no rule found | leash or under control | no rule found |
| **Lessee** | may ask the Board to close; may not charge | may ask for notice by sign and drop box; may not close without DNRC | leased uses are outside the recreation rule |

| Rule | Exact words | Source | Confidence |
|---|---|---|---|
| WY general | "The Board hereby extends to the public the privilege of using legally accessible state lands for casual recreational day uses, unless otherwise closed" | [Board rules ch. 13 s. 4](https://www.law.cornell.edu/regulations/wyoming/060-13-Wyo-Code-R-SS-13-4) | Primary (Cornell copy) |
| WY legally accessible | "via public road, right-of-way, or easement, via public waters, via adjacent state, local, or federal land if such land is open to public use, or via adjacent private land if permission ... has been secured" | ch. 13 s. 2(d) | Primary |
| WY vehicles | "shall be confined to established roads" | ch. 13 s. 5; offence under W.S. 36-2-107(b)(ii), up to $750 / 6 months | Primary |
| WY fire, camping | "No person shall build, maintain, attend or use an open fire, campfire, or charcoal grill"; "No person shall camp overnight", both "except in camping areas established by the Board" | ch. 13 s. 7, 8 | Primary |
| WY summary | "Off-road vehicle use, overnight camping, and open fires are prohibited"; "Cultivated croplands are not open to public use." | [State Lands FAQ](https://lands.wyo.gov/resources/frequently-asked-questions) | Primary |
| MT open | "State lands, including those lands that are leased primarily for other purposes, are open to general recreational use subject to legal access and to closures" | [MCA 77-1-203(3)](https://archive.legmt.gov/bills/mca/title_0770/chapter_0010/part_0020/section_0030/0770-0010-0020-0030.html) | Primary |
| MT rules | figures in the table above; categorical closures: cabin and home sites, growing crops, active military, commercial leases, extreme wildfire threat | [ARM 36.25.1203, .1204, .1207](https://dnrc.mt.gov/_docs/Trust-Land/Recreation/Subchapter-36.25.12-Recreational-Use-of-Trust-Land.pdf), eff. 2025-11-08 | Primary |
| MT lessee | leased lands "may not be closed at any time to the public ... without advance written permission of the department" | MCA 77-1-203(4) | Primary |
| MT from state onto private | trespass "regardless of the absence of fencing or failure to post" | MCA 77-1-806(2), (3) | Primary |
| ID camping, vehicles | "limited to a total of fourteen (14) days within a period of twenty-eight (28) consecutive days"; travel "permitted on department designated roads, trails, and cross-country travel areas" | [IDAPA 20.05.01.020](https://adminrules.idaho.gov/rules/current/20/200501.pdf), 2024-07-01 | Primary |
| ID policy | dispersed camps at least 30 ft from water; e-bikes count as motorized; gated roads "generally open to vehicles 50 inches wide or less, unless otherwise posted" | [IDL Policy 2205](https://www.idl.idaho.gov/wp-content/uploads/2026/03/Recreational-Use-of-State-Endowment-Lands-Policy.pdf), 2025-11-10 | Primary; guidance, not law. Wording is looser than the rule on where vehicles may go |

**Later packs, one line each**
- **Utah** ([Trust Lands](https://trustlands.utah.gov/trust-lands-and-you/), primary): camping "on most trust lands ... for up to 15 consecutive days", some 7-day or closed; open campfires listed as prohibited; no vehicles off designated routes to fetch game.
- **Arizona**: a Recreational Permit is needed even with an off-highway decal; camping 14 days a year. Secondary (agency site refused the download).
- **Washington** (RCW 79A.80.080, WAC 332-52-400, primary): vehicle must show a Discover Pass; vehicles off a road or trail only where posted open. DNR allows dispersed camping in some forests, 200 ft from water, but "Dispersed fires are prohibited".
- **California, Nevada, Florida**: **not reached**.

---

### 6. Trespass, posting, paint

**Card text.** "No sign does not mean allowed." Never colour unposted private land as open.

| State | General walking | Hunting / fishing | Paint | Source | Confidence |
|---|---|---|---|---|---|
| **Wyoming** | Crime if "knowing he is not authorized to do so, or after being notified"; notice by word or by "signs reasonably likely to come to the attention of intruders". Knowing is enough: **a sign is not required** | "No person shall enter upon, travel through or return across the private property ... without the permission of the owner"; no notice needed | None in Titles 6, 23, 24, 36 (word search) | W.S. 6-3-303; 23-3-305(b); [LSO memo 2025](https://wyoleg.gov/InterimCommittee/2025/06-20250605TRW-TopicSummary-CornerCrossing.pdf) | Primary |
| **Montana** | Open unless posted, for the *criminal* offence: privilege arises "by the failure of the landowner ... to post notice". Can be withdrawn by word. Civil trespass still needs no posting | Permission always: "may not hunt ... on private property without first obtaining permission"; includes crossing to reach public land | **Fluorescent orange**, at least 50 sq in; metal posts painted whole. At each outer gate and normal access point, both sides of a stream | [MCA 45-6-201](https://archive.legmt.gov/bills/mca/title_0450/chapter_0060/part_0020/section_0010/0450-0060-0020-0010.html), 45-6-203, 87-6-415; civil: Lt. Gov. slides citing 2017 MT 276 | Primary (civil: secondary) |
| **Idaho** | Crime if one has reason to know: near a home or business, **cultivated**, **fenced** (if it adjoins public land, the fence line must also be posted), or unfenced but posted. Civil trespass: any entry "without permission", no notice | Same test under 36-1603; Fish and Game says written or other lawful permission is needed | "conspicuous 'no trespassing' signs or **bright orange or fluorescent paint**" at property corners and where streams, roads, gates and rights of way enter. No fixed spacing | [Idaho Code 18-7008(2)](https://legislature.idaho.gov/statutesrules/idstat/Title18/T18CH70/SECT18-7008/), 6-202(2)(a), 36-1603 | Primary |
| Utah | Crime if notice given: word, "fencing or other enclosure obviously designed to exclude", or signs | permission rules for cultivated or posted land | yellow, orange or fluorescent (secondary) | Utah Code 76-6-206, eff. 2025-05-07 | Primary for first column |
| Arizona | Crime after a "reasonable request to leave" or "reasonable notice prohibiting entry" | open unless posted; signs at access points, corners and every quarter mile | orange post, 100 sq in, as interval mark only | ARS 13-1502, [17-304](https://www.azleg.gov/ars/17/00304.htm) | Primary |
| California | Offence on land "under cultivation or enclosed by fence", or posted "not less than three to the mile" and at roads and trails | not reached | none seen | Penal Code 602.8 | Read on a third-party copy; official site refused |
| Nevada | Offence after a warning; warning is given by paint, fence, signs (at most 500 ft apart and at corners), cultivation or word | posted or fenced as in NRS 207.200 | **Fluorescent orange**, 50 sq in or top 12 in of a post, at most 1,000 ft apart, at corners and gates | [NRS 207.200](https://www.leg.state.nv.us/nrs/nrs-207.html), 503.240 | Primary (503.240 by extract) |
| Washington | Unfenced "unimproved and apparently unused land" is open unless posted or told; "a field fenced in any manner" is not | not reached | none seen | [RCW 9A.52.010](https://app.leg.wa.gov/RCW/default.aspx?cite=9A.52.010) | Primary |
| Florida | Offence where posted, fenced or cultivated | not reached | **orange** with the words "No Trespassing", plus signs; signs at most 500 ft apart | s. 810.09, 810.011(5) | Primary |

**No purple-paint rule appears in the WY, MT or ID statutes read.** Orange is the colour in Montana; bright orange or fluorescent in Idaho.

---

### 7. Landlocked public land and streams

**Card text.** "Public, but no public way in found. You may be there if you arrive lawfully: with the neighbour's permission, by public water, or (Wyoming) corner to corner on foot."

No law read here forbids being on open federal land merely because it is surrounded; what is forbidden is crossing private land to get there. State trust land differs: in WY and MT the right itself depends on "legally accessible". Montana adds: "Accessibility by aircraft does not render lands legally accessible" (ARM 36.25.1202(12)). For BLM land, arrival by aircraft was not researched.

| State | Float | Wade | Source | Confidence |
|---|---|---|---|---|
| WY | Yes, on water that will float a craft; short portage round obstacles | **No** over private bed: "Wading, bank fishing, or anchoring without permission is trespassing." | [Game and Fish](https://wgfd.wyo.gov/Fishing-Update/Fishing-Access-What-is-trespassing); Day v. Armstrong, 362 P.2d 137 (1961) | Primary for agency; case secondary |
| MT | Yes, all water capable of recreational use "without regard to the ownership of the land underlying" | Yes, bed and banks "up to the ordinary high-water mark"; no crossing private land to get there; reach it from public bridges and county roads | MCA 23-2-301, [-302](https://archive.legmt.gov/bills/mca/title_0230/chapter_0020/part_0030/section_0020/0230-0020-0030-0020.html), -311, -312 | Primary |
| ID | Yes, on navigable streams (floats a 6 in log at normal high water, or small craft) | Yes, within the high-water lines; walk round obstructions | [Idaho Code 36-1601](https://legislature.idaho.gov/statutesrules/idstat/Title36/T36CH16/SECT36-1601/) | Primary |

---

### Unsettled or local

- Corner crossing in Montana and Idaho; corners with state parcels anywhere.
- How far one may pull off a road to park on Wyoming BLM land. The Pinedale plan is silent on distance and limits off-road travel to "necessary tasks". Conservative reading: park on the road's edge or in an existing pull-out or used campsite. That reading is mine, not a BLM statement.
- Whether Montana's 2003 "300 feet" camping exception survives in each later field-office plan.
- Whether a specific old road is public. No national layer proves it.
- Idaho endowment land: the rule says "designated" roads, the policy suggests more is open.
- Interim BLM travel guidance IM 2026-023 exists and overrides parts of BLM's travel manual; content not read.

### Out of reach / not reached

| Item | Why | Link |
|---|---|---|
| BLM IM 2026-023 | bot check | https://www.blm.gov/policy/im-2026-023 |
| Cody approved plan 2015 | official link returns an empty page; archive copy too slow, download stopped at about 78 MB, unreadable | https://eplanning.blm.gov/public_projects/lup/9506/63298/68540/CYFO_Final_ARMP.pdf |
| Lander, Kemmerer, Rock Springs, Butte, Dillon, Billings plans | official links return an empty page; archive refused (429) or offline | https://eplanning.blm.gov |
| Forest Service permit forms, grazing pages, recreation residence permit | site blocked the request | https://www.fs.usda.gov/specialuses/documents/FS-2700-5b.pdf |
| FSH 5409.17 ch. 50 (easements) | 403 | https://www.usda.gov/sites/default/files/guidance-documents/ForestService.Handbook%205409.17%2050%20Terms%20Easements%20and%20Permits.pdf |
| California code (official) | 403 | https://leginfo.legislature.ca.gov |
| Arizona State Land recreation page | 403 | https://land.az.gov/permits/recreational-permits |
| Not attempted | tribal land, parks, refuges, Game and Fish areas (done elsewhere); Florida, Nevada and California state land rules | |

## C. Parks, refuge, state wildlife areas, reservation

- **C1** Yellowstone, pets. Only in developed areas, within 100 ft of roads, parking areas and campgrounds; leash up to 6 ft; not on
 boardwalks, hiking trails, in the backcountry or thermal areas, not even carried. https://www.nps.gov/yell/planyourvisit/pets.htm
- **C2** Yellowstone, bicycles and e-bikes (class 1 and 3 named). Public roads, parking areas and designated routes; never backcountry trails,
 boardwalks, over-snow routes. https://www.nps.gov/yell/planyourvisit/bicycling.htm ; the list of bicycle trails is in the compendium.
- **C3** Yellowstone, horses and pack animals. Allowed on designated trails and off-trail EXCEPT 33 named trails and places; all travel with
 stock prohibited before 1 July unless a trailhead sign says otherwise; free day-ride permit, backcountry permit overnight.
 Superintendent's Compendium of 17 Sep 2026 (36 CFR 2.16), https://www.nps.gov/yell/learn/management/lawsandpolicies.htm ;
 https://www.nps.gov/yell/planyourvisit/horseride.htm
- **C4** Yellowstone, night. A permit or reservation is needed to stay overnight anywhere in the park; the listed campgrounds are the only
 front-country places. Food in a closed vehicle, hard-sided unit or bear box, whole park. Same compendium (36 CFR 2.10).
- **C5** Yellowstone, driving. Off-road prohibited: 36 CFR 4.10(a) "except on park roads, in parking areas and on routes and areas designated".
 Service roads: closed to vehicles, pets and bicycles; foot allowed unless posted. Same compendium.
- **C6** Grand Teton, pets. A pet may go where a car may go; within 30 ft of a road; not on trails, pathway, backcountry.
 https://www.nps.gov/grte/planyourvisit/pets.htm
- **C7** Grand Teton, bicycles. Paved and unpaved roads and the pathway only; no trail, no backcountry.
 https://www.nps.gov/grte/planyourvisit/bike.htm . Teton Park Road closed to cars Taggart Lake to Signal Mountain 1 Nov to 1 May.
- **C8** Grand Teton, stock. "limited to established trails and stock camps". https://www.nps.gov/grte/planyourvisit/back.htm .
 No list of trails closed to stock was found on the park's site in this pass; the park's compendium was not found.
- **C9** National Elk Refuge. Open sunrise to sunset; "There is no night parking or camping on the Refuge" (https://www.fws.gov/refuge/national-elk).
 A search summary gives: main road closed beyond the winter end 1 Dec to 30 Apr, off-road and off-path travel barred, dogs leashed on the road; the
 rules page itself returned 404 to our client. Confidence: good for night parking, medium for the rest.
- **C10** Wyoming wildlife habitat management areas, public access areas, walk-in areas (Game and Fish Commission regulation chapter 23,
 dated 7 Sep 2016). Driving only on designated or established roads. Camping only where a sign or publication says so, at most 14 days in a row, then 72 h away.
 Walk-in and hunter-management areas: hunting or fishing only, for the named species and dates; no horses, fires or other uses unless
 the landowner approved. Area rules on signs may differ.
 https://wgfd.wyo.gov/sites/default/files/attachments/24576_REGULATIONS-CH-23.pdf (a newer edition was not looked for beyond the site search)
- **C11** Wind River Reservation (2026 regulations of the Shoshone and Arapaho Tribal Fish and Game). A non-member needs a tribal fishing permit ($35 to 40 a day) plus
 a $20 recreation stamp to fish, camp, hike, boat or picnic, and only in the open areas; "trespass for any purpose on Tribal lands" without
 authorisation is illegal ($250, $500, $1000). Motor vehicles and bicycles prohibited in the roadless area; non-members' horses only with a
 licensed tribal outfitter; many roads are not open to public travel. Office #1 Wood Avenue, Fort Washakie.
 https://www.windriverfishandgame.com/wp-content/uploads/2026/07/F16881-Fishing-Regulations-Singles-2026.pdf
- **C12** Dogs in the parks of the other packs (each park's pets page, read 2026-12-27): no trails or backcountry in Arches, Canyonlands,
 Mount Rainier, Sequoia and Kings Canyon, Big Cypress; none but named trails in Zion, Capitol Reef, Olympic, Yosemite; North
 Cascades and Mount Rainier allow the Pacific Crest Trail on a leash.
- **C13** Yellowstone data against rule: of 146 km the compendium's names match in YELL_TRAILS, the layer says stock "Yes" on 74 km (Bunsen Peak,
 Fairy Falls, Lava Creek, Clear Lake, Elephant Back, Purple Mountain, Osprey Falls, Natural Bridge ...). scripts/oneoff/landuse_yell_rule_2026_12_27.py

## D. Second check of fifteen statements, by a fresh reader

Checker had not read the claims' notes. "Local" = primary document already in `dl/lawA|lawB|lawC`, read again here.
Service counts were queried today in the box W -111.30, S 42.70, E -109.20, N 45.20.
"Holds with correction" = the core is right but the wording as given would mislead or be incomplete.

### Verdicts, most serious first

| No. | Verdict | What to change |
|---|---|---|
| D3 | Holds with correction (two parts wrong for this region) | Yellowstone's records in our download carry no stock value at all; "N/A" does not occur in this region |
| L2 | Holds with correction | The dot symbol is not always 300 ft: South Beartooth roads are "one vehicle length" |
| L7 | Holds with correction | The court's reasoning rests on no other access; Wyoming law still calls it a civil trespass; federal land only |
| D1 | Holds with correction | Roads: right. Trails: the three districts do have dated records, without shapes, in layer 2. E-bike fields empty for Shoshone and Custer |
| L5 | Holds with correction | Several areas are "designated roads and trails" or closed; OHV rule proposed 2026-12-28 |
| L10 | Holds with correction | (a) more designated-site areas and no-camping zones, (b) designated routes excepted, (c) signs may set another date, (d) permit is a fishing permit |
| L9 | Holds with correction | Idaho: fence next to public land must itself be posted; Montana: roadside rule |
| L1 | Holds with correction | The manual makes the designation choose one of two distances; exceptions; rule being rewritten |
| L3 | Holds with correction | Exemption is for the road itself; full list has nine items; rewrite announced |
| L8 | Holds with correction | "Unless otherwise closed by the Board"; Board camping areas excepted; no damage |
| D4 | Holds with correction | 178 is the count in the box; 191 in total; 39 without dates; now titled 2026 |
| D2 | Holds with correction | Dates are not on every trail; "managed" fields are not permissions |
| L6 | Holds with correction | New rule's words: "barriers"; the no-right sentence is 4130.2(c) |
| L4 | Holds with correction | "Outside a business or residence district", not "outside towns"; passing width also needed |
| D5 | Holds | One Idaho-coded road touches the border line; layer 6 has 38 "not assessed" trails |

None is wrong as a whole. None could not be checked. Limits are at the end.

### Changes in the law that the plan should carry (not in the statements)

1. Forest Service travel rule. Notice of intent, 91 FR 54686, 2026-08-24, to revise 36 CFR 212 and parts of 261 ("access rule"),
   after E.O. 14408 (91 FR 33577) rescinded E.O. 11644 and 11989. Words: "Existing motor vehicle use designations and maps would
   remain in effect until revised under the amended regulations."
   https://www.federalregister.gov/d/2026-17211 . No proposed rule text found. Touches L1, L2, L3.
2. BLM off-highway vehicle rule. Proposed rule, 91 FR 86109, dated 2026-12-28, 43 CFR 8340, comments to 2027-02-26.
   Proposal only; the Pinedale plan limits stand. https://www.federalregister.gov/d/2026-26242 . Touches L5.
3. A 2026 Shoshone sheet (South Half) is listed under a 2026 file name; fs.usda.gov answers 403, so it was not read. Each sheet holds only
   "until superceded by next year's MVUM" (sic). The 2025 Shoshone and Custer Gallatin readings may be out of date.

### Law

**L1. Holds with correction.**
- Map (Shoshone 2025, Jackson, Pinedale 2024/2025, same words): "Motor vehicle designations include parking along designated routes and at
  facilities associated with designated routes when it is safe to do so and when not causing damage to National Forest System resources."
- FSM 7716.1, amendment 7700-2022-2, effective 2022-03-31: "Road designations must specify either that they include parking within one
  vehicle length, or within a specified distance of up to 30 feet, from the edge of the road surface."
  Each page: "Guidance documents lack the force and effect of law". Local `lawA/cfr/fsm7710_2022.pdf`.
- No distance found on the Shoshone, Jackson and Pinedale sheets (text search; the raster sheets by eye).
- Corrected: "Parking beside a road shown as open is allowed when safe and without damage, unless State law, a traffic sign or an order
  forbids it. The Wyoming sheets print no distance. The manual tells the forest to set either one vehicle length or a distance up to 30 ft
  from the road edge; it is policy, and which one applies here is not published on the sheets." Do not show 30 ft as a right.

**L2. Holds with correction.**
- Shoshone 2025, both halves: "up to 300 feet from the centerline of the road, allowing the same vehicles the road allows and the same season
  as the road is open ... This applies to all roads on this map with the exception of those listed below." The south sheet lists only
  "All FS Developed Campground Roads"; the north sheet lists many routes, some for part of their length.
- Custer Gallatin 2025, Gallatin-side sheets: "limited cross-country motor vehicle use is allowed within 300 feet of that route, solely for
  the purpose of dispersed camping."
- Custer Gallatin 2025, South Beartooth sheet: "within a specified distance", with a table: most routes 300 ft; 2071, 20713, 20713A-C, 207110
  "300 feet ... and 100 feet from West Fork Rock Creek live stream"; 2421, 24211-24218, 242110-242119 and spurs
  "One vehicle length off designated route". These roads carry the dots. In the box (south of 45.20 N).
- Bridger-Teton, Jackson and Pinedale 2024: "up to 300 feet from the centerline of the road for the period of allowed use ... except in areas
  where there are Marked Designated Dispersed Sites."
- Pinedale 2025: "Refer to the Dispersed Camping/Game Retrieval Table for specifics." No such table on the front or back (both looked at whole).
- Caribou-Targhee (Teton Basin, Palisades, Ashton) also prints 300 ft from the centreline; the statement leaves it out.
- Corrected: add "from the centreline, same vehicles and season as the road"; "Custer Gallatin: only dotted routes, at the distance in the
  sheet's table (300 ft, or one vehicle length on the upper Rock Creek roads)"; "Bridger-Teton: not where marked sites exist".

**L3. Holds with correction.**
- 36 CFR 261.13: after designation and publication "it is prohibited to possess or operate a motor vehicle on National Forest System lands
  ... other than in accordance with those designations"; exempt (i): "Use of a road or trail that is authorized by a legally documented
  right-of-way held by a State, county, or other local public road authority." https://www.ecfr.gov/current/title-36/section-261.13
- Corrected: the exemption covers use of that road or trail, not driving off it. Others exempt include written authorisations, over-snow
  vehicles and emergency use. Applies only once the unit's map is published.

**L4. Holds with correction.**
- W.S. 31-5-505(a): "Outside a business or residence district no person shall stop, park or leave standing any vehicle ... upon the roadway when
  it is practicable to stop, park or so leave the vehicle off the roadway". Local `lawA/cfr/t31.txt`.
- Corrected: "outside a business or residence district"; also "an unobstructed width of the highway opposite" must stay free; the 200 ft clear
  view applies "in every event". Disabled vehicles exempt (b).

**L5. Holds with correction.**
- Approved Pinedale plan p. 2-36: "Motorized vehicle use, except for over-the-snow equipment, is limited to existing roads and trails unless
  otherwise specified." "No open OHV use areas are designated." "A 14-day campsite occupancy limit applies throughout the planning area."
- No parking or road-to-camp distance found by text search of the plan.
- Corrected: add "closed to motors: Lake Mountain and Scab Creek WSAs, Rock Creek ACEC, East Fork unit and others; designated roads only in
  Boulder Lake, Upper Green River, Scab Creek and CCC Ponds areas, Trapper's Point and others; seasonal closures". The 14 days count within a
  5-mile radius. One recreation area's text also says "Camping is prohibited unless authorized in the RAMP" (which area: not settled here).
- Later plan amendments were not checked.

**L6. Holds with correction.**
- 43 CFR 4140.1(b)(7), today: "Interfering with lawful uses or users including obstructing free transit through or over public lands by force,
  threat, intimidation, signs, barrier or locked gates". Final rule: same, "signs, barriers, or locked gates".
- 4130.2(c), today and kept: "Grazing permits or leases convey no right, title, or interest held by the United States in any lands or
  resources." 91 FR 84382, "effective on January 20, 2027". https://www.federalregister.gov/d/2026-25904
- 43 USC 1063: no person "shall prevent or obstruct free passage or transit over or through the public lands".
- Corrected: say that "gives no right to exclude the public" is our reading of 4130.2(c), 4140.1(b)(7) and 43 USC 1061/1063 together; no
  single text says it. It does not open land the BLM itself has closed.

**L7. Holds with correction.**
- Iron Bar v. Cape, No. 23-8043, 2025-03-18: "the Tenth Circuit has interpreted the UIA to allow corner-crossing if access to public lands is
  otherwise restricted." And: "We conclude that Wyoming would deem the Hunters' corner-crossing an actionable civil trespass."
  The court noted "No foot access to the landlocked federal sections ... is available absent corner-crossing" and leaves open "who might be
  liable during a corner-crossing incident".
- Docket 25-64: "Oct 20 2025 Petition DENIED."
- Montana FWP still says unlawful (press, to May 2026); suit filed 2026-05-14; no ruling found. Idaho Fish and Game, March 2025: "not a
  settled legal issue in Idaho". Wyoming HB 19 (2026), which would have written it into state law, failed in the Senate 2026-03-02.
- Corrected: "In the six Tenth Circuit states, federal law protects stepping on foot from one federal parcel to another at a shared corner,
  without touching private land or doing damage, where the land cannot otherwise be reached. State land corners were not decided."

**L8. Holds with correction.** Board rules ch. 13, secs. 2, 4, 5, 7, 8.
- "The Board hereby extends to the public the privilege of using legally accessible state lands for casual recreational day uses, unless
  otherwise closed by direction of the Board". Vehicles "shall be confined to established roads". No overnight camping and no open fire
  "except in camping areas established by the Board". https://www.law.cornell.edu/regulations/wyoming
- Corrected: add the closure and Board camping-area exceptions; hunting and fishing do not extend to cultivated cropland; "legally accessible"
  includes access over adjacent public land open to use; "fire" includes charcoal grills. Day use is a privilege, not a right.

**L9. Holds with correction.**
- Wyoming 6-3-303(a): enters "knowing he is not authorized to do so, or after being notified to depart or to not trespass". Holds.
- Montana 45-6-201(1) (MCA 2025): privilege is extended "by the failure of the landowner or other authorized person to post notice denying
  entry onto private land." Paint: at least 50 square inches, fluorescent orange. Add: a single sign where a road enters can post the land
  along it for the miles stated ((3)(a)); privilege can be withdrawn by word of mouth. Civil liability: not checked.
- Idaho 18-7008(2)(a) (as amended 2026): also land "reasonably associated with a residence or place of business"; and where fenced land adjoins
  public land, "the fence line adjacent to public land is posted with conspicuous 'no trespassing' signs or bright orange or fluorescent
  paint". So a bare fence next to public land is not enough by itself. It is a "reason to know" test.

**L10. Holds with correction.**
- (a) Order 04-03-24-204, to 2029-07-10: "Camping in Described Area A for more than five days within a 30-day period from May 1st to Labor Day".
  Developed campgrounds and the Gros Ventre Wilderness are excepted. Designated sites only (area D) at Shadow Mountain AND Flat Creek, Curtis
  Canyon, Phillips Ridge, Mosquito Creek, and in Blackrock at Toppings Lake, Spread Creek, Pacific Creek, Colter Dump. Areas B and C ban camping
  (B May 1 to Labor Day, C always). Showing only Shadow Mountain would mislead. Forest-wide limit of 14 days applies as well.
- (b) Order 04-03-24-205: "Going into or being upon Described Area C from December 1st to May 1st, 6AM, annually, except on the routes
  designated by signs on the ground and on Exhibit 1." Add the route exception.
- (c) Compendium, "Last update: September 17, 2026": "All travel by horse and pack animal is prohibited before July 1, unless designated
  otherwise by signs at trailheads." Pets: closed on trails, boardwalks and caves and elsewhere except "within 100 feet of an established road or
  parking area"; one old railroad bed at Gardiner is open. The park's stock web page says only "Overnight stock use is not permitted
  before July 1"; use the compendium.
- (d) Wind River 2026: "Fishing permits will be issued to the general public to fish, camp, hike, boat and picnic in (open or designated)
  areas". The permit is a FISHING permit ($35-$40 a day, $95 / $135 a year); the $20 stamp is "in addition to the fishing permit cost".
  Trespass "1st offense $250, 2nd offense $500, 3rd offense $1000". Holds with "$20 stamp on top of the permit".

### Data

**D1. Holds with correction.** 1,710 road segments in the box. Zero roads for Hebgen Lake, Gardiner or Bozeman, in the box and in the
whole layer. BUT layer 2 (trails) of the same service has 1,718 Custer Gallatin records with no geometry, 498 of them in the three
districts (Bozeman 377, Hebgen 101, Gardiner 20) with dates per vehicle and e-bike class. A box query cannot find them. 36 join by
`rte_cn` = `trail_cn` to forest trails in the box. E-bike fields are filled for Bridger-Teton (744 of 745) and Caribou-Targhee (380 of
380) but for none of 513 Shoshone and none of 71 Custer roads: an empty value there is "not stated", not "not allowed".
The roads of the three districts still have to come from the printed sheets (197 in the box in the basic road layer).

**D2. Holds with correction.** Land trails 1,865, filled 1,861; the four empty ones: Game Creek (2), Dude Creek, Southbound. Stock "managed"
dates are empty on 255 land trails; hiker dates on 717; e-bike "managed" is empty on all, so use `_accpt` and `_restricted`. 39 trails have a
motor code (4/5) in `allowed_terra_use` but no motorcycle or ATV "managed" value, so our code misses them.

**D3. Holds with correction.**
- `agency.py` line 302 looks for "Horse". No park record in any region's raw download contains it. Right: horse is 0 for every park trail.
- Greater Yellowstone raw file: 182 of 2,358 trails say "Pack and Saddle", ALL in Grand Teton. The 2,013 Yellowstone records say only
  "Hiker/Pedestrian" (1,939), with bicycle, ski or unknown for the rest. So correcting the search word mends Grand Teton only.
  Yellowstone needs YELL_TRAILS: 1,033 of 1,737 records there say "Pack and Saddle".
- "Unknown" (3) also becomes 0, that is "not allowed", and should be empty.
- "N/A" as "yes" for motors: right in the code (`yes()` tests only for non-empty, line 240). But the Greater Yellowstone raw file has no "N/A":
  all 206 motor=1 trails have dates. The fault shows in Sierra-Tahoe: 206 of 1,006 motor=1 trails rest on "N/A" alone.
  (Both regions giving 206 is a coincidence: separate files and tests.)
- "PackOrSaddle" was not seen in any file read here.

**D4. Holds with correction.** 191 zones in all, 178 in the box. 39 have DATES "N/A", 28 are "Open", so not all are closures. The item is now
titled "InteragencyTravelZones_2026" (last edit 2026-11). Terms: "end users should not treat these data as authoritative. Data for unofficial
reference purposes only." and "Zones and routes extending outside of Teton County, WY are incomplete." No licence grant. Add the last limit.

**D5. Holds.** Layers 0 and 1: 95 and 14 roads in the box, all ADMIN_ST = ID. East of -111.04 one Idaho-coded road touches the line. Not a gap of the
whole state: 1,085 and 590 Wyoming roads nationally. Layer 6 "Trails Not Assessed for Public" has 38 records in the Wyoming part.
Absence here is missing data, never "closed".

### Not checked or out of reach
- fs.usda.gov answered 403 to a plain client; the host was dropped. Not read: any 2026 vehicle map. The archive copies of the map pages also gave 403.
- L7 Montana and Idaho rest on press reports, not on an agency page or a court file.
- L8 was read in the Cornell copy, not the Secretary of State's.
- 43 USC 1061 and 1063 were read in the Cornell copy.
- D1/D2 say what the service holds, not that a road is open on the ground.
