# 0056 One marine pipeline and one land pipeline for every pack, by config; Salish 0.1.9 as the pilot
Status: ACCEPTED (owner, 2026-12-08, "Accept both": accept, and move the other packs over one at a time, starting
with South Florida, when GISNAV work resumes)
Date: 2026-12-07

## Context
Owner, 2026-12-07 11:35 ET (batch 2, item 6, with screenshots of Salish 0.1.8 imagery on / off): "The build logic for
the Bahamas should inform the build logic for the maritime portions of any pack, the greater Yellowstone logic the land
portions." Item 45 (default yes): rebuild Salish with a coastal shallow-water imagery mask, pack under 2 GB.

Before this record, which region ran which step was code: a `regions=` set on each pipeline step (`exact` or reached
through the template and `rules.enable_groups`), plus module tables the long jobs and assemble read
(`channels.REGIONS`, `channelnet.SHIP_REGIONS`, `reef.AREAS` / `BANKS`, `deepwater.REGIONS`, `tides.REGIONS`,
`waterroute.REGIONS`, `marine.osm.REGIONS`, `land.MASK_REGIONS` / `AGENCY_REGIONS`, `imagery.water.BUILDS`). The
Bahamas steps reached no other pack because each table named the Bahamas, not because other packs lacked the data.

## Decision
### 1. The pipelines
`src/gisnav/config/pipelines.yaml` lists every step once, in build order, in four groups. Each step says what it does,
which pipeline steps (`runs`) or long jobs (`cli`) it switches on, what assemble ships, what it `needs`, and what
happens where that is missing. `python -m gisnav.pipelines plan --region <id>` prints a region's steps on, their
parameters, and the steps skipped with the reason.

Base (every pack): `mask` (land / marine polygons), `coast` (OSM shore layer; needs an OSM mask), `assemble`.

Marine pipeline (the Bahamas build):

| step | what it does | needs | where missing |
|---|---|---|---|
| chart | NOAA ENC -> marine layer, best band per zoom, clipped to marine water | ENC (rules.marine_layers) | no marine layer; every later marine step off |
| osm_hazards | OSM wrecks, rocks, reefs the ENC lacks (0038) | chart; one Geofabrik extract (rules.osm_extract) | off |
| depth_raster | routing depth raster from the ENC (0027) | chart | - |
| tides | NOAA tide table for tracks | chart | - |
| satellite_depths | Sentinel-2 depths fitted to ICESat-2, confidence per cell (0032, 0049, 0050, 0052) | chart; rules.sdb | off: depth from the chart only |
| wide_band_fill | owner and satellite depths inside wide chart bands, depth confidence (0049, 0051) | satellite_depths | off |
| deep_water | GEBCO deep water filled and bridged along owner lines (0051) | satellite_depths; GEBCO grid | off |
| hard_bottom | coral / rock / sand plane for the router (0044) | satellite_depths; Allen Coral Atlas | off; not on by `default` (Bahamas code, below) |
| channels | known channels: USACE NCF, ENC fairways, dredged areas, tracks, lateral-mark gates; router prefers them (0047) | chart | - |
| connectors | bank connectors traced from the pack's depths (0054) | satellite_depths | off |
| channel_network | imagery-led channel network, pruned per level (0055) | satellite_depths, connectors | off |
| reef_zones | reef line, reef front, drying banks by rule (0055) | channel_network; reef atlas (rules.reef_atlas) | off |
| shallow_imagery | imagery over shallow coastal water, cut to a depth mask (0017, 0019, 0021, 0045) | chart; an imagery source | off; Imagery shows lakes only |
| declutter, route_text | viewer only: inferred features thinned at mid zoom; compact route panel | - | every pack has them |

Land pipeline (the Greater Yellowstone build): `terrain` (3DEP DEM -> hillshade, contours, terrain-RGB; NRCan fill in
Canada), `slope` (avalanche bands), `lake_bathy` (published lake surveys; logs "none" where there are none),
`topobathy` (CUDEM; a South Florida study, not on by `default`), `land_features` (OSM outdoors + USFS / NPS / BLM /
PAD-US; parameters `agency`, `clip`), `inland_water` (NHD / OSM), `vegetation` (needs a `nwi_states` entry),
`lake_imagery` (NAIP over lakes >= 0.5 km2), `trails` (routing graph at assemble).

Studies (never inherited, never `default`): `imagery_sizing`, `imagery_shallow_demo`.

### 2. What a region config holds
regions.yaml, per region, a `pipelines:` block next to its `rules`:

    pipelines:
      marine: [default, {shallow_imagery: {zmax: 17, ovr: "1"}}]   # every marine step its config supports
      land: [default]
      studies: []

An entry is a step id or `{step: {parameter: value}}`. `default` turns on every step of that pipeline whose `needs`
pass and is not marked `default: false`; the others are skipped and listed. A region without a list for a pipeline
takes its template's. Checks read config only (rules, states, config/vegetation.yaml), never files on disk, so a
region's step list is the same on the laptop, the box and CI; a step whose files are missing at run time logs and
writes nothing, as before. The data itself and its settings stay where they were (rules.sdb, rules.marine_cells,
rules.mask, rules.lake_grids, rules.routing, ...).

Today's five other packs list their steps explicitly: the lists give exactly the steps and parameters the code gave on
main f266cdc (tests/test_pipelines.py against tests/fixtures/pipeline-plan-pinned-20261207.json: the steps that apply,
the module tables above and the per-region parameters). `rules.enable_groups` is gone (sierra-tahoe: `marine: [chart]`).

