# 0016 POI and label de-duplication thresholds
Status: ACCEPTED (owner, 2026-11-29)
Date: 2026-11-29

## Context
On the device the owner saw "Cutler Wetlands" three times and "Mangrove Preserve" twice (Phase 1 issue D2). The
Phase 0 report also lists doubled peak elevations in Greater Yellowstone. The causes, checked in
`data/work/<region>/land/land-full.gpkg`:
- "Cutler Wetlands" and "Mangrove Preserve" are not POIs. They are PAD-US protected-area polygons: 2 records each,
  several parts. The style labelled every polygon in every tile, so a unit got one label per part and per tile.
- 41 of the 92 NPS peaks in GY carry the elevation in the name ("Mount Moran 12605'"). The label adds the elevation
  attribute, so it showed two figures ("Rockchuck Peak 11144'" over "11,122 ft").
- NPS and OSM summit points for the same peak are often 100-300 m apart. Point de-duplication (Phase 0, 0002 era:
  same class, matching names, within 100 m) missed them.
- Same-name POIs that really are different places (60 NPS "Restroom", 151 "Chevron" stations) must stay.

## Decision
- Protected-area labels come from a derived point layer, `protected_label` (docs/land-schema.md):
  - one point per named unit (same normalised name + manager), at the pole of inaccessibility of its largest part;
  - another point only for a part with at least 5 % of the largest part's area that is at least 8 km from every
    point already placed;
  - the style labels these points, not the polygons.
  Config: `dedupe.label_spacing_m: 8000`, `dedupe.label_min_part: 0.05`.
- Peak names: a trailing elevation ("NNNN'", "NNNN ft") is removed from peak names. It fills `ele_ft` when the record
  has none. Names that are only a number ("Peak 10696") keep it.
- Named peaks and passes are de-duplicated within 300 m (`dedupe.peak_radius_m`). All other POIs keep 100 m and the
  existing name rules. Same-name POIs farther apart, or of another class, are kept.

## Alternatives considered
- MapLibre-only fixes (larger `text-padding`, `symbol-spacing`): collision avoidance does not remove repeats across
  tiles or polygon parts. Rejected.
- One label per unit, always: a unit split into distant parts (state forests, refuges) would be labelled only once
  for the whole region. Rejected; the 8 km spacing keeps a label near each real part.
- Name-only de-duplication within a large radius (for example 1 km) for every POI: merges real separate restrooms,
  trailheads and fuel stations. Rejected.

## Consequences
- The land layer gains one source-layer (additive; format 0.2.0 readers ignore unknown layers).
- Thresholds are config values. Change them in `src/gisnav/config/land.yaml` and rebuild the land layer.
