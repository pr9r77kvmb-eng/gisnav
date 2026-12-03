# 0036 Bahamas: one composite imagery layer, Sentinel-2 colour with the sharpest clean detail (uses 0034 as amended)
Status: ACCEPTED (owner, 2026-12-02)
Date: 2026-12-02

## Owner ruling (2026-12-02)
Accepted as proposed: build imagery-composite nationally, z15 only (not z13-14), in place of imagery-planet-nc.

## Context
The Bahamas pack has four imagery sources over water, each good at one thing:
- imagery-s2 (0021): Sentinel-2 median of 2023-2025, 10 m. Even tone, no cloud, everywhere; soft.
- imagery-noaa (0022): NOAA 2019 aerials, 1 m, the Abacos and Grand Bahama only; turbid after Dorian in places.
- imagery-orbview3 (0033): 2005 pan detail on Sentinel-2 colour, 1 m, parts of Andros and Freeport.
- The Planet 2020 mosaic (0034): 4.8 m (4.3 m on the ground), every bank; about 1.7 times as sharp as imagery-s2 but
  its tone changes by scene, with small clouds, seams and colour streaks.
The owner asked (2026-12-02) whether one generated layer could take the best of each, chose option A (Sentinel-2
colour, detail from the sharpest clean source), asked that the EOX Sentinel-2 cloudless mosaics be looked at as
well, and amended 0034 decision 2 so the Planet mosaic may give detail inside such a layer.

## Decision (proposed)
- Build one layer, imagery-composite, by the method below, nationally on the imagery-water mask, z15 only at WebP
  q90 (about 445 MB). At z13 and z14 it would differ little from imagery-s2, which serves there; its colour is
  imagery-s2's, so the change at z15 is in sharpness only, not tone.
- It is the optional non-commercial layer of 0034 as amended: its own file, off by default, drawn above imagery-s2
  and below imagery-noaa and imagery-orbview3. Its attribution joins the strings the pack already uses for
  imagery-s2, imagery-noaa and imagery-orbview3 with the mosaic's (Planet, Allen Coral Atlas, CC BY-NC-SA 4.0); the
  manifest marks the licence.
- It takes the place of imagery-planet-nc (0034's recommendation), which would then not be built: the composite
  has the mosaic's sharpness without its tone jumps, clouds and seams.
- imagery-s2, imagery-noaa and imagery-orbview3 stay as they are: free layers, and the only ones in a pack without
  the non-commercial file.

## Method (pilot, `python scripts/composite_pilot.py --tile <t> [--no-noaa]`)
- Colour and brightness everywhere from the Sentinel-2 median (orbview3.reference, the files imagery-s2 is built
  from, cubic to the z15 grid).
- Registration: the mosaic sits about 8 m off the Sentinel-2 grid (phase correlation of high-passed luma per z13
  block: median 1.86 z15 px, 87 % of clear blocks 1 px or more, mostly the same direction). Its detail is moved onto
  the grid by the block's own shift where the match is clear (peak 0.06 or more, as orbview3), else by the pilot
  tiles' median (-1.40, -0.96) px; after the move the residual is under 0.1 px. NOAA sits within about 1 px of the
  grid (18 clear blocks) and OrbView-3 was registered by its own build (0033); neither is moved.
- Detail: luma over luma blurred with sigma 6 m, clipped to 0.6-1.8, the intensity modulation of imagery-orbview3.
  One source per pixel, so dates never mix in a pixel: imagery-noaa, else imagery-orbview3, else the mosaic.
  The 6 m comes from a test with known truth: at the 11 NOAA sites, "Sentinel-2" = the aerials blurred 1.75 px (its
  measured blur), "mosaic" = the aerials blurred 1.0 px. The fine band's strength against the 1.0 px picture is 0.92
  with 5 m, 0.99 with 6 m, 1.13 with 8 m and 1.34 with 12 m: above 6 m the layer is over-sharpened. blur_match scores
  8 m and 12 m as sharp as 6 m, so it cannot see the overshoot; a pilot run at 8 m had been chosen on it.
- Gates. NOAA and OrbView-3, per z15 tile: their detail, blurred by 2 z15 px, must correlate with the mosaic's
  (2020, blurred the same) at 0.3 or more, else the mosaic's detail is used (moved sand, plumes, cloud in the older
  picture). Unblurred, the correlation measured the gap in resolution and pixel noise, not the scene: OrbView-3 on
  17RRH passed at 1.6 % of z15 tiles unblurred and 78 % blurred; against the mosaic shifted half a tile, none passed
  (correlation q90 0.03 for both NOAA and OrbView-3).
