# 0065 Who may use a road or trail today: answers with dates in the tiles, worked out on the phone
Status: PROPOSED
Date: 2026-12-27

## Context
The owner, 2026-12-27: "Add a GISNAV task to add information on land use to the greater Yellowstone area first, then the rest of the USA packs. I want
to know what is allowed on trails (motors, pets, horses, etc) the rights of landowners specifically adjacent to blm leases, parkings etc. for example, can
I park anywhere on the side of a forest access road in Wyoming." To the plan of #1174 (owner items 77 to 80): "Accept all recs", with the stricter
wording of item 79: the Teton Conservation District's winter zones go into no pack, tile, test file or picture until the district has answered.

The packs showed closed roads like open ones, read "Pack and Saddle" as "no horses" and "N/A" as "yes", and said nothing where nothing was known
(docs/research/2026-12-27-land-use-discovery.md). This record covers steps 0 to 2: repair, roads, trails. Land rules and winter areas (steps 3 and 4)
follow in build 2.

## Decision
1. **Three answers: yes, no, not known.** A blank is never a yes or a no.
2. **The tiles hold calendars, not "today".** Every road and trail carries, per use, its dates and its sources. The phone compares them with its own
   day, offline. An answer from an order past its end date turns into "not known, ask", with the office.
3. **The stricter source counts, day by day, and both are named.** A park's written rule replaces the park's data. OpenStreetMap may close but not open a
   forest, BLM or park road to motors.
4. **A written rule lives in one file** (`config/landuse.yaml`) with its source, date and end date; the code holds no rule of a single place.
5. **What an empty field may mean is fixed once**: a park's list of uses that leaves out horses, bicycles or motors is a no, because the federal rules allow
   them in parks only where designated. On forest roads walkers, riders and bicycles are a yes until an order says no (36 CFR 261.54). Everything else
   empty is "not known".
6. **Winter zones of item 79:** in the forest districts that have them, foot, horse, bicycle and dog, and motorcycles on trails, are "not known" in the
   closure months, with the office's number. The card says that parts are closed and that the map does not show which.
7. **Roadside parking** is given in words without a distance: the national rule leaves the distance to each forest, and the maps do not print it.
8. **Drawing:** green open to cars, orange only smaller vehicles, red dashes closed, grey dots not known; from zoom 11; one switch, on at first.
9. **Printed map against data:** where the legal printed vehicle map closes a road that the data opens, the printed map is added as a second source.
10. **A record speaks for a line only when it runs the same way** (within 45 degrees). US and state highways take no record of a forest road at all.
11. **A motorcycle with plates follows the cars** on roads open to street-legal vehicles only; the card says so. ATVs and side-by-sides stay "no".
12. (Accepted by the owner 2026-12-27, item 85.) **Where the national data holds no vehicle map, the printed one is read in** (Custer Gallatin districts Gardiner, Yellowstone, Bozeman, Hebgen Lake;
    #1184): route tables as text in `config/mvum_printed/`, put on roads by number and milepost and on trails by number and name, only where the map
    draws them. The vehicle map is the legal list of what is open (36 CFR 212.51), so for the same road or trail it beats three weaker sources: the
    closed-road list (an inventory), the trail data where it contradicts itself, and OpenStreetMap's bare "private" (an exception to 3; a motor tag of
    its own still closes). Two printed dates for cars: the shorter. A road the map does not show, or shows without dates that fit, stays "not known",
    and the card says which of the two.

## Alternatives considered
- *Work out "open today" in the build:* wrong the day after. Rejected.
- *One yes/no per use, dates as text:* the map could not be coloured by day. Rejected.
- *A separate land-use tile layer over the roads:* doubles the lines; a tap would hit two. Rejected; the answers ride on the lines.
- *Forest roads "not known" on foot, because the vehicle map speaks of motors only:* literally true and useless; the regulation settles it. Rejected.
- *The closed-road list alone for red lines:* closed spurs coloured the open road they leave (Madison Arm Road). The road number now decides.

## Consequences
- The pack grows by 1.6 MB of tiles in Greater Yellowstone. Older viewers show the pack as before; older packs show no switch.
- Dates of 2027 for Yellowstone's roads are the park's plan; the source ends on 31 December 2027 and the roads turn grey then.
- Each year in spring, `config/landuse.yaml` and the agency layers need a new reading: a test fails when a rule has no source.
- The other four packs get the repair in code now and in their tiles with build 3 of 3.
