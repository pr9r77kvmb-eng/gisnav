"""The spot check of README.md: draw 40 spots per area by seed, then the readers' sheets.

    python spots.py draw acklins-one        # -> spots.json; reads the alpha of the rendered blocks, shows nothing
    python spots.py sheets acklins-one      # -> /data/runner/scratch/cbers-spots/<area>/sheet-NN.png, key.json kept apart
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from gisnav.imagery import cbers as C
from gisnav.imagery import composite as K
from gisnav.imagery import tiles as T
from PIL import Image, ImageDraw

SEED = 20261227
NAMES = {"acklins-one": "acklins", "grand-bahama": "grand-bahama", "exuma": "exuma"}
N, CONTROLS, HALF = 40, 5, 92                        # 92 px of z16 = about 200 m either side
OUT = Path("/data/runner/scratch/cbers-spots")
HERE = Path(__file__).parent
DAY = {"grand-bahama": "2020-11-18", "exuma": "2025-11-05"}


def lonlat(bx, by, px, py):
    n = 2.0 ** C.BLOCK_Z * 4096
    x, y = bx * 4096 + px, by * 4096 + py
    return round(x / n * 360 - 180, 5), round(float(np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * y / n))))), 5)


def draw(name):
    a = NAMES[name]
    rng = np.random.default_rng(SEED + list(NAMES).index(name))
    jobs = [(a, x, y, True, C.key(a)) for x, y in C.blocks(a)]
    cells, no = [], []
    with ProcessPoolExecutor(3) as ex:
        for (_, x, y, _, _), (_, st, al) in zip(jobs, ex.map(C._job, jobs)):
            if al is None:
                continue
            k = al[0] > 127
            if name == "acklins-one":
                k &= ~al[1]
            # weight by ground area: rows of a block differ by under 0.1 %, blocks by their latitude
            w = np.cos(np.radians(T.tile_lonlat_bbox(C.BLOCK_Z, x, y)[1])) ** 2
            i, j = np.nonzero(k)
            cells.append(np.c_[np.full(len(i), x), np.full(len(i), y), i, j, np.full(len(i), w)])
            if st.get("picture_km2", 0) > 1:
                no.append((x, y))
    c = np.vstack(cells)
    pick = c[rng.choice(len(c), N, replace=False, p=c[:, 4] / c[:, 4].sum())]
    rows = []
    for bx, by, i, j, _ in pick:
        rows.append(dict(kind="spot", bx=int(bx), by=int(by), px=int(j) * C.F + 2, py=int(i) * C.F + 2))
    for q in rng.choice(len(no), CONTROLS, replace=len(no) < CONTROLS):
        rows.append(dict(kind="control", bx=no[q][0], by=no[q][1], seed=int(rng.integers(1 << 30))))
    order = rng.permutation(len(rows))
    rows = [rows[k] for k in order]
    for n, r in enumerate(rows):
        r["n"] = n + 1
        if r["kind"] == "spot":
            r["lonlat"] = lonlat(r["bx"], r["by"], r["px"], r["py"])
    f = HERE / "spots.json"
    d = json.loads(f.read_text()) if f.exists() else {}
    if name in d:
        raise SystemExit(f"{name} is drawn already")
    d[name] = {"seed": SEED + list(NAMES).index(name), "one_date_drawn_km2": round(len(c) * (C.F * 2.2) ** 2 / 1e6, 1), "spots": rows}
    f.write_text(json.dumps(d, indent=1))
    print(name, "drawn", len(c), "cells", d[name]["one_date_drawn_km2"], "km2;", len(no), "blocks")


def comp(bx, by):
    out = np.zeros((2048, 2048, 4), np.uint8)
    for i in (0, 1):
        for j in (0, 1):
            t = K.read_pack_z15("imagery-composite", 2 * bx + i, 2 * by + j)
            if t is not None:
                out[j * 1024:(j + 1) * 1024, i * 1024:(i + 1) * 1024] = t
    return np.asarray(Image.fromarray(out[..., :3]).resize((4096, 4096), Image.BICUBIC))


def block(a):
    """The panels of all spots of one block."""
    area, bx, by, rows = a
    arr, st = C.render(area, bx, by, True, full=True)
    cp, out = comp(bx, by), []
    days = st["dates"]
    for r in rows:
        r = dict(r)
        # which date: the only one that is clear here
        day = max(days, key=lambda d: days[d]["use"][max(0, r.get("py", 0) - 45):r.get("py", 0) + 45, max(0, r.get("px", 0) - 45):r.get("px", 0) + 45].mean() if "px" in r else 0)
        d = days[day]
        if "px" not in r:                                    # the program's control: a place it refused
            rng = np.random.default_rng(r["seed"])
            ts, px = C.tone(st["s2"]), 2.2
            have = (d["pan"] > 0) & (st["wat"])
            raw, _ = C.detail(np.log(np.maximum(d["pan"], 1)), ts, have, px, gate=False)
            # trouble for certain: the program's own cloud or shadow, or strong detail over a bottom Sentinel-2 sees as even;
            # at least 150 m from shore (before Grand Bahama and Exuma were drawn; Acklins had the weaker rule, see README)
            busy = C.gauss(C.down(np.abs(np.clip(raw, -.4, .4))), 6)
            h4 = C.down(have) > .99
            even = C.gauss(np.abs(C.band(C.down(ts), h4, 20, 60, 8.8)), 6)
            odd = busy / np.maximum(even, 0.002)
            bad = C.gauss((d["cloud"] | d["shadow"]).astype(np.float32), 6)
            ok = (C.down(arr[..., 3]) == 0) & (C.gauss(h4, 17) > .97)
            ok[:30], ok[-30:], ok[:, :30], ok[:, -30:] = False, False, False, False
            hard = ok & (bad > .25) & (bad < .75)
            i, j = np.nonzero(hard if hard.sum() > 200 and rng.random() < .5 else ok & (odd > np.percentile(odd[ok], 95))) if ok.any() else ([], [])
            if not len(i):
                r["void"] = True
                out.append((r, None))
                continue
            q = rng.integers(len(i))
            r["py"], r["px"] = int(i[q]) * 4 + 2, int(j[q]) * 4 + 2
            r["lonlat"] = lonlat(bx, by, r["px"], r["py"])
            pic = C.colour(st["s2"], raw)
        else:
            al = arr[..., 3:].astype(np.float32) / 255
            pic = np.rint(arr[..., :3] * al + cp * (1 - al)).astype(np.uint8)
        r["date"] = day
        y0, x0 = r["py"] - HALF, r["px"] - HALF
        cut = lambda z: np.pad(z, ((HALF, HALF), (HALF, HALF)) + ((0, 0),) * (z.ndim - 2), mode="edge")[y0 + HALF:y0 + 3 * HALF, x0 + HALF:x0 + 3 * HALF]   # noqa: E731
        out.append((r, [cut(z) for z in (pic, d["pan"], st["s2"][..., :3], cp)]))
    return out


def panel(z, lo, hi):
    v = np.clip((z.astype(np.float32) - lo) / max(hi - lo, 1) * 235 + 10, 0, 255).astype(np.uint8)
    v = v if v.ndim == 3 else np.repeat(v[..., None], 3, -1)
    im = Image.fromarray(v).resize((500, 500), Image.BICUBIC)
    g = ImageDraw.Draw(im)
    for c in ((125, 125), (375, 125), (125, 375), (375, 375)):               # corners of the 200 m square
        sx, sy = (1 if c[0] < 250 else -1), (1 if c[1] < 250 else -1)
        g.line([c, (c[0] + 25 * sx, c[1])], fill=(255, 0, 0), width=2)
        g.line([c, (c[0], c[1] + 25 * sy)], fill=(255, 0, 0), width=2)
    return im


def mixed():
    """Acklins and Exuma without the program's controls, and the Grand Bahama spots both first readers called false; new numbers."""
    import csv
    d, rows = json.loads((HERE / "spots.json").read_text()), []
    bad = [{int(r["spot"]) for r in csv.DictReader(open(HERE / "reads" / f"grand-bahama-{w}.csv")) if r["verdict"].strip() == "false"} for w in "AB"]
    for a, v in d.items():
        for r in v["spots"]:
            if r["kind"] == "spot" and (a != "grand-bahama" or r["n"] in bad[0] & bad[1]):
                rows.append(r | {"set": a, "old": r["n"], "kind": "control" if a == "grand-bahama" else "spot"})
    for n, k in enumerate(np.random.default_rng(SEED + 3).permutation(len(rows))):
        rows[k]["n"] = n + 1
    return rows


