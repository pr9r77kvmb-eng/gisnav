#!/bin/sh
# Separate data and pack root for land use build 3 (#1177), one region: nothing of the released data or packs is changed.
# Usage: landuse_b3_workroot.sh DATA PACKS ROOT REGION   (then GISNAV_DATA=ROOT/data GISNAV_PACKS=ROOT/packs python -m gisnav build ...)
# Real copies of what the build writes (land, mask, agency queries, the pack), links to the rest.
set -eu
D=$1; P=$2; R=$3; G=$4
mkdir -p "$R/data/raw" "$R/data/work/$G/land" "$R/data/work/$G/.done" "$R/packs"
for s in "$D"/raw/*; do
  n=$(basename "$s")
  case $n in
    usfs-edw|nps-arcgis|usgs-padus|blm-recreation|bia-lar) mkdir -p "$R/data/raw/$n"; [ ! -d "$s/$G" ] || cp -r --update=none "$s/$G" "$R/data/raw/$n/" ;;
    recreation-gov-ridb) mkdir -p "$R/data/raw/$n"; for f in "$s"/*; do [ -e "$R/data/raw/$n/$(basename "$f")" ] || cp -a "$f" "$R/data/raw/$n/"; done ;;
    *) [ -e "$R/data/raw/$n" ] || ln -s "$s" "$R/data/raw/$n" ;;
  esac
done
for s in "$D/work/$G"/*; do
  n=$(basename "$s")
  case $n in
    land|landuse-build3) ;;
    mask) [ -e "$R/data/work/$G/mask" ] || cp -a "$s" "$R/data/work/$G/mask" ;;
    *) [ -e "$R/data/work/$G/$n" ] || ln -s "$s" "$R/data/work/$G/$n" ;;
  esac
done
cp -a "$D/work/$G/.done"/mask.* "$R/data/work/$G/.done/"
for f in osm-land.osm.pbf osm-clip.json; do cp -a "$D/work/$G/land/$f" "$R/data/work/$G/land/"; done
[ -e "$R/packs/$G" ] || cp -a "$P/$G" "$R/packs/$G"
