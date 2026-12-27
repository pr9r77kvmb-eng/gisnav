<!-- search: 2026-12-27 | full | free imagery 5 m or finer Bahamas, CBERS-4A WPM, CBERS-4 PAN5M, INPE, ISS astronaut photos, ISERV, Maxar Vantor Melissa Dorian, OrbView-3, CORONA, ALOS PRISM, SPOT, VENuS, OpenAerialMap | CBERS-4A 2 m black-and-white (CC BY 4.0) is really finer than our map, Exumas and south only; nothing new for Andros, Abaco, Berry Islands, Cay Sal -->
# Imagery trial, method C, part 1: free pictures we do not use yet

Date: 2026-12-27. Task #1166. Search and small samples only: nothing went into a pack.
**Read part 2 first (`2026-12-27-imagery-trial-C.md`): it found a misfiled strip over the north-west and corrects the Exumas share below.**
Footprints: `data/2026-12-27-imagery-trial-C-footprints.geojson` (283 pictures). Script: `scripts/oneoff/imagery_trial_c_2026_12_27.py`.

## 1. Verdict

**Yes, but only for the south. One free source shows finer seabed detail than the map has today and covers a useful area: the Brazilian satellite CBERS-4A, 2 m black-and-white.**
The scenes worth trying lie over about 9 % of the shallow banks: about 44 % of the Exumas and 29 % of the south (Ragged Islands, Long Island, Crooked, Acklins).

**Nothing new that helps over water was found for Andros, Abaco, the Berry Islands or Cay Sal.** There, enhancement (methods A and B) or the old OrbView-3 scenes remain.

**A small pixel is not detail.** The NASA space station photos have 3 m pixels and cover half of the Berry Islands, but over water most of them show no more than our 10 m Sentinel-2. I measured this before ranking (section 3).

| Rank | Source | Why | Weak point |
|---|---|---|---|
| 1 | CBERS-4A, 2 m, 2024 and 2025 | Finer than the map at all 3 places tested; large; free licence | Black-and-white, grainy; whitecaps look like coral |
| 2 | Maxar, Mayaguana, 0.8 m colour, 2025-11-04 | Splits dark blobs into single coral heads | One island, 0.1 % of the banks; non-commercial licence |
| 3 | NASA photos with the 1150 mm lens, Acklins 2015 | Finer than Sentinel-2, colour, public domain | One spot, 0.2 % of the banks; must be fitted to the map by hand or script |

## 2. How much of the banks

Share of the water at most 18 m deep that lies under the footprints. The region boxes are below the table.

| Region | Banks, km2 | CBERS-4A, scenes to try | All ranked sources | Any footprint in the file, useful or not |
|---|---|---|---|---|
| Andros | 22,704 | 0 % | 0 % | 5 % |
| Exumas | 11,289 | 44 % | 44 % | 55 % |
| Abaco and Grand Bahama | 15,492 | 0 % | 0 % | 7 % |
| Eleuthera | 5,834 | 0 % (19 % under a cloudy scene) | 0 % | 37 % |
| Berry Islands | 2,964 | 0 % | 0 % | 50 % |
| Cay Sal | 4,749 | 0 % | 0 % | 0 % |
| The south | 16,928 | about 29 % | 29 % | 85 % |
| Everywhere else (mostly the bank west and south of Andros, Bimini, Nassau) | 37,382 | 1 % | 1 % | 12 % |
| **All banks** | **117,342** | **about 9 %** | **9 %** | **26 %** |

- **This is footprint, not clear water.** Bright cloud covers under 1.2 % of the bank in seven of the eight ranked CBERS-4A scenes and 10 % in the San Salvador one (counted on thumbnails). Thin cloud escapes that count: the Exuma sample had some.
- Boxes (west, south, east, north; earlier rows win where they overlap): Abaco and Grand Bahama -79.4, 25.95, -76.7, 27.6; Berry Islands -78.3, 25.3, -77.55, 25.95; Andros -79.3, 23.6, -77.55, 25.3; Eleuthera -77.0, 24.55, -75.9, 25.8; Exumas -77.2, 23.3, -75.5, 24.55; Cay Sal -80.7, 23.3, -79.3, 24.2; the south -76.6, 20.8, -72.6, 23.3.

