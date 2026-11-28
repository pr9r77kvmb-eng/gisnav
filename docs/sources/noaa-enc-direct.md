# NOAA ENC Direct to GIS (reference only)

Checked 2026-11-28.

- Endpoint: https://encdirect.noaa.gov/arcgis/rest/services (folders incl. encdirect, MCS, NavigationChartData); https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/ENCOnline/MapServer
- Format: ArcGIS REST MapServer (rendered S-57) and WMS
- Licence: US Government, public domain
- Key/account: no
- Size: n/a (online service, not a bulk source)
- Filtering: REST bbox query possible but generalised and per scale; use the S-57 cells for the pack
- New edition: not applicable; use ENCProdCat.xml
- Status: partial: encdirect root directory returned HTTP 200 (version 10.91). ENCOnline MapServer description says it holds only a placeholder point layer (no ENC data). Folders not queried individually.
