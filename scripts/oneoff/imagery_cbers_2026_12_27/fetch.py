"""Rows of INPE's CBERS-4A scenes (one strip per row, CC BY 4.0, no account) to GeoTIFF parts of ROWS rows.

    python -I scripts/oneoff/imagery_cbers_2026_12_27/fetch.py [scene ...]      # all of JOBS, resumes by file

Parts lie at the FILED place (nothing moved), full scene width, under data/raw/inpe-cbers4a/<scene>_<band>/.
At most 3 connections: more gives error 429 (#1167).
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "imagery_trial_c2_2026_12_27"))
import cb                                                                               # noqa: E402
import rasterio                                                                         # noqa: E402
from pyproj import Transformer                                                          # noqa: E402
from rasterio.transform import from_origin                                              # noqa: E402

RAW = Path(os.environ.get("GISNAV_DATA", "/data/gisnav/data")) / "raw" / "inpe-cbers4a"
ROWS = 2048
# scene, band, FILED latitudes to read (south, north). The 2020 strip is filed about 21 km too far south.
LAT = {"20250313_250_085": (22.05, 22.75), "20250308_251_085": (22.05, 22.75), "20250313_250_084": (22.44, 22.80),
       "20201119_255_080": (26.21, 26.70), "20201119_255_079": (26.50, 27.20), "20251105_253_083": (23.21, 24.28)}
JOBS = [(s, "BAND4") for s in LAT] + [(s, "BAND0") for s in LAT]


def one(scene, band, log):
    d = RAW / f"{scene}_{band}"
    d.mkdir(parents=True, exist_ok=True)
    i = cb.Img(scene, band)
    t = Transformer.from_crs(4326, i.epsg, always_xy=True)
    lon = Transformer.from_crs(i.epsg, 4326, always_xy=True).transform(i.x0 + i.W * i.px / 2, i.y0)[0]
    lo, hi = LAT[scene]
    r0 = max(0, int((i.y0 - t.transform(lon, hi)[1]) / i.px))
    r1 = min(i.H, int((i.y0 - t.transform(lon, lo)[1]) / i.px))
    mb, t0, got = i.size[r0:r1].sum() / 1e6, time.time(), 0.0
    log(f"{scene} {band} rows {r0}-{r1} of {i.H}, {mb:.0f} MB")
    (d / "source.json").write_text(json.dumps(dict(url=i.url, epsg=i.epsg, px=i.px, x0=i.x0, y0=i.y0, W=i.W, H=i.H,
                                                   rows=[r0, r1], mb=round(mb, 1), licence="CC BY 4.0, INPE/CBERS"), indent=1))
    for r in range(r0, r1, ROWS):
        n = min(ROWS, r1 - r)
        f = d / f"r{r:06d}.tif"
        m = i.size[r:r + n].sum() / 1e6
        if not f.exists():
            a = i.rows(range(r, r + n), 0, i.W, 3, group=32 if i.px < 4 else 200).astype("int16")
            tmp = f.with_suffix(".part")
            with rasterio.open(tmp, "w", driver="GTiff", height=n, width=i.W, count=1, dtype="int16", crs=i.epsg,
                               transform=from_origin(i.x0, i.y0 - r * i.px, i.px, i.px), nodata=0, compress="deflate",
                               predictor=2, tiled=True, num_threads=2) as o:
                o.write(a, 1)
            tmp.rename(f)
            got += m
            log(f"  {f.name} {m:.0f} MB, {got / max(time.time() - t0, 1):.2f} MB/s")
    (d / "done").touch()


if __name__ == "__main__":
    os.nice(10)
    want = sys.argv[1:]
    for s, b in JOBS:
        if not want or s in want:
            one(s, b, lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True))
