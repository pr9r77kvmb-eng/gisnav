# 0015 USGS topo visual style and trail priority
Status: ACCEPTED (owner, 2026-11-29)
Date: 2026-11-29

## Context
The owner wants trails always on top and easy to read over hillshade, forest tint and imagery, and the land style
as a whole closer to a USGS topographic survey map (handoff-phase1 addendum C2). Before this change, trails were
0.8-2.2 px red/orange dashes at order 745: under the contours' labels but also under marine lines, and on the same
footing as roads. Marine chart styling (0003) is out of scope.

## Sources (read 2026-11-29)
- USGS, US Topo cartographic specifications, usgs.gov/ngp-standards-and-specifications/us-topo-cartographic-specifications-*
  (transportation, elevation, hydrography, land cover, structures, geographic names). Values used, verbatim from
  those pages:
  - contours: index 0.504 pt RGB 145,88,40, intermediate 0.216 pt RGB 179,134,89; index labels Segoe UI Italic
    RGB 131,66,37.
  - woodland: RGB 168,212,131 at 70 % transparency.
  - streams: 1.00 pt RGB 137,172,224; water area fill RGB 174,203,248; water labels Charis SIL Italic RGB 101,137,191.
  - roads: controlled-access 1.25 pt RGB 175,75,76 on a 2.50 pt RGB 130,41,41 casing; secondary highway RGB 201,103,103.
  - label halo: RGB 240,240,240.
  - Terra Trail: 0.90 pt RGB 230,76,0, dash 13-2-2-2-6-2-2-2, on a light casing.
- USGS "Topographic Map Symbols" (classic 7.5-minute quads): pubs.usgs.gov returned HTTP 403, so it was not read.
  "Trails as black dashed lines" on classic quads is the owner's description, not checked against that sheet.

## Decision
- Trail priority: trails get their own z-order band, 880-899. Above them sit only point symbols (soundings,
  hazards, aids, 900+), the inland hazard line, labels (1000+) and the marine overlays (1100). The bands:
  - `land-trail-casing` 880;
  - `land-trail-urban` 885 (footways, cycleways, steps; z13+);
  - `land-trail` 890.
  No other layer shares the band. The web viewer's group reorder only reorders within a band, so it cannot move
  trails under anything. The iOS app draws the composed style in order and only toggles groups. A test
  (tests/test_land.py) checks both.
- Trail symbol: near-black (#141414) dashes over a light casing (#f6f4ec, 80 %), from z9. Width 0.8 px at z9,
  1.5 px at z11, 2.8 px at z14, 4.2 px at z16. Difficulty is shown by dash length, not colour:
  - long dash: easy or unrated;
  - medium dash: moderate;
  - short dash: difficult;
  - dots: expert, or a route with no path.
  Labels follow the line (Open Sans Regular, near-black, light halo, z12+). This follows the owner's classic-quad
  request (black). US Topo itself uses orange (RGB 230,76,0) with a dash-dot pattern.
- Land style toward US Topo:
  - Base: near-white (#fbfaf6).
  - Woodland: tint #dcedcc, about the US Topo woodland on white.
  - Contours: US Topo browns; index contours heavier and labelled in brown italic.
  - Water: US Topo blues; labels #4f76b0, slightly darker than US Topo's 101,137,191 for screen legibility. Depth-
    shaded lakes keep the depth bands.
  - Major roads: red (motorway/trunk #af4b4c, primary/secondary #c96767) with a dark red casing.
  - Tertiary roads: white with a black casing.
  - Minor and service roads, tracks and rail: black or near-black.
  - Labels: near-black with the US Topo 240 grey halo.
- Fonts: unchanged. Packs ship Open Sans Regular, Italic and Semibold only; Segoe UI and Charis SIL are not free to
  ship (Charis SIL is OFL and could be added later; that changes pack assets under 0001). Water and contour labels
  use Open Sans Italic as the italic stand-in.
- Night palette: every changed layer has a night override; the trail is light dashes on a dark casing.

## Alternatives considered
- US Topo orange trails: the owner asked for black. Black also contrasts better on NAIP imagery and forest tint.
  Rejected for now; it is a one-line change.
- Difficulty by colour (the old style): fails for colour-blind users and on imagery. Rejected, per the owner.
- Trails above labels: hides peak and place names. Rejected.

## Consequences
- Trails cross over roads, contours and water lines everywhere. That is intended, but dense urban footway networks
  draw over streets from z13 (kept thin and grey).
- Before/after screenshots: docs/screenshots/*-before.png and *-after.png (GY z11 Tetons, GY z14 Jenny Lake, SF z13
  Key Largo with and without imagery, GY z11 night).
- Packs rebuilt: south-florida 0.1.10, greater-yellowstone 0.1.5.
