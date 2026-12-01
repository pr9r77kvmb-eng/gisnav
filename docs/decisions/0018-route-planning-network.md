# 0018 Route planning: a noded trail network per pack, shortest path between taps
Status: ACCEPTED (owner, 2026-11-29)
Native-app parts frozen by 0025 (2026-11-30); the web viewer is the only supported app.
Date: 2026-11-29

## Context
Owner item O5 (2026-11-29): pick trail sections and join them into a route. Three options were offered; the owner
chose A: an in-house trail graph, tap to add points, the route between taps filled by the shortest path. Measured
before building: only 64 % (GY) and 51 % (SF) of trail ends meet another line exactly; 90 % / 95 % do within 20 m.
OSM lines share junction vertices; USFS and NPS lines do not share vertices with OSM.

## Decision
- Pack file `routing/trails.json` (optional, listed in `files[]`; format in docs/pack-format.md section 1), written by
  `gisnav.routing` in the assemble step.
- Network: every trail; tracks; major roads (tertiary to trunk); minor and service roads only within 500 m of a
  non-sidewalk trail. Left out: unnamed footways and steps outside PAD-US areas (town sidewalks), lines with
  access private/no, trails with foot = 0.
- Noding: shared vertices and line ends are nodes; agency lines are cut where they cross any line; a dangling end
  within 20 m of another line joins it by a connector edge.
- Per edge: length, class, name, difficulty, ascent/descent (3DEP z13 DEM sampled every 10 m, 2 m hysteresis), and
  the simplified geometry (2 m) with an elevation per vertex.
- Cost = length x class factor: trail 1.0, connector 1.0, track 1.15, minor road 1.5, major road 3.0. A* in the
  viewer (straight-line heuristic).
- Taps snap to the network within 30 px (60 m to 2 km). A tap off the network, or on a network that does not connect,
  gives a straight dashed leg with a note.
- Web viewer first (Route button). The plan persists per pack; it saves as a track (Tracks list, GPX) or exports GPX
  with elevations. The native app follows after a push (queued).

Measured on the built packs (2026-11-29): GY 15.1 MB, 31,142 km, 92.7 % of the length in the largest connected
piece; SF in the SF rebuild's commit message.

## Alternatives considered
- B, manual section picking without routing: simpler, but the owner chose A.
- C, plan in an external app and import GPX: no in-app planning.
- Existing engines: BRouter (offline, Android/Java), GraphHopper and OSRM/Valhalla (servers or native builds). None
  runs inside the static web app or the SwiftUI app without a server or a large native port. They were not
  installed and run: the blocker is the platform, not their routing quality.
- geojson-path-finder (JS): joins lines only at identical vertices. That leaves the agency/OSM gaps (the measured
  36-49 % of ends) unjoined. The noding has to happen in the pipeline anyway, and the remaining search is about 150
  lines of JS. Not installed (no Node on this machine).
- All minor roads: SF grew to 49 MB (Miami street grid). Rejected for the 500 m rule.

## Consequences
- Pack size grows by the file (GY 15 MB). The viewer parses it on the first Route tap.
- Route quality depends on OSM and agency line quality. Cost factors and the 20 m snap are tunable here; changing
  them is a pipeline rebuild, not a format change.
- Pack format: one new optional file, no version bump of existing files (readers that do not know it ignore it).
