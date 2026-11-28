# iPhone setup: web viewer over Wi-Fi (owner checklist)

Reader: the owner. Goal: open the pack viewer on the iPhone from the laptop over Wi-Fi, with HTTPS trusted and a
working GPS dot, then test what still works with Wi-Fi off. **Not for navigation**: the viewer is for planning only.

Do the one-time steps (A, C, D, E, F) once. After that, a session is just B, then G.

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

Without this step the profile is installed but Safari still warns, and the service worker (offline cache) will not run.

## F. iPhone, one time: open the viewer, allow location, add to Home Screen

1. Safari: `https://<laptop-ip>:8443/`. There must be **no** certificate warning now. If there is, redo E.
2. Check the red **NOT FOR NAVIGATION** banner at the top. Tap **Layers**, pick the pack.
3. Position: **Phone GPS** > Safari asks to use your location > **Allow** (and in Settings > Privacy & Security >
   Location Services > Safari Websites: **While Using the App**, Precise Location **on**).
4. Check: a blue dot with a pale accuracy circle appears at your position (outdoors or near a window). Tap
   **Centre** to jump to it. Write down the accuracy shown in the panel (for example `±8 m`).
5. Share button > **Add to Home Screen** > Add. Open gisnav from the Home Screen icon. The Home Screen app has its
   own storage and asks for location permission again: allow it.

The certificate is valid until early 2029 (mkcert default, 2 years 3 months). If the laptop's IP changes, the server
makes a new certificate from the same CA automatically; the iPhone needs nothing new.

## G. Wi-Fi-off test (stopgap finding; the native app is the real offline answer)

The viewer keeps a best-effort copy of what you have already viewed (service worker cache). It cannot show map areas
or zoom levels you never opened while connected.

1. In the **Home Screen app**, connected to the laptop: pan and zoom over the area you want, at every zoom level you
   want offline. Switch Day/Night once if you want both. Wait until everything has drawn.
2. Swipe the app away (force quit). Turn on **Airplane Mode** (or turn Wi-Fi off in Settings).
3. Open the app from the Home Screen again.
4. Record, in a note or in docs/phase0-log.md via the main session:

   | item | result |
   | --- | --- |
   | iPhone model, iOS version | |
   | date, pack id and version | |
   | app opens offline (yes/no, error text) | |
   | banner visible | |
   | areas/zooms viewed before: render? | |
   | areas/zooms not viewed before: blank? (expected) | |
   | labels (text) show | |
   | GPS dot appears offline (Airplane Mode with Location on) and its accuracy | |
   | same test again the next day (iOS may evict the cache) | |

5. Turn Airplane Mode off afterwards.

Headless result on the laptop (Chromium, 2026-11-28): with the server stopped after one warm visit, the viewer shell,
styles, glyphs, sprites and every previously viewed tile replayed from the cache; zoom levels not viewed before
stayed blank. Safari on iOS has not been tested yet; that is this step.

## H. Boat NMEA (optional)

If the NMEA bridge is running on the laptop, Position: **Boat NMEA (Wi-Fi)** shows the boat's position (green dot,
heading arrow) and AIS targets (orange triangles; tap one for name, MMSI, SOG, COG). A grey dot with "stale fix" means
the boat feed is old; after 10 s without a good fix the viewer switches to the phone's GPS until the feed returns.

## Troubleshooting

- iPhone cannot load the page: same network? Wi-Fi profile Private? Firewall allowed for Private? Try
  `https://<ip>:8443/packs` in Safari: it should show JSON.
- Server log says `refused client`: the request came from a non-private address (for example a VPN). Turn the VPN off.
- No GPS dot: the page must be `https://` with no certificate warning; check Location Services for Safari Websites.
