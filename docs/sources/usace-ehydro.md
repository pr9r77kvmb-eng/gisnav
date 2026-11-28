# USACE eHydro survey footprints

Checked 2026-11-28.

- Endpoint: https://services7.arcgis.com/n1YM8pTrFmm7L4hs/arcgis/rest/services/eHydro_Survey_Data/FeatureServer/0 (layer SurveyJob, polygons, WGS84)
- Format: ArcGIS FeatureServer; exports csv/shapefile/geoPackage/geojson enabled; maxRecordCount 2000
- Licence: US Government (USACE), public; no restriction found
- Key/account: no
- Coverage: 608 survey-job footprints intersect the SF box (returnCountOnly). The layer holds footprints and metadata; the channel XYZ/bathymetry files are linked from attributes (links not followed).
- Size: not measured
- Filtering: yes: geometry envelope + where (surveytype, dates)
- New edition: fields dateuploaded, surveydatestart/end; query max(dateuploaded)
- Status: verified-by-request (count and field list); survey file links unverified
