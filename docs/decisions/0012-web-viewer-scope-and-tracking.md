# 0012 Web viewer scope and tracking
Status: ACCEPTED (owner, 2026-11-29)
Native-app parts frozen by 0025 (2026-11-30); the web viewer is the only supported app.
Date: 2026-11-29

## Context
The handoff addendum (A1, A5, B4; owner chat 2026-11-29) makes the web viewer the offline backup "paper map", also
usable by friends: live GPS fix, simple breadcrumb tracking, nothing else. iOS stops geolocation for Home Screen web
apps when the screen locks or another app is in front, and web apps cannot track in the background.

## Decision
- Scope: offline map, live position dot, foreground tracking. No NMEA, Signal K, Simrad or other connectivity, no
  background tracking. The native app (ios/) stays the main app.
- Tracking (src/gisnav/viewer/tracks.js):
  - A **Rec** toggle on the map starts a new track named like "Nov 29 09:26" and turns the GPS on. Turning the GPS
    off stops recording. The active track id is kept in localStorage, so a closed or locked app resumes the same
    track when reopened.
  - Logging from watchPosition (high accuracy), all thresholds in one `CFG` object:
    - save a point after 5 s or 5 m, whichever comes first;
    - drop fixes with accuracy worse than 30 m;
    - drop fixes implying more than 40 kn from the last saved point. After 3 such fixes in a row the third is
      accepted, so one bad saved point cannot block logging.
  - Stored in IndexedDB (`tracks`, `points`: lat, lon, time, accuracy, speed), on the device only.
  - Drawing: the active track grows live as a solid line on a light casing. Two saved points more than 60 s apart
    are joined by a thin dashed line, so lost time is never read as a path taken.
  - Track layers draw above every fill and line of the pack (trails included), and below the 900+ band (hazards,
    aids, soundings, labels), so a track never hides a hazard (0003).
  - Track list (**Tracks** button): name, date, distance in nm, duration, points. Per track: show/hide, colour,
    rename, show on map, GPX export (download, or Share where the browser can share files), delete with
    confirmation. **Hide all past tracks** hides every track except the active one. Visibility persists.
  - Distance = the sum of straight lines between saved points, including the chord across a gap (a lower bound
    for that stretch).
  - GPX 1.1: one `trkseg` per solid run (split at gaps); points carry lat, lon and time only.
  - Recording keeps the screen awake by itself (owner, 2026-12-27; Screen Wake Lock): asked for at the tap on Record,
    released at the stop, asked for again when the app returns to the front, after a system release and, after a
    reload, at the next tap. If the phone refuses, recording goes on and a notice says that a lock leaves a gap. The
    checkbox **Keep screen awake when not recording too** is for use without a track. The power button, or another app
    in front, still stops the position.
- When the app returns to the front, the position watch restarts, because iOS can end it silently in the
  background.

## Alternatives considered
- Background tracking through iOS Shortcuts location loops, the Overland GPS Tracker app, Signal K/NMEA in Safari,
  AirPlay to the Simrad: dropped by the owner after discussion (addendum A5).
- GPX import of tracks recorded elsewhere: parked by the owner.
- Logging every fix: too many points when stationary; the 5 s / 5 m rule keeps about 720 points per hour at most.

## Consequences
- Tracks have gaps whenever the phone is locked; the dashed line makes that visible. A continuous track needs the
  screen on and gisnav in front; Record keeps the screen on by itself.
- Tracks live only on the device that recorded them; GPX export is the way to keep or move one. Deleting the Home
  Screen app deletes its tracks.
- Not verified on an iPhone yet: wake lock and GPX download/share in a Home Screen app (docs/iphone-setup.md H).

## Owner ruling 2026-12-01: one menu, no night mode
- The map shows three buttons: Menu, Find and Route. The Menu (formerly "Layers") holds GPS, Rec, Centre on me,
  pack, view, detail, Storage and the layer list. While recording, the Menu button carries a red dot.
- Route opens one panel with two tabs, Plan and Tracks (the former Tracks sheet). Map taps add route points only on
  the Plan tab. The panel opens on Plan.
- No night mode: the viewer always uses the day style and light panels; the pipeline stops writing night styles.
- No page zoom from the menus: 16 px form fields, `maximum-scale=1`, and no pinch or double-tap zoom on the panels.
  The map zooms with pinch, double-tap or the mouse wheel; there are no + / - buttons (owner, 2026-12-01).
