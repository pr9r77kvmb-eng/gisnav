# AIS vessel transit counts 2023 (marinecadastre-ais)

Checked 2026-12-03; three region windows read from the COG by HTTP range (no full download).

- Endpoint: https://ocmgeodatastor1.blob.core.windows.net/marinecadastre/ais/aistransit/ais-transit-count-2023.tif
  (COG, LZW, 446,366,823 B, EPSG:3857, 100 m cells, 126318 x 51892; Last-Modified 2026-04-16)
- Saved: data/raw/marinecadastre-ais-transits/<region>-ais-transit-count-2023.tif (13 MB total; nearest, no
  resampling of values)
- Licence: NOAA Office for Coastal Management / BOEM (MarineCadastre.gov), US Government work; the record's use
  constraint reads "For coastal and ocean planning"; no open licence named in the record read. The 2022 product is
  listed CC0 on data.gov (search result only). Treat as public domain, unverified.
- Attribution: "Vessel traffic: MarineCadastre.gov AIS Vessel Transit Counts 2023 (NOAA OCM, BOEM; USCG NAIS)"
- Coverage: US waters and some way beyond. Non-zero cells: south-florida 3.66 M, salish-cascades 3.11 M. Bahamas
  windows (2023 transits, max / median of non-zero): Nassau harbour 905 cells non-zero, max 95; Great Bahama Bank
  west (Bimini - Nassau, 79.2-78.0 W) 99,134 cells, max 23; Sea of Abaco 14,284 cells, max 16; Exumas
  Highborne - Staniel 2,447 cells, max 4; Inagua 20 cells; Calabash Cay (Andros) 0.
- Class B (recreational) AIS: inclusion not stated in the record read; tracks built with 1 nm / 30 min filters.
- Accuracy: "Untested"; maintenance "None Planned" (per record).
- Status: verified-by-request (windows read, counts above). Not verified: licence text on the hub page; Class B.
