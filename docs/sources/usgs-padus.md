# USGS PAD-US (protected areas)

Checked 2026-11-28.

- Endpoint: Version 4.1 (per search results). REST https://edits.nationalmap.gov/arcgis/rest/services/PAD-US/PAD_US_4_1/MapServer/0 (PADUS4_1Fee); older 3.0-based services under https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/ (Manager_Name_PADUS etc.). Download page https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download
- Format: ArcGIS MapServer; downloads national or per state as zipped geodatabase and KMZ (GPKG not confirmed)
- Licence: US Government, public domain
- Key/account: no
- Coverage: 4.1 Fee layer: 1540 features in the GY bbox. Manager_Name_PADUS (3.0): GY 1584, SF 2436.
- Size: per-state download sizes unverified (download page 403 and ScienceBase Cloudflare challenge for scripts)
- Filtering: yes: envelope query on the 4.1 service (max 2000)
- New edition: version in the service name (PAD_US_4_1) and USGS data-history page
- Status: partial: 4.1 layer 0 verified; other layers and download sizes unverified
- "OA, open access" is no rule: it also stands on state trust land and tribal land. Both have an access value of their own since decision 0065 (`ST`, `TR`).
