Model: Opus 5.5 (or Fable 5.2), high effort. Reason: router numerics across Python and the viewer's JS, safety-relevant depth rules.

# Handoff 2026-12-04: router uses inferred depth where the chart is bad; AIS lines are the default route

Project: OFFLINE GIS NAV (`C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV`). The goal is offline chart packs plus a
web viewer (`src/gisnav/viewer`), served live at https://pr9r77kvmb-eng.github.io/gisnav/. Read CLAUDE.md and
docs/STATE.md first. The session was paused at 97 % of the weekly plan (extra usage off).

## State (verified 2026-12-04)
- `main` is 3 commits ahead of origin and NOT pushed. The owner said not to push until the router work below is done:
  - 4f611f2 Viewer: one inferred callout, no menu legend, full-screen Symbols page (glossary.json, gisnav.glossary)
  - 107ff6f Viewer menu: Storage on the last row beside Symbols, same width
  - 3c7e28c Bahamas owner channels: Bimini shallows bypass (red connector); one Bimini - Chub Cay line
    (curated/bahamas-channels-owner.geojson; script scripts/oneoff/owner_channel_edits_2026_12_04.py)
- Live: BUILD e5ff4a04e78c (commit 78cb4ee); Bahamas 0.1.19 and South Florida 0.1.25 in release data-2026.12.
- Job chain for Bahamas 0.1.20 was queued, and depthconf0120 was running at handoff. The chain is depthconf0120,
  then bottom0120, channels0120, pack0120 and bundle0120. Check it with
  `cd ../RUNNER; uv run python src/nightrunner/jobs.py --project "C:/Users/Pierre/Desktop/Claude/OFFLINE GIS NAV" status`.
  Its bundle carries the 3c7e28c channels but not the router work. Do not release it; rebuild after tasks 1-3.

## Diagnosis (measured 2026-12-04, 200 m samples on the 0.1.19 filled raster)
- Along rt-bimini-chub-bank (161 km):
  - 95 km is open on satellite depth.
  - 48 km sits at value 1: a wide ENC band (DEPARE 0-5.4 m), with no reading within 250 m and no satellite routing
    value.
  - 24 km has no data (255).
  - Only 2 km is blocked by the 250 m published-reading rule.
- Along the Cat Cay, Gun Cay and AIS Bimini lines, 75-80 % is value 1 with no satellite value.
- Why there is no satellite value:
  - (a) The MGRS tile 17RPJ (Bimini, everything west of -79.03) has no depth raster at all. Its 0032 display verdict
    is fail ("2.1 % shoal shown > 5 m"), but its routing gate passed: false-open at most 0.09 % at 1-3 ft, under_share
    0.839 (data/work/bahamas/sdb/fit-report.json). 17RPH (Orange Cay) fails both.
  - (b) In 17RQJ / 17RRJ, about 41 km of the Chub line has the displayed estimate (band 1, conf 4-5) but no band 3.
    Band 3 is the routable mask: the pixel is outside the model's training range or was seen by one scene
    (sdb/layers.py read_route, routable).
- Allen Coral Atlas depths are excluded from routing by the owner's 0034 ruling. Do not use them.

## Owner requests (2026-12-04, chat; verbatim)
"make sure the router knows to use inferred data when no other data is available close by or if the other data looks
prohibitively bad... Also in the cases where we have AIS data default to their route only improving it if a deeper
point is available with 50M."

## Next tasks (in order; each ends with fast tests green and a local commit)
1. Decision 0051 PROPOSED (amends 0049, 0050, 0047): write it from the definitions below and add it to
   docs/decisions/INDEX.md. Proposed definitions:
   - "Prohibitively bad" chart data: the cell still holds a wide band's DRVAL1 floor (`fill` eligibility) and that
     floor is under 1 m.
   - In such cells the 250 m reading rule does not block the satellite fill. The 3 x 3 sounding cap and DRVAL2 still
     hold, so published depths still win.
   - Where band 3 is masked but band 1 exists, use band 1 less a larger margin (e.g. 2.0 ft), always flagged.
   - Owner question first (see queue item 12): may a tile that failed the 0032 display check but passed its routing
     gate (17RPJ) give routing-only depths? This changes a pass/fail criterion, so it needs the owner's yes.
   Acceptance: the decision is written; the owner's answers are recorded in it.
2. Implement the inferred-depth rule:
   - Files: src/gisnav/depthconf.py (tile_inputs, fill), src/gisnav/sdb/layers.py (read_route; band-1-only cells
     coded CONF_SDB and flagged), and, if 17RPJ is approved, src/gisnav/sdb/grid.py (routing-only raster for
     route-gate-ok tiles).
   - Tests go in tests/test_depthconf.py.
   - Acceptance: rerun the diagnosis (`python <scratch>/diag.py` was ad hoc; rewrite it as a test or a
     `depthconf cases` entry). Value-1 km on the Chub and Bimini lines should drop sharply, no published figure
     changes, and tests/test_depthconf.py passes.
