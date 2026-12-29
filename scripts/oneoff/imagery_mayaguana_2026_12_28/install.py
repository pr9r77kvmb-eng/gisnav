"""Put the finished files in their places, right before `build --region bahamas --layers assemble`:

    python scripts/oneoff/imagery_mayaguana_2026_12_28/install.py          # --back puts the old files back, --check only checks

Takes data/work/bahamas/mayaguana-1259/ready/ (SHA256SUMS inside is checked first; the files to be replaced must be those of pack 0.1.29).
assemble takes the pictures from packs/bahamas/tiles and their description from data/work/bahamas/imagery and composite (manifest-part.json).
From this step until assemble has run, tests/test_packs.py fails for bahamas (manifest.json still names the old pictures): so not before.
Everything replaced is kept under data/work/bahamas/mayaguana-1259/before-2026-12-28/:
- packs/bahamas/tiles/imagery-s2, imagery-composite.pmtiles (shipped) and compaction/original/ (the q90 files they come from);
- the store water-bahamas-s2-q90.sqlite: only the changed rows, old rows kept; the Sentinel-2 medians of the squares and their .json;
- the scene plan and the two manifest parts, which name the areas drawn again."""
import json
import os
import shutil
import sqlite3
import sys

from gisnav import manifest, paths
from gisnav.imagery import bahamas as B
from gisnav.imagery import s2

WORK = paths.DATA / "work" / "bahamas"
KEEP = WORK / "mayaguana-1259" / "before-2026-12-28"
MADE, WHERE = "2026-12-28", "Mayaguana and the squares 17RPK, 17RPL (north-west Grand Bahama)"
SQUARES = ("17RPK", "17RPL")
HOW = "from 10 to 18 scenes without sun glint, levelled to the neighbours"
IMG = WORK / "imagery"
READY = WORK / "mayaguana-1259" / "ready"
OLD = {"imagery-s2.pmtiles": "75acfc9114bb7f5d5e0833fb1c6788d3a78a764dd40c0c824280ded8548fa8e5",
       "imagery-composite.pmtiles": "fbb087498e225b4549a122ee319fe8ed522f7560797a1eaade7c78c2792e05a0"}          # shipped in 0.1.29


def check():
    for line in (READY / "SHA256SUMS").read_text().splitlines():
        h, f = line.split(None, 1)
        if manifest.sha256(READY / f) != h:
            raise SystemExit(f"{f} is not the file that was checked")
    for f, h in OLD.items():
        if manifest.sha256(paths.PACKS / "bahamas" / "tiles" / f) != h:
            raise SystemExit(f"packs/bahamas/tiles/{f} is not the one of 0.1.29 (installed already?)")
    print("ready files and the files to be replaced are as expected")


def places(merged, med):
    out = [(merged / sub / f"imagery-{n}.pmtiles", d / f"imagery-{n}.pmtiles") for n in ("s2", "composite")
           for sub, d in (("ship", paths.PACKS / "bahamas" / "tiles"), ("original", WORK / "compaction" / "original"))]
    return out + [(med / f"{c}-median.tif", IMG / "s2-national" / f"{c}-median.tif") for c in ("18QXK", "18QYK", *SQUARES)]


def kept(dst):
    return KEEP / f"{dst.parent.name}--{dst.name}"


def swap(src, dst):
    k = kept(dst)
    if k.exists():
        raise SystemExit(f"{k} exists: installed already?")
    tmp = dst.with_name(dst.name + ".new")
    shutil.copyfile(src, tmp)
    os.link(dst, k)
    os.replace(tmp, dst)


def main(merged, drawn, med):
    KEEP.mkdir(parents=True)
    may = json.loads((med / "mayaguana.json").read_text())
    side = {"18QXK": may["18QXK"]["scenes"], "18QYK": may["18QYK"]["scenes"], **{c: json.loads((med / f"{c}.json").read_text())["scenes"] for c in SQUARES}}
    db = sqlite3.connect(B.s2_store())
    db.execute("ATTACH ? AS n", (str(drawn),))
    db.execute("ATTACH ? AS k", (str(KEEP / "store-rows.sqlite"),))
    with db:
        db.execute("CREATE TABLE k.tiles AS SELECT t.* FROM main.tiles t JOIN n.tiles c ON c.layer = 'imagery-s2' AND t.z = c.z AND t.x = c.x AND t.y = c.y")
        db.execute("CREATE TABLE k.base AS SELECT t.* FROM main.base t JOIN n.base c ON t.x = c.x AND t.y = c.y")
    with db:
        a = db.execute("INSERT OR REPLACE INTO main.tiles SELECT z, x, y, q90 FROM n.tiles WHERE layer = 'imagery-s2'").rowcount
        b = db.execute("INSERT OR REPLACE INTO main.base SELECT x, y, png FROM n.base").rowcount
    print("store rows", a, b)
    db.close()
    for s, d in places(merged, med):
        swap(s, d)
    for c, sc in side.items():
        f = IMG / "s2-national" / f"{c}-median.json"
        shutil.copyfile(f, kept(f))
        f.write_text(json.dumps({**json.loads(f.read_text()), "mended": MADE, "mended_scenes": sc}), newline="\n")
    f = IMG / "s2-plan-bahamas-national.json"
    shutil.copyfile(f, kept(f))
    p = json.loads(f.read_text())
    p["mended"] = {"where": WHERE, "made": MADE, "dates": sorted(f"{q[2][:4]}-{q[2][4:6]}-{q[2][6:8]}" for v in side.values() for q in (i.split("_") for i in v))}
    f.write_text(json.dumps(p, indent=1), newline="\n")
    for g, lid in (("imagery", "imagery-s2"), ("composite", "imagery-composite")):
        f = WORK / g / "manifest-part.json"
        shutil.copyfile(f, kept(f))
        m = json.loads(f.read_text())
        for q in m["layers"]:
            if q["id"] == lid:
                q["notes"] += f"; {WHERE} drawn again on {MADE} {HOW}"
        m["sources"] = [s2.source_entry(p, MADE) if q["id"] == s2.SOURCE_ID else q for q in m["sources"]]
        f.write_text(json.dumps(m, indent=1), newline="\n")
    print("installed; the old files are in", KEEP)


def back(merged, drawn, med):
    db = sqlite3.connect(B.s2_store())
    db.execute("ATTACH ? AS k", (str(KEEP / "store-rows.sqlite"),))
    db.execute("ATTACH ? AS n", (str(drawn),))
    with db:
        db.execute("DELETE FROM main.tiles WHERE (z, x, y) IN (SELECT z, x, y FROM n.tiles WHERE layer = 'imagery-s2')")
        db.execute("DELETE FROM main.base WHERE (x, y) IN (SELECT x, y FROM n.base)")
        db.execute("INSERT OR REPLACE INTO main.tiles SELECT * FROM k.tiles")
        db.execute("INSERT OR REPLACE INTO main.base SELECT * FROM k.base")
    db.close()
    js = [IMG / "s2-national" / f"{c}-median.json" for c in ("18QXK", "18QYK", *SQUARES)] + [IMG / "s2-plan-bahamas-national.json"] + \
         [WORK / g / "manifest-part.json" for g in ("imagery", "composite")]
    for d in [d for _, d in places(merged, med)] + js:
        os.replace(kept(d), d)
    print("the old files are back")


if __name__ == "__main__":
    a = (READY, READY / "drawn.sqlite", READY / "medians")
    if "--back" in sys.argv:
        back(*a)
    else:
        check()
        if "--check" not in sys.argv:
            main(*a)
