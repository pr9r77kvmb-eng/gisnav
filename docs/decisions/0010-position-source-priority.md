# 0010 Position source priority
Status: ACCEPTED (owner, 2026-11-28)
Applies to the native app only, frozen by 0025 (2026-11-30).
Date: 2026-11-28

## Context
The app can get position from an external NMEA stream over Wi-Fi (chartplotter/gateway), an external Bluetooth GNSS receiver, or the phone's own GPS.
The boat's instruments are usually better placed and also give heading and AIS. Sources drop out (gateway reboot, bridge, tunnel) and flapping between them
would make the dot jump. The free Apple ID build cannot hold the multicast entitlement (see docs/nmea-input.md section 7).

## Decision
1. Priority: external NMEA > external Bluetooth GNSS > phone GPS.
2. A fix is valid when RMC status is A and GGA quality > 0. A source is stale after 5 s without a valid fix (configurable).
3. Leave a source after 5 s stale; return to a higher-priority source only after 10 s of continuous valid fixes (hysteresis).
4. Always show the active source and fix age; draw stale positions greyed, never extrapolate.
5. NMEA input is TCP client or UDP unicast first; UDP broadcast only where the multicast entitlement is available (web viewer via the bridge).
6. Heading comes from NMEA HDT/HDG when present, else COG when moving above 1 kn, else the phone compass.

## Alternatives considered
- Phone GPS first: simplest, but ignores better boat data and gives no AIS or heading; rejected as default (remains the fallback).
- Fuse all sources: more complex, hard to validate and explain; not needed for a planning aid.
- No hysteresis: dot jumps between sources on brief dropouts.

## Consequences
Users must configure host/port/protocol for the gateway. Needs a source manager in the app and the viewer. The 5 s / 10 s values are untested on water and should be tuned in Phase 3.
