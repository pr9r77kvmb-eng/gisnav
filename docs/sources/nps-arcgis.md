# NPS (trails, boundaries, POIs, closures)

Checked 2026-11-28.

- Endpoint: https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/ (1,456 FeatureServers, per park). Used: YELL_TRAILS, YELL_POINTS_OF_INTEREST, YELL_ROADS, YELL_HYDRO_LAKES, YELL_MISC_CLOSURES_POLYGON_public_view, GRTE_POI_pt, GRTE_FACILITY_Campground_1, GRTE_TRANS_TrailsWinter_1, GRTE_BND_Wildlife_Closures_py_view, National_Park_Service_Boundaries, EVER_CUL_Campgrounds, EVER_Potential_Chickees_GMP
- Format: ArcGIS FeatureServer (JSON/GeoJSON/PBF)
- Licence: US Government, public domain unless an item says otherwise
- Key/account: no
- Whole-layer counts: YELL_TRAILS 1737; YELL_ROADS 2004; YELL_HYDRO_LAKES 2028; YELL_POINTS_OF_INTEREST 3828; YELL misc closure polygons 26; YELL bird closures 16; GRTE_POI_pt 1721; GRTE campgrounds 7; GRTE winter trails 66; GRTE wildlife closures 2; NPS boundaries 422; EVER campgrounds 2; EVER potential chickees 11
- Gaps: No national NPS trails layer found; trails are per park. No Grand Teton trails layer found. Everglades Wilderness Waterway route/markers not found (only EVER__OWLS_and_Proposed_Paddling_Trails and chickee layers); OSM is the likely source. Yellowstone misc closure polygons are bird/wildlife/other types (26 features), not lake motor/non-motorized zones; those zones were not found as data (regulation text only, unverified).
- Filtering: yes: envelope and where per layer
- New edition: EDITDATE field on YELL_/GRTE_ layers; no versions
- Status: verified-by-request (counts only; attributes beyond YELL POITYPE not inspected)

## Added 2026-12-27 (land use, decision 0065)
- YELL_TRAILS and YELL_ROADS with one field per use, seasons and road status (`config/land.yaml`). Yellowstone's national-layer TRLUSE is empty; the
  park's own layer fills it. Written rules (compendium) are laid over it in `config/landuse.yaml`.
- TRLUSE says "Pack and Saddle", never "Horse": the first search word marked every such trail "no horses".

## Added 2026-12-27 (wildlife closures, decision 0066)
- GRTE_BND_Wildlife_Closures_py_view, YELL_BEAR_MANAGEMENT_AREAS_public_viewview, YELL_BIRD_CLOSURES_public_view, YELL_MISC_CLOSURES_POLYGON_public_view:
  outlines only. The days come from the written rules (`config/landrules.yaml`); where the data has other days the card names them.
- The status and year fields of the Yellowstone layers are stale: do not use them. Hayden Valley has no `BMA_Letter`: match it by `NAME`.
