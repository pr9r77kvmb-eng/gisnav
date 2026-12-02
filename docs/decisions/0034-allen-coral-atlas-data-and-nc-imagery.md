# 0034 Allen Coral Atlas: maps and bathymetry in the packs, the Planet mosaic as a non-commercial layer (amends 0022)
Status: PROPOSED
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

## Alternatives considered
- Keep 0022 as it is (no non-commercial imagery): then nothing sharper than 10 m exists for most of the Bahamas.
- Mix the mosaic into the Sentinel-2 layer: the share-alike and non-commercial terms would then cover that layer too.

## Consequences
- A pack that carries the mosaic layer is no longer free of restrictions: sharing it is fine, selling it or a
  product built on it is not, and derivatives of that layer carry the same licence. The GitHub release notes and
  the manifest must say so.
- Nothing is built yet; this record is the licence ruling and the requests.
