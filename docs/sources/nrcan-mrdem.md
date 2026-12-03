# NRCan Medium Resolution DEM (MRDEM) and HRDEM

Checked 2026-12-03 (Phase 5, decision 0040), documentation only.

- MRDEM 30 m (replaces CDEM, which is no longer supported): https://open.canada.ca/data/en/dataset/18752265-bda3-498c-a4ba-9dfe68cb98da
- HRDEM mosaic 1 m / 2 m (lidar DTM, only where flown): STAC https://datacube.services.geo.ca/stac/api/search,
  collections hrdem-mosaic-1m and hrdem-mosaic-2m; https://open.canada.ca/data/dataset/0fe65119-e96e-4a57-8bfe-9d9245fba06b
- Licence: Open Government Licence - Canada 2.0, attribution only: "Contains information licensed under the Open
  Government Licence - Canada".
- Key/account: no.
- Use: terrain for the Canadian land in the salish-cascades box (southern Vancouver Island, Gulf Islands south of
  49 N) if the 3DEP 1/3" tiles do not cover it (checked in the pilot). Whether MRDEM is a COG that windowed reads
  can use, and HRDEM coverage of Victoria and the Gulf Islands, are unverified.
- Status: D.
