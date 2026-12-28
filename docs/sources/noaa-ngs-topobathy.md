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

Added 2026-12-28 (pg-run #1221, all read by request; void cells are real holes in each):
- `dem/NGS_FL_Topobathy_PostIrma_MiamiToMarquesas_2019_9060/`: Miami to the Marquesas, flown 2018-11 to 2019-03, 1 m, 300 tiles, 13.6 GB,
  NAVD88 (geoid12b), overviews to 1:32. Covers the Keys side of Florida Bay, not the inner bay. Submerged check points: 0.15 m at 95 %.
- `dem/NGS_Everglades_Topobathy_2024_14654/`: Ten Thousand Islands to Cape Sable, 2024, 1 m, 72 tiles, 1.2 GB, NAVD88 (geoid18).
- `dem/NGS_FL_Miami_DEM_Void_2017_8728/`: Miami, 2017, 15 tiles, 0.6 GB.
- NAVD88 to MLLW: NOAA VDatum web service (vdatum.noaa.gov/vdatumweb/api/convert), no account.
- Use: independent check of the South Florida satellite depths only (docs/research/2026-12-28-sf-satellite-depths-check.md).
