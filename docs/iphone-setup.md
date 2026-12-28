# iPhone setup: the gisnav web viewer (owner checklist)

Reader: the owner (and friends, from section F on). Goal: the web viewer installed on the iPhone from its fixed
address, packs stored on the phone, and the map working with no laptop and no network (decision 0011).

What changed on 2026-11-29: the viewer now lives at **https://pr9r77kvmb-eng.github.io/gisnav/** (GitHub Pages)
and keeps whole packs on the phone. The laptop is needed only to download or update a pack over Wi-Fi. The old
Home Screen icon that opened `https://192.168.1.154:8443/` is a different app with its own storage: delete it once
the new one works (long-press > Remove App > Delete from Home Screen).

Laptop steps (A, B) and certificate steps (C, D, E) are only for downloading packs from the laptop over Wi-Fi. You
already did C to E once; they stay valid. Friends who import pack files from Files skip A to E.

## A. Laptop, one time: trust the certificate on this PC (optional, for desktop browsers)

The server makes its own certificate authority (CA) with mkcert in `data\certs\ca\` the first time it starts.
Desktop browsers show a warning until that CA is trusted. To trust it (PowerShell, in the repo folder):

```powershell
$env:CAROOT = "$PWD\data\certs\ca"
& "$env:USERPROFILE\gisnav-tools\mkcert.exe" -install
```

Windows shows a security warning "You are about to install a certificate from a certification authority" -> **Yes**.
Undo later with the same two lines and `-uninstall`. Firefox keeps its own store; mkcert updates it only if
Firefox's `certutil` is found, otherwise import `data\certs\ca\rootCA.pem` in Firefox settings > Certificates.

Keep `data\certs\ca\rootCA-key.pem` on this laptop only. Anyone with that file can make certificates your iPhone
trusts for any website. It is git-ignored and the server never serves it. If it ever leaks: remove the profile on the
iPhone (step D, Remove Profile), delete `data\certs\`, restart the server, and redo C to F.

## B. Laptop, each session: start the server

1. Plug the laptop in.
2. PowerShell in the repo folder:
   ```powershell
   . .\scripts\env.ps1
   python -m gisnav serve
   ```
3. It prints the addresses, for example:
   ```
     viewer   https://192.168.1.154:8443/
     CA cert  https://192.168.1.154:8443/ca.pem
   ```
   The first address is the laptop's Wi-Fi/Ethernet IP. To find it yourself: `ipconfig`, adapter "Wireless LAN
   adapter Wi-Fi", line "IPv4 Address". The server listens on that address and on 127.0.0.1 only, never on every
   interface, and refuses clients outside private address ranges. Stop it with Ctrl+C.
4. **Windows Firewall prompt** (first run only, "Windows Defender Firewall has blocked some features of this app",
   app `python.exe` in `miniforge3\envs\gisnav`): tick **Private networks** only, untick Public, click **Allow access**.
   - The Wi-Fi network must be set to Private: Settings > Network & internet > Wi-Fi > (your network) >
     Network profile type > **Private network**. On a Public network the phone cannot connect.
   - If you clicked Cancel: Control Panel > Windows Defender Firewall > Allow an app or feature through Windows
     Defender Firewall > Change settings > find `python.exe` (the gisnav one) > tick Private only > OK.
5. **Sleep while serving**: the server stops answering when the laptop sleeps.
   - Settings > System > Power & battery > Screen, sleep & hibernate timeouts > "When plugged in, put my device to
     sleep after" > **Never**. The screen may still turn off; that is fine.
   - Or in PowerShell (same effect; the second line restores a 30 min timeout afterwards):
     ```powershell
     powercfg /change standby-timeout-ac 0
     powercfg /change standby-timeout-ac 30
     ```
   - Lid closed while plugged in (optional, keeps serving with the lid shut):
     ```powershell
     powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
     powercfg /setactive SCHEME_CURRENT
     ```
     Undo: same with `1` (sleep) instead of `0`. Unverified whether this needs an administrator prompt on your
     account; if it errors, use Control Panel > Power Options > Choose what closing the lid does.

The iPhone must be on the same network as the laptop. Hotel and guest Wi-Fi often block devices from seeing each
other; then join the laptop to the iPhone's Personal Hotspot instead (the laptop gets a `172.20.10.x` address) or use a
travel router.

## C. iPhone, one time: download the CA profile

1. On the iPhone, in **Safari** (not Chrome), open `https://<laptop-ip>:8443/ca.pem`.
2. Safari warns "This Connection Is Not Private" (expected: the CA is not trusted yet). Tap **Show Details** >
   **visit this website** > **Visit Website**.