## 3. Is the detail real?

Two pictures of the same water share the seabed but not the camera noise or the waves. So I measured how well two pictures agree, from 1 (same) to 0 (nothing in common), for patterns of different size. "14 m" means one light and one dark patch of 7 m each.

| Pair | Place | 30 m | 20 m | 14 m | 10 m |
|---|---|---|---|---|---|
| **CBERS-4A, two dates 5 days apart** | Acklins bight, west | 0.55 | 0.53 | **0.47** | 0.36 |
| | behind Long Cay | 0.41 | 0.33 | **0.28** | 0.22 |
| | San Salvador, north reef | 0.37 | 0.20 | **0.21** | 0.15 |
| CBERS-4A against today's map (composite) | same three | 0.34 to 0.63 | 0.09 to 0.25 | **0.03 to 0.11** | 0.02 to 0.03 |
| Sentinel-2, best two dates | same three | 0.42 to 0.69 | 0.15 to 0.29 | too fine for it | |
| NASA 1150 mm, camera file | Acklins, Fish Cay | 0.84 | 0.64 | 0.35 | 0.14 |
| NASA 1150 mm, camera file | Ragged Islands, hazy | 0.08 | 0.04 | 0.02 | 0.01 |
| NASA 800 mm, 7 pairs | six areas | 0.08 to 0.45 | 0.04 to 0.12 | 0.01 to 0.05 | 0.01 to 0.03 |
| ISERV 3 m, 3 pairs | Andros, Nassau | 0.18 to 0.54 | 0.05 to 0.12 | 0.01 to 0.03 | 0.01 |
| CBERS-4 PAN5M, two dates | Acklins | 0.08 | 0.00 | 0.00 | |
| Control: wrong place on purpose | the three CBERS places | 0.00 to 0.02 | 0.00 | 0.00 to 0.01 | 0.00 to 0.01 |

Medians over 14 to 42 water tiles of 512 m per CBERS-4A place; 35 to 686 tiles for the photos, 39 to 107 for ISERV. The spread between tiles is wide: at 14 m, 0.34 to 0.64, 0.12 to 0.49 and 0.02 to 0.55 (10th to 90th percentile). A second, separately written version of the CBERS-4A test gave the same numbers within 0.02.

- **CBERS-4A repeats detail down to 10 to 14 m that today's map does not contain.** Side by side, reef edges and single dark patches are crisper. The gain is smallest at San Salvador (0.21 against 0.11 at 14 m).
- **It is weak detail.** An agreement of 0.2 to 0.5 means each picture holds more grain than seabed at that size. Two dates averaged will look better than one.
- **The NASA pairs were seconds apart, so the test favours them,** and the 800 mm photos still fail. Their uncompressed camera file did not help (one pair: 0.36, 0.09, 0.02).
- Weak points of the test: three places, all in the south-east; sand moves and the map is compressed, so part of the gap to today's map is change, not sharpness. At the Exumas and Ragged Islands there is only one date, so the gain there is **not shown yet**.

## 4. What to try in part 2

**Option A (recommended): CBERS-4A over Acklins, then the Exumas and Ragged Islands.** Option B: Mayaguana and Fish Cay only; surest gain, tiny area. Option C: use what we have (Sentinel-2 and Planet, methods A and B) and stop here.

### Rank 1: CBERS-4A WPM (INPE, Brazil)
2 m black-and-white, 8 m colour. One black-and-white file is about 2.5 GB, one colour band 110 to 190 MB. No account.

