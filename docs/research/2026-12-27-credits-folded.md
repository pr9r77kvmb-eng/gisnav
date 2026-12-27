# Map credits folded behind the "i" button

Date: 2026-12-27. Task #1159. Reader: the owner; later, whoever adds a source to a pack.

## In plain words
- The credits no longer cover the map when a pack opens. They sit behind an "i" button at the lower right (44 px): one tap opens them, the next closes them. They also start folded after a pack change, and stay folded when you switch a layer on.
- Two sources show a small line at the bottom edge for five seconds after the map is drawn, then it fades (owner, 2026-12-27, item 76). It comes back on a pack change, and when a layer brings a new one of the two: **"© OpenStreetMap (ODbL)"** in every pack, and **"© UK MOD Crown copyright 2015"** (the unverified rocks) in the Bahamas. The scale bars and the compass stand 16 px higher meanwhile.
- No credit was dropped or reworded. The full list, with the TCarta sentence, is the same as before. The routing disclaimer was not touched.
- When opened, the list is a bit taller than before, because the button is bigger.

| Phone screen 390 x 760, share of its height | Before, at opening | Now, at opening | Now, after a tap |
|---|---|---|---|
| Bahamas 0.1.27 | 55.8 % | 5.8 % (the button) + the 16 px line for five seconds | 63.2 % |
| Canyon Country | 21.6 % | the same | 23.7 % |
| Greater Yellowstone | 18.9 % | the same | 21.1 % |

Pictures: `/data/runner/reports/gisnav-credits/`.

## Licence check
"Yes" = the credit may stand one tap away behind a visible button. Rule of the task: unclear counts as "must be visible". All pages read 2026-12-27 unless noted. This is a reading of the terms, not legal advice.

| Source in the footer | What the terms say about the credit | Folded? |
|---|---|---|
| OpenStreetMap (also the land polygons) | Must be seen without the user doing anything. May fold after five seconds or when the map is moved, if an "i" stays. "© OpenStreetMap" is enough; the ODbL must be clear. [Guidelines](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) | **Line first, then folded** |
| MGCP rocks, UK MOD Crown copyright 2015 | "Public Release" and the copyright line; nothing on reuse or on where the credit goes. [Item](https://www.arcgis.com/home/item.html?id=93d46681ec7c420ebfb1bdd13a294423) | **Unclear: line first, then folded (owner)** |
| TCarta | No text found on where a credit goes; rights reserved. None of its data is in the pack. The sentence is the wording you approved (item 62), and the task asks that it stay reachable. `docs/sources/tcarta-bahamas-sdb.md` | Yes |
| Planet mosaic via Allen Coral Atlas (CC BY-NC-SA 4.0) | Any reasonable manner for the medium; a link to a page with the credit is enough (section 3). [Licence](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.en), [Atlas](https://allencoralatlas.org/resources/). The Atlas's guide in our download asks for "easily discoverable" where its live service is used; we do not use that | Yes |
| ESA WorldCover (CC BY 4.0) | Asks for its sentence on a published map; the licence allows any reasonable manner. [Page](https://esa-worldcover.org/en/data-access), [licence](https://creativecommons.org/licenses/by/4.0/legalcode.en) | Yes |
| Copernicus Sentinel-2 | Recipients must be told with a fixed notice; no place named. [Notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice) | Yes |
| NOAA ENC | Free to redistribute; a pointer to the origin is wanted, and copies are not official. No place named. [Agreement](https://www.charts.noaa.gov/ENCs/ENC_Agreement.shtml) | Yes |
| GEBCO | Public domain; asks to be named, no place. [Page](https://www.gebco.net/data-products/gridded-bathymetry-data) | Yes |
| Thomas and others, Bahamas SDB DEM (Apache 2.0) | Licence text and notice of changes go with the files; nothing about the screen. [Licence](https://www.apache.org/licenses/LICENSE-2.0.txt), [record](https://doi.org/10.6084/m9.figshare.22270591) | Yes |
| NRCan MRDEM (Open Government Licence - Canada) | Name the source with its sentence, link where possible; no place. [Licence](https://open.canada.ca/en/open-government-licence-canada) | Yes |
| US federal: other NOAA, USGS (with OrbView-3, NHD, 3DEP, PAD-US, NWIS), USDA NAIP and Forest Service, LANDFIRE, USFWS, NPS, BLM, USACE, NGA Pub. 110 and 147, NASA ICESat-2, chart 26b | US Government works carry no copyright; credit is a courtesy. [17 U.S.C. 105](https://www.law.cornell.edu/uscode/text/17/105), [USGS](https://web.archive.org/web/20261226125844/https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits), `docs/sources/` | Yes |
| Recreation.gov (RIDB) | Its own agreement page came back empty. Data.gov lists it as CC BY (seen in a search result only): any reasonable manner. [Record](https://catalog.data.gov/dataset/recreation-information-database-ridb-58364) | Yes |
| Florida: FWC, SFWMD | Public records; they name themselves, no rule for the credit. [SFWMD](https://geo-sfwmd.hub.arcgis.com/), [FWC](https://gis.myfwc.com/hosting/rest/services/Open_Data/Marinas_Florida/MapServer) | Yes |
| Idaho Fish and Game | For public use; no rule for the credit. [Item](https://www.arcgis.com/home/item.html?id=ed01defb1e234154ab936bfb75382969) | Yes |
| Wyoming Game and Fish | Our two layers state no terms. The department's standard terms on its other layers ask for no credit. [Item](https://www.arcgis.com/home/item.html?id=40f1ee842ae6432f8dcc8dcbb3aa3a37) | Yes |

**Why the line fades.** OpenStreetMap allows it after five seconds if the "i" stays. The rocks' terms say nothing on it; the owner decided on 2026-12-27 to fade that part too ("Fade open street maps and uk part too"). The five seconds count from the drawn map, so a slow phone still shows the line.

**Out of reach:** usgs.gov (403; the archived copy was used), noaa.gov open-data page (error 500), msi.nga.mil (503; the archived copy says nothing on copyright), fsa.usda.gov (connection error), RIDB agreement (empty; not archived). None changes an answer: US Government works, except RIDB as noted.

## For the next source
A new source that needs its credit in view at the start gets a line in `SHOWN_CREDITS` (`src/gisnav/viewer/app.js`). The line holds about 55 characters on a 390 px screen, so a third entry needs shorter words. Test: `tests/test_viewer_credits.py` (Chromium and WebKit, three screen sizes); it fails on the old viewer because the credits are open.

Not checked: a real iPhone.
