Model: Sonnet, effort medium: a guided one-by-one review with the owner; reading, judging positions on imagery and recording verdicts, no pipeline code.

# Scratch prompt: Bahamas POI review, one item at a time

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). The Bahamas research produced 416 points of
interest (POIs) that drive where the pack gets detailed imagery (decision 0020, ACCEPTED). 120 of them carry review
flags. Go through them with the owner one at a time, give a recommended verdict for each, take the owner's answer and
record it. Nothing else: no pipeline code, no class rebuild, no commits. The main Phase 2 session applies the verdicts
afterwards (docs/handoff-phase2c.md, task 0).

Read first: CLAUDE.md (both levels), this file, docs/bahamas-research.md section "Items needing owner review",
docs/decisions/0020-bahamas-region-coverage-and-classes.md.

## The review page
- Build or refresh: `. scripts/env.sh` in Git Bash, then `python -m gisnav.review_bahamas`. It writes
  data/work/bahamas/review/review.html and, only if missing, decisions.json (it never overwrites decisions.json).
- The owner opens review.html in a browser straight from disk (double-click). It needs internet for MapLibre and
  the basemaps: Esri World Imagery (view only), Sentinel-2 cloudless 2023 (EOX), OpenStreetMap. Nothing from these
  basemaps goes into a pack.
- Items are R001-R120, ordered by issue: point on land (17), low-confidence P1 point (44), deep fishing spot that
  drives imagery (17), route over land (14), polygon over 2,000 km2 (2), flat mostly on land (4), flat drawn as a
  rough rectangle (32). An item can carry more than one issue. Its colour on the map is its first issue.
- The URL hash selects an item: `review.html#R017`. Keys n and p step through the list; the drop-down filters by
  issue. The yellow dashed line is the P1 area, the cyan line the 18 m line (GEBCO), and the white dots are the 296
  unflagged POIs.
- A click on the map shows lon, lat and copies it to the clipboard. The owner pastes positions into the chat for a
  move or a redraw.

## Verdicts (record in data/work/bahamas/review/decisions.json)
Each entry: `id`, `poi_idx` (feature index in data/work/bahamas/research/poi-verified.geojson), `name`, `issues`,
`verdict`, `new_geometry`, `note`. Allowed verdicts:
- keep: no change (for example, a harbour light on land whose harbour lies inside the 1-2 km buffer anyway).
- verified: the owner sees the feature on imagery where the point is; confidence goes to med (1 km buffer, not 2).
- move: a new point; `new_geometry` = {"type": "Point", "coordinates": [lon, lat]} from the owner's click.
- redraw: a new line or polygon; `new_geometry` as GeoJSON (EPSG:4326, lon/lat), from clicked vertices.
- demote: the feature stays in search but stops driving imagery (deep fishing spots, the Cay Sal park polygon).
- drop: remove the feature.
`note`: one line with the owner's reason. Write the file after every verdict so nothing is lost if the chat ends.

## How to run each item
1. Say the item: ID, name, issues, what the flag means, and what to look at on the page (hash link).
2. Give your recommendation with one line of reason, from the item's details (coord_method, sources, GEBCO depth,
   land distance) and from what the owner reports seeing. Defaults by issue:
   - point on land: move to the harbour basin or the dive site in water; keep if it is a light and the harbour
     lies within 1 km. James Bond Wrecks (R005) and Devil's Backbone (R002) are real coordinate problems.
   - low-confidence P1 point: verified if the cut or harbour shows at the point; move if it shows nearby; demote
     if it cannot be found.
   - deep fishing spot (GEBCO deeper than 18 m): demote, unless a shallow edge lies within the buffer.
   - route over land: redraw through the water when the line crosses a whole island; keep when the land is small
     cays or mangrove fringe the line threads past.
   - polygon over 2,000 km2: demote the Cay Sal Land and Sea Park (4,957 km2); redraw the west Andros flats
     (2,030 km2) to the flats themselves.
   - flats (rough rectangle, mostly on land): redraw to the flats on imagery, or keep when the owner is happy with
     the box. Offer to handle the 32 rectangles as one group verdict only if the owner wants to speed up.
3. Wait for the owner's answer and record it. Do not move on until it is written.

## Rules
- Free only. Never create accounts. Never push. Do not commit data (data/ is git-ignored); this chat commits nothing.
- Do not edit poi-verified.geojson, classes.gpkg or any code. If the page has a bug, describe it to the owner and
  note it at the end of decisions.json's last entry note; the main session fixes it.
- Positions come from the owner's clicks or from the item's own sources, never from paid charts.
- At the end, report counts per verdict and the list of items still without a verdict.

## Context budget
Follow the session-handoff rule in CLAUDE.md: plan from 350k, target 400k, ceiling 500k (Sonnet). The verdicts live
in decisions.json, so a fresh chat can resume from the first item whose verdict is null.
