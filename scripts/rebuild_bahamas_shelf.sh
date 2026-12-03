#!/usr/bin/env bash
# Bahamas imagery rebuild for the 800 m shelf margin, steps 0-5 of decision 0045 (Consequences).
# Run from the main checkout with scripts/env.sh sourced (the runner's windows lane does both).
# Assemble and bundle are separate long jobs. Stops at the first failure; step 0's copies undo it.
set -euo pipefail
W=data/work/bahamas
B=$W/shelf-margin/before

# 0. copy aside (about 10 GB). Skipped if a previous run already made the copy.
if [ ! -e "$B/.done" ]; then
  mkdir -p "$B/priority" "$B/imagery/s2-national" "$B/packs-tiles" "$B/compaction"
  cp -p $W/priority/classes.gpkg $W/priority/classes-stats.json "$B/priority/"
  cp -p $W/imagery/masks.gpkg $W/imagery/water-bahamas-s2-q90.sqlite $W/imagery/water-bahamas-noaa-q90.sqlite \
        $W/imagery/s2-plan-bahamas-national.json "$B/imagery/"
  cp -p $W/imagery/s2-national/*-median.tif $W/imagery/s2-national/*-median.json "$B/imagery/s2-national/"
  cp -p packs/bahamas/tiles/imagery-*.pmtiles "$B/packs-tiles/"
  cp -rp $W/compaction/original "$B/compaction/"
  date -Is > "$B/.done"
fi
echo "$(date -Is) step 0 done"

python -m gisnav.priority extend;                                              echo "$(date -Is) step 1 done"
python -c "from gisnav.imagery import bahamas as B; B.remask()";               echo "$(date -Is) step 2 done"
python -c "from gisnav.imagery import bahamas as B; B.build_s2(); B.build_noaa(); B.package()"
echo "$(date -Is) step 3 done"
python -m gisnav.imagery.orbview3 build
python -m gisnav.imagery.composite build --workers 6;                          echo "$(date -Is) step 4 done"
python -m gisnav.imagery.compaction bahamas --workers 20;                      echo "$(date -Is) step 5 done"
