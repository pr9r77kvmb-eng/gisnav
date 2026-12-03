# USACE National Channel Framework (usace-ncf)

Checked 2026-12-03; downloaded the same day (bbox queries, no account).

- Endpoint: https://services7.arcgis.com/n1YM8pTrFmm7L4hs/ArcGIS/rest/services/National_Channel_Framework/FeatureServer
  (layers 0 ChannelLine, 1 ChannelArea, 2 ChannelReach, 3 ChannelQuarter; maxRecordCount 2000)
- Format: ArcGIS FeatureServer, saved as GeoJSON (EPSG:4326) per region and layer:
  data/raw/usace-ncf/<region>-{line,area,reach,quarter}.geojson (5.7 MB for both regions)
- Licence: US Government work (17 USC 105), public domain. The service states only copyrightText "US Army Corps of
  Engineers (Mobile District Operations Division Spatial Data Branch)"; no licence field.
- Attribution: "Channels: U.S. Army Corps of Engineers, National Channel Framework"
- Key/account: no
- Counts (bbox intersect): south-florida line 985, area 17, reach 346, quarter 897; salish-cascades line 2466,
  area 34, reach 132, quarter 353. Bahamas: none (federal projects only).
- Attributes: quarter has depthauthorized and depthmaintained (feet, 6-52 in both regions; no nulls), sdsfeaturename,
  channelreachidfk, channelareaidfk, usacedistrictcode, dateuploaded. Line layer: channellinetype is empty in
  south-florida; salish-cascades has StationLine 2355, ToeLine 78, CenterLine 33, so it is not a clean centreline.
- Coverage: federal projects only. South Florida: IWW JAX TO MIA (Palm Beach, Broward, Miami-Dade), IWW MIAMI TO
  CROSSBANK (Dade, Monroe), Miami Harbor and River, Port Everglades, New River, Hillsboro and Bakers Haulover inlets,
  Largo Sound, Boot Key, Key West Harbor, Everglades Harbor, Naples - Big Marco Pass. Not Hawk Channel or the Florida
  Bay route west of Crossbank. Salish: harbours, waterways, small-boat basins; no open-water routes (Haro, Rosario).
- Accuracy: horizontal goal 10 m at 95 % (NOAA InPort, via a search summary; not read directly). Depths are design
  (authorized) and maintained depths, not surveyed controlling depths (those are in eHydro, usace-ehydro.md).
- New edition: fed from eHydro by district; no fixed cadence found.
- Status: verified-by-request (downloaded, counted). Not verified: bulk GDB download, depth datum of the quarter layer
  (MLLW assumed for coastal projects).
