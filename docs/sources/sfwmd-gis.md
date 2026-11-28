# SFWMD GIS (canals, structures, locks)

Checked 2026-11-28.

- Endpoint: https://geoweb.sfwmd.gov/agsext1/rest/services/WaterManagementSystem/All_Structures/FeatureServer and .../Canals/FeatureServer
- Format: ArcGIS FeatureServer; max record 2000 (structures), 30000 (canals)
- Licence: not stated on the service; unverified
- Key/account: no
- SF bbox counts: structures: primary 199, secondary 218, all active 417, inactive 61, water control district/other 249, Miami-Dade culverts 10133; canals: primary/secondary 3319, all canals/streams 44639. Locks are a structure type (lock, weir, spillway, pump, culvert per service text); lock-only count not checked.
- Size: not measured; canals likely several MB GeoJSON (estimated)
- Filtering: yes: envelope and where
- New edition: none checked
- Status: verified-by-request (counts). gis.sfwmd.gov and geoport.sfwmd.gov did not resolve; geoweb.sfwmd.gov works.
