# USGS 3DEP DEMs (1/3 arc-second, 1 m)

Checked 2026-11-28.

- Endpoint: TNM Access API https://tnmaccess.nationalmap.gov/api/v1/products?datasets=...&bbox=W,S,E,N ; S3 https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/n44w111/USGS_13_n44w111.tif ; 1 m: .../Elevation/1m/Projects/<project>/TIFF/
- Format: GeoTIFF, tiled 512, deflate, float32; 1/3 arc-sec = 1x1 degree tiles (n44w111 HEAD 200, 415 MB); 1 m = per-project tiles
- Licence: US Government, public domain
- Key/account: no
- 1/3 arc-sec: SF: 8 tiles, 1.56 GB (TNM sizeInBytes). GY: 12 tiles, 4.85 GB. Newest dates: n26w081 2026-02-25, n44w111 2025-01-23.
- 1 m DEM: SF box: 399 tiles, 94 GB over 13 projects (overlaps double count), including FL_TopobathyFLKeysNOAA_2019_D20: 59 tiles, 2.3 GB, 1 m topobathy of the Keys, published 2022-04. biscayne-bay: 39 tiles, 7.4 GB (FL_MiamiDade_D23 2025-12, Everglades_NP 2026-02). GY: 771 tiles, 146 GB (WY_YellowstoneNP_2020_D20, WY_GrandTetonNP_D22 2025-01, WY_North_Converse_2020_D20, MT_Statewide). teton-jackson: 62 tiles, 10.5 GB.
- Point clouds: exist (SF 24,887 products; GY 86,804); not needed
- Filtering: API bbox returns tile URLs; per-tile download or COG range reads
- New edition: API publicationDate / lastUpdated per tile; 'current' folder files are replaced in place
- Status: verified-by-request (API counts, HEAD, TIFF tag check). 1 m full-region is too large: sub-boxes only.
