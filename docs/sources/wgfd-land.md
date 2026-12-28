# Wyoming Game and Fish, wildlife habitat management areas

Checked 2026-12-27.

- Endpoint: https://services6.arcgis.com/cWzdqIyxbijuhPLw/arcgis/rest/services/WildlifeHabitatManagementAreaBoundaries/FeatureServer/0 (see `config/land.yaml`, `wgfd-land/whma`)
- Format: ArcGIS FeatureServer (GeoJSON). Edition 2024, last edit 2025-07-14; the department renews it each March.
- Licence: public data of the Wyoming Game and Fish Department, State of Wyoming; credit the department. It asks users to fetch the data from it directly, which the build does.
- Key/account: no
- Used for: outlines of the winter closures (decision 0066). The days come from the pages and lists of the department, not from this layer: `config/landrules.yaml`, source `gl`.
- Limits: Spence & Moriarity is closed only west of the East Fork county road. That part is cut out in `config/landrules_outlines.geojson` (`scripts/oneoff/landuse_b2_outlines.py`).
