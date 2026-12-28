# BLM Ground Transportation Linear Features (public display)

Checked 2026-12-28.

- Endpoint: https://gis.blm.gov/arcgis/rest/services/transportation/BLM_Natl_GTLF_Public_Display/MapServer
- Format: ArcGIS MapServer. Used: layer 0 (roads open), 1 (roads with a limit), 2 (motor trails), 7 (all trails for the public; 2 to 5 are parts of it)
- Licence: US Government, public domain
- Key/account: no
- What it holds: the routes a BLM office manages for the public after its travel plan. A road it lacks is not known, never "closed"
- Fields used: `PLAN_ALLOW_MODE_TRNSPRT` (who may use it), `PLAN_OHV_ROUTE_DSGNTN` (Open, Limited, Closed), `OHV_ROUTE_DSGNTN_LIM` and
  `OHV_DSGNTN_LIM_EXPLAIN` (which limit), `PLAN_ACCESS_RSTRCT`, `PLAN_MODE_TRNSPRT`, `ROUTE_PRMRY_NM`. How they become answers: `landuse.blm_answers`
- Counts in the box: Canyon Country 24,101 open roads (17,445 km), 440 limited, 344 trails; Sierra-Tahoe 426, 69 and 85. Nothing in Wyoming, Washington, Florida
- Traps: the layers 3 to 7 lack the field `Original_GlobalID` and answer a query that names it with error 400; California writes its words in capitals and
  mostly "UNKNOWN"
- Filtering: yes: envelope, object ids
- New edition: none stated; the service gives no edit date, so the card shows the day of the query
- Status: verified-by-request
