# What the next Bahamas build does for the router (for whoever runs that build)
**Done: this is in pack 0.1.30** (#1252), results in [the release note](2026-12-28-bahamas-0130-release.md).

Tasks #1220, #1228, #1244 and #1247, 2026-12-28. Measured on pack 0.1.29 and, for step 3, on a scratch build of the whole routing chain. Goes together with the Mayaguana seam (docs/research/2026-12-27-imagery-cbers-build.md).

1. **Label of bridged water** (0051, amendment 2026-12-28). Rebuild the routing raster from `python -m gisnav.depthconf routing` on, then the bottom and channel planes (step order: src/gisnav/config/pipelines.yaml).
   Check, with step 3 in the source: `bridge_runs` 23, `bridge_cells` 8,694, `bridge_blocked` empty in depth-filled-report.json, no code 8 left in the two Haulover passages' gaps, code 11 there.
2. **The owner's Bimini - Andros crossing** (0069). `assemble` writes `routing.prefer` by itself. Check: the key is in the manifest, and tests/test_waterroute_owner_route_cases.py passes on the new pack.
3. **Channel lines out to deep water** (owner item 90, 2026-12-28: lines 1, 2, 3 and 5 to 15; not 4 Nassau east, 16 Egg Island, 17 Harbour Island).
   Also one short line of its own north of Great Isaac, `own-great-isaac-north` (owner, 2026-12-28, "Yes to all"; 26.0947 N, 78.9005 to 78.8943 W).
   And two more short lines, `own-andros-town-east` and `own-chub-cay-southwest` (owner item 92, 2026-12-28, "Yes"; see "The two short lines" below).
   All are in curated/bahamas-channels-owner.geojson (scripts/oneoff/channel_line_extensions_2026_12_28.py, great_isaac_line_2026_12_28.py,
   andros_town_chub_cay_lines_2026_12_28.py); nothing to add by hand.
   - Run in this order: `python -m gisnav.channels build --region bahamas` (the drawn layer; its tap card says "outer end bridged, inferred", at Highborne
     and Warderick Wells also "coral heads, go by eye", north of Great Isaac, off Andros Town and off Chub Cay "bridged, inferred"), then step 1 (`depthconf routing`, `bottom routing`, `channels routing`), then `connectors blocks`;
     `build --layers assemble` traces the channel network again by itself.
   - The viewer goes out with the pack (popup.js shows the new words; an older viewer shows only the name).
   - Check: tests/test_channel_line_extensions_pack.py passes on the new pack. It skips a pack numbered under 0.1.30, so look that it ran.

## What step 3 does (scratch build, 3 and 5 ft)
Against 0.1.29 only these cells of the raster differ: 6,647 without a depth now carry one (code 11), 1,567 bridged ones changed label; no depth changed. The channel plane follows the lines.
- All 14 cuts lead out, no red. Tilloo at 5 ft goes round by another cut (18.9 km); its bank side is too shallow. The three left out stay closed on their outer part.
- George Town, Highborne, Nassau and Little Harbour reach the deep water; Nassau - Little Harbour 158 to 167 km in one leg.
- **Eleuthera - Abaco** needs one point in between, just off Nassau's west entrance: Hatchet Bay - Little Harbour 101 + 162 km. In one leg the app says "search limit reached".
- **Nassau - Bimini** works both ways with one point in between, best at 26.0 N, 78.6 W: 282 km at 3 and 5 ft, no red, over the line north of Great Isaac
  (509 m opened, 232 cells, charted deeper than 82 ft on the west side, GEBCO 205 m or deeper in the gap). In one leg the app says "search limit reached".
  A point right at the line works from Nassau but not back; 78.6 W and 78.3 W work both ways.
- **Nassau - Andros Town** 73 to 74 km and **Nassau - Chub Cay** 81 km, each in one leg, both ways, 3 and 5 ft, no red, no yellow (#1247; before, 354 to 421 km round Great Isaac).
  With the line off Chub Cay there is also a shorter Nassau - Bimini over the bank: 228 to 232 km with a point at 25.412 N, 77.950 W, both ways, 3 and 5 ft, no red,
  least depth 3.3 ft at the 3 ft slider and 5.2 ft at 5 ft. In one leg only Nassau to Bimini at 3 ft (228 km). The deep way of 282 km stays as it was.
- Rudder Cut: 400 m of the extension near its bank end have no depth and stay closed (a gap between two banks is never bridged); the route passes 160 m beside, on our own depths.
- The 197 bench runs of 0069 are identical up to the Great Isaac line, also with the connectors traced again. With the two short lines 195 are; the other two: Chub Cay - Nassau
  at 6 ft now exists (79 km), and a random leg on the bank (rand24, 4 ft) is 156.2 km instead of 156.0, same least depth, no red. No other named run changed than those above and Nassau east end - Bimini at 3 ft (now found, 235 km). Planes 1 and 2 of the connectors (traced channels, reef zones) were those of 0.1.29.

## The two short lines (owner item 92, #1247)
Both strips lie outside the reef, between the outer limit of our satellite depths and the GEBCO deep water. Every straight crossing near the two places was measured; the checks of the 14 lines
(refused if a rock, coral head, reef, land or water under 10 ft lies within 150 m, or any source reads under 10 ft on the line) ran before the lines went into the source.

| | Off Andros Town | Off Chub Cay |
|---|---|---|
| Line | 24.7393 N, 77.7436 to 77.7370 W | 25.4068 N 77.9388 W to 25.4040 N 77.9464 W |
| Length; opened; cells | 668 m; 563 m; 194 | 825 m; 709 m; 286 |
| Bank side, routed value | 31 ft all round within 150 m, but "no bottom seen": dark water, no laser within 3 km | 41 ft (26 ft or more within 150 m); laser 53 ft or more within 250 m, TCarta 40 ft |
| GEBCO along it | 11, 58, 205 m (from satellite gravity) | 13, 449, 866 m (deep end from soundings) |
| Nearest reef or hard bottom | 2.1 km | 660 m |
| Nearest water under 10 ft | 2.3 km | 318 m |
| Nearest known rock | old chart rock or shoal, 2.6 km | old chart rock, 1.7 km |

- **Why there.** Andros Town: straight out from the opening in the reef; the shortest crossing (550 m, 250 m south) has 17 ft water beside its bank end, so the line takes 14 m more. The 501 m ones
  are 9 km away. One 5.7 km from the town, further north, was refused (GEBCO 2 m on it).
- Chub Cay: the shortest crossing (646 m, 25.3967 N, 77.923 W) also passes, but its bank side is 15 ft on the weakest satellite estimate alone, with nothing to confirm it.
  The chosen one is 62 m longer and has laser, a second satellite source and soundings behind it. The route is 1 to 3 km longer.
- An independent recheck agreed on every distance and found a bright spot 11 m off the Chub Cay line in our picture. Read on 25 single Sentinel-2 dates: there on 2025-03-12 only,
  part of long drifting streaks (weed or foam). On 2024-05-11 a ship about 250 m long passes some 300 m from the line. One lone satellite pixel of 1.9 m beside it is not confirmed (the overlapping tile reads 13.8 m). At Andros Town ETOPO reads land over the first 130 to 200 m; GEBCO, GMRT and the picture show deep water.
- No NOAA chart cell covers either place. A coral head smaller than about 20 m inside a strip would not show in anything we hold.
