# 0013 Remove "Not for navigation" disclaimers; pack format 0.2.0
Status: ACCEPTED (owner, 2026-11-29)
Native-app parts frozen by 0025 (2026-11-30); the web viewer is the only supported app.
Date: 2026-11-29
Amended by the owner, 2026-12-26: one short disclaimer on marine routing only, "Use at your own risk, essentially". It stands in
the route panel for water routes and on the Symbols page, never as a pop-up. Everything else below stands.

## Context
Since Phase 0, CLAUDE.md required a "Not for navigation" label on every chart view. The apps had a red banner, popup
footers, an attribution suffix and a style-name suffix, and the manifest carried a required `not_for_navigation: true`
that the iOS app checked before installing a pack. On 2026-11-29 the owner ruled (handoff-phase1 addendum A2): the
apps are for personal use, and every disclaimer goes, in both apps. On the device the banner also covered the scale
bar (Phase 1 issue D1).

## Decision
- Both apps: no banner, no popup footer, no disclaimer text in settings, pack list, layer sheet or the location
  permission string.
- Packs: style names lose the " - Not for navigation" suffix. Style metadata, PMTiles metadata, source attributions
  and layer notes lose the disclaimer text. Source attribution stays (OSM ODbL, NOAA, USGS, NAIP, agencies), because
  it is a licence requirement.
- Manifest: `not_for_navigation` is no longer written. Removing a required key breaks the contract, so the format goes
  from 0.1.0 to 0.2.0. The schema still validates 0.1.0 manifests (with the key), so the server keeps serving old
  packs until they are rebuilt.
- iOS: the app reads formats 0.1.x and 0.2.x and no longer requires the key. The owner chose to drop the key at once
  rather than phase it out: the app installed before this change rejects 0.2.0 packs ("Pack format 0.2.0 is not
  supported by this app") until the new build is installed.
- CLAUDE.md: the hard rule now says the disclaimers were removed and must not come back.
- Tests now check that disclaimer text is absent.

## Alternatives considered
- Phase the key out: new packs keep writing it until the new app is installed. Offered to the owner; the owner chose
  to remove it now.
- Keep a small, non-blocking label: the owner asked for no disclaimers. Rejected.

## Consequences
- The next Sideloadly install must be the new build before the phone can sync rebuilt packs.
- Chart-safety rules of 0003 are unchanged: hazards are visible at every zoom, one band per location.
- Records written before 2026-11-29 (0007 text, the Phase 0 log and report) still mention the label as history.
