# Hazardous rocks of a UK/US military map (mgcp-dorian)

Checked 2026-12-25. In use since decision 0057 (gisnav.maprocks). The owner decided on its use (2026-12-25: "the 403
rocks from a mil map is OK. This is GOV data and if in public is free use").

- What: MGCP (Multinational Geospatial Co-production Program) vector cells of the Bahamas, made by the UK Defence Geographic
  Centre, posted openly on ArcGIS Online by the US NGA's "Hurricane_Dorian" account in September 2019.
- Item: https://www.arcgis.com/home/item.html?id=93d46681ec7c420ebfb1bdd13a294423 ("MGCP Foundation Feature Data
  Service"). Layer read: .../cc7nIINtrZ67dyVJ/arcgis/rest/services/MGCP_Layer/FeatureServer/10 (danger points).
- Files: data/raw/mgcp-dorian/DangerP.geojson (1.1 MB, sha256 fb14c68674ea043824121590951ff743c2c060354eadbd294291db1b4fd2ebef);
  data/raw/mgcp-dorian/cells/ (10 of the 16 one-degree cells as shapefiles, 13 MB, ids and sha256 in
  data/work/bahamas/sources-review-1078/ext/p2b/mgcp/files.txt).
- Terms as stated by the source: the item says "Public Release" and "(c) UK MOD Crown copyright 2015". The cells hold files
  named "PUBLIC_RELEASE_United_Kingdom_100K_TRD3_data_over_Bahamas" and "Unclassified_Unresticted_United_Kingdom_approved
  for public release". Per feature, of the 3,642 rocks in the 10 cells: 438 "Unrestricted. For Public Release.", 3,204
  "REL MGCP participating nations (GBR)"; copyright notes "UK MOD Crown copyright, 2015", "2019", and "Crown copyright 2014
  ... Copyright letter to NGA". No text grants reuse in so many words.
- Attribution: "MGCP Foundation Feature Data, Public Release, (c) UK MOD Crown copyright 2015" (style source and manifest).
- Content used: feature code BD130 (hazardous rock), 5,651 points. SRC_DATE = date of the image or sheet, 1972-2012; the 1975
  ones come from the 1:25,000 sheets of Abaco (BLS series 311), the rest from images.
- Accuracy as stated: absolute circular error 25 m (attribute ACE) on every rock in the 10 cells; the other 6 cells
  were not opened and are taken to be the same. No depth is given over any rock. The water-level code (WLE: 0, 1, 2, 4) is not
  used: its meaning was not found in a source we could open.
- Key/account: no.
- Status: V (file opened); the rocks themselves are unverified (the look on the imagery: decision 0057).
