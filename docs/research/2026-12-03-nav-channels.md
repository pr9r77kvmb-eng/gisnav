# Marked channels and proven routes: sources, licences, recommendation (2026-12-03)

Reader: the owner, deciding decision 0046 (Channels layer and router channel preference), and the build task that
follows it. Owner request (2026-12-03): "make sure the router prefers known navigation channels ... map it as a
toggled layer to show channels in boating preset. The Bahamas data might have to be crowdsourced ... use all
available means."

Method: three source-finder passes (US; Bahamas; Bahamas open-licence follow-up), each checking robots.txt and site
terms before anything was collected; then bbox downloads of the US public-domain layers and the openly licensed
density rasters; then counts on the local OSM extract and the ENC GeoPackages. Nothing was fetched behind a login.
Tags: [V] verified by request or on local data this session; [D] from documentation or search results only.

## Summary

| | Channels layer (drawn, toggled in the boating preset) | Router preference |
|---|---|---|
| US (South Florida, Salish) | USACE National Channel Framework channel quarters (maintained depth, name) + ENC FAIRWY / DRGARE polygons + ENC RECTRC / NAVLNE lines + lateral-mark gates from ENC BOYLAT / BCNLAT | Lower cost inside the polygons and within 50 m of RECTRC / NAVLNE, on cells already open at the slider depth only, on both search levels; AIS 2023 transit counts as a weak extra term only if a pilot earns it |
| Bahamas | OSM seamarks (fairway, dredged_area, lateral marks: thin), ENC on Bimini / Cay Sal, the owner's own tracks, and a short hand list of public-domain or CC0 positions (routes.csv) | Tracks the owner marks as proven; AIS 2023 transit counts where they exist (Nassau, Bimini - Nassau, Abaco); nothing from forums, guides or GPS-track sites |

No free source holds the Bahamas bank routes (Exumas, Andros, Berry Islands). The realistic way to get them is the
owner's own GPS tracks and hand-mapping in OSM (decision 0038 item 3). Forums, cruising guides and track sites either
forbid harvesting or could not be read; they are listed for the owner (section 4), none was collected.

## 1. US official sources

| Source | What | Licence | Coverage (counts in region box) | Verdict |
|---|---|---|---|---|
| USACE National Channel Framework (docs/sources/usace-ncf.md) | federal channel area, reach, quarter polygons; line layer is station and toe lines, not a centreline | US Gov work, public domain [V: no licence field; copyright text USACE] | SF quarters 897, areas 17 (ICW Jupiter-Miami and Miami-Crossbank, harbours, inlets); Salish quarters 353, areas 34 (harbours and waterways only) [V] | USE: layer and routing |
| NOAA ENC objects (noaa-enc.md; already in marine-full.gpkg) | FAIRWY, DRGARE (DRVAL1), RECTRC (CATTRK), NAVLNE, BOYLAT / BCNLAT (CATLAM) | NOAA ENC user agreement, free | SF: FAIRWY 154 (19 named Intracoastal Waterway), DRGARE 335, RECTRC 67 (37 Intracoastal Waterway, 18 Everglades Wilderness Waterway), NAVLNE 15, BOYLAT 140 (70 port, 70 starboard), BCNLAT 1939 (931 port, 1001 starboard, 7 preferred-channel); lateral marks with a port or starboard category 2072. Hawk Channel has no FAIRWY, DRGARE or RECTRC; only its beacons (7 BCNLAT named Hawk Channel). Bahamas (Bimini, Cay Sal cells): FAIRWY 1, DRGARE 1, BOYLAT 1 [V]. Salish not built yet. TSSLPT / TSELNE are not extracted by the pipeline (s57.py CHART_CLASSES). | USE: primary where present |
| ENC Direct Coastal Maintained Channels (noaa-encdirect-channels.md) | DRGARE / FAIRWY polygons pre-merged with source date and cell | public domain | SF 304, Salish 184 [V] | cross-check only: derived from the same ENC objects, but 304 polygons against 489 FAIRWY + DRGARE in marine-full.gpkg; the two sets were not compared |
| ICW route ("magenta line") | NOAA removed the recommended route from ICW charts in 2013 and restored it from 2014 as an advisory line [D] | - | in ENC as RECTRC "Intracoastal Waterway" in SF [V]; no separate dataset found [D] | via ENC RECTRC |
| National Waterway Network (bts-ntad-waterways.md) | generalised waterway links, 1:100,000 | public domain [V] | SF 76, Salish 228; Bahamas box 108, all Florida coast or ocean spines [V] | NO for the layer (too coarse); optional heading hint |
| USCG Light List (uscg-light-list.md) | aids with Light List number, characteristic, structure | public domain | navcen.uscg.gov: HTTP 403 including robots.txt, not used; NOAA AtoNs mirror: SF 2745, Salish 1286, Bahamas 3 [V] | ENC lateral marks stay primary; mirror kept for freshness checks |
| MarineCadastre AIS transit counts 2023 (marinecadastre-ais.md) | vessel transits per 100 m cell | US Gov work; record says "For coastal and ocean planning", no open licence named [V]; CC0 for 2022 [D] | SF, Salish, and part of the Bahamas (see 2.5) [V] | USE as a weak routing term after a pilot; owner question Q5 |
| World Bank / IMF ship density, leisure (worldbank-ship-density.md) | AIS density 2015-2021, 0.005 deg (about 500 m) | CC BY 4.0 [V] | global | NO for channels (a cell spans most cuts); kept as a regional prior |

