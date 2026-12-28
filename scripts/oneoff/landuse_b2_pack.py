"""Checks of the built Greater Yellowstone pack of build 2 (#1176).

1. Every file present and equal to its manifest, nothing extra.
2. Which files differ from build 1c and from the released pack.
3. Earlier layers of land.pmtiles against build 1c: every tile, every layer both have. Per layer: features missing, features extra.
   A line tippecanoe draws in another order, or a corner it rounds otherwise, counts as the same if attributes and extent (4 units) agree.

Run from the repo root: python scripts/oneoff/landuse_b2_pack.py PACK BUILD_1C_PACK RELEASED_PACK
"""
import gzip
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import mapbox_vector_tile as mvt
from pmtiles.reader import MmapSource, Reader, all_tiles

new, prev, rel = map(Path, sys.argv[1:4])
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731


def tiles(p):
    with open(p, "rb") as f:
        return {zxy: hashlib.sha256(d).digest() for zxy, d in all_tiles(MmapSource(f))}


def feats(layer):
    c = Counter()
    for f in layer["features"]:
        xy = []

        def walk(q):
            if q and isinstance(q[0], (int, float)):
                xy.append(q)
            else:
                for r in q:
                    walk(r)
        walk(f["geometry"]["coordinates"])
        ext = [round(g / 4) for g in (min(x for x, _ in xy), min(y for _, y in xy), max(x for x, _ in xy), max(y for _, y in xy))] if xy else []
        c[json.dumps([f["properties"], f["geometry"]["type"][-6:], ext], sort_keys=True)] += 1
    return c


def compare(zxys):
    out = {}
    with open(new / "tiles/land.pmtiles", "rb") as a, open(prev / "tiles/land.pmtiles", "rb") as b:
        A, B = Reader(MmapSource(a)), Reader(MmapSource(b))
        for z, x, y in zxys:
            n, o = (mvt.decode(gzip.decompress(r.get(z, x, y) or gzip.compress(b""))) for r in (A, B))
            for k in set(o) | set(n):
                if k in ("land_units", "closures"):
                    continue
                fo, fn = (feats(t[k]) if k in t else Counter() for t in (o, n))
                e = out.setdefault((k, z), [0, 0, 0, 0])
                miss, extra = fo - fn, fn - fo
                e[0] += sum(fo.values())
                e[1] += sum(miss.values())
                e[2] += sum(extra.values())
                e[3] += sum(v for q, v in extra.items() if '"class": "district"' in q)
    return out


if __name__ == "__main__":
    m = json.loads((new / "manifest.json").read_text())
    files = m["files"] if isinstance(m["files"], dict) else {f["path"]: f for f in m["files"]}
    disk = {str(p.relative_to(new)) for p in new.rglob("*") if p.is_file()} - {"manifest.json"}
    bad = [k for k, f in files.items() if k not in disk or (new / k).stat().st_size != f.get("size_bytes", f.get("bytes")) or sha(new / k) != f["sha256"]]
    print(f"version {m['pack_version']}: {len(files)} files in the manifest, {len(disk)} on disk, extra {sorted(disk - set(files))}, bad {bad}")
    print("bytes", sum((new / k).stat().st_size for k in disk) + (new / "manifest.json").stat().st_size)
    for name, old in (("build 1c", prev), ("released", rel)):
        od = {str(p.relative_to(old)) for p in old.rglob("*") if p.is_file()} - {"manifest.json"}
        dif = [k for k in sorted(disk & od) if (new / k).stat().st_size != (old / k).stat().st_size or sha(new / k) != sha(old / k)]
        print(f"against {name}: only new {sorted(disk - od)}, only old {sorted(od - disk)}, differ:")
        for k in dif:
            print("   ", k, (old / k).stat().st_size, "->", (new / k).stat().st_size)
    ta, tb = tiles(new / "tiles/land.pmtiles"), tiles(prev / "tiles/land.pmtiles")
    todo = sorted(set(ta) | set(tb))
    print(f"land.pmtiles: {len(ta)} tiles now, {len(tb)} in build 1c")
    tot = {}
    with ProcessPoolExecutor(3) as ex:
        for part in ex.map(compare, [todo[i::60] for i in range(60)]):
            for k, v in part.items():
                tot[k] = [a + b for a, b in zip(tot.get(k, [0, 0, 0, 0]), v)]
    for k in sorted({k for k, _ in tot}):
        rows = {z: v for (j, z), v in tot.items() if j == k}
        s = [sum(v[i] for v in rows.values()) for i in range(4)]
        print(f"  {k}: {s[0]} drawn pieces in 1c, {s[1]} missing now, {s[2]} extra (of them district lines {s[3]})", {z: v[1:3] for z, v in sorted(rows.items()) if v[1] or v[2] - v[3]})
