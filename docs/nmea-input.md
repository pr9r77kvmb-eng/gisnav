# NMEA over Wi-Fi: position, heading, speed and AIS from the boat

Status: design plus working test tools (src/gisnav/nmea/).
Verified = run in this repo's tests or on the laptop. Unverified = from documentation or forums only.

## 1. Transport: NMEA 0183 over TCP or UDP

Lines of ASCII, `$` (or `!` for AIS), comma fields, `*HH` XOR checksum, CRLF. One sentence per line.

| Mode | Who connects | Notes |
|---|---|---|
| TCP, gateway is server | app connects to gateway ip:port | Most reliable; usually limited client count (e.g. 3 on Digital Yacht WLN10, per its manual). Reconnect on loss. |
| UDP unicast | gateway sends to the app's IP | Needs the gateway to know the phone IP (often set in the gateway UI). |
| UDP broadcast | gateway sends to x.x.x.255 | App just binds the port. Needs the iOS multicast entitlement, see section 6. |

Ports are vendor choices, not a standard. Seen: 10110 (SignalK's NMEA 0183 TCP output; common default
in docs and apps), 2000 (Digital Yacht WLN10 default 192.168.1.1:2000, per its handbook), 1457 (example
YDWG-02 raw setting in a SignalK FAQ), 39150 (reported for some Quark-elec / Raymarine Wi-Fi setups, unverified).
The app must therefore take host, port and TCP/UDP as user settings, and offer "listen on UDP port" with no host.

