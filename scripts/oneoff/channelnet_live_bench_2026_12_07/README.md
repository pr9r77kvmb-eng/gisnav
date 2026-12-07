# Channel network pilot live: bench and slider checks (pg-run #310, 2026-12-07, box paths)

Reader: whoever re-runs the with / without table of decision 0055 "Pilot live".

1. Next to these files: `waterrouting.mjs` (a copy of src/gisnav/viewer/waterrouting.js) and `pmtiles.cjs.txt` (the
   pmtiles 4.x CommonJS build, as /data/runner/tasks/309/scratch/node/pmtiles.cjs.txt); a `dumps/` folder.
2. The merged connectors file: `channelnet.merge_connectors(read_tiles(0054 connectors), read_plane(channelnet-own))`
   written with `write_connectors_v2` (CONN env, default /data/runner/tasks/310/scratch/connectors-v2.pmtiles).
3. `python3 bench.py b1.jsonl none,c54,c55 1` (none: no connectors; c54: pilot off; c55: pilot on).
4. `python check.py b1.jsonl checks.json` (gisnav env): check A (blocking: un-red cells under the slider on the
   router's own raster) and check B (raw satellite estimate: isolated / runs / charted / owner line).
5. `python draw.py out.png --bbox=W,S,E,N --route label=dump.json:#color --mark=lon,lat`.
Raster: RASTER env (default the published pack's routing/depth.pmtiles); check.py reads the channelnet input cache,
so the trace and the bench must be of the same raster.
