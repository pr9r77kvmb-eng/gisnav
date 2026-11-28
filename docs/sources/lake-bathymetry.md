# Lake bathymetry for Greater Yellowstone

Checked 2026-11-28.

- Yellowstone Lake: USGS SIM 2973 (Morgan et al. 2007), multibeam surveys 1999-2002 (not 2008). Page https://pubs.usgs.gov/sim/2007/2973/ (200). GIS: https://portal.wsgs.wyo.gov/ags/rest/services/YVO/YVO_Hydro/MapServer layer 5 depth points (71), 6 depth contours (108), 9 bathymetry raster (10 m DEM per search-result metadata); layer list queried, geometry not downloaded.
- Other lakes: Jackson, Lewis, Shoshone, Fremont, Green River Lakes: no GIS bathymetry found. A University of Wyoming Jackson Lake mapping effort and a 2021 CHIRP survey exist, not published as data here. State agencies publish PDF lake maps (Montana FWP example). Shapes: NHD, OSM, YELL_HYDRO_LAKES.
- Licence: USGS public domain; WSGS service terms unverified
- Key/account: no
- Size: not measured
- Filtering: REST envelope on the WSGS service
- Status: partial: Yellowstone verified; ScienceBase blocked (403 Cloudflare to scripts); other lakes none found
