# Bahamas batch, steps 6 and 2: boat soundings as a standing check, and laser passes checked against each other

Date: 2026-12-25. Task #1082. Built and tested only: no pack, no release. Plan: 2026-12-25-bahamas-sources-review.md,
section 4. Work folder: `data/work/bahamas/laser-1082/` (not committed).

## 2. Rules written down before the data were looked at

Committed before the satellite pictures were opened and before any roughness value or score was computed.

**Pictures (first gate).** Places: the 128 samples of track 370, 2024-10-10, in tile 17RQL that read under 3 m where our
depth is over 5 m. On every Sentinel-2 scene that sees a place clear, the present tile model gives a depth from that one
scene. Before: 24 months to 2024-10-09. After: 2024-10-11 on. The laser says the water went from about 5 m to 1.1 m, a change
of 4 m.
- Bottom changed: at more than 10 % of the places the median after is over 1.0 m shoaler than the median before.
- Cannot tell: under 3 clear scenes on either side at more than half the places; or the scenes fail to show known shoals
  (laser samples of other, calm dates under 2 m in the same tile must read under 3 m at 80 % of the places, before and after).
- Either result: the pass stays and the place is marked as shoal. The pictures are also looked at by eye.

**Roughness.** Scatter of the sea surface: standard deviation of the photons classed as sea surface (class 41) about the
modelled surface, about each beam's own mean, in windows of 0.02 degrees of latitude; up to three windows a pass, at the 1/6,
1/2 and 5/6 points of its kept bins. A pass's value is the median of its windows. All passes held are measured.
Limit: median + 3 x 1.4826 x MAD of the pass values. No score, depth or error enters it.

**Dropping.** Only a pass over the limit can fall, tile by tile. Its samples in the tile are compared with every other date
within 100 m (depth under each pass's own surface). A place contradicts it when every other date there differs by over 2 m, and
agrees when one is within 1 m. The pass falls as a whole within the tile when at least 20 of its samples are contradicted and at most
10 % of the places that decide (contradicted plus agreeing) agree. Copies of one pass under two dates count as one date.
A calm pass is never dropped, whatever the other dates say.

**Other dates.** In small boxes round the contradicted or bad samples: witnesses only, never in the fit or the score, so that
easy water added there cannot lift a tile's marks. For 17RPL and 18RVN the added dates cover the tile's whole mask
along the track and are not chosen by any score: they join the fit and the score.

**Pass marks** are the plan's: 17RQL and 17RQK pass the 0032 limits; the Bimini pass 2024-03-17 stays; no tile that passes now
fails; every place outside the two tiles over 0.3 m deeper is listed and explained; the boat check is no worse.

**The limit, fixed 2026-12-25 before any depth or score was looked at: 0.3617 m** (165 pass files, 157 with a value, median 0.199 m,
95 % under 0.324 m). Over it: track 1132 of 2024-03-01 (0.507 m), track 370 of 2024-10-10 (0.419 m), track 507 of 2024-07-20
(0.368 m). The Bimini pass 1376 of 2024-03-17 reads 0.187 m: calm. The two passes of 2018-12-27 read 0.244 and 0.228 m: calm.

**Changed during the work, 2026-12-25 12:45, before the final fit was started.** The first fit used the added dates. At 10 m it left
17RPL failing (mean error 0.88 m) and turned 17RPK, drawn today, from "near" to "fail": the tiles overlap, so half of 17RPK's samples were
new. That breaks "no tile that passes now fails". By the task's rule the part that fails is left out: the added dates join neither
the fit nor the score (`added_dates`, off), and the final fit differs from today's by the one dropped pass only. What the added dates
say is still reported, tile by tile, in section 6: the choice was made after seeing a score, so the owner should see both.

**Corrected 13:15 the same day, after the 20 m scores with the added dates were seen.** The two groups of added dates are 300 km apart
and give opposite results. Cat Island (18RVN) turns from "fail" to "pass" on ten times the samples, and no neighbour fails. At 17RPL
nothing is gained and 17RPK fails. So 18RVN uses its dates and 17RPL's stay out. Added dates now count only in the tile they
were fetched for and never enter the shared model, so no other tile changes by them.