def sheets(name):
    spots = mixed() if name == "mixed" else json.loads((HERE / "spots.json").read_text())[name]["spots"]
    by = {}
    for r in spots:
        by.setdefault((NAMES[r.get("set", name)], r["bx"], r["by"]), []).append(r)
    with ProcessPoolExecutor(3) as ex:
        got = [v for b in ex.map(block, [(*k, v) for k, v in by.items()]) for v in b]
    got = sorted((v for v in got if v[1]), key=lambda v: v[0]["n"])
    o = OUT / name
    o.mkdir(parents=True, exist_ok=True)
    for k in range(0, len(got), 3):
        im = Image.new("RGB", (4 * 510, 3 * 530), "white")
        g = ImageDraw.Draw(im)
        for q, (r, ps) in enumerate(got[k:k + 3]):
            s = ps[2].astype(np.float32)
            lo, hi = np.percentile(s, 0.5) - 6, np.percentile(s, 99.5) + 6
            for c, (z, t) in enumerate(zip(ps, ("LAYER", "RAW PICTURE", "SENTINEL-2", "TODAY'S MAP"))):
                l, h = (np.percentile(z, [1, 99.5]) if c == 1 else (lo, hi))
                im.paste(panel(z, l, h), (c * 510, q * 530 + 24))
                g.text((c * 510 + 4, q * 530 + 4), f"SPOT {r['n']}   {t}", fill="black", font_size=18)
        im.save(o / f"sheet-{k // 3 + 1:02d}.png")
    (OUT / f"key-{name}.json").write_text(json.dumps([v[0] for v in got], indent=1))
    print(name, len(got), "spots,", sum(v[0]["kind"] == "control" for v in got), "controls")


if __name__ == "__main__":
    {"draw": draw, "sheets": sheets}[sys.argv[1]](sys.argv[2])
