# iPhone app: cloud build and install (owner steps)

**Unsupported since decision 0025 (2026-11-30).** The native app is frozen; the HTML web viewer is the only supported
app. This guide is kept for reference: anyone may build and sideload the app at their own effort.

Reader: the owner. Goal: build the GisNav iPhone app on GitHub's Macs from this Windows laptop, install it with a free
Apple ID, and keep it from expiring.

Facts below were checked on 2026-11-28 (sources at the end). Claude Code does not create accounts or repos and does
not push; you run every step here.

You need: a free GitHub account (sign up at https://github.com/signup if you have none), your Apple ID (free), the
iPhone, its USB cable, this laptop.

## 1. Create the GitHub repo and push (one time; done)

Done on 2026-11-28: the repo is https://github.com/pr9r77kvmb-eng/gisnav, made public the same day (decision 0006).
The steps are kept for reference; a new repo would be created the same way.

1. On https://github.com/new: Repository name `gisnav` (any name), **Private**, and do **not** add a README,
   .gitignore or licence (the repo must start empty). Click **Create repository**.
2. PowerShell on the laptop (replace `<you>` with your GitHub user name):
   ```powershell
   cd "C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV"
   git status                      # should say: On branch main, nothing to commit
   git remote add origin https://github.com/<you>/gisnav.git
   git push -u origin main
   ```
   Git for Windows opens a browser window to sign in to GitHub the first time (Git Credential Manager). data/ and
   packs/ are git-ignored, so no map data or certificates are uploaded. Later pushes: `git push`.

## 2. Run the workflow and download the IPA

1. A push that changes `ios/` or `.github/workflows/ios-build.yml` starts the build. To start it by hand: repo page >
   **Actions** > **ios-build** > **Run workflow** > branch `main` > **Run workflow**. (If Actions asks you to enable
   workflows, click the green button.)
2. Wait for the green tick (estimate 10-20 minutes; not yet measured). A red cross: open the run, read the first
   failing step, and send the log to Claude Code.
3. Open the finished run > **Artifacts** > **GisNav-unsigned-ipa** downloads a zip. Unzip it; it holds
   `GisNav-unsigned.ipa` and `GisNav-unsigned.ipa.sha256`. Optional check (must match the .sha256 file):
   ```powershell
   (Get-FileHash .\GisNav-unsigned.ipa -Algorithm SHA256).Hash.ToLower()
   ```
   Artifacts are kept 14 days.

The IPA is unsigned on purpose. Sideloadly or SideStore signs it with your Apple ID.

## 3. Install with Sideloadly on Windows (first install)

Prerequisites, one time:
1. iTunes and iCloud from Apple's website, not the Microsoft Store. If the Store versions are installed, uninstall
   them first (Settings > Apps > Installed apps). Downloads: iTunes 64-bit https://www.apple.com/itunes/download/win64,
   iCloud: the "Web iCloud" link on https://sideloadly.io.
2. Sideloadly from https://sideloadly.io (Windows installer). Version checked: 0.71.0.
3. iPhone: a passcode must be set. Connect by USB, unlock, tap **Trust This Computer**, enter the passcode.

Install:
1. Open Sideloadly. Your iPhone appears in the device list.
2. Drag `GisNav-unsigned.ipa` into Sideloadly.
3. Apple ID field: your Apple ID. Click **Start** and enter the Apple ID password when asked (Sideloadly signs in to
   Apple to create a free 7-day development certificate). If it reports that the bundle ID is not available, open
   **Advanced options**, tick a bundle-ID change (any unique reverse-DNS name, e.g. `local.<yourname>.gisnav`), Start
   again.
4. **Developer Mode** (iOS 16 and later, one time): Settings > Privacy & Security > scroll to the bottom >
   **Developer Mode** > on > **Restart**; after the restart tap **Turn On** and enter the passcode. The switch only
   appears after a development-signed app has been installed or the phone has been paired with a developer tool, so
   do this after the first Sideloadly install.
5. **Trust the developer profile** (one time per Apple ID): Settings > General > **VPN & Device Management** > under
   Developer App, tap your Apple ID > **Trust "<Apple ID>"** > **Trust**.
6. Open GisNav. iOS asks for Location ("While Using the App") and, at the first sync or NMEA connection, Local
   Network: tap **Allow** for both.

## 4. Weekly re-sign (current method) and SideStore (not working at present)

**Current method (since 2026-11-28): re-sign with Sideloadly every week.** SideStore sign-in fails with Apple HTTP 503
(SideStore issue #1745, seen since 2026-11-20). Until that is fixed:
1. Within 7 days of the last install, connect the iPhone to the laptop and repeat section 3, steps 1-3, with the newest
   `GisNav-unsigned.ipa` (or the same one). Keep the bundle id `local.gisnav.offline` (the default): Sideloadly then
   replaces the app in place and the stored packs stay.
2. The current install expires about 2026-12-06. A new IPA (built by the ios-build workflow after a push) is installed
   the same way.

SideStore, for when issue #1745 is fixed: Sideloadly re-signs only with the laptop at hand; SideStore re-signs on the
iPhone itself.
1. Laptop: install **iloader** (https://iloader.app, Windows MSI). It needs iTunes (step 3.1).
2. iPhone: install **LocalDevVPN** from the App Store (https://apps.apple.com/app/localdevvpn/id6755608044), open it,
   **Connect**, allow the VPN configuration.
3. USB-connect the iPhone, open iloader, sign in with your Apple ID, select the iPhone, **Install SideStore (Stable)**.
4. iPhone: Settings > General > VPN & Device Management > trust your Apple ID (as in 3.5); Developer Mode on if not yet.
5. Open SideStore, sign in with the same Apple ID. In **My Apps**, tap the **7 DAYS** counter next to SideStore to
   refresh it once (answer **Yes** / **Refresh Now** to certificate prompts).
6. Put GisNav under SideStore: copy `GisNav-unsigned.ipa` to the iPhone (AirDrop is not available from Windows;
   upload it to iCloud Drive at https://www.icloud.com and it appears in the Files app), then in SideStore
   **My Apps** > **+** > pick the IPA. SideStore may give it a new app ID (one of your 10 per week). Remove the Sideloadly-installed copy if two
   GisNav icons appear (its packs are in that copy's own folder; re-import or re-sync them).
7. Refresh: keep LocalDevVPN connected and open SideStore every few days, or let its background refresh run.
   Optional automation (community guides, unverified): Shortcuts > Automation > Time of Day, daily > action
   SideStore "Refresh All Apps", **Run Immediately**, notifications off.

## 5. Limits and the expiry risk

- Free Apple ID: **3 active sideloaded apps** at a time (SideStore counts as one, so SideStore + GisNav = 2), **10
  app IDs per 7 days** (each new bundle ID or reinstall under a new ID uses one), and apps **expire 7 days** after the
  last signing. App Store apps such as LocalDevVPN do not count.
- An expired app does not open until it is re-signed. Re-signing (SideStore or Sideloadly) talks to Apple's servers,
  so it needs internet; SideStore also needs LocalDevVPN connected.
- **Trips longer than 7 days without internet: the app will stop opening, and there is no free way around it.**
  Refresh in SideStore the day you leave (this restarts the 7 days). Keep the packs also usable another way:
  the web viewer saved in Safari (see docs/iphone-setup.md, only if its offline-cache test passed) or QField
  (docs/qfield.md).
- A paid Apple Developer account (USD 99/year) gives 1-year signing; it is outside the free-only rule.

## 6. GitHub Actions minutes

- Private repo on GitHub Free: USD 12 of Actions compute a month is included; macOS runners cost USD 0.062 a minute
  (Linux 0.006), so about **190 macOS minutes a month**, about 10-15 builds at 10-20 minutes each (estimate). Without
  a payment method, builds simply stop when the allowance is used up; nothing is charged. Artifact storage: 500 MB
  included; the 14-day retention keeps IPAs within it.
- Public repo (this repo, public since 2026-11-28, decision 0006): standard GitHub-hosted runners are free and
  unlimited for this use, macOS included. Anyone can read the code; no data, keys or certificates are in the repo.
  The private-repo budget above applies only if the repo is made private again.
- To save minutes: the build runs only on pushes that touch `ios/` or the workflow, and a newer push cancels a
  running build of the same branch. Use **Run workflow** when you just want a fresh IPA.

## 7. Using the app

- **Import a pack**: copy a pack folder (e.g. `packs\south-florida`) or a .zip of it to the iPhone (iCloud Drive, or
  Files > On My iPhone > GisNav via Finder/iTunes file sharing), then in GisNav tap **Import** and pick it. Every file
  is checked against the manifest's SHA-256 before the pack replaces an older copy.
- **Sync from laptop**: start the server (`python -m gisnav serve`, docs/iphone-setup.md section B), in GisNav tap
  **Sync**, enter `https://<laptop-ip>:8443`, **Load packs**, tap a pack. Only files whose SHA-256 changed are
  downloaded, into a temporary folder; they are verified, then the pack is swapped in. Unchanged files are reused.
- **Trusting the laptop server** (HTTPS with the mkcert certificate). The app never turns off certificate checks.
  It accepts the server in one of three ways:
  1. Best: the mkcert root CA profile installed and fully trusted on the iPhone (docs/iphone-setup.md sections C-E;
     Settings > General > About > Certificate Trust Settings). Then the app trusts the server with no prompt.
  2. Import the root CA into the app: put `data\certs\ca\rootCA.pem` (public certificate only, never
     `rootCA-key.pem`) on the iPhone, then Sync > **Import mkcert root CA**.
  3. Approve the certificate once: the app shows its SHA-256 fingerprint; compare it with the laptop's:
     ```powershell
     python -c "import ssl,hashlib;print(hashlib.sha256(ssl.PEM_cert_to_DER_cert(open(r'data\certs\lan.pem').read())).hexdigest())"
     ```
     Trust only if they match. The server makes a new certificate when the laptop's IP changes; then approve again
     (option 1 or 2 avoids this). Settings > **Forget approved server certificates** removes approvals.
- **Map**: day/night toggle (moon/sun), **Layers** (groups from the style's `gisnav:group`), **Locate**.
- **NMEA over Wi-Fi** (Settings): host, port (default 10110), TCP or UDP. TCP connects to the gateway. UDP listens for
  datagrams sent to the iPhone's own IP; UDP broadcast does not reach the app, because iOS requires the multicast
  entitlement, which a free Apple ID cannot get (docs/nmea-input.md). The dot follows NMEA after 10 s of continuous
  valid fixes and falls back to the phone GPS when the NMEA fix is older than 5 s (decision 0010); the label at the
  bottom shows the source. Test with the laptop NMEA simulator from workstream H.

## 8. Not in this spike (Phase 3 scope)

AIS decoding and targets (the app counts !AIVDM sentences only), Bluetooth GNSS, background location, tap-to-inspect,
display levels (base/standard/full), stale-dot greying and fix-age on the map, resumable downloads (Range).

## 9. What was not verified

Nothing here has been compiled or run yet: Swift cannot be built on Windows. The first CI run is the compile check.
Untested on a device: PMTiles rendering from a real pack, the ATS setting `NSAllowsLocalNetworking` with an in-app
trusted CA or approved certificate (if sync fails with error -1200 or -1202 while option 1 works, tell Claude Code),
SideStore background refresh, build time per run.

## Sources (checked 2026-11-28)

- MapLibre Native releases: https://github.com/maplibre/maplibre-native/releases (ios-v7.1.0, 2026-11-25); PMTiles
  doc at tag ios-v7.1.0: platform/ios/MapLibre.docc/PMTiles.md; SPM: https://github.com/maplibre/maplibre-gl-native-distribution
- Runner images: https://github.com/actions/runner-images (README; images/macos/macos-26-arm64-Readme.md, image 20261123)
- Actions billing: https://docs.github.com/en/billing/concepts/product-billing/github-actions
- Sideloadly: https://sideloadly.io (v0.71.0, web iTunes/iCloud requirement)
- SideStore: https://docs.sidestore.io/docs/installation/prerequisites, /docs/installation/install, /docs/faq
- iloader: https://iloader.app
- Apple: Developer Mode https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device;
  ATS https://developer.apple.com/documentation/security/preventing-insecure-network-connections and
  NSAllowsLocalNetworking; local network privacy TN3179
  https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy
