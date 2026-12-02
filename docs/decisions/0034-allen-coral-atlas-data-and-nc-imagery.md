# 0034 Allen Coral Atlas: maps and bathymetry in the packs, the Planet mosaic as a non-commercial layer (amends 0022)
Status: ACCEPTED (owner, 2026-12-02; decision 2 amended)
Date: 2026-12-02

## Context
0022 (ACCEPTED) ships only imagery whose licence allows redistribution in a shared pack and lists the Allen Coral
Atlas as "no redistribution". Checked on allencoralatlas.org/resources on 2026-12-02, with the owner signed in:
- "Allen Coral Atlas maps, bathymetry and map statistics are (c) 2018-2026 Allen Coral Atlas Partnership and Arizona
  State University Center for Global Discovery and Conservation Science and licensed CC BY 4.0";
- "The Satellite Coral Reef Mosaic is (c) 2021 Planet Labs and licensed CC BY-SA-NC 4.0".
So the maps and the bathymetry may be redistributed with attribution; the mosaic may be shared non-commercially, with
attribution, under the same licence. 0022 measured the mosaic at 4.77 m (Sentinel-2: 10 m); it covers the banks
nationally, Bimini and the Berry Islands included, where 0033 has nothing.

Owner, 2026-12-02: "Request all imagery for the Bahamas and even Florida bay and keys up to Naples so we can update
the Florida pack as well if the data is better. Yes we accept the non commercial license for these layers and amend
0022."

## Decision
1. Allen Coral Atlas maps and bathymetry (CC BY 4.0) may enter the packs, each layer with the attribution the
   package's licence guide asks for. Planned uses, each to get its own check before it ships: bathymetry as a
   cross-check of 0032 and a display-only fill where 0032 has no depths; the benthic map as a bottom-type layer and
   for the error-by-bottom-type task of 0032.
2. The Planet mosaic may enter a pack as the form 0022 already describes for non-commercial sources: its own
   optional PMTiles file, off by default, its own attribution naming Planet and CC BY-NC-SA 4.0, never blended into a
   free layer (so no pan-sharpening or mosaicking with Sentinel-2, NOAA or OrbView-3 pixels in one file). The
   manifest marks the layer's licence so a pack built without it stays free of the non-commercial term.
3. Whether the mosaic replaces or sits above imagery-s2 in the Bahamas, and whether South Florida uses it at all
   (its NAIP and NOAA aerials are far sharper), is decided after the data is seen.

## State (2026-12-02)
- Downloaded: the pre-built archive "Northern Caribbean, Florida & Bahamas" (benthic, geomorphic, reef extent
  vectors; 2,563,099,587 bytes; data/raw/allen-coral-atlas/package/).
