# Copernicus Sentinel-2 L2A (Earth Search COGs)

Checked and built 2026-11-30 (decision 0019, last-resort fill).

- Endpoint: STAC https://earth-search.aws.element84.com/v1/search, collection sentinel-2-l2a; assets `visual`
  (TCI.tif) and `scl` (SCL.tif) on https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/...
- Format: COG. TCI 10980 x 10980 px, 10 m, uint8 RGB, pixel-interleaved, 1024 px blocks, nodata 0, about 161 MB per
  tile-scene (124 MB of it full resolution). SCL 5490 x 5490 px, 20 m, 512 px blocks, under 1 MB.
- Licence: EC "Legal notice on the use of Copernicus Sentinel Data and Service Information" (EU Regulation
  1159/2013, arts. 7-8; read 2026-11-30 from https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice):
  free, full and open; reproduction, distribution, communication to the public, adaptation and combination allowed.
  Required notice for modified data: "Contains modified Copernicus Sentinel data [Year]".
- Key/account: no.
- Filtering: STAC bbox + datetime + eo:cloud_cover; read cost from the TIFF block table (BLOCK_SIZE_x_y) before any
  pixel read; only blocks touching the mask are read.
- Use: SF layer imagery-shallow-s2 (gisnav.imagery.s2): 515 scenes under 3 % cloud 2024-01-01 to 2026-11-30, 50
  chosen (5 per MGRS tile, 10 tiles), 0.86 GB read, 5,170 km2 imaged, 3.5 MB at z10-z14.
- New edition: rerun with a later end date (delete data/work/south-florida/imagery/s2-scenes-*.json and s2-plan-*.json).
- Status: V.
