# 0048 Bahamas channels from the owner's own knowledge: candidates from free data, a review mode on the phone, an importer (builds 0046 Q6, 0047)
Status: PROPOSED
Date: 2026-12-03

## Context
No free source holds the Bahamas bank routes (docs/research/2026-12-03-nav-channels.md; 0046). The Bahamas Channels
layer of 0047 has 25 features, none on the banks. Owner, 2026-12-03, answering 0046 Q6: "you can ask me to validate
waypoints. I know the Bahamas well, if you give me waypoints to validate on a map I can help you draw the important
channels." So the owner's knowledge becomes the source. Guide waypoints (Explorer Chartbooks and similar) are not
copied; the owner validates on the map instead.

Options looked at for the review tool:
- Use an existing tool: geojson.io, uMap or the OSM iD editor. All need the network, none shows the pack's satellite
  depths and hard-bottom-aware routes, uMap needs hosting or an account, iD publishes to OSM (public, ODbL).
- A separate review web app: new hosting, a second thing to install on the phone.
- A mode of the existing viewer (chosen): the Bahamas pack's imagery, satellite depths and chart are already on the
  phone, it works offline, and it ships through the same Pages update (0042).

## Decision (proposed)
1. Candidates: `python -m gisnav.channel_review candidates` writes data/work/bahamas/channel-review/candidates.geojson
   and the copy the viewer reads, src/gisnav/viewer/review/bahamas-channels.json (114 KB, build 391d9ab9338a). Every
   candidate has id, area, name, kind (channel, cut, waypoint, area, caution), source, confidence and a short reason.
   128 candidates:

   | Source | n | How | Confidence |
   |---|---|---|---|
   | router | 20 | The viewer's own router (waterrouting.js; 0039, 0044, 0047 cost) at 4 ft on the pack's routing raster, between named settlements, anchorages and cuts (26 routes, 34 legs). It keeps to deeper water and off coral, so it follows the troughs the satellite depths show. Lines simplified to 30 m. | medium if nothing is shallower than 4 ft and under 0.1 km is over coral, else low |
   | water-path | 7 | Where the router finds no passage because the raster has no depth (Sea of Abaco, much of the Bight of Eleuthera, Morgan's Bluff side), the least-cost way by water around the OSM land, deeper water preferred where there is a depth (45 m grid). | low |
   | ais-2023 | 4 | Least-cost path over the MarineCadastre 2023 transit counts (100 m) between the same end points, kept only where at least 60 % of it runs on cells with traffic. Bench data while 0046 Q5 is open: drawn for the owner to judge, never shipped as AIS. | low |
   | depth-cut | 19 | At each cut named in the 2026-11-30 research positions (positions by judgment, km out), the least-cost passage between the cays from the bank side to the sound side through the deepest covered water, trimmed to 1.2 km either side of its narrowest point. 7 of 26 found no passage or no bank / sound pair (Loggerhead Channel, Bimini harbour entrance, Gun Cay Cut, Current Cut, Fleeming Channel, Galliot Cut, Jewfish Cut). | low |
   | research | 51 | The research cut and anchorage positions, as waypoints to move onto the spot or reject. | low (community where the research said medium) |
   | nga-pub147 | 8 | The routes.csv positions (1 minute). | low |
   | osm-seamarks / noaa-enc | 15 / 1 | The Channels layer's existing Bahamas features, to confirm or reject. | community / official |
   | owner-observation | 3 | The lines already traced from the owner's screenshots (curated/bahamas-owner-observations.geojson), including the South Bimini north-shore sketch the owner was to redraw. | owner |

   Areas offered in "Go to": the owner's test areas first (Sweetings Cay - Moore's Island; Cat Cay - Bimini east
   side; Andros Town - Nicholls Town; Calabash Cay), then Exumas, Berry Islands, Abaco, Eleuthera, Nassau and the
   Yellow Bank, the Great Bahama Bank crossing and the Little Bahama Bank. A rebuild marks candidates the owner has
   already judged (property reviewed), so the page shows them as done.
2. Review mode of the viewer (viewer/review.js): Menu > Channel review (shown with the Bahamas pack), or
   `?review=channels`. It turns on imagery, depths, satellite depths, hazards and labels, and draws the candidates in
   colour by source. Tap a line or point: its card shows source, confidence, reason and length. Accept, Reject,
   Undecide; Move points (drag a point; delete or add a point); Use as channel or caution (shallow); least depth in
   feet; a note. Draw channel, Draw caution, Add waypoint. Next steps through what is still to check in the chosen
   area. The review is kept on the phone (localStorage `gisnav:review:bahamas-channels`) and nothing is sent anywhere.
   Export / share writes one GeoJSON file, `bahamas-channel-review-<date>-<time>.geojson`, through the iPhone share
   sheet (Mail, Messages, AirDrop, Save to Files), or as a download where sharing is not available. review.js and the
   candidates file are in the service worker's shell, so the page works offline.
3. Export format `gisnav-channel-review-v1`: a FeatureCollection with `gisnav_review` {format, region "bahamas",
   candidates_build, exported, counts}. One feature per judged or annotated candidate and per owner drawing:
   review_id, origin (candidate / owner), status (accepted, rejected, pending with a note, drawn, deleted), kind
   (channel, caution, waypoint, area), name, note, depth_ft, edited, candidate_source, candidate_confidence, updated.
   Geometry: the line or point as the owner left it (polygons are judged, not copied: geometry null). Every item
   touched on the phone is exported, "pending" included, so Undecide withdraws an earlier verdict and moved points
   are never lost; items whose candidate id is no longer in the build go out marked stale. Notes are saved as they
   are typed.
