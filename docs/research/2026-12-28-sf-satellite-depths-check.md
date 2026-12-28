# South Florida satellite depths: the check report (pg-run #1221)

Reader: the owner, who decides which areas, if any, go into a pack (decision 0052, PROPOSED). Nothing was put in a pack.

## Pass lines, written down before any result was looked at
Committed on 2026-12-28 while the downloads were still running. Settings: 20 m pictures, router rules unchanged, `ship: false`.

**A. The gate of decision 0032, unchanged, per picture tile.** Laser tracks of the ICESat-2 satellite that were kept out of the
fit, water 1-10 m deep: median error at most 0.50 m, 9 of 10 errors within 1.50 m, bias within 0.30 m, at most 2 % of the water
truly under 3 m shown deeper than 5 m. Near miss: 0.60 / 1.80 / 0.40 m, same 2 %. A tile that fails, or has no tracks, gets no depths.

**B. The chart gate, unchanged (`grid.CHART_LIMITS`, set in December 2026), per 5 km square.** Charted soundings under 14 m outside dredged
areas: pass if the estimate reads at most 0.5 m deeper in the middle and at most 25 % of soundings read over 1 m too deep; near
1.0 m and 40 %; a square that fails is cut; a square with fewer than 10 soundings counts as unchecked.

**C. The independent test: airborne laser, per tile and water area, on what is left after A and B.** Never used in the fit. Cells of
20 m, laser depth 1-10 m under chart datum (MLLW):

| | median error | 9 of 10 within | bias | true under 3 m shown over 5 m | true 0.5-3 m shown over 1 m too deep |
|---|---|---|---|---|---|
| pass | 0.50 m | 1.50 m | 0.30 m | 2 % | 5 % |
| near miss | 0.60 m | 1.80 m | 0.40 m | 2 % | 8 % |

The first four are 0032's. The last is new and looks at the dangerous side only; the Bahamas tiles that shipped had 2.2 %, their
worst bottom type 6.4 %. Fewer than 2,500 cells (1 km2) or fewer than three 5 km squares: "not tested".

**What each outcome means, decided now.** Pass or near miss in both A and C: the area may be offered to the owner (near miss: marked
lower confidence). Fail in A or C: no depths, whatever the other says. Not tested in C: not recommended, and said so.

**What counts as airborne laser.** CUDEM is a mix. Its source map shows land laser that sees only the water's surface, sonar, old
soundings and chart digits beside the seabed laser. So the test uses the seabed laser surveys themselves (NOAA NGS), with their holes left as
holes, and from CUDEM only cells whose source is a seabed laser survey. CUDEM's sonar cells are reported apart, as a second look.
Heights go from NAVD88 to MLLW with NOAA VDatum, not with the tide stations the estimate uses, so a datum fault shows up as error.

**The five waters** are drawn in `scripts/sdb_sf_areas.py`: Florida Bay, Ten Thousand Islands, Biscayne (with Card Sound and the ocean side up
to Fort Lauderdale), Keys (ocean side, lower Keys, Marquesas, Dry Tortugas), Gulf side (the rest).
