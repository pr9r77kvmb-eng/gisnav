# Data sources catalogue (Workstream A)

Checked 2026-11-28 by direct requests (HEAD, REST count queries, STAC, small file reads). Nothing was downloaded over 50 MB and nothing was written under data/. Sizes are HEAD Content-Length or API sizeInBytes unless stated. Status: V = verified-by-request, P = partial, D = doc-only.

| id | what | format | licence | key? | filter method | SF size | GY size | status |
|---|---|---|---|---|---|---|---|---|
| noaa-enc | S-57 ENC cells + catalog | S-57 zip, XML | public domain | n | per-cell, catalog coverage polygons | 176 cells, ~14 MB | none | V |
| noaa-enc-direct | ENC Direct REST | ArcGIS REST | public domain | n | bbox | reference only | none | P |
| usace-ehydro | channel survey footprints | FeatureServer | public | n | bbox + where | 608 footprints | none | V |
| noaa-coops | tide stations | JSON | public domain | n | client-side | 229 stations | none | V |
| noaa-bluetopo | bathymetry 4-16 m | tiled GeoTIFF + GPKG scheme | public domain | n | per-tile from scheme | 3.39 GB (419 tiles) | none | V |
| ncei-cudem | topobathy 1/9" | tiled GeoTIFF | public domain | n | per-tile name | ~11.2 GB (40 tiles) | none | V |
| usgs-3dep | DEM 1/3" and 1 m | tiled GeoTIFF | public domain | n | TNM API bbox, range reads | 1.56 GB (1/3"), 1 m 94 GB (too big) | 4.85 GB (1/3"), 1 m 146 GB | V |
| uscg-light-list | aids list (navcen 403; NOAA AtoNs mirror) | FeatureServer, PDF, XML | public domain | n | bbox (mirror) | 2745 aids | none | V (mirror) |
| geofabrik-osm | OSM extract | PBF | ODbL | n | none (clip locally) | 662 MB (FL) | 329 MB (WY+ID+MT) | V |
| usfs-edw | trails, roads, MVUM, rec sites, wilderness | MapServer | public domain | n | bbox | none | small (tens of MB est.) | V |
| usfs-fire-closures | outlines of the Forest Service's closure orders after fires (Regions 3 and 6) | FeatureServer; one map as PDF | public domain | n | bbox + where | none | none in force | V |
| nps-arcgis | trails, POIs, closures, boundaries | FeatureServer | public domain | n | bbox/where | small | small | V (gaps) |
| blm-gtlf | BLM roads and trails managed for the public | MapServer | public domain | n | bbox | none | 25,500 lines | V |
| blm-recreation | rec sites, NLCS | MapServer | public domain | n | bbox | none (0 features) | small | V |
| usgs-padus | PAD-US 4.1 | MapServer, GDB zips | public domain | n | bbox | ~2.4k features (3.0) | 1540 features | P |
| bia-lar | outlines of Indian reservations (BIA Land Area Representation) | FeatureServer | public domain | n | bbox | not asked | 1 reservation, 0.3 MB | V |
| wgfd-land | Wyoming Game and Fish wildlife habitat management areas (outlines) | FeatureServer | public data of the state, credit | n | bbox | none | 24 areas, 0.3 MB | V |
| blm-wy-maps | BLM Wyoming maps of limits for visitors (two closed areas read from them) | PDF | public domain | n | none | none | 2 areas | V |
| recreation-gov-ridb | facilities, campsites | CSV zip (bulk) | open data | bulk n, API y | none | part of 252 MB national | same | P |
| usgs-nhd | NHDPlus HR | GDB zip | public domain | n | HUC4 file or REST | n/a | 1.17 GB (5 HUC4) | V |
| naip | aerial imagery | GeoTIFF via STAC | public domain | n (anonymous token) | STAC bbox, range reads | sub-box only, ~400 MB/item | same | V |
| noaa-ngs-2019-keys | Florida Keys aerial mosaic 2019, 0.3 m | COG tiles | public domain (US Gov work) | n | tile index, range reads | 1,534 km2 fill | none | V |
| sentinel-2 | Sentinel-2 L2A, 10 m | COG via STAC (Earth Search) | Copernicus free and open, notice | n | STAC, block-table range reads | 0.86 GB read | none | V |
| noaa-ngs-dorian-2019 | Bahamas aerial imagery 2019 (Hurricane Dorian), about 25 cm | COG tiles (NODD) | public domain (US Gov work) | n | key list, range reads | none (Bahamas only) | none | V |
| inpe-cbers4a-wpm | CBERS-4A satellite pictures, 2 m (Bahamas: Acklins) | GeoTIFF via STAC | CC BY 4.0, credit INPE/CBERS | n | STAC, row range reads | none (Bahamas only) | none | V |
| icesat2-atl24 | ICESat-2 laser bathymetry photons (calibration and check of Bahamas satellite depths) | CSV zip via OpenAltimetry API | NASA open data, cite DOI | n | track + date + box | none | none | V |
| gebco | GEBCO 2026 grid + TID, 15 arc-sec | netCDF byte ranges -> GeoTIFF | public domain, attribution requested | n | HTTP byte ranges | none (Bahamas only) | none | V |
| census-tiger | county polygons | shapefile zip | public domain | n | none | 84 MB national | none | V |
| osm-land-polygons | land mask | shapefile zip | ODbL | n | none | 932 MB global | none | V |
| sfwmd-gis | canals, structures | FeatureServer | unstated | n | bbox | 44.6k canal lines, 417 structures | none | V |
| usace-ncf | federal channel areas, reaches, quarters (authorized/maintained depth) | FeatureServer | public domain | n | bbox | 897 quarters | none | V |
| bts-ntad-waterways | National Waterway Network lines | FeatureServer, GPKG | public domain | n | bbox | 76 links | none | V |
| noaa-encdirect-channels | ENC Direct coastal maintained channels | FeatureServer | public domain | n | bbox | 304 polygons | none | V |
| marinecadastre-ais | AIS vessel transit counts 2023, 100 m | COG | US Gov work (licence text unverified) | n | range reads | 3.7 M non-zero cells | none | V |
| worldbank-ship-density | leisure ship density 2015-2021, 0.005 deg | GeoTIFF in zip | CC BY 4.0 | n | /vsizip/ window | 11 k cells | none | V |
| fwc-boating | manatee/boating zones | MapServer | unrestricted | n | bbox | 128 + 35 zones | none | V (ramps not found) |
| usgs-nwis | stream gauges | RDB / GeoJSON | public domain | n | bbox | 108 sites | 55 sites | V |
| lake-bathymetry | Yellowstone Lake etc. | FeatureServer/raster | public domain | n | bbox | none | Yellowstone Lake only | P |
| noaa-ngs-topobathy | Dry Tortugas topobathy | BigTIFF | NOAA | n | per file | 193 MB | none | V |
| tcarta-bahamas-sdb | satellite depths by TCarta, Bahamas, 100 m | layer package (GeoTIFF) | all rights reserved; model input only (0059) | n | none, 27 MB whole | none (Bahamas only) | none | V |
| campsites | USFS/NPS/BLM/OSM sites | see files | public | n | bbox | OSM 94 | USFS 806, NPS 3.5k pts, OSM 514 | V |
| noaa-maritime-boundaries | US maritime limits, US-Canada line (salish-cascades) | shapefile zip | US Gov, presumed public domain | n | none (clip locally) | n/a | n/a | P (2.4 MB) |
| esa-worldcover | WorldCover 2021 10 m land cover (Canadian woodland, 0040) | COG tiles (AWS) | CC BY 4.0 | n | per 3-degree tile | n/a | n/a | V (124.8 MB, 2 tiles) |
| nrcan-mrdem | MRDEM 30 m / HRDEM (Canadian land terrain, conditional) | COG / STAC | OGL-Canada | n | STAC bbox | n/a | n/a | D |
| chs-nonna | CHS NONNA-10/100 bathymetry (not used: licence) | GeoTIFF, BAG | CHS NONNA licence + OGL-Canada | unverified | WCS / portal | n/a | n/a | D |
| thomas-gbb-sdb | Satellite depths, Great Bahama Bank, 30 m (model input, 0059) | GeoTIFF in zip | Apache 2.0 | n | zip members by range reads | none (Bahamas only) | none | V |
| nga-pub110 | NGA List of Lights, Bahamas (0057) | PDF | public domain | n | section | none | none | V (archive copy) |
| geyman-maloof-andros | Boat soundings, tide gauges and tide maps, NW Andros (tide maps in use, 0057) | text, GeoTIFF | CC BY 4.0 | n | whole file | none (Bahamas only) | none | V |
| mgcp-dorian | Hazardous rocks of a UK/US military map, Bahamas (0057) | FeatureServer, shapefiles | "Public Release", (c) UK MOD Crown copyright 2015 | n | bbox | none (Bahamas only) | none | V |

## Recommended picks

- Keys and Dry Tortugas topobathy: use NOAA BlueTopo as the base for water depths (4 m tiles cover the whole box including the Dry Tortugas, 3.4 GB). For land-sea continuity near the Keys add USGS 3DEP 1 m FL_TopobathyFLKeysNOAA_2019_D20 (59 tiles, 2.3 GB) or CUDEM 1/9 arc-second (Key West northward, not the Dry Tortugas, ~11 GB). For the Dry Tortugas shoals use NGS 2015 topobathy (one 193 MB tile). Datums differ (BlueTopo MLLW vs CUDEM/3DEP NAVD88): decide in Workstream C; charts remain the primary depth source.
- Campsites: GY developed and dispersed sites from USFS EDW (CAMPING AREA 715 / CAMPGROUND 91), NPS Yellowstone (Campsite 2213, Primitive Camping 292) and Grand Teton (Campsite 1328) points, BLM (67 + 5), merged with OSM tourism=camp_site (514). Dedupe by name and distance. Verify that USFS CAMPING AREA means dispersed before labelling.
- Lake bathymetry: only Yellowstone Lake has real data (USGS SIM 2973, surveyed 1999-2002; contours, points, 10 m DEM on the WSGS service). Other lakes: shape only unless a source is found.
- Boat ramps SF: no FWC layer; use OSM leisure=slipway (273) plus ENC, marinas from FWC Marinas_Florida.
- Land mask SF: avoid the 930 MB OSM land polygons by building from ENC LNDARE plus TIGER counties unless coast accuracy requires them.

## Coverage per water body (GY draft)

| water body | charted | surveyed | shape-only |
|---|---|---|---|
| Yellowstone Lake | no (no NOAA chart) | yes, USGS SIM 2973 multibeam 1999-2002 | also in NHD/OSM |
| Jackson Lake | no | not found (UW/CHIRP work exists, unpublished data) | yes |
| Lewis Lake | no | not found | yes |
| Shoshone Lake | no | not found | yes |
| Fremont Lake | no | not found (state PDF map likely, unverified) | yes |
| Green River Lakes | no | not found | yes |

Non-motorized and closed lake zones for Yellowstone and Jackson Lakes were not found as data (Yellowstone misc closure polygons are bird/wildlife/other types). Treat as regulation text unless found.

## Keys, accounts and failures

- No account or key was needed for any source used. RIDB REST API needs a free key (not requested; use the bulk CSV).
- Blocked to scripts (403): navcen.uscg.gov (Light List), sciencebase.gov and usgs.gov PAD-US download page. gis1.usgs.gov returned 502. SFWMD gis/geoport hosts do not resolve (geoweb.sfwmd.gov works). atoll.floridamarine.org ramp path failed.
- Not found: FWC boat ramp layer, Everglades Wilderness Waterway route/markers, national NPS trails layer, lake motor-zone data.
- Unverified: COG overviews for BlueTopo/CUDEM/NAIP, RIDB contents and columns, PAD-US per-state sizes, BlueTopo datum, Dry Tortugas DEM resolution, SFWMD licence.