Not checked: NOAA Coast Pilot route text, WSDOT / WA DNR ferry routes, FWC boating layers (FWC returned HTTP 500).

### 1.1 Gates from lateral marks
ENC BOYLAT / BCNLAT carry CATLAM (1 port, 2 starboard, 3/4 preferred channel). A gate is a port and a starboard
mark within a few hundred metres whose joining segment crosses a FAIRWY, DRGARE or RECTRC, or lies across a NCF
quarter. ICW marks are irregular and many will not pair; unpaired marks still say "the channel is on this side". No
pairing was computed in this task.

### 1.2 Does traffic follow the charted channels? (screening, Biscayne Bay sub-box)
AIS 2023 transit counts on the 100 m grid inside -80.45..-80.10 W, 25.25..25.80 N, water = ENC DEPARE: channel cells
(FAIRWY or DRGARE, or within 50 m of RECTRC / NAVLNE) are 1.8 % of the water cells but carry 40.1 % of the transits;
mean 2005 transits per channel cell against 56 elsewhere; 50.9 % of the top 1 % cells lie in channels [V, computed
2026-12-03]. Much of that is ships in ship channels, so the screen was repeated with the ship channels masked
(DRGARE with DRVAL1 >= 6 m or named Miami Harbor, Miami River, Government Cut, plus 300 m; 1122 cells): the remaining
channel cells are 1.5 % of the water and carry 16.0 % of the transits; median 276 transits per channel cell against
8 elsewhere; 96.6 % of channel cells and 79.4 % of the other water cells have at least one transit [V]. So AIS
traffic also concentrates on the small-craft channels (ICW, local channels), but it is spread over most of the bay
too. Limits: AIS mixes all vessel types and Class B (recreational) inclusion is not stated; in the Bahamas the
coverage reflects how far the receivers reach (Bimini and Abaco are near Florida) as much as where boats go, so an
empty Exuma cell is not evidence of no route. AIS is a candidate term for a pilot, not a channel source.

## 2. Bahamas sources