Sources: [Signal K server NMEA 0183 output](https://unpkg.com/signalk-server@2.13.5/docs/built/features/navdataserver/navdataserver.html),
[WLN10 handbook](https://all-guidesbox.com/manual/1762991/digital-yacht-smart-wln10-product-handbook-8.html),
[SignalK FAQ (YDWG example)](https://github.com/SignalK/signalk-server/wiki/FAQ:-Frequently-Asked-Questions/e9135573fcbbeb7b0c7d2d9b7c024be687762776).

## 2. Sentences supported

| Sentence | Used for |
|---|---|
| RMC | position, SOG, COG, UTC time, status A/V (V = no valid fix). Primary fix sentence. |
| GGA | position, fix quality (0 = invalid), satellites, HDOP, altitude. |
| GLL | position fallback when no RMC/GGA. |
| VTG | SOG/COG (km/h and knots). |
| HDT / HDG | true heading / magnetic heading with deviation and variation (HDT preferred). |
| !AIVDM / !AIVDO | AIS from other vessels / own transponder. |

Everything else is ignored but counted as received. Units internally: knots on the wire, metres for the
rest of the project; the bridge emits knots and degrees, the viewer converts for display.
Lenient mode accepts a missing checksum (cheap gateways) but never a wrong one.

## 3. AIS decoding

Implemented: types 1/2/3 (class A position), 5 (class A static and voyage), 18 and 19 (class B), 24 (class B
static, parts A and B). Payload is 6-bit armoured; types 5 and 19 span two fragments (`!AIVDM,2,1,3,A,...`):
the decoder buffers by (sequence id, channel) until all fragments arrive. Class A name/type come from
type 5 and class B from type 24, so the bridge keeps a per-MMSI record and merges static data into
position messages. Lat 91 / lon 181 / SOG 1023 / COG 3600 / HDG 511 decode to null. `!AIVDO` is flagged `own`.

## 4. How NMEA 2000 boats reach Wi-Fi

NMEA 2000 is CAN bus and cannot be read directly. A gateway joins the backbone and serves either converted
NMEA 0183 text, the raw N2K frames in a vendor ASCII format, or SignalK. For this app prefer gateways that
output 0183 (position, heading, speed, AIS become RMC/GGA/VTG/HDT/AIVDM). Examples (check current
firmware and conversion lists before buying; none were hardware-tested here):

- Yacht Devices YDWG-02: N2K to Wi-Fi, TCP and UDP, 0183 conversion plus RAW. [Manual](https://www.yachtd.com/downloads/ydwg02.pdf)
- Digital Yacht WLN10 is 0183 only (serial to Wi-Fi). Digital Yacht also sells N2K gateways (e.g. WLN30,
  NavLink2); protocol details unverified. [WLN10 handbook](https://all-guidesbox.com/manual/1762991/digital-yacht-smart-wln10-product-handbook-8.html)
- Actisense W2K-1: N2K to Wi-Fi/Ethernet; per Actisense, N2K needs a dedicated gateway to translate CAN to IP; output formats unverified. [Actisense](https://actisense.com/?p=287410)
- Hatlabs Sailor Hat Wi-Fi Gateway (Raspberry Pi based, runs SignalK): [docs](https://docs.hatlabs.fi/sh-wg/print_page/)
- A Raspberry Pi with a CAN HAT running Signal K server gives NMEA 0183 on TCP 10110 and the SignalK API on 3000.
- Chartplotters with Wi-Fi (Garmin, Raymarine, Simrad) often re-serve data with their own, partly proprietary protocols; unverified per model.

## 5. SignalK (future input)

Signal K server (default port 3000) offers REST and WebSocket JSON: `ws://host:3000/signalk/v1/stream?subscribe=all`
with deltas such as `navigation.position`, `navigation.speedOverGround`, `navigation.courseOverGroundTrue`,
`navigation.headingTrue`, and AIS vessels under `vessels.<urn>`. The bridge's output JSON was designed so a SignalK
adapter can feed the same viewer messages later. Not implemented. A SignalK server also re-serves 0183 on 10110, so
the 0183 input already covers it.

## 6. Source priority, hysteresis and stale rules

Priority: external NMEA (Wi-Fi) > external Bluetooth GNSS > phone GPS. See decision 0010.

- A source is "good" when it delivered a valid fix (RMC A and GGA quality > 0) within the last 5 s (configurable, `stale_after_s`).
- Switch away from a source after it has been stale for 5 s; switch back to a higher-priority source only after
  it has delivered 10 s of continuous valid fixes (hysteresis, avoids flapping when a boat goes under a bridge or a gateway reboots).
- While stale, keep drawing the last position, mark it stale (grey dot, age counter) and never extrapolate silently.
- Stale conditions: no valid fix for > 5 s; RMC status V; GGA quality 0. Implemented in `gisnav.nmea.bridge` (verified by tests).
- The UI always shows the active source name and the fix age.

## 7. iOS local-network permission (native app)

Native app frozen by 0025 (2026-11-30); the web viewer is the only supported app. Kept for reference.

- Info.plist `NSLocalNetworkUsageDescription` is required; iOS 14+ shows a prompt on first local-network access.
  Without it the connection fails silently. `NSBonjourServices` is needed only if the app browses Bonjour services
  (e.g. to discover `_signalk-ws._tcp` or the LAN pack server); not needed for a typed IP.
- Unicast TCP/UDP to or from LAN hosts needs only that permission (Apple Local Network Privacy FAQ).
- Multicast and UDP broadcast: Apple documents that sending or receiving them needs the entitlement
  `com.apple.developer.networking.multicast`, which must be requested from Apple and requires a paid
  Developer Program account. [Apple FAQ](https://developer.apple.com/forums/thread/663875),
  [TN3179](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy.md).
  Forum reports say BSD-socket enforcement began in iOS 14.5, and recent iPadOS 26 reports show EACCES on broadcast even with the entitlement.
- Verified: nothing on iOS (no device test possible here). Unverified: whether UDP broadcast receive works on the
  owner's iPhone with a free Apple ID and sideloaded build; assume NO. Test on the device in Phase 3.
- Consequence: design for TCP client or UDP unicast. Ask the owner to configure the gateway to send UDP to the phone's IP
  (fixed or DHCP-reserved), or use TCP. Broadcast stays a desktop (web viewer through the bridge) option.
- Free-account sideloading re-signs entitlements; the multicast entitlement cannot be added.

## 8. How the native app consumes it

Native app frozen by 0025 (2026-11-30); the web viewer is the only supported app. Kept for reference.

Network.framework: `NWConnection(host:port:using:.tcp)` with `receive(minimumIncompleteLength:1,maximumLength:4096)`
loop, line-buffering to CRLF, auto-reconnect with backoff (`stateUpdateHandler` .failed/.waiting); for UDP unicast
`NWListener(using:.udp, on: port)` with `newConnectionHandler` receiving datagrams. Port the parser (sentences.py, ais.py are ~400 lines, no
dependencies) to Swift, using the Python tests and fixtures as a spec. Feed a source-manager that applies section 6.
Run on a background queue; publish to MapLibre on main. Off-screen use needs the app to stay alive: use background location mode only if
phone GPS is also in use (unverified for NMEA-only).

## 9. Test tools (this repo)

Library evaluation (installed in the gisnav env and run on known vectors): pynmea2 1.19.0 decoded the Wikipedia/NMEA RMC and GGA examples with checksum
validation; pyais 3.3.1 decoded the published type 1 vector `!AIVDM,1,1,,B,15M67FC000G?ufbE...` (MMSI 366053209) and encoded/decoded types 1, 5, 24.
Both work. We keep our own thin codecs (no new runtime dependency, environment.yml untouched, easy to port to Swift) and use both libraries as test
oracles (tests skip if not installed; `pip install pynmea2 pyais`).

Simulator (LAN addresses only; public IPs refused):

    python -m gisnav.nmea sim --track tests/fixtures/nmea/biscayne-track.csv --ais tests/fixtures/nmea/ais-targets.json \
        --udp 192.168.1.255:10110 --tcp-server 192.168.1.20:10110 --rate 1 --loop --dropout 120:20 --dropout 300:10:void --sentences GLL,HDG
    python -m gisnav.nmea listen --port 10110        # print what arrives
    python -m gisnav.nmea mktrack out.csv            # regenerate the synthetic loop

`--dropout START:DUR[:silent|void]`: silent sends nothing, void sends RMC V and GGA quality 0.
AIS intervals: class A 2 s (>14 kn) / 10 s, 30 s when stopped (spec: 3 min); class B 30 s moving / 60 s stopped; static (type 5, or 24 A+B) every 6 min.
The fixture track is a synthetic 10 min loop off Dinner Key (about 23 kn, which is fast; coordinates approximate and not checked against a coastline).

Windows firewall: the first run of Python listening on a TCP port or receiving UDP triggers a Windows Defender Firewall prompt: allow **Private networks only**.
Do not allow public networks. No admin install is needed. Broadcast UDP to the phone also needs the router not to isolate Wi-Fi clients (AP/client isolation off).

Not wired yet: no viewer code connects to the bridge, so position, speed and course come only from the phone. Wiring is deferred to the NAVSTATION navigation work, with the bridge faults of owner queue item 17 fixed first (owner, 2026-12-05).

Bridge for the web viewer: `from gisnav.nmea.bridge import router; app.include_router(router)` gives `GET /nmea/status` and WebSocket `/nmea/ws`
(options `?udp=10110&tcp=host:port&stale=5`, or env `GISNAV_NMEA_UDP_PORT`, `GISNAV_NMEA_TCP`, `GISNAV_NMEA_STALE_S`). Listeners open on the first client.
