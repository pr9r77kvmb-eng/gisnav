# 0043 Viewer always at full detail; Bottom type overlay not drawn
Status: PROPOSED
Date: 2026-12-03

## Context
Owner, 2026-12-03: "default to full detail and remove the detail option." The Detail select (Base, Standard, Full)
hid layers marked `gisnav:display` above the chosen level. Calabash Cay screenshots (docs/screenshots/owner/) showed
the Bottom type overlay (decision 0035: red/yellow/dashed outlines and fills) too busy, blocking the imagery: "we don't need them".

## Decision
- The viewer has no Detail control. Every layer draws; group toggles and presets still apply. `gisnav:display` stays in
  styles (the iOS app is frozen) but the web viewer ignores it. The stored pref `level` is removed at start and `?level=` is ignored.
- Bottom type is in no preset, and `style.compose()` leaves it out of built styles (`UNDRAWN_GROUPS`). The
  `bottom-hard` layer stays in the pack for routing (task waterroute-bottom-type). Packs built before this change keep the
  group in their style until rebuilt.

## Alternatives considered
- Keep the control, default Full: the owner asked for it removed.
- Hide the group by default but keep it in the style: the layers would still load tiles and clutter the layer list. Rejected.

## Consequences
- Phones that saved Standard or Base get full detail after the in-place update (0042; sw BUILD bumped).
- Amends 0035 (drawing of hard bottom) and 0042's viewer shell.
- Packs built before this decision (Bahamas 0.1.14 on the release) still carry the Bottom type layers and presets
  in their style. The viewer drops every layer of the Bottom type group when it loads a style, so the overlay is
  gone after the app update alone, with no pack rebuild (test_viewer_never_draws_bottom_type_from_an_older_pack).
