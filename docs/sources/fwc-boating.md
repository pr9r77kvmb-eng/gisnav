# FWC manatee zones, boating safety zones, boat ramps

Checked 2026-11-28.

- Endpoint: https://gis.myfwc.com/hosting/rest/services/Open_Data/State_Manatee_Protection_Zones_in_Florida/MapServer/9 ; .../Open_Data/State_Boating_Safety_Zones_Florida/MapServer/10 ; .../Open_Data/Marinas_Florida
- Format: ArcGIS MapServer (json/geojson, max 2000)
- Licence: FWC metadata: unrestricted; Florida Administrative Code 68C-22 prevails over the data
- Key/account: no
- SF bbox counts: manatee protection zones 128; boating safety (restricted) zones 35; Marinas_Florida exists (count not checked)
- Boat ramps: not found: no ramp layer among the 128 Open_Data services (searched ramp/launch/boat/access). Alternatives: OSM leisure=slipway (273 in the SF box, Overpass count), BLM/USFS boating sites in GY. The atoll.floridamarine.org OpenData_Boating path from a search result failed.
- Size: small
- Filtering: yes: envelope
- New edition: none checked
- Correction (2026-11-28, workstream D2): FWC boat ramps DO exist: gis.myfwc.com FWC_Florida_Boat_Ramp_Inventory MapServer layer 4, 259 ramps in the SF box, keyless. Used by the inland layer.
- Status: verified-by-request for zones and ramps
