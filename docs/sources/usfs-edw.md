# USFS Enterprise Data Warehouse

Checked 2026-11-28.

- Endpoint: https://apps.fs.usda.gov/arcx/rest/services/EDW/ (145 MapServers); bulk https://data.fs.usda.gov/geodata/edw/datasets.php
- Format: ArcGIS MapServer (json/geojson/pbf, maxRecordCount 2000, resultOffset paging); bulk zips
- Licence: US Government, public domain
- Key/account: no
- GY bbox counts: EDW_TrailNFSPublish_01/0 trails 2011; EDW_MVUM_02 roads 1710 (layer 1) and trails 181 (layer 2); EDW_RoadBasic_01/0 roads 1913; EDW_RecInfraRecreationSites_02/0 sites 1421 (CAMPING AREA 715, TRAILHEAD 246, CAMPGROUND 91, DAY USE 81, BOATING 32, FISHING 29); EDW_Wilderness_02/0 wilderness 11; EDW_RecreationOpportunities_01 325. Not applicable to SF.
- Size: not measured; likely tens of MB as GeoJSON (estimated from counts)
- Filtering: yes: envelope query, where on site_type
- New edition: no edition field in REST; bulk page shows last-updated; re-pull at build
- Status: verified-by-request (returnCountOnly). CAMPING AREA likely includes dispersed sites; confirm attributes before labelling.
