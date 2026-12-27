#!/bin/sh
# A real copy, not hard links: some build steps write a file in place.
# Separate data and pack root for the land-use work build (#1175): nothing of the released data or packs is changed.
# Usage: landuse_b1_workroot.sh DATA PACKS ROOT   (then GISNAV_DATA=ROOT/data GISNAV_PACKS=ROOT/packs python -m gisnav build ...)
set -eu
D=$1; P=$2; R=$3; G=greater-yellowstone
mkdir -p "$R/data/raw" "$R/data/work/$G/land" "$R/data/work/$G/.done" "$R/packs"
for s in "$D"/raw/*; do
  n=$(basename "$s")
  case $n in
    usfs-edw|nps-arcgis|usgs-padus|blm-recreation) mkdir -p "$R/data/raw/$n"; cp -r --update=none "$s/$G" "$R/data/raw/$n/" ;;
    *) [ -e "$R/data/raw/$n" ] || ln -s "$s" "$R/data/raw/$n" ;;
  esac
done
for s in "$D/work/$G"/*; do
  n=$(basename "$s"); [ "$n" = land ] || [ -e "$R/data/work/$G/$n" ] || ln -s "$s" "$R/data/work/$G/$n"
done
for f in osm-land.osm.pbf osm-clip.json; do cp --update=none "$D/work/$G/land/$f" "$R/data/work/$G/land/"; done
[ -e "$R/packs/$G" ] || cp -a "$P/$G" "$R/packs/$G"
