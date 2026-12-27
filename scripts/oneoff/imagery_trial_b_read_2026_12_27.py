"""Imagery trial, method B (task #1163): read the clear Sentinel-2 passes of one area, windows only, into one .npz per pass.

    python scripts/oneoff/imagery_trial_b_read_2026_12_27.py WORK AREA [AREA ...] [--cloud 40] [--clear 0.85] [--threads 12] [--max 140]

WORK holds scenes.json and areas.json. Step 1 reads the 20 m scene class over the area for every candidate pass; step 2 reads B02
B03 B04 B08 (10 m, uint16 reflectance x 10000 + offset) of the clearest. A pass is read once per UTM tile that covers the area in
full: the same pass resampled on another UTM grid is a second set of sample points. Writes WORK/passes/<area>/<tile>_<time>_<coll>.npz
and WORK/passes/<area>.json (what was read, what was not, and the compressed bytes)."""
import argparse
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds

ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif", "GDAL_HTTP_MAX_RETRY": "3",
       "GDAL_HTTP_RETRY_DELAY": "5", "GDAL_HTTP_TIMEOUT": "60", "VSI_CACHE": "TRUE", "GDAL_NUM_THREADS": "1"}
RIM = 24                      # 10 m pixels read beyond the area on every side


def win10(ds, b3857, rim=RIM):
    """Window (10 m pixels, even start and size) of the area on the tile's grid, and whether the tile holds it in full."""
    b = transform_bounds(3857, ds.crs, *b3857)
    w = from_bounds(*b, ds.transform)
    c0, r0 = 2 * ((math.floor(w.col_off) - rim) // 2), 2 * ((math.floor(w.row_off) - rim) // 2)
    c1, r1 = 2 * math.ceil((w.col_off + w.width + rim) / 2), 2 * math.ceil((w.row_off + w.height + rim) / 2)
    return Window(c0, r0, c1 - c0, r1 - r0), c0 >= 0 and r0 >= 0 and c1 <= ds.width and r1 <= ds.height


def screen(a):
    row, win = a
    try:
        with rasterio.open("/vsicurl/" + row["href"]["scl"]) as d:
            s = d.read(1, window=Window(win[0] // 2, win[1] // 2, win[2] // 2, win[3] // 2))
        bad = float(np.isin(s, (0, 1, 3, 8, 9, 10)).mean())
        return {**row, "bad": round(bad, 4), "cirrus": round(float((s == 10).mean()), 4), "data": round(float((s > 0).mean()), 4)}
    except Exception as e:                                                  # noqa: BLE001 (listed in the report)
        return {**row, "error": str(e)[:200]}


def read(a):
    row, win, out, epsg, tr = a
    f = out / f"{row['tile']}_{row['time'][:19].replace(':', '')}_{'c1' if 'c1' in row['coll'] else 'l2a'}.npz"
    if f.exists():
        return f.name, 0, None
    try:
        w, bands, off, n = Window(*win), [], [], 0
        for k in ("blue", "green", "red", "nir"):
            with rasterio.open("/vsicurl/" + row["href"][k]) as d:
                bands.append(d.read(1, window=w))
                off.append((d.scales[0], d.offsets[0]))
                bs = d.block_shapes[0]
                for r in range(win[1] // bs[0], (win[1] + win[3] - 1) // bs[0] + 1):
                    for c in range(win[0] // bs[1], (win[0] + win[2] - 1) // bs[1] + 1):
                        n += int(d.get_tag_item(f"BLOCK_SIZE_{c}_{r}", "TIFF", bidx=1) or 0)
        tmp = f.with_suffix(".tmp.npz")
        np.savez(tmp, bands=np.stack(bands), win=np.array(win), epsg=epsg, transform=np.array(tr[:6]), scale=np.array(off),
                 meta=json.dumps({k: row[k] for k in ("id", "coll", "tile", "time", "sat", "cloud", "baseline", "offset", "sun_el", "bad")}))
        tmp.rename(f)
        return f.name, n, None
    except Exception as e:                                                  # noqa: BLE001
        return f.name, 0, str(e)[:200]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("work", type=Path)
    p.add_argument("areas", nargs="+")
    p.add_argument("--cloud", type=float, default=40)
    p.add_argument("--clear", type=float, default=0.85)
    p.add_argument("--threads", type=int, default=12)
    p.add_argument("--max", type=int, default=140, help="most dates per area")
    p.add_argument("--since", default="2015")
    p.add_argument("--coll", default="prefer-c1", choices=["prefer-c1", "both"])
    a = p.parse_args()
    a.work = a.work.resolve()
    scenes = json.loads((a.work / "scenes.json").read_text())
    box = {x["id"]: x["bounds_3857"] for x in json.loads((a.work.parent / "areas.json").read_text())}
    with rasterio.Env(**ENV), ThreadPoolExecutor(a.threads) as ex:
        for ar in a.areas:
            t0 = time.time()
            rows, best = [r for r in scenes[ar] if r["cloud"] < a.cloud and r["time"] >= a.since], {}
            for r in rows:                                                  # one per tile, second and collection: newest baseline
                k = (r["tile"], r["time"][:16], r["coll"])
                if k not in best or str(r["baseline"]) > str(best[k]["baseline"]):
                    best[k] = r
            if a.coll == "prefer-c1":
                best = {k: r for k, r in best.items() if "c1" in k[2] or (k[0], k[1], "sentinel-2-c1-l2a") not in best}
            wins = {}
            for t in sorted({k[0] for k in best}):
                r = next(r for k, r in best.items() if k[0] == t)
                with rasterio.open("/vsicurl/" + r["href"]["blue"]) as d:
                    w, full = win10(d, box[ar])
                    if full:
                        wins[t] = ((int(w.col_off), int(w.row_off), int(w.width), int(w.height)), d.crs.to_epsg(), tuple(d.transform))
            seen = list(ex.map(screen, [(r, wins[k[0]][0]) for k, r in best.items() if k[0] in wins]))
            good = [r for r in seen if "error" not in r and r["data"] > 0.98 and r["bad"] <= 1 - a.clear]
            dates = sorted({r["time"][:10]: 0 for r in good}, key=lambda t: min(r["bad"] for r in good if r["time"][:10] == t))[:a.max]
            good = [r for r in good if r["time"][:10] in set(dates)]
            t1 = time.time()
            out = a.work / "passes" / ar
            out.mkdir(parents=True, exist_ok=True)
            got = list(ex.map(read, [(r, wins[r["tile"]][0], out, wins[r["tile"]][1], wins[r["tile"]][2]) for r in good]))
            err = [r for r in seen if "error" in r] + [{"file": f, "error": e} for f, _, e in got if e]
            rep = {"area": ar, "tiles": {k: v[0] for k, v in wins.items()}, "candidates": len(seen), "clear": len(good), "dates": len(dates),
                   "bytes": sum(n for _, n, _ in got), "seconds": [round(t1 - t0), round(time.time() - t1)], "errors": err,
                   "files": sorted(f for f, _, e in got if not e), "first": min(dates, default=""), "last": max(dates, default="")}
            (a.work / "passes" / f"{ar}.json").write_text(json.dumps(rep, indent=1))
            print({k: v for k, v in rep.items() if k not in ("files", "errors")}, "errors", len(err), err[:1], flush=True)


if __name__ == "__main__":
    main()
