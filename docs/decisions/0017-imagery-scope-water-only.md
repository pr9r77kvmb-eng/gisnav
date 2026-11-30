# 0017 Imagery scope: shallow water and lakes only, no land imagery
Status: ACCEPTED (owner, 2026-11-29)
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
  - shallow-water imagery over the whole 0-20 ft shallow mask, WebP with alpha (zoom and quality below),
    gap-filled per addendum C;
  - plus lakes and other inland water bodies inside the region.
- greater-yellowstone: lake imagery (Jackson, Jenny, Yellowstone, Leigh, String, Phelps, Lewis, Shoshone, Heart,
  Palisades and the other lakes in the inland-water layer). NAIP clipped to the lake polygons, with alpha outside
  the water.
- Zoom and quality (owner, 2026-11-29: "closer zoom", "WebP q90 should do it"):
  - max zoom = the source's native detail, replacing the 0007 shallow cap of z17. NAIP Florida 2025 is 0.3 m, so
    SF shallow water and lakes go to z19 (0.27 m/px at 25 N). NAIP Wyoming 2024 is 0.6 m, so GY lakes go to z18
    (0.43 m/px at 44 N). Gap-fill sources stop at their own native zoom (Sentinel-2 10 m: z14); MapLibre overzooms
    above.
  - encoding WebP q90 with alpha for all water imagery (0007 had q85).
  - fallback (owner, 2026-11-29): if a pack at q90 is too big to live in the web app's local storage, use q85.
    Test: the pack's total size must fit within 80 % of the quota the iPhone Home Screen app reports (Storage
    screen, "used X of Y", from the owner's iPhone test), together with the other pack. If not, rebuild that
    pack's water imagery at q85. If q85 does not fit either, stop and ask.
  - lakes smaller than a minimum area are skipped (threshold set with the size estimate).
  - before any download, the next session reports area, estimated download and pack size, and gets a go-ahead
    (budget guard).
- Both layers ship through GISNAV_OPTIONAL_LAYERS / the Imagery group, off by default in the style.

## Alternatives considered
- Land z15 imagery as an optional layer (the handoff default): about 1.8 GB for little value, in the owner's view.
  Rejected by the owner.

## Consequences
- Size: each zoom step costs about 3.3-4x (0007), so z19 makes SF water imagery several GB. A rough guess, not
  measured: the NAIP-covered shallow area alone is about 8 GB at q85; q90 is perhaps 1.3-1.5x that. A Biscayne Bay
  pilot at z18/z19 q90 measures the real density before the full estimate, and the budget-guard checkpoint follows.
  Layers over 1.9 GiB are split by zoom band or sub-area (C1).
- The phone download grows accordingly; Storage shows usage and quota before and after.
- The imagery group needs a lake mask (from the inland-water `water` polygons) beside the shallow mask.

## Amendment (owner, 2026-11-29, after the pilots)
Pilots (a198a52, independently re-computed) showed z19 would need about 434 GB of NAIP reads for SF, far over the
100 GB budget guard; the iPhone quota (41.23 GB, 80 % = 32.98 GB) does not limit. Owner's choice:
- greater-yellowstone: lakes and other inland water bodies of at least 0.5 km2 (all named lakes kept), z18 from
  full-resolution NAIP (0.6 m), WebP q90. About 36 GB of reads, about 0.35 GB of pack.
- south-florida: shallow water under 20 ft only (Biscayne Bay, the Keys, the Dry Tortugas and the west coast); no
  lakes or rivers. Max zoom z17, read from NAIP's 1.2 m overview, WebP q90. About 34 GB of reads, about 0.7-0.9 GB of
  pack inside NAIP. The 7,024 km2 of the shallow mask outside NAIP waits for the gap-fill checkpoint.