- Requested, link to come by e-mail to the owner; sizes unknown until then (budget guard: ask over 20 GB):
  - area "Bahamas gisnav" (-80.75, 20.8, -72.6, 27.6): bathymetry (composite depth); the 2020 mosaic ("Coral Reefs
    2020 Visual V1 Mosaic") and seagrass 2023-2024;
  - area "Florida Keys to Naples gisnav" (-83.15, 24.35, -79.95, 26.35, the south-florida box): the 2020 mosaic;
    bathymetry (composite depth), for comparison with the NOAA depths the Florida pack already has.
  The site also offers the 2019 and 2018 mosaics, one per request; not requested.
- The saved areas must stay in the owner's account until the files are downloaded (the site says so).
- Arrived 2026-12-02 (owner download, moved to data/raw/allen-coral-atlas/package/, download-log.jsonl): Bahamas
  bathymetry (7,533,158,484 bytes; bathymetry_0.tif 10 m, int16 cm, 0 = no data); Florida 2020 mosaic
  (5,576,173,920 bytes); Florida bathymetry (957,189,059 bytes); Bahamas 2020 mosaic + seagrass 2023-2024
  (21,228,279,816 bytes, over the 20 GB guard, owner's yes of 2026-12-02; satellite_imagery_0.tif 21.9 GB, RGBA,
  EPSG:3857, 4.777 m, 189,909 x 173,861 px; seagrass_2023_0.tif 97 MB).
- Deleted 2026-12-02 at the owner's request, after the ruling that South Florida gets no mosaic layer: the Florida
  2020 mosaic archive (Florida-Keys-to-Naples-gisnav-20261202140720.zip). scripts/planet_mosaic_look.py
  `--region south-florida` needs it downloaded again.

## Bathymetry check (2026-12-02; `python scripts/aca_bathy_compare.py [--res 10]`, sdb/aca-compare[-10m].json)
The atlas depths come from Sentinel-2 with one global blue/green ratio model, no local calibration and no tide datum
(Methods-Bathymetry.pdf), so every ICESat-2 bin of 0032 is independent truth for them. Samples 1-10 m deep, the
atlas covers 99.7 % of them. "Ours" = the 0032 held-out prediction at the same samples.

| | samples | atlas: median error, bias, p90 abs | ours: median error, bias, p90 abs | 0032 verdict (why) |
|---|---|---|---|---|
| all 43 tiles with samples | 1,866,901 | 1.16, +0.40, 2.61 m (RMSE 1.62) | 0.23, +0.01, 0.81 m | |
| 17RPJ Bimini | 70,136 | 0.86, +0.67, 1.76 | 0.33, +0.01, 1.50 | fail (2.1 % shoal shown > 5 m) |
| 17RPH Orange Cay | 42,907 | 1.19, +1.04, 2.46 | 0.37, +0.04, 1.75 | fail (track 1376 artefact) |
| 17RQL Little Bahama Bank N | 25,285 | 1.30, -0.34, 2.70 | 0.46, -0.01, 1.37 | fail (6.9 % shoal > 5 m) |
| 17RPL Little Bahama Bank NW | 400 (too few to rank) | 1.28, +1.11, 2.74 | 1.36, +1.17, 3.43 | fail (pooled model) |
| 18RTN Nassau | 27,783 | 1.67, -1.55, 3.32 | 0.17, +0.02, 0.59 | fail (7.9 % shoal > 5 m) |
| 18RVN Cat Island | 6,248 | 1.33, +1.23, 2.41 | 0.27, +0.03, 0.73 | fail (3.7 % shoal > 5 m) |

- The atlas's RMSE of 1.62 m is inside the 1.2-1.9 m it publishes. Under the 0032 display criteria it passes in one
  tile of the 40 with enough data (18QTK; near miss 18QWK). Its bias swings from -1.55 to +1.89 m between tiles, but it
  is not only an offset (the atlas states no vertical datum, so part of the bias may be datum): with one constant per
  tile fitted on the other tracks it still fails everywhere except 18QTK (pass) and 17QQG, 18QWK (near miss). The 10 m
  sample set gives the same (atlas 1.11 m, ours 0.23 m).
- Checked by an independent agent that did not see this script (its own sampling, half-pixel shifts, rasterio
  sample() on 20,000 points): every figure above agrees; half-pixel shifts move the totals by 0.002 m at most.
- Routing gate with the atlas as the routing depth: passes in 9 tiles (it reads shallow there), none of the six above.
- Recommendation: no display fill from the atlas in 17RPJ, 17RPH, 17RQL, 17RPL, 18RTN, 18RVN, and no routing from
  it. Where our model has samples it is 3-10 times closer than the atlas, so a fill would draw depths about a metre
  off. In five of the six our median figures pass and the tile fails on the shoal rule; 17RPJ and 17RPH are inside
  ENC coverage, where no SDB is drawn anyway. What the atlas is good for: an independent opinion on suspect ICESat-2
  returns (0032, after "Error by bottom type").

## Mosaic, first look: South Florida (2026-12-02; `python scripts/planet_mosaic_look.py --region south-florida`)
The file (satellite_imagery_0.tif, 5.65 GB) is RGBA, EPSG:3857, 4.777 m pixels, which is the z15 pixel (4.3 m on the
ground at 25 N), with no overviews. It covers the whole requested box, land included.
- Coverage: all of Florida Bay, the Keys, the Gulf coast to Naples (docs/screenshots/sf-planet-mosaic-overview.jpg).
- Cloud: scattered cumulus far out in the Gulf, outside the pack's water under 20 ft.
- Seams: a grid of bright scene seams and glint stars across western Florida Bay and the Gulf west of Cape Sable,
  which is the water where the pack has only Sentinel-2 (5,182 km2, docs/imagery-coverage-sf.md).
- Against the pack at z15 (docs/screenshots/sf-z15-*-planet-vs-pack.jpg): the NAIP and NOAA aerials (1.2 m) are far
  sharper at Key Largo; at the Marquesas the aerials are sharper but hazy, the mosaic softer with more contrast in
  the channels; off Naples the mosaic is clear and a little sharper than Sentinel-2, with little bottom to show.
- Size: WebP q75 at z15, 0.3-4.6 kB per km2 over the blocks looked at (smooth water compresses well), so a layer over
  the 5,182 km2 Sentinel-2 area would be in the order of 10-30 MB (estimate, not built).
- Recommendation for South Florida: no mosaic layer. Where the pack has aerials they are sharper, and where it has
  only Sentinel-2 the mosaic gains a factor of two in pixel size but carries seam artefacts over open, turbid water.
  The Bahamas half of this look waits for the Bahamas mosaic.

## Mosaic, first look: Bahamas (2026-12-02; `python scripts/planet_mosaic_look.py --region bahamas`)
The file (satellite_imagery_0.tif, 21.9 GB) has the same grid as the Florida one: its pixels lie on the z15 tile grid
(offset under 0.001 px), so tiles are cut from it without resampling. One pixel is 4.3 m on the ground at 25.7 N.
- Coverage (docs/screenshots/bs-planet-mosaic-overview.jpg, a 1 % overview): every bank and island, land and a deep-water
  rim included, with one hole: a square on Cay Sal Bank (23.57-23.72 N, 79.63-79.80 W, 305 km2, 297 km2 of it water the
  pack's imagery covers). The overview shows purple and green specks on the banks west of Andros; at full resolution
  the densest of them (24.78 N, 78.37 W) is plain water, so they come from the overview's averaging, not the data.
- Cloud: small cumulus over deep water off the bank edges and a few haze patches on the banks. A scene seam with a glint
  star crosses the bank west of Andros.
- Sharpness (`--sharpness`, data/work/bahamas/planet-mosaic/sharpness.json): at 11 places where the pack has the 1 m
  NOAA 2019 aerials (z13 cells with at least 14 of 16 z15 tiles, Abacos and Grand Bahama; the NOAA footprint has no
  others), `blur_match` finds the Gaussian blur of the aerials whose fine detail (scales under about 30 m) best matches
  each layer's. Mosaic: median 1.0 z15 pixel (0.75-1.5); imagery-s2: median 1.75 (0.75-4.0, the 4.0 a failed match).
  The mosaic is sharper at 10 places and level at 1, never behind. Counting the z15 pixel's own blur (added in
  quadrature), Sentinel-2's total blur is 1.7 times the mosaic's: the mosaic is about 1.7 times as sharp, a little
  softer than its own 4.3 m pixel. The matches are weak (correlation 0.18-0.59): the aerials show turbid water after
  Dorian. OrbView-3 cannot serve as the reference: that layer is the Sentinel-2 picture times the pan detail (0033),
  so its 10-30 m detail is Sentinel-2's own (correlation 0.97 at Fresh Creek), and it shows 2005.
- Against the pack at z15 (docs/screenshots/bs-z15-*-planet-vs-pack.jpg):
  - Bimini: sharper than Sentinel-2 (canal, docks, seagrass patches); one small cloud over deep water.
  - Marsh Harbour, West End: clearer than the NOAA aerials, which show the turbid water after Dorian; sharper than
    Sentinel-2.
  - Great Harbour Cay (Berry Islands): darker, with less bottom contrast on the shallow bank than Sentinel-2, and thin
    red and blue streaks (single-band artefacts, a few pixels wide).
  - Fresh Creek (the creek inland), Staniard Creek: crisper shores than Sentinel-2 and ripples in the channel;
    OrbView-3 shows more bottom texture where it has pixels.
- Colour: the tone differs from the Sentinel-2 composite by tile, both ways (median offset, red/green/blue of 255:
  17RPJ -11/-7/-11, 18RTQ +18/+14/+15, 18QUM +21/+23/+24, 17RQH +25/+16/-2). On tidal flats and marsh the mosaic is
  greyer. The change of tone shows wherever the layer meets imagery-s2.

## Pilot layer imagery-planet-nc, four MGRS tiles (2026-12-02; `python scripts/planet_nc_pilot.py --tile <t>`)
Built as decision 2 asks: its own file, the mosaic's pixels only, alpha = the mosaic's alpha x the imagery-water mask
of the other Bahamas imagery layers (0021), WebP q90 with near-uniform tiles snapped (0024 d), z15 cut from the file,
z14 and z13 by 2 x 2 means. data/work/bahamas/planet-nc-pilot/ (report-<tile>.json; not in any pack). 17RPJ is the
priority tile asked for; 18RTQ (Abacos), 18QUM (Exumas) and 17RQH (west Andros, with the seam) were added after an
independent review called one tile too few for a national size.

| tile | imagery water km2 | z15 q90 MB | kB per km2: z15 q90 / z13-15 q90 / z15 q75 | bright / dark share | blocks over 1 % bright |
|---|---|---|---|---|---|
| 17RPJ Bimini | 3,428 | 12.6 | 3.6 / 5.0 / 1.2 | 0.31 % / 0.46 % | 24 of 208 |
| 18RTQ Abacos | 6,850 | 26.3 | 3.8 / 5.5 / 1.5 | 1.03 % / 2.50 % | 129 of 446 |
| 18QUM Exumas | 6,233 | 22.9 | 3.7 / 5.2 / 1.3 | 1.17 % / 1.32 % | 96 of 371 |
| 17RQH west Andros | 9,707 | 24.4 | 2.5 / 3.3 / 0.8 | 1.07 % / 0.73 % | 144 of 585 |

Bright, dark and the colour offsets were measured again on 2026-12-02 after a fix to the Sentinel-2 reader
(0036, "Found on the way"); the first run read the neighbouring tile's median in MGRS overlap strips.

The mosaic covers all the imagery water of the four tiles (km2 imaged within 0.5 % of the mask's area; the difference
is tile-area against equal-area arithmetic). Bright and dark: water pixels more than 40 of 255 above or below the
composite after the block's median difference, on a 19 m grid. They count disagreement, not cloud: they catch cloud,
shadow and seams in either picture and differences of tone, and miss thin haze and streaks a few pixels wide. The
worst blocks (docs/screenshots/bs-z14-<tile>-planet-{bright,dark}-blocks.jpg, Sentinel-2 left, mosaic right):
- 17RPJ: small cumulus in the mosaic over deep water off the bank edge (16 % of that block) and a larger cumulus
  group at 26.00 N, 79.01 W; tone on bright sand.
- 18RTQ, 18QUM, 17RQH: differences of tone on tidal flats, marsh and inland ponds (the mosaic greyer, the composite
  yellower), the composite's deep water darker, and a few small clouds in the mosaic. No large defect.

National size, scaled from the four tiles (26,331 km2 imaged) over the 119,223 km2 of imagery water: z15 only q90 about
390 MB (300-450 MB at the tiles' extremes); z14-15 q90 about 510 MB; z13-15 q90 about 540 MB; z15 only q75 about
140 MB. For scale: the whole pack is 1,279 MB, imagery-s2 152 MB.

## Recommendation (Bahamas mosaic)
- Ship imagery-planet-nc as decision 2 describes: one optional file, off by default, z15 only (where imagery-noaa and
  imagery-orbview3 start; imagery-s2 stops at z14 and is overzoomed above it), drawn above imagery-s2 and below
  imagery-noaa and imagery-orbview3, nationally except the Cay Sal hole.
- Do not let it replace imagery-s2: it is about 1.7 times as sharp, but its tone changes from tile to tile and on the
  flats, and it has small clouds, seams and colour streaks that the median composite does not have. With both, the
  owner can switch.
- Quality: q90 as the other layers (about 390 MB) or q75 (about 140 MB); the owner chooses.
- Withdrawn: "imagery-s2 has a cloud and shadow at 25.20-25.24 N, 78.97-79.01 W". The cloud is in the neighbouring
  tile's median, which the measuring code read by mistake (0036); imagery-s2 is clean there.
- Superseded by 0036 (accepted by the owner, 2026-12-02): the composite layer has the mosaic's sharpness without its
  tone jumps, clouds and seams; imagery-planet-nc is not built.

## Owner ruling (2026-12-02): decision 2 amended
Owner: "Option A ... Change rule 0034 to allow for use of planet in this way and run the pilot." Decision 2 now also
allows the mosaic inside one composite imagery layer (0036): Sentinel-2 gives the colour and brightness everywhere,
and the mosaic gives only detail finer than about 10 m where no sharper clean source has it. That layer carries the
mosaic's licence (CC BY-NC-SA 4.0), its own attribution naming every source, and the non-commercial mark in the
manifest; it stays an optional file. The free layers (imagery-s2, imagery-noaa, imagery-orbview3) are unchanged and
keep no non-commercial term.

## Owner ruling (2026-12-02): the rest accepted as recommended
- Decision 1 accepted: Allen Coral Atlas maps and bathymetry (CC BY 4.0) may enter the packs with attribution, each
  use after its own check (the benthic map: 0035).
- Bathymetry: no display fill and no routing from the atlas depths anywhere; they serve only as an independent
  opinion on suspect ICESat-2 returns (0032).
- Decision 3: South Florida gets no mosaic layer; for the Bahamas the question is settled by 0036 (the composite).

## Alternatives considered
- Keep 0022 as it is (no non-commercial imagery): then nothing sharper than 10 m exists for most of the Bahamas.
- Mix the mosaic into the Sentinel-2 layer: the share-alike and non-commercial terms would then cover that layer too.

## Consequences
- A pack that carries the mosaic layer is no longer free of restrictions: sharing it is fine, selling it or a
  product built on it is not, and derivatives of that layer carry the same licence. The GitHub release notes and
  the manifest must say so.
- Nothing is in a pack yet; the only builds are the four pilot files in data/work/bahamas/planet-nc-pilot.
