# 0046 Channels layer and a router preference for known channels; sources and licences (US official, Bahamas open only)
Status: PROPOSED
Date: 2026-12-03

## Context
Owner, 2026-12-03: "make sure the router prefers known navigation channels ... map it as a toggled layer to show
channels in boating preset." The 0039 cost prefers deeper water and clearance from the shoal edge, and 0044 keeps off
hard bottom, but neither knows about marked channels. In South Florida a route runs across the flats beside a marked
channel (docs/screenshots/owner/2026-12-03-sf-route-misses-channel.png). The research, sources and counts are in
docs/research/2026-12-03-nav-channels.md. The source entries are usace-ncf, bts-ntad-waterways,
noaa-encdirect-channels, marinecadastre-ais, worldbank-ship-density, uscg-light-list, nga-pub147 and osm-seamarks, in
docs/sources/.

Facts that drive the choice (verified 2026-12-03):
- South Florida has official channel geometry: 897 USACE National Channel Framework (NCF) channel quarters with
  project depth, covering the ICW from Jupiter through Miami to Crossbank, harbours and inlets. The ENC adds FAIRWY 154,
  DRGARE 335, RECTRC 67 (37 named Intracoastal Waterway), NAVLNE 15, and 2072 lateral marks with a port or starboard
  category. All of these are public domain or under the NOAA ENC terms. Hawk Channel has beacons only: no FAIRWY,
  DRGARE or RECTRC.
- Salish Sea: the NCF covers harbours and waterways only (353 quarters). Open-water routes come from the ENC, which is
  not built yet.
- The Bahamas has almost nothing:
  - ENC: FAIRWY 1 and DRGARE 1, both at Bimini.
  - OSM: fairway 1, dredged_area 14, 18 lateral marks, no recommended tracks.
  - NGA Pub. 147: names passages and harbours at 1-minute positions (8 kept), but gives no small-boat routes.
  - Forums, guides and GPS-track sites forbid harvesting, need an account, or could not be read.
- AIS 2023 transit counts (100 m cells, MarineCadastre) concentrate on charted channels. In Biscayne Bay, with the ship
  channels masked out, channel cells are 1.5 % of the water but carry 16 % of the transits (median 276 per cell against
  8). Over the Bahamas the counts show Nassau, the Bimini - Nassau crossing and Abaco, and almost nothing on the Exuma
  and Andros banks. This may only mean receiver range ends there, not that no boats go.

## Decision (proposed)
1. Channels layer: one toggle, on in the boating preset, off elsewhere.
   - US:
     - NCF channel quarters, labelled with the name and the project depth in feet. Where an eHydro survey is newer,
       its controlling depth and date replace the project depth.
     - ENC FAIRWY and DRGARE, drawn above the NCF where they overlap.
     - ENC RECTRC and NAVLNE.
     - Lateral-mark gates between paired port and starboard marks, drawn only (not used by the router).
   - Bahamas:
     - ENC FAIRWY and DRGARE at Bimini.
     - OSM seamark fairway, dredged_area, recommended_track, navigation_line and lateral marks, from the Geofabrik
       extract under the ODbL.
     - The owner's tracks marked as proven.
     - The routes.csv positions, drawn as labelled points, never as routes.
   - Attribution:
     - US: "Channels: U.S. Army Corps of Engineers National Channel Framework; NOAA Office of Coast Survey ENC".
     - Bahamas: "Channels: (c) OpenStreetMap contributors (ODbL); NOAA Office of Coast Survey ENC; NGA Sailing
       Directions Pub. 147".
2. Router: add a channel term to the 0039 / 0044 cost.
   - What counts as channel: channel polygons, plus 50 m either side of RECTRC, NAVLNE and proven owner tracks.
   - Where it applies: only on cells already open at the slider depth. It never opens a closed cell and never lowers
     0044's hard-bottom term.
   - It is applied on both search levels. The fine search sees only about 210 m either side of the coarse path, so the
     coarse level needs the term too.
   - Preferred form: a penalty for cells near but outside a channel, so every cost stays at 1 or more and the A*
     heuristic is unchanged. The alternative is a discount inside the channel, with the heuristic scaled to match; the
     pilot compares the two by expansions and capped searches.
   - Pass criteria, set before the deciding run (not the channel share alone, which any discount raises):
     - The owner's Key Largo leg follows the marked channel.
     - No bad segments and no lost legs (0039 criterion 1).
     - Length over cells within 0.5 m of the slider minimum does not go up.
     - Length and time stay within 0039's limits.
   - Near miss: only the owner leg fails → report it with the route drawn and ask; any other criterion fails → no
     change.
   - The term needs a routing plane or a vector lookup in the viewer. That is a pack-format change, part of the build
     decision.
3. AIS 2023 transit counts become a pilot candidate for the same term, only after Q5. It is kept only if routes agree
   better with transit counts on held-out legs, without breaking item 2's criteria. It is never drawn unless the owner
   asks.
4. Bahamas crowd-sourced routes: nothing is taken from forums, blogs, cruising guides or GPS-track sites unless their
   terms clearly allow reuse.
   - data/raw/bahamas-routes/routes.csv holds only positions from public-domain or CC0 / CC BY sources, with source
     URL, date and confidence. Text is never copied.
   - Today it holds 8 passage, harbour and anchorage positions from NGA Sailing Directions Pub. 147 (public domain,
     to 1 minute).
   - The ways to add Bahamas routes are hand-mapping in OSM (0038 item 3) and the owner's own tracks.
