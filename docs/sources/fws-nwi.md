# USFWS National Wetlands Inventory (NWI)

Checked 2026-12-01.

- Endpoint: state downloads https://documentst.ecosphere.fws.gov/wetlands/data/State-Downloads/<ST>_geodatabase_wetlands.zip
  (also <ST>_geopackage_wetlands.zip; the shapefile zips returned 403). Keyless REST:
  https://fwspublicservices.wim.usgs.gov/wetlandsmapservice/rest/services/Wetlands/MapServer/0 (maxRecordCount 500;
  5,928 polygons in the Tetons pilot box), not used.
- Format: file geodatabase, layers <ST>_Wetlands (ATTRIBUTE = Cowardin code, WETLAND_TYPE, ACRES, NWI_ID) and
  <ST>_Riparian (not used), EPSG:5070-equivalent Albers. Read in place with /vsizip/ and a bbox filter.
- Licence: US federal government work (USFWS), treated as public domain. The download page links a disclaimer and
  "Data Limitations, Exclusions, and Precautions"; no licence wording was read; unverified.
- Key/account: no.
- Size (geodatabase zips, HEAD Content-Length, Last-Modified): WY 1,064 MB (2026-10-01), ID 600 MB (2026-10-01),
  MT 1,476 MB (2026-10-01), UT 630 MB (2026-10-01), AZ 583 MB (2026-10-09), CA 1,041 MB (2026-10-09), NV 772 MB
  (2026-10-09), FL 739 MB (2026-10-01). GeoPackage zips are about twice as large.
- Edition: the state file's Last-Modified date (kept next to the cached zip as <file>.edition); the inventory itself
  mixes mapping years (project metadata layer, not read).
- Used for: marsh (emergent), wooded marsh (palustrine forested and scrub-shrub), mangrove (estuarine forested and
  scrub-shrub), submerged flag from the water regime; decision 0030.
- Status: verified-by-download (WY, ID, MT, UT, AZ, FL at 2026-12-01).
