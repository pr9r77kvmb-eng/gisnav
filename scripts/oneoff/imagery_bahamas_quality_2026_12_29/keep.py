"""Give an area #1259's tiles again: python keep.py <drawn.sqlite> <drawn.sqlite of #1259> <w> <s> <e> <n>
Every tile that touches the box is taken from #1259's set. Stops if the two sets do not hold the same tiles there, or if their uncompressed zoom 14 tiles differ."""
import sqlite3
import sys

from gisnav.imagery import tiles as T

if __name__ == "__main__":
    w, s, e, n = map(float, sys.argv[3:7])
    db = sqlite3.connect(sys.argv[1])
    db.execute("ATTACH ? AS k", (sys.argv[2],))

    def hit(z, x, y):
        a = T.tile_lonlat_bbox(z, x, y)
        return a[0] < e and a[2] > w and a[1] < n and a[3] > s
    keys = [{q for q in db.execute(f"SELECT layer, z, x, y FROM {t}.tiles") if hit(*q[1:])} for t in ("main", "k")]
    if keys[0] != keys[1]:
        raise SystemExit(f"not the same tiles: {len(keys[0])} and {len(keys[1])}")
    base = [{q for q in db.execute(f"SELECT x, y, png FROM {t}.base") if hit(14, *q[:2])} for t in ("main", "k")]
    if base[0] != base[1]:
        raise SystemExit("the uncompressed zoom 14 tiles differ")
    with db:
        for q in keys[0]:
            db.execute("INSERT OR REPLACE INTO main.tiles SELECT * FROM k.tiles WHERE layer = ? AND z = ? AND x = ? AND y = ?", q)
    print(len(keys[0]), "tiles taken from #1259;", len(base[0]), "uncompressed zoom 14 tiles are equal")
