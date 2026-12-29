"""Draw the changed tiles of the two picture files from new medians.

    python draw.py <dir of new medians> <out.sqlite> <area> [<area> ...]     # area: mayaguana or a square, e.g. 17RPJ; two processes
    ... --redo=17QNG     # keep the sqlite and draw again only what touches this square

All areas in one run (they share tiles at small scales). tiles(layer, z, x, y, q90, q87, mixed), base(x, y, png). The changed area is the areas' own
water (what is drawn from the new squares) and MARGIN metres round it, the reach of the resampling; the program stops if the picture differs anywhere outside it. Every pixel outside keeps
the value it has in the file of today. A tile where nothing differs is not written.
A tile with both kinds (mixed) is stored lossless, so that its unchanged pixels stay exactly as they are; the others go through the same
two WebP steps as the shipped files (q90, then q87).
With DRAW_QUALITY=95 in the environment (#1265) they are stored once at that quality instead, never as one flat colour, the same bytes in both columns. DRAW_WORKERS: processes, 2 if not set."""
import concurrent.futures as cf
import io
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from PIL import Image

from region import BOX, changed

from gisnav import paths
from gisnav.imagery import bahamas as B
from gisnav.imagery import compaction as C
from gisnav.imagery import composite as K
from gisnav.imagery import orbview3 as O
from gisnav.imagery import s2
from gisnav.imagery import sizing as S
from gisnav.imagery import tiles as T
from gisnav.imagery import water as W

ORIG = paths.DATA / "work" / "bahamas" / "compaction" / "original"
SHIP = paths.PACKS / "bahamas" / "tiles"
MARGIN = 40.0
QUALITY, WORKERS = int(os.environ.get("DRAW_QUALITY", 0)), int(os.environ.get("DRAW_WORKERS", 2))


def inside(g3857, bounds, n):
    """Pixels of an n x n grid that the changed area touches."""
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    g = g3857.intersection(shapely.box(*bounds))
    if g.is_empty:
        return np.zeros((n, n), bool)
    return rasterize([g], out_shape=(n, n), transform=from_bounds(*bounds, n, n), fill=0, all_touched=True, dtype="uint8").astype(bool)


def dec(b):
    return None if b is None else np.asarray(Image.open(io.BytesIO(b)).convert("RGBA"))


def lossless(t):
    b = io.BytesIO()
    Image.fromarray(t[..., :3] if (t[..., 3] == 255).all() else t).save(b, "WEBP", lossless=True, quality=100, method=6, exact=True)
    return b.getvalue()


def pack_tile(new, chg, old90, old87):
    """(q90, q87, mixed) of a tile: `new` RGBA wanted, chg = changed pixels, old* = the files' own tiles (None = absent)."""
    a, b = dec(old90), dec(old87)
    vis = ~chg & (new[..., 3] > 0)
    if a is not None and vis.any():
        out = []
        for o in (a, b if b is not None else a):
            t = o.copy()
            t[chg] = new[chg]
            out.append(lossless(t))
        return out[0], out[1], 1
    if QUALITY:
        q = W.encode(new, QUALITY)
        return q, q, 0
    q = W.encode(new, 90, snap=True)
    return q, C.reencode(q, 87), 0


def reduce4(ch):
    """Parent of four children {(i, j): array or None} by the layer's own rule (tiles.reduce_level)."""
    lv = {k: v for k, v in ch.items() if v is not None}
    return T.reduce_level(lv).get((0, 0)) if lv else None


G = {}                                       # per process: medians old and new with extents, water, changed area, open files


def setup(newdir, areas):
    mask = B.masks(cache_only=True)["s2"]
    codes = sorted(s2.plan(cache_only=True, job=B.S2_JOB)["tiles"])
    use = [c for a in areas for c in (("18QXK", "18QYK") if a in BOX else (a,))]
    old = [s2.median_path(c, B.S2_JOB) for c in reversed(codes)]
    ext = s2.median_bounds(old)
    G["old"] = list(zip(old, ext))
    G["new"] = [(Path(newdir) / f.name if f.name[:5] in use else f, e) for f, e in G["old"]]
    reg = changed(areas)
    G["area"] = reg.buffer(MARGIN)
    G["reg"] = reg = gpd.GeoSeries([G["area"]], crs=3857).to_crs(4326).iloc[0]
    shapely.prepare(G["area"])
    G["pieces"] = W.Pieces(W.to3857(mask))
    G["st"] = sqlite3.connect(f"file:{B.s2_store()}?mode=ro", uri=True)
    G["f"] = {lid: (K._PackIndex(ORIG / f"{lid}.pmtiles"), K._PackIndex(SHIP / f"{lid}.pmtiles")) for lid in ("imagery-s2", "imagery-composite")}


