# NAIP imagery (Planetary Computer STAC)

Checked 2026-11-28.

- Endpoint: STAC https://planetarycomputer.microsoft.com/api/stac/v1/search (collection naip); blobs https://naipeuwest.blob.core.windows.net/naip/v002/<st>/<year>/...; token https://planetarycomputer.microsoft.com/api/sas/v1/token/naip
- Format: GeoTIFF 4-band: 0.3 m FL 2025, 0.6 m WY 2024 (from item paths)
- Licence: NAIP, public domain (USDA FSA)
- Key/account: no. STAC search needed no key; the SAS token endpoint returned a 24 h token anonymously; an unsigned HEAD of one WY blob also returned 200.
- Coverage: biscayne-bay latest 2025-11-17 (also 2023, 2022); teton-jackson latest 2024-08-01 (also 2022). Statewide latest year not queried.
- Size: about 400 MB per quarter-quad item (HEAD 401 MB for the WY item); sub-boxes need many items; use windowed reads
- Filtering: STAC bbox/datetime search; windowed reads (COG status not confirmed)
- New edition: item datetime and id suffix
- Status: verified-by-request. USGS alternative not checked.