- Mosaic cloud, on a 19 m grid: brighter than the Sentinel-2 median by more than 40 of 255 and by a factor over 1.4
  after the block's offset, white and bright, wider than about 57 m (a 3 x 3 opening drops the thin lines that
  waterline differences make); no mosaic detail there, grown 150 m. On the worst cumulus block of 17RPJ the factor
  keeps the whole mask; on Bimini's sand flats it and the opening remove the false hits. Over bright sand (Sentinel-2
  luma above about 180) the factor cannot be met, so cloud there would not be masked: in the 40 most-disagreeing
  blocks of each of 18QUM, 18RTQ and 17RQH, what the factor drops is land and tidal-flat edges, and no cloud over
  bright sand was seen. Where the mask fires falsely (tidal flats of west Andros) the layer falls back to imagery-s2's
  picture.
- No Sentinel-2 cloud test. A first version had one, and replaced the colour from the mosaic there; at Bimini it fired
  on bright sand and left square seams between z13 blocks. The only Sentinel-2 cloud it was built for was a reader
  fault (below).
- Alpha = the imagery-water mask (0021) x the Sentinel-2 reference's alpha. WebP q90, near-uniform tiles snapped
  (0024 d), z15 cut, z14 and z13 by 2 x 2 means.

## Pilot results (2026-12-02; data/work/bahamas/composite-pilot/, not in any pack)
Four MGRS tiles: 17RPJ (Bimini), 18RTQ (Abacos, NOAA), 17RRH (Andros east, OrbView-3) and 17RQH (west Andros, with a
scene seam in the mosaic). Detail share = share of the layer's water pixels whose detail comes from each source.

| tile | water km2 | z15 MB | z15 kB/km2 | z13-15 kB/km2 | detail: mosaic / NOAA / OrbView-3 / none | gate passed of tried |
|---|---|---|---|---|---|---|
| 17RPJ Bimini | 3,443 | 18.9 | 5.5 | 7.5 | 99.6 / - / - / 0.4 % | - |
| 18RTQ Abacos | 6,878 | 29.6 | 4.3 | 6.3 | 92.7 / 6.8 / - / 0.5 % | NOAA 528 of 1,172 |
| 17RRH Andros east | 5,355 | 25.1 | 4.7 | 6.7 | 93.2 / - / 6.2 / 0.6 % | OrbView-3 360 of 483 |
| 17RQH west Andros | 9,750 | 21.4 | 2.2 | 2.9 | 97.5 / - / 1.4 / 1.2 % | OrbView-3 126 of 194 |

- "None" is the mosaic-cloud mask: there the layer is imagery-s2's own picture.
- Sharpness (`--sharpness`, sharpness.json): blur_match against the NOAA aerials at the 9 NOAA sites inside 18RTQ, of
  the composite built without NOAA (`--no-noaa`) so the reference is not in it. Median blur in z15 px: imagery-s2
  1.75, mosaic 1.0, composite 1.0 (0.5-2.25). The composite is sharper than imagery-s2 at all 9 sites; against the
  mosaic it is sharper at 3, level at 4, softer at 2. So it is about as sharp as the mosaic, which is about 1.7 times
  as sharp as imagery-s2, with imagery-s2's colour. The matches are weak (correlation 0.18-0.60), as in 0034, and the
  band test above, not this measure, set the detail scale.
