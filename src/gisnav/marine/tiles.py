"""PMTiles (MVT) writing with GDAL's PMTiles driver and per-zoom size measurement."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from . import bands


def write_pmtiles(tiling_gpkg: Path, conf: dict, out: Path, name: str = "marine",
                  description: str = "NOAA ENC S-57, best band per zoom.", zooms: tuple[int, int] | None = None) -> Path:
    from osgeo import gdal
    gdal.UseExceptions()
    cfg = bands.config()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.pmtiles")
    for p in (tmp,):
        if p.exists():
            p.unlink()
    z0, z1 = zooms or (cfg["tile_minzoom"], cfg["tile_maxzoom"])
    dsco = [f"MINZOOM={z0}", f"MAXZOOM={z1}", f"CONF={json.dumps(conf)}",
            f"EXTENT={cfg['mvt_extent']}", f"SIMPLIFICATION={cfg['simplification']}",
            f"SIMPLIFICATION_MAX_ZOOM={cfg['simplification_max_zoom']}",
            # never let the writer drop or degrade features in dense tiles (hazards, soundings)
            "MAX_SIZE=50000000", "MAX_FEATURES=10000000", f"NAME={name}", f"DESCRIPTION={description}"]
    gdal.VectorTranslate(str(tmp), str(tiling_gpkg), format="PMTiles", datasetCreationOptions=dsco,
                         options=["-t_srs", "EPSG:3857"])
    if out.exists():
        out.unlink()
    tmp.replace(out)
    return out


def size_by_zoom(pm: Path) -> dict:
    """Sum of stored (compressed) tile bytes and tile counts per zoom, read from the PMTiles directory."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    sizes, counts = defaultdict(int), defaultdict(int)
    with pm.open("rb") as f:
        src = MmapSource(f)
        for (z, _x, _y), data in all_tiles(src):
            sizes[z] += len(data)
            counts[z] += 1
        header = Reader(src).header()
    return {"bytes": dict(sorted(sizes.items())), "tiles": dict(sorted(counts.items())),
            "file_bytes": pm.stat().st_size,
            "bounds": [header["min_lon_e7"] / 1e7, header["min_lat_e7"] / 1e7,
                       header["max_lon_e7"] / 1e7, header["max_lat_e7"] / 1e7],
            "minzoom": header["min_zoom"], "maxzoom": header["max_zoom"]}


def metadata(pm: Path) -> dict:
    from pmtiles.reader import MmapSource, Reader
    with pm.open("rb") as f:
        return Reader(MmapSource(f)).metadata()
