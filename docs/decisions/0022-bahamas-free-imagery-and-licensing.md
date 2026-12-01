# 0022 Bahamas: free imagery only, licensing per layer
Status: ACCEPTED (owner, 2026-11-30)
Date: 2026-11-30

## Context
The Bahamas pack mixes sources with different licences, and packs are shared with friends through GitHub Releases
(0014). The owner's brief allows free imagery only. Research F (data/work/bahamas/research/imagery-sources.md,
retrieved 2026-11-30) found:
- Sentinel-2 L2A (Copernicus legal notice, free and open): the only source covering the whole country.
- NOAA NGS Dorian 2019: about 15-25 cm, public domain (US Government work; NODD terms), 531 COGs, 35.4 GB, Abaco and
  Grand Bahama shores only, post-storm.
- Maxar Dorian: no longer hosted. Maxar Melissa 2025 (west Mayaguana only): CC BY-NC 4.0.
- Allen Coral Atlas mosaic (Planet, 4.77 m): CC BY-NC-SA, login, no redistribution. EOX cloudless 2016: CC BY 4.0;
  2018-2025: CC BY-NC-SA. OpenAerialMap: a few drone surveys of land (CC BY, CC BY-SA, CC BY-NC).

## Decision
- Ship only sources whose licence allows redistribution in a shared pack: Sentinel-2 (own composite) and NOAA
  Dorian. Attribution strings:
  - "Contains modified Copernicus Sentinel data 2024-2026"
  - "Imagery: NOAA National Geodetic Survey, Hurricane Dorian Emergency Response Imagery (2019)"
- One PMTiles file per source (`imagery-s2`, `imagery-noaa`), each with its own attribution in the manifest and
  style, so a layer can be dropped without rebuilding the others.
- CC BY-NC layers (Maxar Melissa, OAM NC surveys), if the owner ever accepts them: separate PMTiles files, off by
  default, with their NC attribution; never mixed into a free layer. None is proposed now (Maxar Dorian is gone;
  Melissa covers west Mayaguana only).
- Not used: Allen Coral Atlas (no redistribution), EOX 2018-2025 (NC-SA), paid sources.
- Vector layers and POI-derived data from OSM keep the ODbL attribution (0014).

## Alternatives considered
- Accept CC BY-NC for personal use: the packs are shared on GitHub, so NC terms would bind friends too. Owner
  question; default none.
- EOX 2016 (CC BY) as the S2 base instead of our composite: older (2016; the 2024 EOX layer even replaces much of the banks
  with dark ocean fill, research F); our composite is newer and tuned for water. Kept as a fallback only.

## Consequences
- High-res detail exists only on the Abaco and Grand Bahama strips.
- Separate per-source files add one source and one attribution per layer to the style; the size cost is a few KB.
- Optional sign-ups (owner said yes, 2026-11-30; the owner creates the accounts): Copernicus Data Space (S2
  quarterly mosaics), NASA Earthdata (ICESat-2 nearshore bathymetry, Landsat), Allen Coral Atlas (maps; the mosaic
  stays out, NC-SA). Each new source still needs its licence checked per layer before it enters a pack.
- CC BY-NC layers: owner ruling 2026-11-30: allowed, personal use. They follow the rule above (separate PMTiles
  files, off by default, NC attribution, never mixed into a free layer). Candidate: Maxar Melissa 2025 (west
  Mayaguana). The ruling covers CC BY-NC only: NC-SA (EOX 2018-2025) was not asked, and sources that forbid
  redistribution (Allen Coral Atlas mosaic) stay out.