| Scene | Where | File |
|---|---|---|
| 20250313_250_085 | Acklins bight, clear | [BAND0](https://data.inpe.br/bdc/data/CB4A-WPM-L2-DN/2025_03/CBERS_4A_WPM_RAW_2025_03_13.02_03_24_ETC2/250_085_0/2_BC_UTM_WGS84/CBERS_4A_WPM_20250312_250_085_L2_BAND0.tif) |
| 20250308_251_085 | the same bight, west part, 5 days earlier | [BAND0](https://data.inpe.br/bdc/data/CB4A-WPM-L2-DN/2025_03/CBERS_4A_WPM_RAW_2025_03_08.02_06_27_ETC2/251_085_0/2_BC_UTM_WGS84/CBERS_4A_WPM_20250307_251_085_L2_BAND0.tif) |
| 20250313_250_084 | Crooked Island and Long Cay | [BAND0](https://data.inpe.br/bdc/data/CB4A-WPM-L2-DN/2025_03/CBERS_4A_WPM_RAW_2025_03_13.02_03_24_ETC2/250_084_0/2_BC_UTM_WGS84/CBERS_4A_WPM_20250312_250_084_L2_BAND0.tif) |
| 20251105_253_083 | Exumas and the bank west of them; cloud in the east | [BAND0](https://data.inpe.br/bdc/data/CB4A-WPM-L2-DN/2025_11/CBERS_4A_WPM_RAW_2025_11_07.00_42_39_ETC2/253_083_0/2_BC_UTM_WGS84/CBERS_4A_WPM_20251105_253_083_L2_BAND0.tif) |
| 20240225_251_085 | Ragged Islands, clear, some glint | [BAND0](https://data.inpe.br/bdc/data/CB4A-WPM-L2-DN/2024_02/CBERS_4A_WPM_RAW_2024_02_25.02_23_16_ETC2/251_085_0/2_BC_UTM_WGS84/CBERS_4A_WPM_20240224_251_085_L2_BAND0.tif) |

- **Licence: may go in the public pack**, with credit to INPE/CBERS. The catalogue says "Creative-Commons-Attribution-4.0-International" ([catalogue](https://data.inpe.br/bdc/stac/v1/collections/CB4A-WPM-L2-DN-1)); INPE's service page: "distribuídas sem restrições de uso ou custos" (given out without limits on use or cost; [page](https://www.gov.br/pt-br/servicos/obter-imagens-de-sensoriamento-remoto-da-terra-geradas-pelo-satelite-cbers-04a)). An older copy on Amazon says CC BY-SA 3.0; take the files from INPE.
- **Fetch crops, not whole files:** the server gave about 0.25 MB/s, so a whole file takes about 3 hours. GDAL's remote reads broke off; the script's `crop` command works (17 to 24 MB per 1 km high strip).
- **Move it first:** in the four places measured it lies about 40 to 50 m east and 45 to 70 m south of Sentinel-2.
- Whitecaps, breakers and detector seams show in the 2 m band. Keep only what both dates show, or a false coral head gets drawn. Scene 253_084 (south of Exuma) is nearly cloud-free but mostly waves: leave it.
- The 2020-11-19 strip (255_078 to 255_087) is placed wrongly. **Corrected in part 2:** it shows Grand Bahama, the Berry Islands and the bank west of Andros, filed about 120 km too far east.

### Rank 2: Maxar/Vantor open data, Hurricane Melissa
Image 103001011D87AB00, 2025-11-04, 0.8 m colour, seen from 41 degrees off vertical, scattered cloud. It covers 0.6 % of the southern banks. No account.
- [Abraham's Bay, tile 122000121003](https://maxar-opendata.s3.amazonaws.com/events/Hurricane-Melissa-Oct-2025/ard/18/122000121003/2025-11-04/103001011D87AB00-visual.tif) (sample viewed: today's dark blobs become groups of heads)
- [North shore, tile 122000103223](https://maxar-opendata.s3.amazonaws.com/events/Hurricane-Melissa-Oct-2025/ard/18/122000103223/2025-11-04/103001011D87AB00-visual.tif) (sample fell on deep water)
- [All 149 tiles](https://maxar-opendata.s3.amazonaws.com/events/Hurricane-Melissa-Oct-2025/ard/acquisition_collections/103001011D87AB00_collection.json)
- **Licence: only as a separate layer, off by default** (decision 0022). The [event record](https://maxar-opendata.s3.amazonaws.com/events/Hurricane-Melissa-Oct-2025/collection.json) says "CC-BY-NC-4.0"; the record of this image says "proprietary". Clear that up before publishing.
- Cloud shadows look like coral heads here too.

### Rank 3: NASA astronaut photos, 1150 mm lens
Acklins, Fish Cay shoals, 2015-04-14, 3.1 to 3.3 m pixels, almost no cloud: [ISS043-E-120512](https://eol.jsc.nasa.gov/DatabaseImages/ESC/large/ISS043/ISS043-E-120512.JPG), [120515](https://eol.jsc.nasa.gov/DatabaseImages/ESC/large/ISS043/ISS043-E-120515.JPG), [120516](https://eol.jsc.nasa.gov/DatabaseImages/ESC/large/ISS043/ISS043-E-120516.JPG), [120517](https://eol.jsc.nasa.gov/DatabaseImages/ESC/large/ISS043/ISS043-E-120517.JPG), [120520](https://eol.jsc.nasa.gov/DatabaseImages/ESC/large/ISS043/ISS043-E-120520.JPG). The same place as rank 1, so the two can check each other.
- **Licence: may go in the public pack**, credit NASA/JSC: "NASA material is not protected by copyright unless noted" ([FAQ](https://eol.jsc.nasa.gov/FAQ/)).
- **Use the camera files, not the JPEGs** (0.35 against 0.18 at 14 m). Open `https://eol.jsc.nasa.gov/SearchPhotos/RequestOriginalImage.pl?mission=ISS043&roll=E&frame=120516&file=iss043e120516.nef`, wait some minutes, then fetch `https://eol.jsc.nasa.gov/OriginalImagery/iss043e120516.nef` (15 MB). No account.
- They carry no map position. Matching to Sentinel-2 placed them (33 to 50 shared points).
- Worth one test: ISS044-E-18893 (cays of Great Exuma, 2015-07-19, some cloud). The other long-lens frames are cloudy or hazy.

### Suggested pass mark for part 2
At 14 m the new layer must agree with a picture it was not made from clearly better than today's map does (0.03 to 0.11), at three places or more, and no whitecap or cloud shadow may survive as a dark or light spot in 40 spots looked at. Near miss: ship nothing, report.

## 5. Everything else found

| Source | What there is | Licence | Verdict |
|---|---|---|---|
| NASA photos, 800 mm | 469 of the 495 catalogued Bahamas frames of 800 mm or longer, 2001 to 2021; the file holds the well-placed, mostly cloud-free ones | public domain | No gain over Sentinel-2 in 7 pairs |
| [ISERV](https://registry.opendata.aws/iserv), space station camera | 75 pictures, 2014-10-11 (Andros to Nassau) and 2014-10-26 (Nassau to north Eleuthera), 3 m, no account | public domain (ODC PDDL) | No gain; neighbours disagree by 200 to 290 m in position |
| CBERS-4 PAN5M, 5 m | 34 scenes; two over Acklins lie right (2025-03-25, 2025-10-30) | CC BY 4.0 | No gain in one test, with a poor match between the dates |
| OpenAerialMap drone mosaics | 56 with an open licence, Abaco and Grand Bahama, 2019 to 2023; nothing newer than our November list | CC BY, BY-NC, BY-SA | Centimetres, but land: 0.1 % of the Abaco banks |
| Drone mosaics on ArcGIS Online | San Salvador, 7 sites, January 2026 (University of Rhode Island); Lucayan park 2021 (Perry Institute); Seahorse park, Eleuthera 2023-24 | none stated, so no | Ask the makers (owner item) |
| [WorldStrat](https://zenodo.org/records/6810792), SPOT 1.5 m | two squares of 2.5 km2 (west Nassau, west Grand Bahama) in a very large archive | CC BY-NC 4.0 | Only as test truth |
| OrbView-3, 1 m | 197 scenes; 110 previews seen before (0032) | public domain | Still the only lead for Andros and Cat Island; needs a USGS account |
| ESA ALOS PRISM, 2.5 m | [244 scenes](https://fedeo.ceos.org/collections/ALOS_PRISM_L1B/items) in the box | "authorised to use the TPM restrained data only for the ESA-approved activity" ([terms](https://earth.esa.int/eogateway/documents/20142/1560778/ESA-Third-Party-Missions-Terms-and-Conditions.pdf)) | Out for a public pack |
| NASA commercial archive (WorldView) | thousands of scenes | "cannot be freely redistributed" (search summary) | Out |
| Maxar, Dorian 2019 | release no longer on Maxar's site; Esri's copies are under Esri's licence | not free | Out |
| Allen Coral Atlas | mosaics 2018, 2019, 2020 (4.8 m); 2020 is in the map | CC BY-NC-SA | No newer one found |
| Declassified film (CORONA, KH-7, KH-9) | black-and-white, 1960s to 1980s | public domain | Bahamas cover not settled; needs a USGS account |

**This corrects decision 0032**, which knew one CBERS swath over the Bahamas (5 m, 2020, under cloud) and the licence CC BY-SA 3.0. There are 65 scenes of CBERS-4A and 34 of CBERS-4, now under CC BY 4.0.

**Not found, with these words in these places on 2026-12-27:**
- NOAA storm flights over the Bahamas after Dorian: all tile names of Melissa (2025), Isaias (2026) and the 2026 pre-storm flights read; Melissa is Jamaica only, the others are US coasts.
- Maxar open data: of 55 storm and disaster sets only Melissa touches the box; Vantor's 12 sets of 2026: none.
- Wyvern (all 157 open scenes): none in the box. ESA's open Copernicus contributing missions through FedEO: none.
- "orthophoto", "orthomosaic", "aerial", "BNGIS" for the Bahamas government: no open pictures. "Bahamas" with "orthomosaic", "drone imagery", "aerial photographs", "Exuma UAV", "Andros Island imagery" on Zenodo, figshare, Dryad, PANGAEA and DataCite: no picture set except WorldStrat.

## 6. Coverage of the search

A second searcher worked without seeing our notes or my list.

| Question | Topic pass | Place pass | Both | Repeat rounds | Stopped because |
|---|---|---|---|---|---|
| Which free pictures of 5 m or finer cover the Bahamas? | 11 sources (section 5 and the ranked three) | 1 more (drone mosaics on ArcGIS) | 8 of the 12 found by both searchers; the second added only the closed NASA archive | 2 | the last wordings and place names brought no new source |
| Is their detail finer than the map? | 4 sources measured, 1 by eye | about 20 spots | not done | 2 | rank order no longer changed |

## Not searched
- **Did not answer (three tries):** the French archives (geodes-portal.cnes.fr, regards.cnes.fr, theia.cnes.fr), so SPOT World Heritage (2.5 to 5 m) and VENuS (4 to 5 m) are **not settled**; ESA's own catalogue (eocat.esa.int).
- **Need an account:** the 87 unseen OrbView-3 previews and declassified film ([EarthExplorer](https://earthexplorer.usgs.gov)), Google's open SkySat pictures ([Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/SKYSAT_GEN-A_PUBLIC_ORTHO_RGB)), the reef maps of the Living Oceans Foundation (by request).
- NASA photos with 400 to 700 mm lenses (the query timed out) and frames after 2021 (none catalogued by place). The first are coarser still.
- Two open records not opened: [north-west Andros](https://doi.org/10.34770/27zb-m284) (a 5 m seabed map, CC BY 4.0) and [storm damage after Dorian](https://doi.org/10.17603/ds2-asez-6v23). Old air photos at NCAP (UK) are paid.
- Languages: English and Portuguese only.

## For sources/
- **Paid off:** INPE catalogue (data.inpe.br/bdc/stac/v1, no account, CC BY 4.0; rows as byte ranges). NASA camera files through `RequestOriginalImage.pl` (no account).
- **New, no gain over water:** ISERV bucket `nasa-iserv`. **Closed:** ESA third-party missions, NASA CSDA. **Down:** CNES hosts.

## Samples kept outside the repository
Checksums (sha256) of the camera files the photo numbers rest on: iss043e120516.nef `4f8e0359f94bc770b7d7b0405f76af3bbc5971abe061a1a0551fdc9ea287ea0b`, iss043e120517.nef `f7010500ee24a0db7e58746ec1007f6bf78e4b569dd5eab5aede003ba391d435`, iss026e005107.nef `5fd9d44b65a2ed17542774872926d3c428cc42c0bec0c695e6a719352e27e3a4`, iss026e005108.nef `ad81607d58b2a093e8aa7af7fc630bc0b7d25482b4fa1cdee24861c543f0f7b0`. CBERS-4A strips: 512 rows each, centred at -74.33 22.55, -74.28 22.66 and -74.47 24.14; the `crop` command fetches them again.
