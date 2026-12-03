# ENC Direct Coastal Maintained Channels (noaa-encdirect-channels)

Checked and downloaded 2026-12-03.

- Endpoint: https://encdirect.noaa.gov/arcgis/rest/services/NavigationChartData/MarineTransportation/FeatureServer/1
- Format: polygons, GeoJSON: data/raw/noaa-encdirect-channels/<region>-coastal-maintained-channels.geojson (876 KB)
- Licence: US Government work, public domain (copyright field names USACE; no licence field)
- Attribution: "Chart data: NOAA Office of Coast Survey ENC; USACE"
- Counts: south-florida 304, salish-cascades 184.
- Attributes: OBJNAM, THEMELAYER (e.g. Dredged Area), DRVAL1 (m), QUASOU, SORDAT, DSNM (source ENC cell),
  DATATYPE (e.g. USACE Dredge Surveys).
- Use: the same DRGARE/FAIRWY polygons the ENC cells already give the pipeline (marine-full.gpkg), pre-merged with a
  source date. Kept as a cross-check; the cells stay the primary source.
- Status: verified-by-request.
