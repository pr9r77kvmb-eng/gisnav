# NOAA NGS 2019 Florida Keys 4-band mosaic (InPort 63292)

Checked 2026-11-29 (tile index, one gdalinfo per set); built 2026-11-30 (decision 0019).

- Endpoint: tile index data/raw/noaa-gapfill/ti9213/tileindex_FLKeys_2019.shp; tiles
  https://coastalimagery.blob.core.windows.net/digitalcoast/FLKeys_2019_9213/<tile>_orthomosaic.tif
- Format: COG, 4-band, 0.3 m, DEFLATE, 512 px blocks, full overviews. No declared nodata: black (0, 0, 0) is no data.
- Dates: flown January-May 2019.
- Licence: metadata states "Access Constraints: None" and no licence; US federal work, read as public domain
  (17 U.S.C. 105). Owner accepted 2026-11-30 with the citation: "National Geodetic Survey, 2019 NOAA NGS
  Ortho-rectified 4-band Mosaic of Florida Keys: Miami to Key West, FL, InPort item 63292".
- Key/account: no (public blob).
- Use: SF layer imagery-shallow-noaa2019, read at overview 1 (1.2 m) for z17, only where NAIP 2025 and NAIP 2021 have
  no pixels. 1,871 z15 blocks, 1,533.6 km2 imaged.
- Status: V.