| Source | Licence and terms | Coverage | Verdict |
|---|---|---|---|
| OSM seamarks in the Geofabrik extract (osm-seamarks.md) | ODbL 1.0 [V] | local extract 2026-11-29 [V]: fairway 1 way, dredged_area 14 ways, lateral marks 18 (14 beacons, 4 buoys; 4 carry a category, 2 port and 2 starboard; 14 have none), light_major 7, light_minor 14, harbour 59, anchorage 8, separation_boundary 4 ways, no recommended_track or navigation_line; route=ferry 33 | USE (thin); the place to add hand-mapped channels |
| OpenSeaMap tiles | data ODbL via OSM; tile licence page 404 [V] | same data as above | not needed (read OSM directly) |
| NOAA ENC (Bimini, Cay Sal) | NOAA ENC agreement | FAIRWY 1, DRGARE 1, BOYLAT 1 [V] | USE |
| NGA Sailing Directions Pub 147 / old DMA charts | US Gov work, public domain [V: title page] | msi.nga.mil does not resolve here; copy from 1yachtua.com; see 2.6 | USE (positions to 1 minute) |
| UKHO Admiralty, Explorer Chartbooks, Waterway Guide, Pavlidis, Wilensky | paid or all rights reserved | - | NO (free-only rule) |
| noonsite.com | site policies: "You may not reproduce or distribute site content without prior written permission" and no "Scrape or harvest data without permission" [V] | place pages | NO |
| cruisersforum.com | robots.txt HTTP 403 [V] | - | NO (terms unreadable) |
| eMarine "Navigation waypoints Exuma" | "(c) 2026, eMarine LLC. All Rights Reserved."; robots allows /pages/ [V]; origin of the 25 waypoints unknown | Exumas, 25 points | UNCLEAR: Q2 |
| noforeignland | robots: Content-Signal ai-train=no, use=reference; ClaudeBot disallowed; terms 403 [V] | community places and tracks | NO / UNCLEAR: Q3 |
| ActiveCaptain (Garmin) | API needs an access request [V] | - | NO (account) |
| Bob423 blog | "may be downloaded for personal use ... cannot be otherwise distributed" [V]; US only | - | NO |
| OSM public GPS traces | robots.txt: Disallow /traces and /api/ [V]; trace licence not stated on pages read | Nassau test bbox returned at least 3 tracks [V] | UNCLEAR: Q1 |
| Wikiloc | robots and terms 403; snippet: "only for domestic and private purposes" [D] | - | NO |
| Strava, Garmin Connect, Navionics, PredictWind, YellowBrick | accounts or proprietary | - | NO |
| Global Fishing Watch | account and API key required [V] | - | NO |
| Bahamas government (Port Department, Bahamas Maritime Authority) | bahamas.gov.bs robots 403 [V]; no notice with channel coordinates found | - | UNCLEAR: Q4 |

Note on the OSM trace test: the Bahamas source-finder made one test request to
api.openstreetmap.org/api/0.6/trackpoints for a 0.1 x 0.04 deg box at Nassau, as the brief asked, before checking that
robots.txt disallows /api/ for generic agents. Nothing from it was stored. No further request was made.

### 2.5 AIS 2023 over the Bahamas (MarineCadastre, 100 m) [V]
Non-zero cells and maximum transits per cell in 2023: Nassau harbour 905 cells, max 95; Great Bahama Bank west
(79.2-78.0 W, Bimini - Nassau) 99,134 cells, max 23; Sea of Abaco 14,284 cells, max 16; Exumas Highborne - Staniel
2,447 cells, max 4; Inagua 20; Calabash Cay (Andros) 0. So it shows the Bimini - Nassau crossing and Abaco but almost
nothing on the Exuma and Andros banks. Counts this low are a few boats a year; a single track can dominate.

### 2.6 Public-domain and CC0 positions (open-licence follow-up)
- NGA Sailing Directions (Enroute) Pub. 147, Caribbean Sea Vol. 1, 15th ed. 2015 (docs/sources/nga-pub147.md): title
  page "(c) COPYRIGHT 2015 BY THE UNITED STATES GOVERNMENT. NO COPYRIGHT CLAIMED UNDER TITLE 17 U.S.C." [V]. msi.nga.mil
  does not resolve here; a third-party copy (1yachtua.com, robots.txt does not disallow the path) was downloaded and
  read locally. Sectors 2-3 (The Bahamas) give 83 named positions, 67 inside the region box, all to 1 minute (about
  1.8 km). It is written for ships: it names passages, harbours and anchorages, not small-boat routes or cut
  waypoints. 8 channel, passage, harbour or anchorage positions went to data/raw/bahamas-routes/routes.csv (position,
  name, paragraph number; no text). Parsed positions match a second, layout-mode text extraction on 4 of 4 checked.
- Wikidata (CC0): 33 strait-type items in the box, 23 of them in the Bahamas (sounds and passages, e.g. Exuma Sound,
  Mayaguana Passage, Hanover Sound) [V by the follow-up agent]; GeoNames centroids, one point per water body.
  Toponyms only; not collected.
