# What the next Bahamas build does for the router (for whoever runs that build)
Tasks #1220 and #1228, 2026-12-28. Measured on pack 0.1.29 and, for step 3, on a scratch build of the whole routing chain. Goes together with the Mayaguana seam (docs/research/2026-12-27-imagery-cbers-build.md).

1. **Label of bridged water** (0051, amendment 2026-12-28). Rebuild the routing raster from `python -m gisnav.depthconf routing` on, then the bottom and channel planes (step order: src/gisnav/config/pipelines.yaml).
   Check, with step 3 in the source: `bridge_runs` 20, `bridge_cells` 7,982, `bridge_blocked` empty in depth-filled-report.json, no code 8 left in the two Haulover passages' gaps, code 11 there.
2. **The owner's Bimini - Andros crossing** (0069). `assemble` writes `routing.prefer` by itself. Check: the key is in the manifest, and tests/test_waterroute_owner_route_cases.py passes on the new pack.
3. **Channel lines out to deep water** (owner item 90, 2026-12-28: lines 1, 2, 3 and 5 to 15; not 4 Nassau east, 16 Egg Island, 17 Harbour Island).
   The ends are in curated/bahamas-channels-owner.geojson (scripts/oneoff/channel_line_extensions_2026_12_28.py); nothing to add by hand.
   - Run in this order: `python -m gisnav.channels build --region bahamas` (the drawn layer; its tap card says "outer end bridged, inferred", at Highborne
     and Warderick Wells also "coral heads, go by eye"), then step 1 (`depthconf routing`, `bottom routing`, `channels routing`), then `connectors blocks`;
     `build --layers assemble` traces the channel network again by itself.
   - The viewer goes out with the pack (popup.js shows the new words; an older viewer shows only the name).
   - Check: tests/test_channel_line_extensions_pack.py passes on the new pack. It skips a pack numbered under 0.1.30, so look that it ran.

## What step 3 does (scratch build, 3 and 5 ft)
Against 0.1.29 only these cells of the raster differ: 6,415 without a depth now carry one (code 11), 1,567 bridged ones changed label; no depth changed. The channel plane follows the lines.
- All 14 cuts lead out, no red. Tilloo at 5 ft goes round by another cut (18.9 km); its bank side is too shallow. The three left out stay closed on their outer part.
- George Town, Highborne, Nassau and Little Harbour reach the deep water; Nassau - Little Harbour 158 to 167 km in one leg.
- **Eleuthera - Abaco** needs one point in between, just off Nassau's west entrance: Hatchet Bay - Little Harbour 101 + 162 km. In one leg the app says "search limit reached".
- **Nassau - Bimini does not work properly.** The water round Bimini, Chub Cay and Andros is still apart from Nassau's: 440 to 500 m without a depth lie between, and no approved line crosses them.
  Only a long way round past West End is open (385 km, two points in between, found from Nassau but not back).
  A 510 m bridge at 26.0947 N, 78.9 W, north of Great Isaac, would open it: charted deeper than 82 ft on one side, GEBCO 205 m or deeper in the gap. Tried on a copy: 284 km both ways with one point in between.
  It is a new line, so it waits for the owner.
- Rudder Cut: 400 m of the extension near its bank end have no depth and stay closed (a gap between two banks is never bridged); the route passes 160 m beside, on our own depths.
- The 197 bench runs of 0069 are identical, also with the connectors traced again. Planes 1 and 2 of the connectors (traced channels, reef zones) were those of 0.1.29.
