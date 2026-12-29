"""Read the blocks of chosen Sentinel-2 scenes (true colour 10 m, scene classes 20 m) over a window and keep them on disk.

    python fetch.py <dir> <jobs.json> [workers]     # jobs: [{id, tci, scl, col, row, w, h}] in 10 m pixels, even numbers

Source: Earth Search COGs on AWS open data, no account (the layer's own source, gisnav.imagery.s2). Three tries with a pause.
Writes <dir>/<id>.npz (tci h x w x 3, scl h/2 x w/2) and <dir>/sha256.txt."""
import concurrent.futures as cf
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

from gisnav.imagery import s2


def one(j, out):
    f = out / f"{j['id']}.npz"
    if f.exists():
        return f.name, 0
    for k in range(3):
        try:
            with rasterio.Env(**s2.GDAL_ENV):
                with s2._open(j["tci"]) as d:
                    t = d.read(window=Window(j["col"], j["row"], j["w"], j["h"]))
                with s2._open(j["scl"]) as d:
                    c = d.read(1, window=Window(j["col"] // 2, j["row"] // 2, j["w"] // 2, j["h"] // 2))
            tmp = f.with_suffix(".tmp.npz")
            np.savez(tmp, tci=np.moveaxis(t, 0, -1), scl=c)
            tmp.replace(f)
            return f.name, f.stat().st_size
        except Exception as e:                                          # noqa: BLE001
            err = e
            time.sleep(10 * (k + 1))
    return f"FAILED {j['id']}: {err}", 0


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    jobs = json.loads(Path(sys.argv[2]).read_text())
    with cf.ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 8) as ex:
        r = list(ex.map(lambda j: one(j, out), jobs))
    print(len(r), "scenes,", round(sum(q[1] for q in r) / 1e9, 2), "GB on disk;", [q[0] for q in r if q[0].startswith("FAILED")])
    with (out / "sha256.txt").open("w") as h:
        for f in sorted(out.glob("*.npz")):
            h.write(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n")