5. Not used:
   - National Waterway Network lines (1:100,000, representative paths).
   - World Bank ship density (500 m cells).
   - The USCG Light List from navcen (HTTP 403). A NOAA mirror is kept for checks only.

## Owner questions (all reversible)
- Q1 OSM public GPS traces over the banks. The trace licence is not stated on the pages read, and robots.txt
  disallows /api/ and /traces.
  - Recommended: leave them out of the data. The owner may view public traces in iD or JOSM while hand-mapping
    channels into OSM.
- Q2 eMarine waypoint tables (Exumas, Bimini; "All Rights Reserved"; origin unknown): record them as facts?
  - Recommended: leave out.
- Q3 noforeignland (terms unreadable; robots.txt disallows AI agents): ask them for permission, or leave out?
  - Recommended: leave out.
- Q4 Bahamas government notices (Port Department, Bahamas Maritime Authority; the 2024 booklet reserves all rights):
  read them by hand once the terms are found?
  - Recommended: leave out until the terms allow.
- Q5 MarineCadastre AIS 2023 (13 MB of clips, in data/raw only). It is a US Government work, but its use constraint
  reads "For coastal and ocean planning", and the full record was not read.
  - Recommended: read the record first; until then, benches only and never in a pack; delete the clips if the answer
    is no.
- Q6 Waypoints from cruising guides the owner bought, typed in by hand: allowed in packs? The guides' waypoints are
  arguably the author's judgment, not bare facts.
  - Recommended: leave out of packs.
- Q7 Crowd-sourcing scope. The owner asked for "all available means". This task collected only where the terms allow,
  and found nothing it could take. Owner steps that are lawful:
  - asking cruisersforum and noforeignland for permission;
  - a sign-up (ActiveCaptain, Global Fishing Watch), but only if the owner relaxes the no-account rule;
  - pre-1976 Admiralty charts (Crown copyright has expired) and US chart scans at the Library of Congress or NOAA.
  - Recommended: keep the scope. Queue research tasks for a Sentinel-2 test on known cuts and a search for chart scans.

## Alternatives considered
- Channels from the ENC only: misses NCF names and project depths, and the Bahamas has the same gap.
- NCF only: misses the Florida Bay ICW west of Crossbank, Hawk Channel's marks, and all open-water routes.
- A discount on owner tracks without a "proven" mark: each recorded route would attract the next one.
- Gates as router lines: staggered ICW beacons and inlet junctions make false gates across shoals.
- Harvesting forums, blogs, Wikiloc or OSM traces for Bahamas routes: the terms read forbid it or are unreadable.
- Cruising-guide waypoint lists (Explorer, Waterway Guide): paid or all rights reserved.
- AIS density as the main Bahamas source: too sparse on the banks (Exumas: at most 4 transits per cell in 2023;
  Andros: 0).
- Sentinel-2 channel detection: not tested. The satellite depths already carry the troughs that the 0039 depth term
  follows.

## Consequences
- A build task:
  - a channels group (NCF and ENC in the US; OSM, ENC and Pub. 147 points in the Bahamas);
  - the viewer style and toggle;
  - the pack-format change for the routing term;
  - a router pilot against the criteria in item 2;
  - source and attribution entries in the manifests.
- The Bahamas Channels layer will be nearly empty at first. It fills as the owner records tracks and maps in OSM.
- Downloaded 2026-12-03, git-ignored, under 60 MB in total: data/raw/usace-ncf, bts-ntad-waterways,
  noaa-encdirect-channels, uscg-light-list, marinecadastre-ais-transits (Q5), worldbank-ship-density, nga-pub147 and
  bahamas-routes.

## Owner answers (2026-12-03, chat)
- Q6 (guide waypoints): not copied. The owner validates candidate waypoints and draws the important Bahamas channels
  on a map ("I know the Bahamas well, if you give me waypoints to validate on a map I can help you draw the important
  channels"): task bahamas-channel-review (candidates from free data, a phone review page, an importer for the
  owner's file).
- Q7 (sign-ups): "you can sign up for these" (ActiveCaptain, Global Fishing Watch). Accounts for these two only;
  each service's terms are read before any data is used, and the owner sets passwords and verification codes.
- Q1-Q5: open, default leave out.
- Terms read 2026-12-03 before signing up; no account created:
  - Global Fishing Watch (https://globalfishingwatch.org/our-apis/documentation/docs/license-rate-limits): accounts
    are for applicants "on behalf of an organization", the API terms forbid "derivative products from the API",
    data CC BY-NC; its AIS is commercial fishing vessels, nearly blind to small craft. No use for channels.
  - ActiveCaptain (Garmin Terms of Use, https://www.garmin.com/en-US/legal/terms-of-use/, effective 2026-04-01):
    content "solely for your personal and non-commercial use", not to be "copied, reproduced ... or distributed" for
    publication, and no process "automated or manual, that ... copies, or scrapes content"; API access is the
    ActiveCaptain Business Program. The owner may consult it while validating channels; nothing goes into packs.
