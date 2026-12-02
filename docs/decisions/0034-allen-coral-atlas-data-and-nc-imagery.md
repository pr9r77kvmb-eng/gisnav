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

## Alternatives considered
- Keep 0022 as it is (no non-commercial imagery): then nothing sharper than 10 m exists for most of the Bahamas.
- Mix the mosaic into the Sentinel-2 layer: the share-alike and non-commercial terms would then cover that layer too.

## Consequences
- A pack that carries the mosaic layer is no longer free of restrictions: sharing it is fine, selling it or a
  product built on it is not, and derivatives of that layer carry the same licence. The GitHub release notes and
  the manifest must say so.
- Nothing is built yet; this record is the licence ruling and the requests.