2b. East Andros: same problem, plus a red fallback. Owner, 2026-12-04, with a screen recording:
   "the same router problem of unusable sat imagery depth is plaguing east Andros. The router should attempt to link
   the two points through the deepest sections between them and highlight the sections of the route where depth is
   too shallow in Red."
   - The recording is at
     `C:\Users\Pierre\.claude\uploads\de3a03f1-3f2d-48f2-ac33-27704f2c5236\784f403e-ScreenRecording_12-04-2026_10-16-46_1.mp4`.
     It has not been watched yet: this machine had no ffmpeg, cv2 or av. Pull frames with a throwaway
     `uv run --with imageio-ffmpeg` script in the scratchpad.
   - Likely cause, to verify: the 0027 amendment 1 fallback (least-shallow route, pieces drawn red) only crosses
     charted water (values 1..need-1). Satellite pixels outside the routable mask, and 17R* tiles without a raster,
     are 255, so the fallback cannot cross them and the leg fails or detours.
   - Fix: let the fallback cross those cells on their displayed estimate (band 1), or at a high cost where there is
     no estimate but the imagery water mask says water. Draw every piece below the slider depth in red.
   - Acceptance: a case on the owner's east Andros legs (inside the reef; owner line from the 0050 evaluation
     `east-andros-inside-reef`) returns one connected route with red pieces where it is too shallow, and no route
     crosses land.
3. AIS default route:
   - (a) Router: in gisnav.channels, AIS lines (owner-channel with candidate_source "ais-2023", or a MarineCadastre
     source) get a stronger preference than other channels. Proposed: a new plane, or a distinct cost, so cells more
     than 50 m (6 fine cells) from an AIS line cost more within ~2 km of it. Inside the 50 m corridor the route may
     shift only to deeper cells.
     - Files: src/gisnav/channels.py, src/gisnav/viewer/waterrouting.js (CHANNEL cost, Depth.ch reader), and the
       tests (tests/test_waterroute_*.py, channel cases).
   - (b) Data: redo the Bimini - Chub Cay merge. Take the AIS 2023 line (ais-bimini-chub-bank, in git before 3c7e28c
     and in the `deleted` list now). Move each 500 m station to the deepest point within 50 m only if it is deeper,
     then smooth. Restore it as the one line and delete rt-bimini-chub-bank (edit `deleted` accordingly).
     scripts/oneoff/owner_channel_edits_2026_12_04.py has the depth sampler.
   - Acceptance: the Chub line stays within 50 m of the AIS path everywhere; route cases pass; the owner's screenshot
     areas still route as before.
4. Rebuild Bahamas: re-enqueue depthconf, bottom, channels, pack and bundle jobs with new ids. Use bare ids in --needs;
   pack takes `--env GISNAV_OPTIONAL_LAYERS=...` as in the 0120 jobs (`jobs.py show pack0120`).
   - Then run tests/test_waterroute_bottom_cases.py and the channel cases. Optionally check the Bimini area in the
     preview (launch config gisnav-viewer, port 8765).
5. Release and push (owner said: push once 1-4 are done):
   - Run `gh release upload data-2026.12 <tar>`, then check the proxy returns 206 with CORS and that its first and
     last KiB match the local file.
   - Run `python -m gisnav release-index --tag data-2026.12 --proxy https://gisnav-packs.pr9r77kvmb.workers.dev
     --packs bahamas`. It overwrites viewer/packs.json with Bahamas only: splice the entry into the HEAD copy and
     restore packs/_dist/packs.json.
   - Update the README row, `python scripts/stamp_sw.py`, run the fast tests, commit and push.
   - Watch the viewer-pages run. Its WebKit test is flaky: rerun it with `gh run rerun <id> --failed`.
   - Confirm the live BUILD with `curl -s "https://pr9r77kvmb-eng.github.io/gisnav/sw.js?x=$RANDOM" | grep -o "const BUILD = '[^']*'"`.

## Open owner questions: docs/status/owner_queue.yaml item 12
Item 12 covers three questions: using 17RPJ for routing only; the band-1-only margin; and whether "AIS default" also
replaces the owner's 3c7e28c merge. The default for the merge is yes: redo it on the AIS line, per the later message.

## Constraints that bite here
- Published depths win (CLAUDE.md).
- No disclaimers.
- Decisions stay PROPOSED until the owner decides.
- Never push without the owner. This push is already authorised once tasks 1-4 pass.
- Git identity: PETRAGARRIGA <362543284+pr9r77kvmb-eng@users.noreply.github.com>.
- Keep the weekly plan at or under 100 % (extra usage stays off). The plan resets 2026-12-07 01:00 UTC.

## Files to read first
CLAUDE.md, docs/STATE.md, docs/decisions/0049-*.md, 0050-*.md, 0047-*.md, src/gisnav/depthconf.py (docstring, fill,
tile_inputs), src/gisnav/sdb/layers.py (docstring, read_route), src/gisnav/viewer/waterrouting.js (header comment,
COST), src/gisnav/channels.py (docstring).

At the end of that session, follow the root CLAUDE.md "Session handoff" rule again.
