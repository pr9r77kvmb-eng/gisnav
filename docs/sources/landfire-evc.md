# LANDFIRE Existing Vegetation Cover (EVC)

Checked 2026-12-01.

- Endpoint: keyless ArcGIS image services, https://lfps.usgs.gov/arcgis/rest/services/Landfire_LF2025/LF2025_EVC_CONUS/ImageServer
  (also LF2024, LF2023 ... folders; EVT, EVH and fuels layers alongside). exportImage with bbox and imageSR 5070,
  nearest neighbour, S16 GeoTIFF. maxImageWidth/Height 100,000; the pipeline asks for 4096 px chunks. The bulk zip
  path tried (landfire.gov/data-downloads/US_250/LF2024_EVT_250_CONUS.zip) returned 404; not needed.
- Format: thematic raster, 30 m, EPSG:5070, on the NLCD/TCC grid (service extent and the exported transform are
  multiples of 30 m from the NLCD origin; checked on the Moab box). Codes (service legend): 11 open water, 12 snow/ice,
  13-32 developed, barren and agricultural classes, 100 sparse vegetation canopy, 110-199 tree lifeform with
  cover = code - 100 %, 210-299 shrub lifeform with cover = code - 200 %, 310-399 herb lifeform.
- Licence: LANDFIRE is a US federal program (USGS, USDA Forest Service, DOI); data treated as US public domain. The
  licence wording itself was not found (landfire.gov/data/faq returned 404); unverified.
- Key/account: no.
- Size: an export of a region window is about 2 bytes per 30 m pixel before compression (greater-yellowstone about
  0.1 GB); cached per window in data/raw/landfire-evc/ and logged in data/work/download-log.jsonl.
- Edition: LF 2025 Update (vegetation current to 2025 disturbances; CONUS released 2026 per landfire.gov/data).
- Used for: dense shrubland (shrub lifeform, cover >= 30 %) and water/ice exclusion; decision 0030.
- Status: verified-by-request (exports on the pilot boxes).
