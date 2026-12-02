# 0033 Bahamas: OrbView-3 1 m imagery on the Andros east coast and at Freeport (optional layer; adds to 0022)
Status: ACCEPTED (owner, 2026-12-02)
Date: 2026-12-02

## Owner ruling (2026-12-02)
Accepted as proposed: the optional imagery-orbview3 layer from the six pan scenes, as in the decision below; the
multispectral scenes are not drawn.

## Context
Owner, 2026-12-01: the Bahamas pack lacks imagery detail, above all around Andros, Bimini, the Abacos, Grand Bahama
and the Berry Islands. 0032 found one free, redistributable source sharper than Sentinel-2 outside the NOAA Dorian
aerials: the USGS OrbView-3 archive (GeoEye 2003-2007, public domain), about a dozen clear scenes, behind a free USGS
account. The owner signed in; 12 scenes were downloaded on 2026-12-02 (1.58 GB, docs/sources/usgs-orbview3.md):
- 6 panchromatic, 1 m: a strip of five down the Andros east side (2005-10-10) and the clearest of 27 Freeport passes
  (2005-05-14);
- 6 multispectral, 4 m: Fresh Creek (2006), four rows of a strip down the west of Andros (2005), the Abaco Marls
  (2006).
There is no scene over Bimini or the Berry Islands in that archive.

## Decision
1. One optional layer, `tiles/imagery-orbview3.pmtiles` (z15-17, WebP q90, 204 MB), from the six pan scenes; own
   source entry and attribution "OrbView-3 imagery courtesy of USGS / GeoEye, public domain" (0022 rule). It draws
   above imagery-s2 and under the NOAA aerials; like them it ships only when named in GISNAV_OPTIONAL_LAYERS.
2. Geometry: the scenes' RPCs at sea level, then one shift per scene onto the Sentinel-2 composite, measured by
   phase correlation in 2.5 km windows (`gisnav.imagery.orbview3.register`).
3. Colour: the Sentinel-2 composite's colour and brightness, times the pan detail finer than 10 m (pan / pan blurred
   to 10 m, limited to 0.6-1.8). The layer therefore matches the picture around it and a cloud shadow leaves no trace.
4. Transparent: land, water outside the imagery mask (0021), and cloud (pan far brighter than the Sentinel-2 median of
   the visible and near-infrared bands, grown by 150 m).
5. The six multispectral scenes are not drawn.

## Results (build of 2026-12-02; data/work/bahamas/orbview3/scenes.json, build-report.json)
- 505.9 km2 of clear water imaged, 11,347 tiles. The Andros strip runs just inside the east coast: it covers the
  creeks and the three bights, not the reef or Fresh Creek town. Footprints:
  docs/screenshots/bs-orbview3-footprints.png.
- Position before the shift, against Sentinel-2: 7 to 24 m (the Andros strip drifts from 7 m in the south to 24 m in
  the north; Freeport 10 m). After it: under 1 m left, spread between windows 0.4-2.4 m (68 to 101 windows a scene).
- Cloud removed: 0 to 27 % of a scene's water (South Bight and Middle Bight scenes most).
- Side by side with Sentinel-2 at z16: docs/screenshots/bs-z16-stafford-creek-orbview3-vs-s2.jpg,
  bs-z16-middle-bight-orbview3-vs-s2.jpg, bs-z16-freeport-lucaya-orbview3-vs-s2.jpg. Near shores, creeks and flats
  the gain is plain (channels a few metres wide appear). Over open sand and seagrass it is small and the pan's
  sensor noise shows as grain.
- The multispectral scenes register as well as the pan ones (3 to 11 m before, under 1 m after) but test renders
  were worse than Sentinel-2: haze and cloud shadow over the water, and at 4 m little that 10 m does not show.

## Alternatives considered
- Draw the multispectral scenes too (a second file, z15): needs a haze and shadow mask that two attempts did not
  give; the 2005 colours would also differ from the Sentinel-2 picture around them. Not done; the scenes stay on disk.
- Level 1GST (already rectified by the vendor) instead of Level 1B: same pixels; 1B with RPCs lets the pipeline
  place them itself and measure the error.
- Colour the pan with the multispectral scene of the same pass: only Fresh Creek has both, and the dates differ.
- Ship 1 m everywhere it exists (more scenes): the previews of 110 scenes showed cloud on most (0032).

## Consequences
- An optional 204 MB layer for 506 km2. Rebuild: `python -m gisnav.imagery.orbview3 build` (10 minutes, no network;
  needs the scenes, the imagery-s2 medians and the 10 m reflectance tiles of gisnav.sdb).
- A new scene is one line in `orbview3.SCENES` and one download through the owner's browser.

## Weak points; what would change this
- The pictures are from 2005: sand bores, cuts and docks have changed. Colour is 2024-2026, detail is 2005; where
  the bottom moved the two disagree and the result is a blend, not a picture of any one day.
- One shift per scene: a scene's own distortion (under 2.4 m between windows) stays in.
- Grain over open water (above). If it bothers on the phone: draw the layer only within some distance of land, or
  blur the pan where the water is deeper than a few metres.
- Not yet looked at in the viewer or on the phone; the layer is built and in the pack folder, the style entry is in,
  and a screenshot view exists (scripts/screenshots.py, `bs-z16-middle-bight-orbview+imgp`).
