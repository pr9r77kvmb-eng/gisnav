# BIA Land Area Representation (reservations)

Checked 2026-12-27.

- Endpoint: https://biamaps.geoplatform.gov/server/rest/services/DivLTR/BIA_AIAN_National_LAR/MapServer/0 (see `config/land.yaml`, `bia-lar/reservations`)
- Format: ArcGIS MapServer (GeoJSON)
- Licence: US Government, public domain
- Key/account: no
- Used for: outline and name of reservations, `protected` + `boundaries` (decision 0065). Greater Yellowstone: 1 (Wind River).
- Limits: the outline is a cartographic picture, not a legal boundary. Inside it some land is private or state; the map does not tell which.
