# 0057 Tide on the inner bank, and rocks from a military map (with the light list and deep contours of the same batch)
Status: ACCEPTED (owner, 2026-12-25) for: the shifted tide on the inner bank, the light list, the deep contours, and drawing the
military map's rocks as unverified hazards with a routing caution. PROPOSED: the numbers chosen to do it (marked "choice").
Date: 2026-12-25

Owner, 2026-12-25 (box chat), to steps 1-6 of the plan in docs/research/2026-12-25-bahamas-sources-review.md: "Yes". And: "Use old
charts for verification in low certitude areas, the 403 rocks from a mil map is OK. This is GOV data and if in public is free
use." Results, checks and pictures: docs/research/2026-12-25-bahamas-batch-tide-lights-rocks.md.

## Context
- The app read the tide on the Great Bahama Bank from the nearest of NOAA's stations, all at the ocean's edge. North-west of
  Andros three gauges (Geyman and Maloof, 2018) show it hours late and about half as high: up to 1 m wrong.
- The chart carries 14 lights in the Bahamas. A UK/US military map posted for Hurricane Dorian holds rocks where our depths
  show clear water. The ocean between the banks was blank.

## Decision
1. **Tide, mapped area.** Inside the published maps' 3-hour line the tide is Fresh Creek's, later by the map's lag and with its
   range scaled about mean level. Choice: blended with the nearest station from 0.5 km outside to 1.5 km inside that line.
2. **Tide, the rest of the inner bank.** More than 8 km over water from the ocean's edge and 5 km from any station (choice) the
   app still shows the nearest station, and says the figure is the ocean side's: the bank's is later and smaller. The same words
   stand where a route's shallowest point lies there. No number is made up where nothing was measured.
3. **Lights.** NGA Pub. 110 fills what the chart lacks. Extinguished lights are not drawn. A position good only to 0.1 minute is
   labelled "PA". Beacons and buoys come from OSM.
4. **Deep contours.** GEBCO 2026, 50 to 5,000 m, overview zooms only. Where GEBCO says the depth was not sounded, the line is an
   inferred feature (0049): dashed, orange, off until switched on.
5. **Rocks.** Those lying where we draw over 2 m are shown at every zoom, orange, labelled "rock? <year of the image>".
   Matching distance 25 m (choice): the position error the source states for every rock. A rock is kept when the shallowest
   depth we draw within 25 m is over 2 m. Rocks on land or within 25 m of it, and those already drawn, are left out.
6. **Routing.** An unverified rock costs, never closes (owner's brief). Choice: + 4 on the cell cost within 25 m, gone at 50 m; the
   weight of coral rubble in 0044, a fifth of a shoal's. The route panel says how many the line passes within 160 ft.
7. **Terms.** The source says "Public Release" and "UK MOD Crown copyright 2015". The credit names it so. Many rocks carry the
   mark "REL MGCP participating nations". Recorded in docs/sources/mgcp-dorian.md; the owner has decided on the use.

## Alternatives considered
- Tide: the ocean tide with a warning everywhere (leaves up to 1 m of error where the shift is measured); a tide model (none
  resolves the bank; the plan's search found no free one).
- Rocks: as charted rocks (nobody surveyed them); as a closure in the router (on the imagery 8 of 20 show clearly, 8 show nothing);
  only under the inferred switch (a hazard one must switch on is missed); a depth of zero at each (would overwrite our depths).
- Matching distance 0 m (580 rocks, many beside a shoal we already show), 50 m (331, drops rocks that a separate shoal is near).

## Consequences
- Three layers and one routing file, built by hand (gisnav.banktide, marine.lightlist, deepcontours, maprocks) and copied in at the
  next assemble. A pack without them reads and routes as before.
- A new Pub. 110 edition or a new download of the rocks stops its build until the checks are run again.
- Routes shift by some metres near these rocks; the owner's route cases that change are listed in the note.
