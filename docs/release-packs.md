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
Map data in these packs:
- Public domain (US Government works): USGS 3DEP, NHD, PAD-US and NWIS; NOAA ENC and NOAA NGS imagery; USDA NAIP;
  USFS (tree canopy cover), USFWS (National Wetlands Inventory), LANDFIRE, NPS, BLM.
- OpenStreetMap data, ODbL 1.0: (c) OpenStreetMap contributors.
- Copernicus Sentinel-2 data (contains modified Copernicus Sentinel data); GEBCO grid (public domain).
- RIDB (Recreation.gov) open data.
Attribution for each layer is shown in the map's footer.
