# Source from Git Bash: . scripts/env.sh  -> conda env gisnav + single-binary tools on PATH.
E="$HOME/miniforge3/envs/gisnav"
T="$HOME/gisnav-tools"
export PATH="$E:$E/Library/bin:$E/Scripts:$E/Library/usr/bin:$T/pmtiles:$T:$T/spreet:$PATH"
export GDAL_DATA="$(cygpath -w "$E/Library/share/gdal")"
export PROJ_DATA="$(cygpath -w "$E/Library/share/proj")"
export JAVA_HOME="$(cygpath -w "$E/Library")"
export PYTHONUTF8=1
