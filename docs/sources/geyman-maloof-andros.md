# Boat soundings and tide on the bank, north-west Andros (geyman-maloof-andros)

Checked 2026-12-25 by opening them (docs/research/2026-12-25-bahamas-sources-review.md). Tide maps in use since decision
0057 (gisnav.banktide); soundings not in use yet (plan step 6).

- Soundings: https://doi.org/10.1594/PANGAEA.911254 (add `?format=textfile`; sha256 6de4f789...e1e2d565faa1). 239,962
  echosounder depths, June 2017 and June 2018, 24.77-25.37 N, 78.07-78.33 W, 0.44-6.12 m. Some rows sit at 0, 0: drop them.
  Not tide-corrected
  (their difference from our depths follows the local tide); against ours a median 0.41 m deeper.
- Tide gauges: PANGAEA 911249 to 911253, five stations, 5-13 days each. Times are not labelled; they fit only as local
  summer time (UTC-4).
- Tide maps (data/raw/geyman-maloof-andros/, sha256 in gisnav.banktide.FILES and SHA256 beside the files):
  https://doi.org/10.1594/PANGAEA.911256, `phase.tif` (hours after Fresh Creek) and `amplitude.tif` (m), 100 m
  cells, 2,670 km2, UTM 17N.
- Paper: doi:10.1029/2019EA000958 (open access; author's copy at maloof.princeton.edu).
- Licence: CC BY 4.0. Attribution: "Geyman and Maloof (2020), PANGAEA"
- Key/account: no. Size: under 20 MB in all.
- Use: check of the satellite depths, never for fitting (plan step 6); tide correction west of Andros (step 1).
- Status: V.