def row(lid, z, x, y, new, chg):
    a, b = (i.get(z, x, y) for i in G["f"][lid])
    q90, q87, mixed = pack_tile(new, chg, a, b)
    return lid, z, x, y, q90, q87 if (b is not None or a is None) else None, mixed       # absent today though built: hidden under another layer (0041)


def stored(x, y):
    r = G["st"].execute("SELECT png FROM base WHERE x = ? AND y = ?", (x, y)).fetchone()
    return W._unpng(r[0]) if r else None


def z14_block(b):
    """One z12 block of imagery-s2, as s2.render draws it. ([(x, y, old raw, new raw, changed)], rows, pixels of the store, of them not reproduced)"""
    bb = shapely.box(*T.tile_bounds_3857(s2.RENDER_Z, *b))
    arr = []
    with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
        for side in ("old", "new"):
            s2.warp_block([f for f, e in G[side] if e.intersects(bb)], *b, Path(td) / "b.tif")
            arr.append(s2.render_block(S.read_rgba(Path(td) / "b.tif"), *b, G["pieces"]))
    out, rows, px, bad = [], [], 0, 0
    z0 = np.zeros((256, 256, 4), np.uint8)
    for k in sorted(set(arr[0]) | set(arr[1])):
        a, n = arr[0].get(k, z0), arr[1].get(k, z0)
        have = stored(*k)
        have = z0 if have is None else have
        v = have[..., 3] > 0
        px += int(v.sum())
        bad += int((np.abs(have.astype(int) - a).max(-1)[v] > 0).sum())
        diff = (a != n).any(-1) & ((a[..., 3] > 0) | (n[..., 3] > 0))              # colour under full transparency does not show
        if diff.any():
            chg = inside(G["area"], T.tile_bounds_3857(14, *k), 256)
            if (diff & ~chg).any():
                raise RuntimeError(f"z14 {k} differs outside the area")
            t = have.copy()
            t[chg] = n[chg]
            out.append((*k, have, t, chg))
            rows.append(row("imagery-s2", 14, *k, t, chg))
    return out, rows, px, bad


