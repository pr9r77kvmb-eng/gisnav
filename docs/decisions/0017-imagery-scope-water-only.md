# 0017 Imagery scope: shallow water and lakes only, no land imagery
Status: PROPOSED
Date: 2026-11-29

## Context
0007 accepted imagery caps of land z15, shallow z17, WebP q85. The Phase 1 addendum (A3) asked whether to build
land z15 imagery for both regions (about 0.4 GB SF, 1.4 GB GY) or only water imagery. On 2026-11-29 the owner
answered: "I want shallow water imagery and lakes only on both packs. No need for land sat imagery at all." Owner
item O1 asked for imagery over the lakes around Jackson and Yellowstone.

## Decision
- No land imagery in either pack. The land z15 cap of 0007 is not built. The `imagery-<subbox>-z<N>` sizing
  archives stay only as the sizing study.
- south-florida:
  - shallow-water imagery over the whole 0-20 ft shallow mask, z17 WebP q85 with alpha (0007), gap-filled per
    addendum C;
  - plus lakes and other inland water bodies inside the region.
- greater-yellowstone: lake imagery (Jackson, Jenny, Yellowstone, Leigh, String, Phelps, Lewis, Shoshone, Heart,
  Palisades and the other lakes in the inland-water layer). NAIP clipped to the lake polygons, with alpha outside
  the water.
- Defaults until the owner says otherwise:
  - lake imagery uses the shallow cap, z17 WebP q85;
  - lakes smaller than a minimum area are skipped (threshold set with the size estimate);
  - before any download, the next session reports area, estimated download and pack size, and gets a go-ahead
    (budget guard).
- Both layers ship through GISNAV_OPTIONAL_LAYERS / the Imagery group, off by default in the style.

## Alternatives considered
- Land z15 imagery as an optional layer (the handoff default): about 1.8 GB for little value, in the owner's view.
  Rejected by the owner.

## Consequences
- Pack sizes drop well below the 0007 targets (SF about 1.1 GB, GY about 1.8 GB). New estimates come at the C
  checkpoint.
- The imagery group needs a lake mask (from the inland-water `water` polygons) beside the shallow mask.
