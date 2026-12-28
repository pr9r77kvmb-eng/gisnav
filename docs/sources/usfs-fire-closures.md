# USDA Forest Service: outlines of fire closure orders

Checked 2026-12-28. Used for the four fire closures drawn on forest land (decision 0067, point 5). Nothing else of these layers is used: the same
services also hold winter and restoration closures, which the owner ruled out.

- Pacific Northwest (Region 6): https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/R06_FireClosureOrders_PublicView/FeatureServer
  (layer 2 areas, layer 1 closed lines, layer 0 points). Fields: order number, status, first and last day.
- Southwest (Region 3): https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/r03_ForestOrder/FeatureServer/1
- Intermountain (Region 4): https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/R04_Forest_Orders_PUBLIC_VIEW/FeatureServer: no fire closure in force in our boxes on 2026-12-28.
- Regions 1, 2 and 5 (Montana, Wyoming east of the divide, California): no such service for our boxes was found among the Forest Service's public
  ArcGIS layers (search of 2026-12-28 with the words closure, forest order, fire closure).
- Format: polygons as GeoJSON, asked with the region's box and a filter. Licence: US Government, public domain. No key, no account.
- Pick by order number, never by name: an old order of the same fire can stay "Active" in the layer.

| Closure | Order | Last day | Outline |
|---|---|---|---|
| Little Giant Fire | 06-17-07-2026-48 | 30 April 2027 | layer; 227,622 acres. Its field `GIS_Acres` (266,496) is left over from order -46 |
| Three Queens Fire | 06-17-03-2026-47 | 30 April 2027 | the layer stops at order -45 (63,625 acres), which is replaced; read off the map of -47 |
| Road 2451 and Copper Creek Trail (Bear Gulch Fire) | 06-09-26-10 | 30 April 2027 | layer; 200 feet on either side |
| White Sage and Dragon Bravo fires | 03-07-03-26-07 | 30 April 2027 | layer; 714 acres |

**The Three Queens outline.** [Exhibit A of the order](https://inciweb-prod-media-bucket.s3.us-gov-west-1.amazonaws.com/s3fs-public/2026-10/ThreeQueensFireClosure-MAP.pdf?VersionId=0hDBxZrayrJA8xr8QKN4GupEd1lxxgFb)
is a PDF with map coordinates; one pixel is 17 m. `scripts/oneoff/landuse_fires_trace.py` follows the inner side of its red line: 37,801 acres. Where the
line runs with that of order -45 the two are 6 to 8 m apart (median), 22 m at 90 %.

- New edition: the layers change with each order. The build stops when an order named in the rules is no longer in them
  (`landrules.outline`): then read the new order first.
- Out of reach: the texts of 06-17-07-2026-48 and 03-07-03-26-07 (www.fs.usda.gov refuses automated clients; no archived copy).
