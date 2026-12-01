# Annual NLCD land cover (USGS / MRLC)

Checked 2026-12-01. Downloaded and tested; not used in the packs (decision 0030: LANDFIRE EVC replaced it).

- Endpoint: bundle https://www.mrlc.gov/downloads/sciweb1/shared/mrlc/data-bundles/Annual_NLCD_LndCov_2024_CU_C1V1.zip ;
  keyless WCS https://www.mrlc.gov/geoserver/ows and /geoserver/mrlc_download/wcs (2.0.1 GetCoverage with Lat/Long
  subsets worked on the pilot box; the 2024 annual land cover is coverage
  mrlc_display__Annual_NLCD_LndCov_2024_CU_C1V1-wmstest). The S3 paths tried returned 403.
- Format: GeoTIFF (deflate, tiled 512, overviews) inside a zip (deflated), 160,000 x 105,000 px, 30 m, EPSG:5070.
  Classes 11-95 (NLCD legend), NoData 250.
- Licence: US public domain (USGS).
- Key/account: no.
- Size: 1,442,142,769 bytes (Last-Modified 2025-06-11); extracted tif 1,458 MB. The download was deleted on
  2026-12-01 (owner); fetch it again if a later phase needs it.
- Edition: Annual NLCD Collection 1 version 1, year 2024.
- Why not used: class 52 Shrub/Scrub covered 94 % of the Moab pilot box (sparse desert shrub), which classic quads
  leave white; it has no cover threshold. LANDFIRE EVC gives shrub cover in percent on the same grid.
- Status: verified-by-download.
