"""Put the drawn tiles into new copies of the picture files: python merge.py <all.sqlite> <out dir>
Every other tile is copied as bytes; header, metadata and the compaction record stay. Writes <out>/ship/*.pmtiles and <out>/original/*.pmtiles."""
import sqlite3
import sys
from pathlib import Path

from pmtiles.tile import zxy_to_tileid
from pmtiles.writer import Writer

from gisnav import paths
from gisnav.imagery import compaction as C

SHIP, ORIG = paths.PACKS / "bahamas" / "tiles", paths.DATA / "work" / "bahamas" / "compaction" / "original"
HEAD = ("tile_type", "tile_compression", "min_zoom", "max_zoom", "min_lon_e7", "min_lat_e7", "max_lon_e7", "max_lat_e7", "center_zoom",
        "center_lon_e7", "center_lat_e7")


def merge(old, new, out):
    a = C.Archive(old)
    out.parent.mkdir(parents=True, exist_ok=True)
    added = [t for t in new if t not in a.ids]
    with out.open("wb") as f:
        w = Writer(f)
        for t in sorted(set(a.ids) | set(new)):
            w.write_tile(t, new[t] if t in new else a.blob(t))
        w.finalize({k: a.header[k] for k in HEAD}, a.metadata)
    a.close()
    print(out, out.stat().st_size, "was", old.stat().st_size, "replaced", len(new) - len(added), "added", len(added), flush=True)


if __name__ == "__main__":
    db, out = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True), Path(sys.argv[2])
    for lid in ("imagery-s2", "imagery-composite"):
        for col, src, sub in (("q87", SHIP, "ship"), ("q90", ORIG, "original")):
            new = {zxy_to_tileid(z, x, y): b for z, x, y, b in db.execute(f"SELECT z, x, y, {col} FROM tiles WHERE layer = ? AND {col} IS NOT NULL", (lid,))}
            merge(src / f"{lid}.pmtiles", new, out / sub / f"{lid}.pmtiles")