4. Importer: `python -m gisnav.channel_review import <file>` merges the file into curated/bahamas-channels-owner.geojson
   (committed: the owner's own work, not third-party data):
   - accepted and drawn lines and points become features with source "owner", confidence "owner", kind
     owner-channel, owner-caution or owner-waypoint, name, note, depth_ft / depth_m, from_candidate and
     candidate_source (traceability) and edited;
   - an unedited OSM or ENC line accepted as a channel with no depth is recorded under confirmed_candidates, not
     copied; one the owner moved, turned into a caution line or gave a depth becomes an owner feature, and the OSM
     original is then "superseded";
   - an accept of the raw candidate never undoes points the owner moved in an earlier import (a phone that lost its
     stored review);
   - pending without a note withdraws an earlier accept or reject; a stale accept with no geometry is skipped;
   - rejected candidates go to rejected_candidates, notes on candidates still pending to notes, deleted drawings to
     deleted (so an older file sent again cannot bring them back);
   - a later `updated` wins; the same file imported twice changes nothing but the import log.
   It refuses a file that is not this format or region, or has a position outside the Bahamas, a line of one point,
   a kind with the wrong geometry or a depth outside 0-200 ft.
5. Channels layer and router (gisnav.channels, builds 0047): the Bahamas build reads the owner file.
   - owner-channel: drawn solid purple and routed like a recommended track (50 m either side into plane 4, the same
     0047 term). owner-caution: drawn dashed orange, never routed (as the owner's South Bimini caution channel asks).
     owner-waypoint: a purple dot with its name.
   - OSM and ENC features the owner judged carry owner_review = confirmed / rejected / superseded. A rejected or
     superseded OSM feature is no longer routed. An ENC feature stays routed: published charts win (CLAUDE.md, owner
     2026-12-03). Lateral-mark gates are built across charted and OSM channels only, never across owner lines or
     rejected OSM lines. Checked on the built Bahamas data: the 16 OSM / ENC candidate ids, hashed from
     channels.gpkg, match all 17 rows collected afresh (one OSM feature is duplicated).
   - The owner's least depth stays an attribute. It does not enter the depth raster (published depths win; a later
     task may use it only where there is no published figure).
   - Source entry "owner" in the manifest; no attribution line is needed for the owner's own work.
   - After an import: `python -m gisnav.channels build --region bahamas`, then `python -m gisnav.channels routing
     --region bahamas`, then assemble.

Screenshots (phone viewport 390 x 844, 2x; `python -m gisnav.channel_review screenshots`):
docs/screenshots/channel-review/01-menu-button.png to 12-accepted-and-rejected.png (the four test areas, Exumas cut
card, Abaco, moving the points of the South Bimini sketch, drawing a caution line, accepted and rejected lines).
Tests: tests/test_channel_review.py (importer rules, owner kinds in the layer and the router geometry, the committed
candidates file, and the page end to end: accept, move, reject, draw, note, reload, export through the download path,
import).

## Owner questions (all reversible)
- Q1 The candidates file ships with the viewer, so it becomes public on GitHub Pages when main is pushed. It holds 4
  AIS-derived lines (0046 Q5 still open), OSM-derived lines (ODbL, attributed on the page) and router lines.
  Recommended: keep them, labelled "AIS 2023 (bench)"; if Q5 is answered no, rebuild with `--no-ais`.
- Q2 Owner lines pull the router as strongly as other channels (0047, C = 1). Recommended: keep; revisit once there
  are owner lines to bench against.
- Q3 The owner's least depth: attribute only. Recommended: keep; under the published-depths rule it may later fill
  only where no published figure exists.

## Owner answers
- Q1 (2026-12-03, chat): "Push, keep AIS lines". The candidates file ships with the 4 AIS 2023 (bench)
  lines.

## Alternatives considered
- geojson.io, uMap, the iD editor: online only, no pack imagery or satellite depths offline; uMap needs hosting or an
  account; iD publishes to OSM.
- A separate review page or app: new hosting or a second install; the viewer already has the map and the pack.
- Copying cruising-guide waypoints: refused by the owner (0046 Q6).
- AIS density as the main source: too sparse on the banks (4 lines kept of 26 routes tried).
- Cuts from imagery alone (Sentinel-2 detection): not tried; the satellite depths already carry the deep cuts the
  cut search follows.

## Consequences
- The owner's steps: open the review page, judge, export, send the file to the laptop; then one import and the three
  build steps above. The Bahamas pack needs a re-assemble to carry the owner's channels.
- An independent red-team review (2026-12-03) found: verdicts could not be withdrawn; edits without Accept were
  dropped; caution on an OSM line was lost; ids changed between a router and a water-path line of the same leg; a
  raw accept could undo moved points; notes were saved only on change; gates were built across owner lines. All
  fixed above, each with a test. Left open: the router cost was not checked for an owner line pulling a route over
  ENC-charted shallows (the 0047 term never opens a closed cell, so the slider depth still holds).
- Weakest points:
  - Dragging points and the share sheet were checked in Chromium with phone touch emulation, not on an iPhone.
    navigator.share with files needs iOS 15 or later; the download path is the fallback.
  - Router lines where the bank reads 0 ft (east of Bimini, the Bimini - Chub Cay crossing: 78 of 152 km shallower
    than 4 ft) are mostly "red"; the AIS line is the second opinion there.
  - Cut lines start from research positions that may be km out, and the land mask is OSM's; a found passage may be
    a neighbouring cut, which is why the card says how far it is from the named position.
  - water-path lines know no depth where the raster has none; they are drawn for the owner to move, not to follow.
  - Unexported work lives only in the phone's site storage; export after each session (iOS may clear the storage of
    a site not opened for weeks; the Home Screen app asks for persistent storage on every launch).
- Candidates can be rebuilt at any time; ids are stable (router legs by name, OSM / ENC by geometry), so verdicts
  carry over.
