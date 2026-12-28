# Publishing packs on GitHub (owner steps)

Reader: the owner. Decisions 0014 (GitHub Releases) and 0031 (one-tap download through a Cloudflare Worker).
Claude Code builds everything on the laptop and pushes the repo when you say so. You do the account, upload and
deploy steps below.

## Once: switch on GitHub Pages
github.com/pr9r77kvmb-eng/gisnav > Settings > Pages > Build and deployment > Source: **GitHub Actions**.
After the next push to `main`, the viewer is at https://pr9r77kvmb-eng.github.io/gisnav/ (the `viewer-pages`
workflow tests it, then deploys it).

## Once: the download proxy (Cloudflare Worker, free)
1. Create a free account at dash.cloudflare.com/sign-up. The Workers free plan needs no card.
2. Workers & Pages > Create > Create Worker. Name it `gisnav-packs` > Deploy.
3. Edit code: replace everything with the contents of `tools/pack-proxy/worker.js` from this repo > Deploy.
4. Copy the Worker's address, for example `https://gisnav-packs.<your-subdomain>.workers.dev`, and give it to
   Claude Code.

## Each data release
1. Claude Code runs `python -m gisnav bundle --region <id>` for each pack, then
   `python -m gisnav release-index --tag data-YYYY.MM --proxy <Worker address>`.
   Output is in `packs\_dist\`: one folder per pack holding `.tar` volumes, plus `packs\_dist\packs.json`.
2. github.com/pr9r77kvmb-eng/gisnav > Releases > Draft a new release.
   - Tag: `data-YYYY.MM` (the same tag as step 1), "create new tag on publish", target `main`.
   - Title: "Data YYYY.MM".
3. Drag in every `.tar` from the newest folder of each pack, plus `packs\_dist\packs.json`. Each file must be under
   2 GiB; the bundles are.
4. Release note: paste the licence text below > Publish release.
5. Tell Claude Code the release is up. It checks one byte range through the Worker. The check is equivalent to:
   ```powershell
   curl.exe -s -D - -o NUL -r 0-1023 https://<Worker address>/data-YYYY.MM/<one volume name>.tar
   ```
   The answer must be `HTTP/1.1 206` with `access-control-allow-origin: *`. Claude Code then commits
   `src/gisnav/viewer/packs.json` and pushes, and Pages redeploys.
6. On the iPhone, open the viewer: Menu > Storage > Get packs online > Download.

Old releases can be deleted from the Releases page. Before deleting one, make sure the committed packs.json names
a newer tag.

## Release note (licences)
Map data in these packs (attribution for each layer is shown in the map's footer):
- Public domain (US Government works): USGS 3DEP, NHD, PAD-US, NWIS and the 2017 Lake Powell survey; NOAA NCEI
  CUDEM and NOAA NGS imagery; USDA NAIP; USDA Forest Service (tree canopy cover, recreation), LANDFIRE; USFWS
  National Wetlands Inventory; NPS; BLM; Bureau of Indian Affairs; NOAA Florida Keys National Marine Sanctuary (zones).
- NOAA Electronic Navigational Charts: free to use and redistribute under the NOAA ENC user agreement.
- OpenStreetMap data, ODbL 1.0: (c) OpenStreetMap contributors.
- Contains modified Copernicus Sentinel data (Sentinel-2), under the Copernicus data legal notice.
- GEBCO grid: public domain; GEBCO Compilation Group (2026) GEBCO 2026 Grid.
- Bahamas and South Florida satellite depths: our own estimate from Copernicus Sentinel-2 data, calibrated with NASA ICESat-2 ATL24
  (doi:10.5067/ATLAS/ATL24.003; no ICESat-2 data is in the pack); tide levels from NOAA CO-OPS predictions.
- Bahamas from 0.1.27 on:
  - TCarta satellite-derived bathymetry was used for the verification and enhancement of our own depth models. © TCarta, all rights reserved.
  - Bahamas SDB DEM (Thomas and others, doi:10.6084/m9.figshare.22270591), Apache License 2.0: used, changed, as an input of the depth model; the grid itself is not in the pack.
  - Bank tide: Geyman and Maloof (2020), PANGAEA (doi:10.1594/PANGAEA.911256), CC BY 4.0.
  - Lights: NGA List of Lights, Pub. 110 (2024), US Government work; beacons, buoys and some positions (c) OpenStreetMap contributors, ODbL 1.0.
  - Unverified rocks: MGCP Foundation Feature Data, Public Release, (c) UK MOD Crown copyright 2015.
  - Coral heads: found in Copernicus Sentinel-2 pictures; the detector was trained on heads drawn by Franceschini and others 2023 (BCO-DMO 932211), CC BY 4.0.
- Bahamas from 0.1.29 on: CBERS-4A pictures (c) INPE/CBERS, CC BY 4.0, changed: placed on Sentinel-2, joined and coloured from Copernicus Sentinel-2 data.
- State public records: Florida Fish and Wildlife Conservation Commission, South Florida Water Management District,
  Idaho Department of Fish and Game, Wyoming Game and Fish Department.
- Recreation.gov (RIDB) US Government open data.
- Fonts: Open Sans, Apache License 2.0.
