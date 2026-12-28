# What the next Bahamas build does for the router (for whoever runs that build)
Task #1220, 2026-12-28. Measured on pack 0.1.29. Goes together with the Mayaguana seam (docs/research/2026-12-27-imagery-cbers-build.md).

1. **Label of bridged water** (0051, amendment 2026-12-28). Rebuild the routing raster from `python -m gisnav.depthconf routing` on, then the bottom and channel planes (step order: src/gisnav/config/pipelines.yaml).
   Check: `bridge_runs` 6 and `bridge_cells` about 1,566 in depth-filled-report.json, no code 8 left in the two Haulover passages' gaps, code 11 there.
2. **The owner's Bimini - Andros crossing** (0069). `assemble` writes `routing.prefer` by itself. Check: the key is in the manifest, and tests/test_waterroute_owner_route_cases.py passes on the new pack.
3. **Channel lines out to deep water**: only those the owner has approved by number.
   Proposal: docs/research/data/2026-12-28-channel-line-extensions-proposal.geojson (nothing reads it); picture and table: the report folder gisnav-deep-lines on the box.
   - Add the approved end point to the line in curated/bahamas-channels-owner.geojson before step 1, with the approval quoted in its note. Warderick Wells is drawn from the sea inwards: its new point goes first.
   - Tried in memory with today's `deepwater.bridge`: each of the 14 lines not refused opens a gap and joins the deep water at 3, 4 and 6 ft.
     Rudder, Tilloo and Whale Cay are themselves partly closed at the slider on the bank side, so check a route through each.
     Line 5 (Nassau west) alone already joins Nassau, the Exumas and Eleuthera to the deep water.
   - They change the channel plane as well, so the connectors and the traced channels (gisnav.connectors, gisnav.channelnet) are traced again.
   - Then the closed body of water (Nassau, Exumas, Eleuthera) opens to the deep water, and the bench of 0069 is run again: far more routes will change.

How it was found (item 18): on 0.1.29 the coarse level of the raster, which is optimistic, still shows Nassau (both entrances), Highborne, Staniel Cay, George Town, Hatchet Bay, Spanish Wells, Rock Sound and Governor's Harbour
as one closed body at 1, 3, 4 and 6 ft, so no route can leave it. Abaco reaches the deep water only the long way round by West End.
