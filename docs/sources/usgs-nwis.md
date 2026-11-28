# USGS stream gauges (NWIS / Water Data API)

Checked 2026-11-28.

- Endpoint: legacy https://waterservices.usgs.gov/nwis/site/?format=rdb&bBox=W,S,E,N&siteType=ST,LK,...&siteStatus=active&hasDataTypeCd=iv ; new https://api.waterdata.usgs.gov/ogcapi/v0/collections/monitoring-locations/items?bbox=...&f=json
- Format: RDB text or GeoJSON
- Licence: US Government, public domain
- Key/account: no (both answered without a key; the new API may rate-limit anonymous use)
- Coverage: active sites with instantaneous values, types ST/LK/ES/OC/ST-CA/ST-DCH/ST-TS: GY 55, SF 108
- Size: tiny
- Filtering: yes: bBox
- New edition: re-query; legacy service is being migrated to the Water Data API
- Status: verified-by-request
