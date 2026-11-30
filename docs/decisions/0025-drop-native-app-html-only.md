# 0025 Drop native app support; the HTML web viewer is the only app
Status: ACCEPTED (owner, 2026-11-30)
Date: 2026-11-30

## Context
The native iPhone app (ios/, decision 0006) is built on GitHub Actions and installed with a free Apple ID. Free
signing expires every 7 days. SideStore, the planned on-phone auto-refresh, cannot sign in (Apple HTTP 503,
SideStore issue #1745, still failing on 2026-11-30 after switching anisette servers), so every week the owner must
re-sign with Sideloadly over USB from the laptop, and juggle the free account's certificate and app-ID limits
(iloader and Sideloadly certificates revoke each other). A trip longer than 7 days without internet makes the app
stop opening. The paid Apple Developer Program (USD 99/year: 1-year signing, TestFlight, multicast entitlement) was
reviewed and rejected by the owner (free-only rule).

Background tracking with the screen locked was reviewed again: impossible in a web app on iOS (geolocation stops
when the screen locks or the app leaves the front); Shortcuts location loops and Overland were already dropped
(0012); a separate GPS-logger app plus GPX import was judged not worth building. Background location in the native
app was the remaining route; the owner chose not to pursue it.

## Decision
- The HTML web viewer (src/gisnav/viewer/, served from GitHub Pages, packs stored on the phone, 0011) is the only
  supported app. All new features go there.
- The native app is frozen as is: no further development, testing, fixes or signing support. ios/,
  .github/workflows/ios-build.yml and docs/ios-build-and-install.md stay in the public repo unchanged; anyone who
  wants to build and sideload it may, unsupported.
- Supersedes 0012's framing of the web viewer as a backup "paper map" behind the native app. 0012's tracking design
  stays in force.

## Alternatives considered
- Keep the native app with weekly Sideloadly re-signing: works, but a weekly USB chore and the 7-day offline-trip
  failure remain; rejected.
- SideStore auto-refresh: blocked by issue #1745; even when fixed, still 7-day signing with a VPN app kept running.
- Paid Apple Developer Program: rejected (cost, free-only rule).
- Background location in the native app: the only way to a locked-screen track; rejected with the native app.
- Logger app (or Simrad) + GPX import into the viewer: not worth building (owner, 2026-11-30). GPX import stays parked.

## Consequences
- No background tracking. A continuous track needs the viewer in the front with the screen on (Keep screen awake,
  0012); locked-screen periods show as dashed gaps.
- No NMEA / Simrad input in practice: Safari cannot open raw TCP or UDP sockets. 0010 (position source priority) and
  docs/nmea-input.md apply only to the frozen native app. A future Simrad link would need a WebSocket bridge on the
  boat (e.g. Signal K), which 0012 dropped; reopening it needs a new decision.
- The paused Phase 2 depth-logging feature (logged Simrad depths along the track) depends on NMEA and is shelved with
  it. Water routing with a minimum depth (Phase 2) is unaffected: it runs in the viewer on chart depths.
- No 7-day expiry, no signing, no certificate or app-ID limits. The viewer works offline indefinitely once packs are
  stored; iOS may evict website data from a Home Screen app that goes unused for a long time (see 0011).
- Native-only items in docs/phase1-issues.md and the Phase 3 list in docs/ios-build-and-install.md section 8 (AIS,
  Bluetooth GNSS, background location, display levels) are closed as won't-do.
- Follow-ups for Claude Code: mark 0006 and 0010 "native app only, frozen (0025)"; update README, CLAUDE.md (iPhone
  line, ios/ layout note) and docs/ios-build-and-install.md (header note: unsupported, kept for reference); the
  ios-build workflow can stay, as it only runs on changes to ios/.
