# Satellite-derived depths, Great Bahama Bank, 30 m (thomas-gbb-sdb)

Checked 2026-12-25 by opening it (docs/research/2026-12-25-bahamas-sources-review.md). Input of our depth model since 2026-12-25 (decision 0059, switched on for the next Bahamas build).

- Record: https://doi.org/10.6084/m9.figshare.22270591 ("Bahamas SDB DEM", published 2025-04-28). Paper:
  doi:10.1109/TGRS.2022.3192825. The same set sits behind a subscription at IEEE DataPort (10.21227/dwex-hm52); use figshare.
- Endpoint: https://ndownloader.figshare.com/files/39602818 (Bathymetry.zip, 1.75 GB, md5
  52b36bbae79ee06d986c2336e3b9e2a5). HEAD is refused (403); range GET works, so single members can be read (375 MB for two).
- Format: GeoTIFF float32, 1/3600 degree. Separate median, mean, count, spread and maximum. Used here: median
  (sha256 3343096c...63604c8) and count (59cedbd3...cdcf69).
- Coverage: 91,357 km2, 79.32-74.82 W, 21.72-26.05 N. The title says Andros; it is most of the Great Bahama Bank.
- Method: 221 Landsat 8 scenes fitted to 224 ICESat-2 tracks. **Not independent** of our own depths (same laser).
- Datum: about mean sea level; tile offsets against ours -0.53 to +0.26 m. No value under 1 m, cap 30 m.
- Licence: Apache 2.0 in the DataCite record; the figshare API field is empty. Keep the notice, state changes.
- Key/account: no
- Use: one input of our own depth model from about 5 ft of water down (0059); the grid itself is not packed. Also the second opinion of plan step 3.
- Status: V.