### 3. Today's per-region code paths, mapped
Now config (the module tables read `gisnav.pipelines`): every Step's region set; `marine.REGIONS` (chart),
`marine.osm.REGIONS` (osm_hazards), `waterroute.REGIONS` (depth_raster), `tides.REGIONS` (tides), `channels.REGIONS`
and `ATTRIBUTION` (channels, parameter `attribution`), `deepwater.REGIONS` (deep_water), `channelnet.SHIP_REGIONS`
(channel_network, parameter `mode`), `reef.AREAS` / `BANKS` (reef_zones, parameters `areas`, `banks`),
`land.MASK_REGIONS` / `AGENCY_REGIONS` (land_features, `clip`, `agency`), `imagery.water.BUILDS` (lake_imagery /
shallow_imagery parameters; a region can now have both, packaged one by one).

Still region code, named here so the next region knows what to parameterise first:
- `bottom.REGION = "bahamas"` (hard_bottom): one module constant; `default: false` until it is a parameter.
- `depthconf`: the owner's lines, candidates and warnings are read for the Bahamas only (`region_id == "bahamas"`);
  a second region needs its own owner-lines file as a parameter of wide_band_fill.
- `deepwater.GEBCO` is the Bahamas grid path; rules.sdb.gebco already names a grid per region.
- Imagery packaging: `packager` south-florida (gapfill: NAIP 2025 + NAIP 2021 + NOAA 2019 + Sentinel-2) and bahamas
  (composite, OrbView-3, NOAA Dorian) are each one region's code; `naip-store` (water.package) is the generic one.
- `mask.build` branches by rules.mask (ENC counties for South Florida, OSM coastline, OSM land polygons, box).
- Tools with `--region bahamas` defaults (channelnet, connectors, reef, depthconf, sdb CLIs) take any region already.

### 4. The pilot: Salish 0.1.9
salish-cascades runs both pipelines by `default`. Plan: base mask, coast, assemble; marine chart, depth_raster, tides,
channels (new), shallow_imagery (new), declutter, route_text; land terrain, slope, lake_bathy, land_features,
inland_water, vegetation, lake_imagery, trails. Skipped and why: osm_hazards (two OSM extracts, WA and BC; the code
reads one), satellite_depths (no rules.sdb: no scene plan, mask or ICESat-2 bins for Salish; the water is not clear
enough for the Bahamas method without a pilot), and with it wide_band_fill, deep_water, connectors, channel_network,
reef_zones; hard_bottom and topobathy (not on by default). Nothing is faked for a skipped step.

Coastal imagery (item 45): NAIP over the ENC 0-20 ft mask (as South Florida, 0017), US side, z10-17 read from NAIP's
1.2 m overview, WebP q90 with alpha, layer `imagery-shallow`. Pilot (120 random blocks of 7,811): 1.63 MB read per
block, 0.12 MB of tiles per km2 of water. Criteria set after the pilot: pack under 2.0 GB, NAIP reads under the 20 GB
guard; a layer over 450 MB would drop z17. Results: see "Salish 0.1.9 results" below.

### Salish 0.1.9 results (built on the laptop, 2026-12-07)
- Coastal imagery: 7,811 blocks, 2,022.7 km2 of water under 20 ft imaged (164.8 km2 of the mask lies outside the
  newest NAIP quads), 13.4 GB of NAIP read, about 85 minutes with 12 workers. Layer `imagery-shallow` z10-17:
  276.0 MB (under the 450 MB line, so z17 stays). The Imagery switch is no longer labelled "lakes only".
- Channels: 744 features (USACE NCF 353; ENC dredged 221, fairway 55, navigation line 47, track 23, gates 45), cut
  to the region box; plane 4 of routing/depth.pmtiles (263 of 13,361 fine tiles).
- Pack: 0.1.8 1,529.6 MB, 9 layers -> 0.1.9 1,806.5 MB, 11 layers (+ imagery-shallow, channels); routing/depth.pmtiles,
  styles/day.json changed; routing/trails.json same graph (34 bytes, order). Under 2 GB.
- Seen in the screenshots: NAIP flights meet in visible seams on the water at z14 (Westcott Bay); at z11-13 the
  imagery is a darker band along the shore.

## Alternatives considered
- Keep the per-module tables and add Salish to each: what was done for 0040; every new region touches many modules
  and nothing lists what a region does not get or why.
- One generic `marine` / `land` step per module that probes the data on disk: a pack's contents would depend on what
  a machine has downloaded; the box, the laptop and CI would disagree. Checks read config only.
- A full rewrite of the Bahamas-only modules (bottom, depthconf owner lines, imagery packagers) into parameters now:
  not needed to build Salish; each is listed above for the region that first needs it.
- Coastal imagery from Sentinel-2 (10 m, a few MB, as Bahamas imagery-s2): too coarse to show the shore detail the
  owner's screenshot asks for; NAIP 0.6 m read at 1.2 m fits the size budget (pilot above).

## Consequences
- A new region states `marine: [default]` / `land: [default]` and gets what its config supports; the plan report
  lists what it does not get and why.
- Live packs: same steps and parameters as before (pinned test). Their packs were not rebuilt.
- A step must be named in pipelines.yaml to be gated; a pipeline step no config step names runs everywhere
  (tests/test_pipelines.py fails if a real step is not named).
- Weak points: the satellite-depth chain is the Bahamas method and is untried in turbid water, so `default` skips it
  for any region without rules.sdb; the `needs` checks are config-level, so a region that claims ENC but has no cells
  on disk still fails at run time, as before. What would change the choice: a region whose marine data is not NOAA
  ENC (Canadian CHS charts), which needs a second `chart` source.
