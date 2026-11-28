# NOAA BlueTopo (2/4/8/16 m bathymetry)

Checked 2026-11-28.

- Endpoint: https://noaa-ocs-nationalbathymetry-pds.s3.amazonaws.com/BlueTopo/<tile>/ ; scheme .../BlueTopo/_BlueTopo_Tile_Scheme/BlueTopo_Tile_Scheme_20261127_165118.gpkg (6.7 MB, downloaded and read)
- Format: tiled, deflate GeoTIFF (512 px tiles) plus RAT file; scheme is GeoPackage with rtree, fields tile, GeoTIFF_Link, RAT_Link, Delivered_Date, Resolution, UTM, SHA256. COG overviews not checked (no GDAL installed).
- Licence: NOAA, public domain
- Key/account: no (anonymous S3)
- Coverage: SF box: 427 scheme tiles (372 at 4 m, 45 at 8 m, 2 at 16 m, 8 without resolution). Dry Tortugas box 21 tiles, Key West box 21, biscayne-bay 37 (35 at 4 m). Keys and Dry Tortugas are covered.
- Size: SF: 419 tiles with links total 3.39 GB, largest 51 MB (HEAD Content-Length of each link). GY: none.
- Filtering: per-tile download chosen by bbox from the scheme; windowed reads only if tiles are COG (tiled, unconfirmed)
- New edition: scheme filename carries a timestamp; per-tile Delivered_Date and SHA256; link filename embeds the delivery date
- Status: verified-by-request (scheme, counts, sizes, TIFF header)

Vertical datum is chart datum (MLLW) per BlueTopo docs (doc-only); CUDEM is NAVD88. Check before merging.
