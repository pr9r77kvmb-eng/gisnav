# USFS / NLCD Tree Canopy Cover (TCC)

Checked 2026-12-01.

- Endpoint: https://data.fs.usda.gov/geodata/rastergateway/treecanopycover/ ; CONUS file used:
  docs/v2025-6/nlcd_tcc_conus_2025_v2025-6_wgs84.zip (NLCD product of the v2025.6 suite, year 2025). Annual files
  1985-2025 exist under the same path. MRLC also serves older TCC (v2021-4, 2011-2021) by WCS
  (https://www.mrlc.gov/geoserver/ows, coverage mrlc_download__nlcd_tcc_conus_<year>_v2021-4), tested on the pilot box.
- Format: one GeoTIFF stored (uncompressed) in the zip, read in place with /vsizip/. 154,180 x 97,279 px, 30 m,
  Albers equal-area on a WGS 84 datum, same 30 m grid as NLCD and LANDFIRE (origin offsets are multiples of 30 m).
  Byte, percent canopy 0-100, NoData 255, internal overviews. Water and non-tree cropland are masked in this NLCD
  product (the Science product is not masked).
- Licence: public domain. Zip metadata: "complete, current and consistent public domain tree canopy cover
  information"; "can be used without additional permissions or fees". Requested citation: USDA Forest Service. 2026.
  USFS NLCD Percent Tree Canopy CONUS v2025-6. Salt Lake City, UT.
- Key/account: no.
- Size: 3,598,621,213 bytes (HEAD Content-Length, Last-Modified 2026-04-30). Downloaded 2026-12-01 at about
  5 MB/s, cached in data/raw/usfs-tcc/.
- Edition: v2025.6, year 2025, metadata pubDate 2026-04-01.
- Used for: woodland (canopy >= 20 %, the US Topo woodland rule) and closed woodland (>= 50 %); decision 0030.
- Status: verified-by-download. Not verified: canopy accuracy in pinyon-juniper (on the Moab pilot box TCC put the
  median of LANDFIRE tree-lifeform pixels at 14 % canopy).