- Old US chart scans (DMA / NIMA 26xxx): the one found (Stanford, NIMA Tongue of the Ocean, 2003) is a public-domain
  chart behind an access restriction ("available to Stanford University affiliates only"): not used. Yale, Library of
  Congress, NOAA historical charts and David Rumsey: not reached or not checked.
- GitHub: no openly licensed Bahamas cruising GPX found; the Grand Bahama Port Authority repository (CC BY 4.0) holds
  addresses, not channels.
- Bahamas Port Department safety booklet 2024: all rights reserved [D]. eMarine also lists Bimini waypoints
  ("Northwest Channel Light") [D]; same Q2.

So routes.csv holds 8 low-confidence public-domain positions. It confirms the conclusion: open sources name the
Bahamas passages but do not trace the small-boat routes.

### 2.7 What Sentinel-2 shows
Not tested on our imagery in this task. Literature [D]: 10 m MSI resolves tidal channels and straits; dredged harbour
cuts (Nassau, Freeport, Lucaya) should show; prop scars and boat-made trails across bank sand are unlikely to show
at 10 m. No paper maps boat channels on carbonate banks. Our satellite depths (0021) already carry the troughs: the
owner's ideal Calabash Cay route (docs/screenshots/owner/2026-12-03-calabash-cay-route-ideal.jpg) follows a darker
trough in the composite that the 0039 depth term already prefers. Sentinel-2 is a check on cuts, not a channel source.

## 3. Recommendation

### 3.1 Channels layer (one toggle "Channels", on in the boating preset)
- US: NCF channel quarters (fill, labelled with area name and project depth in feet), ENC FAIRWY and DRGARE (fill),
  ENC RECTRC and NAVLNE (dashed lines with ORIENT), gates drawn as a short line between paired lateral marks.
  ENC first where both cover the same water (the ENC is what the chart shows); NCF adds names and maintained depth.
- Bahamas: ENC FAIRWY / DRGARE (Bimini), OSM seamark:type fairway, dredged_area, recommended_track, navigation_line
  and lateral marks, the owner's saved tracks (already in the viewer), and routes.csv points (8 Pub 147 area positions today, shown as
  labelled points only, never as a route).
- Attribution lines (map footer, per style source):
  - US: "Channels: U.S. Army Corps of Engineers National Channel Framework; NOAA Office of Coast Survey ENC"
  - Bahamas: "Channels: (c) OpenStreetMap contributors (ODbL); NOAA Office of Coast Survey ENC; NGA Sailing
    Directions Pub. 147"
  - If AIS is drawn: "Vessel traffic: MarineCadastre.gov AIS Vessel Transit Counts 2023 (NOAA OCM, BOEM, USCG)"

### 3.2 Router preference
- A channel term in the 0039 / 0044 cost, applied only to cells already open at the slider depth (a channel never
  opens a cell the chart or satellite depth closes, and never lowers 0044's hard-bottom term). Channels for routing
  = channel polygons plus 50 m either side of RECTRC, NAVLNE and tracks the owner marks as proven; lateral-mark gates
  are drawn only, not routed on (staggered ICW beacons and junctions make false gates).
- Both search levels: the fine search only looks about 3 coarse cells (about 210 m) either side of the coarse path,
  so the coarse cost must carry the channel term too, or a channel 200 m off the coarse path is never seen.
- Form: a penalty for cells near but outside a channel (all costs stay >= 1, the heuristic and its speed are
  unchanged) is preferred over a discount inside (heuristic scaled by the smallest factor, more expansions on
  35-90 km legs that already take 2.4-2.5 s at p95). The pilot decides, logging expansions and capped searches.
- Pass criteria must not be the channel share alone (any discount raises it). Proposed: the owner's Key Largo leg
  (docs/screenshots/owner/2026-12-03-sf-route-misses-channel.png, end points fixed at the pilot) follows the marked
  channel; no bad segments and no lost legs (0039 criterion 1); length over cells within 0.5 m of the slider minimum
  not up; length and time within 0039's limits; for AIS, a held-out check (routes against transit counts on legs not
  used to tune it).
- Depth: NCF depthmaintained is the project (design) depth in feet, not a survey; the eHydro survey footprints
  (usace-ehydro.md) give controlling depths and dates and should override it where newer. The layer label says
  "project depth".
