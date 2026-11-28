"""gisnav: offline region-pack pipeline. Chart output is for planning only, not for navigation."""
__version__ = "0.1.0"
FORMAT_VERSION = "0.1.0"

# Make GDAL/PROJ data discoverable when the conda env is used without activation.
import os as _os
import sys as _sys
from pathlib import Path as _Path

_lib = _Path(_sys.prefix) / "Library" / "share"
for _var, _sub in (("GDAL_DATA", "gdal"), ("PROJ_DATA", "proj")):
    if not _os.environ.get(_var) and (_lib / _sub).exists():
        _os.environ[_var] = str(_lib / _sub)
