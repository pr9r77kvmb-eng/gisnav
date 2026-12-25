# OSM wrecks, rocks and reefs (osm-seamarks)

Checked 2026-12-02 on the extract already on disk (no download).

- Endpoint: none of its own. A subset of the region's Geofabrik extract (geofabrik-osm.md); Bahamas:
  data/raw/osm-geofabrik/bahamas-261129.osm.pbf (rules.osm_extract central-america/bahamas).
- Tags read: `seamark:type=wreck`, `seamark:type=rock` (OpenSeaMap) and `natural=reef`, on nodes, ways and
  multipolygons (`osmium tags-filter`, then pyosmium). OpenSeaMap `seamark:*:water_level`, `seamark:wreck:category`
  and `seamark:*:value_of_sounding`, and the `wreck:visible*` tags of `historic=wreck`, are mapped onto S-57 WATLEV,
  CATWRK and VALSOU, so the icons follow the ENC rules.
- Format: PBF
- Licence: ODbL 1.0, attribution "(c) OpenStreetMap contributors". The layer has its own style source, so the map
  footer credits OSM beside the NOAA ENC line; the manifest carries source `osm-seamarks`.
- Key/account: no
- Size (Bahamas, extract 2026-11-29): 519 features in the region box, 495 reefs, 13 wrecks, 11 rocks; 19 rocks above
  high water left to the OSM coastline. marine-osm.pmtiles 0.60 MB.
- ENC first: an OSM wreck, rock or reef node within 100 m (ground metres, geometry to geometry) of an ENC hazard of a
  matching class (wreck: WRECKS, OBSTRN; rock and reef node: UWTROC, OBSTRN) is dropped. Bahamas: 1 wreck dropped
  (0 m from a WRECKS area in US4FL2AL). The ENC covers only Cay Sal and Bimini (0026), so the rest are kept. Nearest
  ENC hazard: 3 features within 100 m, still 3 within 250 m, 5 within 1 km. The result does not change for any
  threshold from 100 to 250 m.
- New edition: with the Geofabrik extract (daily). Hand-mapped hazards (decision 0038, decision 3) arrive with the
  next downloaded extract.
- Lights, beacons, buoys (source id `osm-aids`, decision 0057, gisnav.marine.lightlist; same extract): 17 beacons and 10 buoys
  drawn; 26 light positions used for listed lights. An OSM light is drawn on its own only if neither the list nor the chart
  has it and the list does not call it extinguished: none today.
- Channel tags (counted 2026-12-03 on bahamas-261129.osm.pbf, whole extract, for 0046): seamark:type fairway 1 way,
  dredged_area 14 ways, separation_boundary 4 ways, recommended_track 0, navigation_line 0; lateral marks 18 (14
  beacon_lateral, 4 buoy_lateral; 2 port and 2 starboard carry a category, 14 none); light_major 7, light_minor 14;
  harbour 59; anchorage 8; route=ferry 33. Not read by the build yet.
- Status: verified on the local extract. Not checked: how accurate the positions are (OSM traces from imagery; no
  free survey to compare them with outside the ENC cells).
