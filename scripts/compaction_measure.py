"""Bahamas compaction, step 1: bytes per layer and per zoom of a built pack, from the PMTiles directories alone.

Counts tiles (address count, run-length expanded), stored blobs (distinct offsets: what the PMTiles writer already
dedups) and bytes per zoom. Writes out/compaction/measure-<pack_version>.json and prints a table.

    python scripts/compaction_measure.py [pack_dir]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from pmtiles.reader import MmapSource, deserialize_directory, deserialize_header, tileid_to_zxy


def entries(path: Path):
    """Yield (z, x, y, offset, length, run_length) for every directory entry of a PMTiles file."""
    with open(path, "rb") as f:
        get = MmapSource(f)
        h = deserialize_header(get(0, 127))

        def walk(off, ln):
            for e in deserialize_directory(get(off, ln)):
                if e.run_length > 0:
                    yield (*tileid_to_zxy(e.tile_id), e.offset, e.length, e.run_length)
                else:
                    yield from walk(h["leaf_directory_offset"] + e.offset, e.length)

        yield from walk(h["root_offset"], h["root_length"])


def measure(path: Path) -> dict:
    per = defaultdict(lambda: {"tiles": 0, "blobs": 0, "bytes": 0, "bytes_if_no_dedup": 0})
    seen: set[int] = set()
    for z, _x, _y, off, ln, run in entries(path):
        p = per[z]
        p["tiles"] += run
        p["bytes_if_no_dedup"] += ln * run
        if off not in seen:
            seen.add(off)
            p["blobs"] += 1
            p["bytes"] += ln
    return {"file_bytes": path.stat().st_size, "zooms": {str(z): per[z] for z in sorted(per)}}


def main() -> None:
    from gisnav import paths
    pack = Path(sys.argv[1]) if len(sys.argv) > 1 else paths.PACKS / "bahamas"
    m = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    out = {"pack_version": m["pack_version"], "total_bytes": m["total_bytes"], "layers": {}}
    for lyr in m["layers"]:
        r = measure(pack / lyr["file"])
        out["layers"][lyr["id"]] = r
        print(f"{lyr['id']:22s} {r['file_bytes'] / 1e6:9.1f} MB")
        for z, p in r["zooms"].items():
            print(f"   z{z:>2s} tiles {p['tiles']:9,d} blobs {p['blobs']:9,d} {p['bytes'] / 1e6:9.2f} MB "
                  f"(dedup saves {(p['bytes_if_no_dedup'] - p['bytes']) / 1e6:.2f})")
    dst = paths.REPO / "out" / "compaction"
    dst.mkdir(parents=True, exist_ok=True)
    (dst / f"measure-{m['pack_version']}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
