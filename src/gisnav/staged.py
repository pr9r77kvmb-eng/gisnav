"""Layers built outside the pack, in data/work/<region>/<layer>/<layer>.pmtiles, and copied in at assemble (0057)."""
from __future__ import annotations

import shutil
from pathlib import Path

from . import paths

LAYERS = ("marine-lights", "deep-contours", "map-rocks", "depth-warnings", "coral-heads", "depth-sdb-overview")


def ship(region_id: str, pack_dir: Path, layers=LAYERS) -> list[str]:
    """Copy each built layer to tiles/; remove a stale copy of one that is no longer built. Returns those in the pack."""
    out = []
    for name in layers:
        src = paths.work(region_id, name) / f"{name}.pmtiles"
        dst = pack_dir / "tiles" / f"{name}.pmtiles"
        if not src.exists():
            dst.unlink(missing_ok=True)
            continue
        if not dst.exists() or dst.read_bytes() != src.read_bytes():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        out.append(name)
    return out