3. "This website is trying to download a configuration profile. Do you want to allow this?" > **Allow** > Close.

## D. iPhone, one time: install the profile

Settings > General > **VPN & Device Management** > under Downloaded Profile, tap the `mkcert ...` profile >
**Install** > enter the passcode > **Install** > **Install** > Done. (Recent iOS also shows a "Profile Downloaded"
shortcut at the top of Settings.)

## E. iPhone, one time: enable full trust

Settings > General > About > **Certificate Trust Settings** (at the bottom) > under "Enable full trust for root
certificates", turn **on** the `mkcert ...` certificate > **Continue**.

Without this step the profile is installed but Safari still warns, and the Pages app cannot download from the laptop.

## F. iPhone: install the viewer and store a pack

1. Safari: open **https://pr9r77kvmb-eng.github.io/gisnav/**. A first run says "No packs on this device yet".
2. Share button > **Add to Home Screen** > Add. Open **gisnav** from the Home Screen icon and do the rest there (the
   Home Screen app has its own storage, separate from Safari tabs).
3. Tap **Menu** > **Storage**. Check "Persisted": iOS may answer **no** at first; it may change to yes after the app
   has been used for a while. Tap **Ask again** after a pack is stored.
4. Get a pack, one of:
   - **Online** (GitHub release): under **Get packs online** tap **Download** next to the pack. Keep the app open and
     the screen on until the log says "every file checked against the manifest". If it stops, tap Download again: it
     resumes.
   - **From Files** (no laptop; a friend's copy or files from a release): put the pack's `.tar` files in Files,
     then **Import from Files** > select all the `.tar` files of the pack at once > Open. The log names any file
     still missing.
5. **Close**. The map opens the stored pack. Its name in the Pack list has no "from server" note.

## F2. Updating the viewer and the packs (no reinstall)

Never delete the Home Screen icon to update: on iOS that deletes every stored pack with it (decision 0042).

- **Viewer**: open gisnav with a connection. When a new version is ready a banner says "A new version of gisnav is
  ready"; tap **Update now** (the app reloads; packs, tracks and settings stay). To check by hand: Menu > Storage >
  **Check for app update**. A deploy can take up to 10 minutes to reach the phone.
- **Packs**: Menu > Storage > **Update all packs**. It fetches changed files only; the map keeps the old version of a
  pack until the new one is complete. Packs imported from Files are updated by importing the new files.
- An installed app from before 2026-12-02 shows no banner yet: open it online, wait about 10 s, then Menu > Storage:
  "A new version of the viewer is ready" > **Update now**. If that line does not appear, swipe gisnav away, open it
  again online and look again (iOS checks for a new version when the app starts).

## G. Offline test (the check for the 2026-11-29 blank-map bug)

1. With south-florida stored (F4), turn on **Airplane Mode**. Leave Location Services on.
2. Swipe gisnav away (force quit). Open it again from the Home Screen icon.
3. Pan and zoom at every zoom level, from the whole region down to the closest zoom, over:
   Key Largo, Biscayne Bay, Key West, the Dry Tortugas.
4. Tap **Menu** > **GPS**: the blue dot appears (outdoors or near a window).
5. Menu > Storage > **Verify** next to the pack: it should say "OK".
6. Record, and send it to the main session:

   | item | result |
   | --- | --- |
   | iPhone model, iOS version | |
   | date, pack id and version (Storage screen) | |
   | app opens in Airplane Mode after force quit (yes/no, any message) | |
   | Key Largo: every zoom draws (yes/no; which zooms blank) | |
   | Biscayne Bay: every zoom draws | |
   | Key West: every zoom draws | |
   | Dry Tortugas: every zoom draws | |
   | labels (text) and symbols show | |
   | GPS dot offline, accuracy shown | |
   | Storage: Persisted yes/no, used / quota | owner 2026-11-29, Biscayne test pack: 490.7 MB used of 41.23 GB (0017 limit: 80 % = 32.98 GB for all packs) |
   | Verify result | |
   | same test the next day without opening the laptop | |

7. Turn Airplane Mode off afterwards.

Headless result on the laptop (2026-11-29): in Chromium, the fixture pack downloaded into storage, then rendered
with the server stopped and the network off, after a reload and after closing and reopening. Verify read a tile from
every archive. Deleting a stored file showed the "pack is incomplete" message, not a blank map. Playwright's Windows
WebKit cannot write OPFS at all, so the full WebKit run happens on the macOS CI job before each Pages deploy. iOS
itself is this test.

## H. Tracking test (web viewer, after G)

Recording works only while gisnav is open on screen. **Record** keeps the screen awake by itself, so the phone does not
lock on its own. The power button, or another app in front (a call, Messages), still stops the position: iOS does that
to every web app. That time is drawn as a thin dashed line, never as a path taken.

1. Outdoors, GPS on. Tap **Menu** > **Rec**: it turns red ("● Rec") and the Menu button shows a red dot. Walk or drive for about 5 minutes.
2. Lock the phone for 2 minutes while moving, then unlock and reopen gisnav: Rec is still red, and the locked time is
   a thin dashed line.
3. Force quit gisnav while Rec is on, reopen it: the same track continues.
4. Tap **Menu** > **Rec** to stop. **Route** > **Tracks**: the track shows distance (nm), duration and points. Rename it, change its colour,
   tap **Hide all past tracks**, then show it again. Force quit and reopen: the hidden/shown state stays.
5. **GPX** (or **Share GPX**): save the file to Files and open it, or AirDrop it to the laptop.
6. The screen test: section H2.
7. Record, and send it to the main session:

   | item | result |
   | --- | --- |
   | track draws live while walking (yes/no) | |
   | after a 2-minute lock: dashed gap, recording resumed (yes/no) | |
   | after force quit: same track resumed (yes/no) | |
   | distance looks right (nm shown vs. known route) | |
   | show/hide, colour, rename, hide all: work and persist (yes/no) | |
   | GPX: which button worked (GPX / Share GPX), file opens elsewhere (yes/no) | |

Headless result on the laptop (2026-11-29): tests/test_viewer.py::test_tracking_logging_gaps_persistence_and_gpx
(Chromium, mocked GPS) covers logging, the gap line, resume after reload, persistence, GPX contents and delete.

## H2. Screen test: Record keeps the screen on (5 minutes)

1. iPhone Settings > Display & Brightness > **Auto-Lock** > **30 seconds**. Low Power Mode off. In gisnav (opened from the
   Home Screen icon) Route > Tracks: **Keep screen awake when not recording too** is off.
2. **Menu** > **Record**, then lay the phone down and do not touch it for 2 minutes. The screen must stay on.
3. Force quit gisnav while recording and open it again. A red box asks for one tap: tap the map once, the box goes.
   Leave the phone for 1 minute: the screen must stay on.
4. **Menu** > **Record** to stop. Leave the phone: it must lock again after about 30 seconds.
5. Repeat step 2 with **Low Power Mode** on (Settings > Battery). Then put Auto-Lock and Low Power Mode back.

   | item | result |
   | --- | --- |
   | 2: screen stays on while recording (yes/no) | |
   | 3: box asked for a tap, screen stays on after it (yes/no) | |
   | 4: phone locks again after the stop (yes/no) | |
   | 5: stays on in Low Power Mode (yes/no; any red box) | |

If the screen locks in step 2 with no red box: turn off **Adaptive Power** (Settings > Battery > Power Mode; on by default
on iPhone 17 models) and try again. A web app cannot see that iOS ignored the request.

## Troubleshooting

- **The laptop server's own page** (`https://<laptop-ip>:8443`, B) lists its packs as "from server" in the Pack list;
  if it does not load, is the server running, on the same network? `https://<laptop-ip>:8443/packs` should show JSON
  with no certificate warning (if it warns, redo E).
- Server log says `refused client`: the request came from a non-private address (for example a VPN). Turn the VPN off.
- **"Pack ... is incomplete or unreadable"**: iOS removed some stored files, or an import missed a volume. Tap
  Download again (from the laptop) or Import files.
- **"Not enough storage"**: free space on the iPhone, or delete a pack in Storage.
- No GPS dot: Settings > Privacy & Security > Location Services > Safari Websites: While Using the App, Precise on.