def z8_tree(arg):
    """The changed parents, z13 to z8, under one z8 tile."""
    top = {(x, y): (h, n, c) for x, y, h, n, c in arg}
    rows = []

    def raw(z, x, y):
        if z == 14:
            return stored(x, y)
        return reduce4({(i, j): raw(z + 1, 2 * x + i, 2 * y + j) for i in (0, 1) for j in (0, 1)})
    lv = top
    for z in range(13, B.S2_ZMIN - 1, -1):
        up = {}
        for px, py in sorted({(x >> 1, y >> 1) for x, y in lv}):
            old, new, cc = {}, {}, np.zeros((512, 512), bool)
            for i in (0, 1):
                for j in (0, 1):
                    c = (2 * px + i, 2 * py + j)
                    if c in lv:
                        old[(i, j)], new[(i, j)], cc[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = lv[c]
                    else:
                        old[(i, j)] = new[(i, j)] = raw(z + 1, *c)
            a, b = reduce4(old), reduce4(new)
            a = np.zeros_like(b) if a is None else a
            chg = cc.reshape(256, 2, 256, 2).any((1, 3))
            up[(px, py)] = (a, b, chg)
            if (a != b).any():
                rows.append(row("imagery-s2", z, px, py, b, chg))
        lv = up
    return rows


def z13_block(k):
    """One z13 block of imagery-composite (composite.compose) on the new reference."""
    x, y = k
    b = T.tile_bounds_3857(13, x, y)
    O._REF["med"] = G["old"]
    r0 = O.reference(b, K.N, K.N)
    O._REF["med"] = G["new"]
    r1 = O.reference(b, K.N, K.N)
    rgba, info = K.compose(x, y, G["pieces"].at(x, y, 13))
    if rgba is None:
        return [], (0, {})
    diff = (r0 != r1).any(-1) & (rgba[..., 3] > 0)
    chg = inside(G["area"], b, K.N)
    if (diff & ~chg).any():
        raise RuntimeError(f"z13 {k} of the composite differs outside the area")
    rows = []
    for (tx, ty), t in T.cut_tiles(rgba, x << 2, y << 2, drop_empty=False).items():
        j, i = ty - (y << 2), tx - (x << 2)
        s = np.s_[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256]
        if diff[s].any():
            rows.append(row("imagery-composite", 15, tx, ty, t, chg[s]))
    return rows, (info.get("water_px", 0), info.get("share", {}))


def redo_rows(db, areas):
    """For a second run after one square was levelled anew: drop what touches it. Returns (its z12 blocks, the kept z14 tiles of its z8 trees)."""
    g = changed(areas).buffer(MARGIN)
    shapely.prepare(g)
    hit = lambda z, x, y: g.intersects(shapely.box(*T.tile_bounds_3857(z, x, y)))                 # noqa: E731
    ll = gpd.GeoSeries([g], crs=3857).to_crs(4326).iloc[0]
    blocks = W.blocks(shapely.make_valid(ll), s2.RENDER_Z)
    trees = {(x >> 4, y >> 4) for x, y in blocks}
    for lid, z, x, y in db.execute("SELECT layer, z, x, y FROM tiles").fetchall():
        k = z - 8
        if (hit(z, x, y) if z >= 14 else (x >> k, y >> k) in trees):
            db.execute("DELETE FROM tiles WHERE layer = ? AND z = ? AND x = ? AND y = ?", (lid, z, x, y))
    keep = []
    for x, y, png in db.execute("SELECT x, y, png FROM base").fetchall():
        if hit(14, x, y):
            db.execute("DELETE FROM base WHERE x = ? AND y = ?", (x, y))
        elif (x >> 6, y >> 6) in trees:
            h = stored(x, y)
            t = W._unpng(png)
            keep.append((x, y, np.zeros_like(t) if h is None else h, t, inside(G["area"], T.tile_bounds_3857(14, x, y), 256)))
    db.commit()
    return blocks, keep


def main(newdir, out, areas, redo=()):
    t0 = time.time()
    setup(newdir, areas)
    out = Path(out)
    if not redo:
        out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.execute("CREATE TABLE IF NOT EXISTS tiles (layer TEXT, z INT, x INT, y INT, q90 BLOB, q87 BLOB, mixed INT, PRIMARY KEY (layer, z, x, y))")
    db.execute("CREATE TABLE IF NOT EXISTS base (x INT, y INT, png BLOB, PRIMARY KEY (x, y))")
    put = lambda r: (db.executemany("INSERT INTO tiles VALUES (?, ?, ?, ?, ?, ?, ?)", r), db.commit())      # noqa: E731
    top, px, bad, shares = [], 0, 0, []
    blocks, keep = redo_rows(db, redo) if redo else (W.blocks(shapely.make_valid(G["reg"]), s2.RENDER_Z), [])
    with cf.ProcessPoolExecutor(WORKERS, initializer=setup, initargs=(newdir, areas)) as ex:
        for a, r, n, m in ex.map(z14_block, blocks):
            if redo:                                      # a z12 block of the square also holds tiles that were kept
                was = {q[:2] for q in db.execute("SELECT x, y FROM base")}
                a, r = [q for q in a if q[:2] not in was], [q for q in r if q[2:4] not in was]
            top += a
            px, bad = px + n, bad + m
            put(r)
        db.executemany("INSERT INTO base VALUES (?, ?, ?)", [(x, y, W._png(t)) for x, y, _, t, _ in top])
        print(len(top), "z14 tiles; old picture drawn again: pixels", px, "not equal to the store", bad, round(time.time() - t0), "s", flush=True)
        trees = {}
        for q in top + keep:
            trees.setdefault((q[0] >> 6, q[1] >> 6), []).append(q)
        for r in ex.map(z8_tree, trees.values()):
            put(r)
        print("smaller scales", round(time.time() - t0), "s", flush=True)
        todo = sorted({(q[0] >> 1, q[1] >> 1) for q in top})
        for i, (r, sh) in enumerate(ex.map(z13_block, todo)):
            if redo:
                was = {q[:2] for q in db.execute("SELECT x, y FROM tiles WHERE layer = 'imagery-composite'")}
                r = [q for q in r if q[2:4] not in was]
            put(r)
            shares.append(sh)
            if i % 50 == 0:
                print("composite block", i, "of", len(todo), round(time.time() - t0), "s", flush=True)
    n = sum(q[0] for q in shares) or 1
    rep = {"areas": areas, "store_px": px, "store_px_not_reproduced": bad, "seconds": round(time.time() - t0),
           "composite_share": {k: round(sum(w * s.get(k, 0) for w, s in shares) / n, 3) for k in K.SRC.values()},
           "tiles": {f"{lid} mixed={m}": [c, b] for lid, m, c, b in db.execute("SELECT layer, mixed, COUNT(*), SUM(LENGTH(q87)) FROM tiles GROUP BY 1, 2")}}
    out.with_suffix(".json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep), flush=True)


if __name__ == "__main__":
    names = [a for a in sys.argv[3:] if not a.startswith("--redo=")]
    main(sys.argv[1], sys.argv[2], names, [a[7:] for a in sys.argv[3:] if a.startswith("--redo=")])
