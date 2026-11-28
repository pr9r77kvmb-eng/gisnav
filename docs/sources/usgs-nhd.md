# USGS NHD / NHDPlus HR

Checked 2026-11-28.

- Endpoint: GY HUC4s from the WBD service: 1002 Missouri Headwaters, 1007 Upper Yellowstone, 1008 Big Horn, 1404 Great Divide-Upper Green, 1704 Upper Snake. Download https://prd-tnm.s3.amazonaws.com/StagedProducts/Hydrography/NHDPlusHR/Beta/GDB/NHDPLUS_H_<HUC4>_HU4_GDB.zip ; state files NHD/State/{GDB,GPKG}/NHD_H_Wyoming_State_*.zip ; REST https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer and wbd/MapServer
- Format: zipped file geodatabase per HUC4; state GPKG exists; NHDPlusHR GPKG URL returned 404
- Licence: US Government, public domain
- Key/account: no
- Size: GY five HUC4 GDBs: 160+139+331+239+305 = about 1.17 GB (HEAD Content-Length). Wyoming state GDB 452 MB, GPKG 957 MB. SF: not needed.
- Filtering: REST bbox query (service directory responds; queries not tested) or download per HUC4 and clip
- New edition: Last-Modified on the zip
- Status: verified-by-request (HEAD, WBD query). NHD has lake shapes only, no bathymetry.