- Looked at (docs/screenshots/bs-z15-<place>-composite.jpg: imagery-s2 | mosaic | NOAA or OrbView-3 | composite):
  - Bimini: Sentinel-2 colour with the mosaic's crisper shore, canal and docks; the mosaic's cloud and its greyer
    tone on the sand flats do not show. No line at a z13 block corner at full resolution.
  - Abacos: the NOAA picture's turbid water and cloud shadows do not come through. A block where NOAA and the mosaic
    each give half the detail shows no edge where they meet, at full resolution.
  - The worst cumulus blocks of 17RPJ and the scene seam with its glint band in 17RQH (24.37-24.61 N, near
    78.57 W, a 40 of 255 jump in the mosaic's tone) leave no mark.
  - Not fixed: the composite takes imagery-s2's own defects, e.g. brownish patches over deep water at 26.00 N,
    79.01 W.
- National size, scaled from the four tiles (25,425 km2) to the 119,223 km2 of imagery water: z15 only about 445 MB
  at q90 (260-650 MB at the tiles' extremes); z13-15 about 620 MB. The z15 tiles cost more than the mosaic alone
  (imagery-planet-nc 2.5-3.8 kB/km2) where the bank has bottom texture.
- Build time: 61-159 s per tile with 6 workers, about 40 minutes nationally (scaled, not run). Most of a block's time
  had been a slow mask filter; a distance transform gives the same masks, and a block now takes about 1.8 s against
  13.9 s (registration included). No GPU is needed: what remains is reading pack tiles and WebP encoding.

## National build (2026-12-02; `python -m gisnav.imagery.composite build`, composite/build-report.json)
The module (src/gisnav/imagery/composite.py) reproduces the pilot byte for byte: 17RRH, 17RPJ and 18RTQ rebuilt by
it equal the pilot's z15 tiles (4,938, 3,012 and 6,272 tiles). National, z15 only, WebP q90: 7,210 blocks, 102,466
tiles, 119,755 km2, 396.2 MB (3.3 kB per km2; estimate 445 MB, range 260-650), 24 minutes with 6 workers. Detail
share of the water: mosaic 97.7 %, NOAA 0.55 %, OrbView-3 0.37 %, none 1.35 %; mosaic cloud masked 1.1 %. Gates passed:
NOAA 710 of 1,651 z15 tiles, OrbView-3 492 of 697. In pack 0.1.11 (optional; manifest layer `licence`).
Looked at (docs/screenshots/bs-z15-<place>-composite-national.jpg, imagery-s2 | composite; viewer:
bs-z15-<place>-composite-imgp.png): Bimini, Marsh Harbour, Fresh Creek, and two places not piloted, Staniel Cay
(Exumas) and Great Harbour Cay (Berry Islands). Sharper shores, channels and patch reefs; tone as imagery-s2; no
seam, cloud or tile-edge source switch seen; the mosaic's colour streaks at Great Harbour Cay (0034) do not show.
Over open deep water near-uniform tiles are snapped (0024 d) in both layers alike.

## EOX Sentinel-2 cloudless (owner request; `python scripts/eox_look.py`)
EOX publishes yearly cloudless Sentinel-2 mosaics at 10 m: 2016 and 2017 under CC BY 4.0, 2018 onward under
CC BY-NC-SA 4.0. The free route is the WMTS tile service (JPEG, native to z14); the full-resolution GeoTIFFs are sold.
Twelve z14 tiles per place and year were fetched (data/raw/eox-s2cloudless/, in the download log) and set beside the
pack (docs/screenshots/bs-z14-{bimini,bimini-s2-cloud,marsh-harbour,fresh-creek}-eox.jpg):
- 2017 (the free-licence year): water is painted one flat dark blue; only land is imagery. Of no use on the banks.
- 2024: water is imagery, at the same 10 m as imagery-s2, so no sharper; the banks show blotches and straight seams
  between scenes (bimini-s2-cloud) that the pack's median does not have, and it carries the non-commercial licence.
- Rejected as a source: it adds neither detail nor cleaner colour, and only tiles at z14 can be had for free.

## Found on the way: the reference read the wrong file in overlap strips (fixed)
orbview3.reference and reference_pan stacked their files in forward MGRS code order. gdalwarp draws later files on
top, so in the strips where tiles overlap the neighbour's median showed, while imagery-s2 (bahamas.py) and the depth
layers (sdb/layers.py) use reverse order so that the owning tile wins. The "cloud and shadow in imagery-s2 at
25.20-25.24 N, 78.97-79.01 W" reported in 0034 is in the neighbour's median, not in imagery-s2. Both readers now use
reverse order. The 0034 pilot measures, rerun with the fixed reader, barely move (bright and dark shares within 0.1
point per tile; 0034 has the new figures). Over the OrbView-3 scenes the two orders differ little (mean luma
difference 0-2.7 of 255; under 0.5 % of pixels by more than 20), so the imagery-orbview3 in pack 0.1.10 needs no
rebuild before its next build. The change for reference_pan (refl10) was not measured.

## Alternatives considered
- Option B, ship the sources as separate layers and let the owner switch (0034's recommendation): no build, but the
  viewer then shows one source at a time, with the mosaic's tone jumps and clouds on view.
- Option C, the EOX cloudless mosaics: rejected above.
- Blend sources per pixel (weighted average of detail): mixes dates in a pixel; moved sand bars would show twice.
- Pansharpen-style detail from the mosaic's own bands: the mosaic has no finer pan band; its luma is the detail.

## Weak points (after an independent review on 2026-12-02)
- Sharpness on real data rests on 9 sites, all in the Abacos, against a turbid 2019 reference. The detail scale rests
  on the band test, which assumes imagery-s2's blur is 1.75 px everywhere (its measured median; 0.75-4.0 by site).
- The gate has no positive check: nobody has looked, blind, at whether the NOAA and OrbView-3 tiles it rejects are
  really turbid or changed. A tile with a plume over part of it can still pass. Sources switch at z15 tile edges
  without feathering; no edge was seen in the places looked at.
- The cloud mask's recall was not measured on hand-labelled blocks; haze is not masked (weak in the detail: the
  ratio is clipped and haze has little fine texture), nor are cumulus shadows beyond 150 m of the cloud.
- The size is scaled from four tiles chosen for their sources, whose cost per km2 differs by a factor of 2.5.
- Would change the choice: a national build that shows seams or cloud the pilot did not, or the owner finding the
  layer no sharper than imagery-s2 on the phone (the iPhone check comes after this layer).

## Consequences
- The layer carries the mosaic's licence (CC BY-NC-SA 4.0) and its own attribution naming every source; it is an
  optional file, off by default (0034 decision 2 as amended). imagery-s2, imagery-noaa and imagery-orbview3 stay free
  layers and unchanged.
- Nothing is in a pack yet; the pilot files are in data/work/bahamas/composite-pilot/.
- A national build needs a module beside orbview3.py (block reader, registration, gates and mask from
  scripts/composite_pilot.py), a manifest entry with `optional` and the licence, a style fragment and tests.