- Pack: the channel term needs a new routing plane or a vector lookup in the viewer; 0044 found the manifest admits no
  new key, so this is a pack-format change for the build decision.
- Owner tracks: only tracks the owner marks as proven, so a route does not reinforce itself.

## 4. Owner questions (default for every one: leave out)
- Q1 OSM public GPS traces: trace licence not stated where read; robots.txt disallows /api/ and /traces. Options: leave
  out of the data; ask the OSM Foundation; or the owner views public traces in iD or JOSM as background while
  hand-mapping channels into OSM (the 0038 item 3 route; traces are offered there for exactly that).
- Q2 eMarine Exuma waypoints (25 points, all rights reserved, origin unknown): record as facts or not.
- Q3 noforeignland: ask them for permission, or leave out.
- Q4 Bahamas government notices: read by hand for coordinates once terms are found, or leave out.
- Q5 MarineCadastre AIS 2023: a US Government work, but the record's use constraint reads "For coastal and ocean
  planning" and the full record (InPort, HTTP 403) was not read; it may carry more. The 13 MB of clips are in
  data/raw only, collected as a US official source before this was noticed. Recommended: read the full record first;
  until then use it in benches only, never in a pack; delete the clips if the answer is no.
- Q6 Coordinates the owner reads from guides they bought (Explorer Chartbooks and similar), typed in by hand for
  personal routing: bare facts are not copyrightable in the US (Feist v. Rural, 1991), but a guide's waypoints are
  arguably the author's judgment rather than facts (CCC v. Maclean Hunter, 1994), a compiled list can carry
  copyright, and the guide's licence may forbid it. Default: leave out of packs.
- Q7 Crowd-sourcing scope. The owner asked for forums, charts and track logs crawled by agents "by all available
  means"; this task collected only where terms allow, and the terms found forbid it or could not be read. Lawful ways
  that need the owner: ask cruisersforum and noforeignland for permission (sending a message is the owner's step);
  sign-ups the owner could make (ActiveCaptain API access, Global Fishing Watch), against the free / no-account rule
  only if the owner relaxes it; Admiralty charts of the Bahamas published before 1976 (Crown copyright on published
  works runs 50 years; scans not searched); Library of Congress and NOAA historical scans of US charts (not reached);
  a Sentinel-2 test on known cuts (not run). Default: leave the scope as is; queue the Sentinel-2 test and the scan
  search as research tasks.

## 5. Collected (data/raw, git-ignored), 2026-12-03

| Directory | Files | Size |
|---|---|---|
| usace-ncf | {south-florida,salish-cascades}-{line,area,reach,quarter}.geojson | 5.7 MB |
| bts-ntad-waterways | {south-florida,salish-cascades,bahamas}-lines.geojson | 0.5 MB |
| noaa-encdirect-channels | {south-florida,salish-cascades}-coastal-maintained-channels.geojson | 0.9 MB |
| uscg-light-list | {south-florida,salish-cascades,bahamas}-atons.geojson | |
| marinecadastre-ais-transits | {south-florida,salish-cascades,bahamas}-ais-transit-count-2023.tif | 13 MB |
| worldbank-ship-density | ShipDensity_Leisure.zip, {bahamas,south-florida}-leisure-density.tif | 29 MB |
| nga-pub147 | Pub147bk.pdf (15th ed. 2015) | 6.1 MB |
| bahamas-routes | routes.csv: 8 rows (Pub 147 positions) | 2 KB |

Total under 60 MB; free disk 404 GB.

## 6. Not verified
- NCF bulk download, depth datum of the quarter layer, update cadence; NOAA InPort record (HTTP 403).
- MarineCadastre licence page and Class B inclusion.
- NGA msi.nga.mil (does not resolve here, also not through 1.1.1.1), so the Pub 147 copy could not be compared with NGA's current edition; OpenSeaMap tile licence; OSM trace licence.
- Terms pages that returned 403: navcen, cruisersforum, Wikiloc, noforeignland, Waterway Guide, bahamas.gov.bs.
- Whether NOAA encodes the restored ICW advisory line as RECTRC everywhere (SF names suggest so).
- Sentinel-2 visibility of cuts on our own imagery.
