# NOAA NGS topobathy DEMs (Digital Coast on AWS)

Checked 2026-11-28.

- Endpoint: https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/FL_DryTortugas_NGS_DEM_2015_6212/ ; other FL prefixes via ?list-type=2&prefix=dem/FL (Miami_Dade 2015/2018/2021, Martin County, etc.)
- Format: BigTIFF GeoTIFF, tiled 512, deflate; STAC collection/items, VRT, metadata XML; NAVD88 (g12b)
- Licence: NOAA; STAC licence field NLPL (unclear, likely no restriction)
- Key/account: no
- Coverage: Dry Tortugas 2015 NGS topobathy lidar: bbox -82.975,24.549 to -82.759,24.739; one 193 MB tile. Resolution not read (unverified).
- Size: 193 MB (HEAD)
- Filtering: per file; windowed read (tiled)
- New edition: dataset id suffix and STAC created date
- Status: verified-by-request

For the Keys proper, the best topobathy found is USGS 3DEP 1 m FL_TopobathyFLKeysNOAA_2019_D20 (see usgs-3dep) and CUDEM 1/9 arc-second (ncei-cudem).
