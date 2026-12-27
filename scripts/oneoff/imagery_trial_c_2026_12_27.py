"""Imagery trial, method C (task #1166): read a crop of a CBERS-4A scene, and test how fine two pictures agree.

crop    INPE's files are one deflated strip per row and GDAL's /vsicurl reads of them came back short, so this
        reads the wanted rows as plain byte ranges and writes a small GeoTIFF. No account needed.
          python imagery_trial_c_2026_12_27.py crop 20250313_250_085 -74.33 22.55 a13.tif --rows 512 --cols 8192
detail  Agreement (coherence, 0 to 1) of two registered GeoTIFFs on one grid, per detail size. Camera noise and
        waves differ between dates, the seabed does not: what agrees is real. --control shifts B by 600 m: want 0.
          python imagery_trial_c_2026_12_27.py detail a13.tif a08.tif --water water.tif
"""

import argparse
import json
import math
import struct
import time
import urllib.request
import zlib

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform

STAC = "https://data.inpe.br/bdc/stac/v1/collections/CB4A-WPM-L2-DN-1/items/CBERS_4A_WPM_{}_L2"
PERIODS_M = (150, 100, 70, 50, 40, 35, 30, 25, 20, 17, 14, 12, 10, 8)
TIFF_TYPES = {3: "H", 4: "I", 12: "d", 16: "Q"}


def read_range(url, start, size):
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{start + size - 1}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                if r.status != 206:
                    raise SystemExit("server ignored the byte range")
                data = r.read()
            if len(data) == size:
                return data
        except OSError:
            pass
        time.sleep(2)
    raise SystemExit(f"short read at {start} of {url}")


def open_tiff(url):
    """(end mark, tag reader) of a remote TIFF or BigTIFF."""
    head = read_range(url, 0, 16)
    e = "<" if head[:2] == b"II" else ">"
    big = struct.unpack(e + "H", head[2:4])[0] == 43
    word, count_t, n0, step = ("Q", "Q", 8, 20) if big else ("I", "H", 2, 12)
    width = struct.calcsize(word)
    ifd = struct.unpack(e + word, head[8:16] if big else head[4:8])[0]
    block = read_range(url, ifd, 2000)
    tags = {}
    for i in range(struct.unpack(e + count_t, block[:n0])[0]):
        q = block[n0 + i * step : n0 + (i + 1) * step]
        tag, kind = struct.unpack(e + "HH", q[:4])
        tags[tag] = (kind, struct.unpack(e + word, q[4 : 4 + width])[0], q[4 + width :])

    def tag(t, first=0, n=None):
        kind, count, value = tags[t]
        n, code = n or count, TIFF_TYPES[kind]
        size = struct.calcsize(code)
        if size * count <= len(value):
            raw = value[first * size : (first + n) * size]
        else:
            raw = read_range(url, struct.unpack(e + word, value)[0] + first * size, n * size)
        return struct.unpack(e + code * n, raw)

    return e, tag, tags


def crop(a):
    with urllib.request.urlopen(STAC.format(a.scene), timeout=60) as r:
        url = json.load(r)["assets"][a.band]["href"]
    e, tag, tags = open_tiff(url)
    if tag(278)[0] != 1 or tag(258)[0] != 16:
        raise SystemExit("not the one-row-per-strip int16 layout this reader knows")
    px, tie, height = tag(33550)[0], tag(33922), tag(257)[0]
    epsg = a.epsg or 32600 + int((a.lon + 180) // 6) + 1
    (x,), (y,) = transform(4326, epsg, [a.lon], [a.lat])
    c0, r0 = round((x - tie[3]) / px) - a.cols // 2, round((tie[4] - y) / px) - a.rows // 2
    if c0 < 0 or r0 < 0 or r0 + a.rows > height:
        raise SystemExit("the crop leaves the scene")
    offsets, sizes, rows = tag(273, r0, a.rows), tag(279, r0, a.rows), []
    for i in range(0, a.rows, 64):
        part = list(zip(offsets[i : i + 64], sizes[i : i + 64]))
        start = min(o for o, _ in part)
        blob = read_range(url, start, max(o + s for o, s in part) - start)
        for o, s in part:
            v = np.frombuffer(zlib.decompress(blob[o - start : o - start + s]), e + "i2").astype("int16")
            if 317 in tags and tag(317)[0] == 2:
                v = np.cumsum(v, dtype="int16")
            rows.append(v[c0 : c0 + a.cols])
    out = np.array(rows)
    where = from_origin(tie[3] + c0 * px, tie[4] - r0 * px, px, px)
    with rasterio.open(a.out, "w", driver="GTiff", height=out.shape[0], width=out.shape[1], count=1, dtype="int16",
                       crs=epsg, transform=where, nodata=0, compress="deflate") as d:  # fmt: skip
        d.write(out, 1)
    print(f"{a.out}: {out.shape}, {sum(sizes) / 1e6:.1f} MB read, no data {np.mean(out == 0):.1%}")


def shift_to(ref, img, win):
    """img moved by the sub-pixel shift that fits ref best, and that shift in pixels."""
    cross = np.fft.fft2(ref * win) * np.conj(np.fft.fft2(img * win))
    peak = np.fft.ifft2(cross / (abs(cross) + 1e-9)).real
    iy, ix = np.unravel_index(peak.argmax(), peak.shape)
    n = len(ref)
    dy, dx = (iy + n // 2) % n - n // 2, (ix + n // 2) % n - n // 2
    near = peak[np.ix_([(iy + k) % n for k in range(-2, 3)], [(ix + k) % n for k in range(-2, 3)])].clip(0)
    k = np.arange(-2, 3)
    dy, dx = dy + (near.sum(1) @ k) / near.sum(), dx + (near.sum(0) @ k) / near.sum()
    f = np.fft.fftfreq(n)
    return np.fft.ifft2(np.fft.fft2(img) * np.exp(-2j * np.pi * (f[:, None] * dy + f[None] * dx))).real, math.hypot(dx, dy)


def detail(a):
    with rasterio.open(a.a) as d:
        A, px = d.read(1).astype(float), d.res[0]
    with rasterio.open(a.b) as d:
        B = d.read(1).astype(float)
    water = np.ones(A.shape, bool)
    if a.water:
        with rasterio.open(a.water) as d:
            water = d.read(1) > 0
    if A.shape != B.shape or A.shape != water.shape:
        raise SystemExit("the pictures must share one grid")
    if a.control:
        B = np.roll(B, round(600 / px), 1)
    n = 2 ** round(math.log2(512 / px))
    win = np.outer(np.hanning(n), np.hanning(n))
    f = np.fft.fftfreq(n, px)
    radius = np.hypot(f[:, None], f[None])
    out = []
    for y in range(0, A.shape[0] - n + 1, n // 2):
        for x in range(0, A.shape[1] - n + 1, n // 2):
            s = np.s_[y : y + n, x : x + n]
            p, q = A[s], B[s]
            if water[s].mean() < 0.99 or p.min() <= 0 or q.min() <= 0:
                continue
            p, q = p - p.mean(), q - q.mean()
            if not a.control:
                q, moved = shift_to(p, q, win)
                if moved > 6:
                    continue
            P, Q = np.fft.fft2(p * win), np.fft.fft2(q * win)
            row = []
            for t in PERIODS_M:
                m = (radius > 0.88 / t) & (radius < 1.12 / t)
                row.append((P * Q.conj())[m].sum().real / math.sqrt((abs(P[m]) ** 2).sum() * (abs(Q[m]) ** 2).sum()))
            out.append(row)
    if not out:
        raise SystemExit("no usable water tile")
    print(len(out), "tiles; metres per cycle: median agreement (10th to 90th percentile)")
    for t, v in zip(PERIODS_M, np.array(out).T):
        print(f"  {t:4d}: {np.median(v):.2f} ({np.percentile(v, 10):.2f} to {np.percentile(v, 90):.2f})")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)
    c = sub.add_parser("crop")
    c.add_argument("scene", help="date_path_row, for example 20250313_250_085")
    c.add_argument("lon", type=float)
    c.add_argument("lat", type=float)
    c.add_argument("out")
    c.add_argument("--band", default="BAND0", help="BAND0 = 2 m pan, BAND1 to BAND4 = 8 m blue, green, red, infrared")
    c.add_argument("--rows", type=int, default=512)
    c.add_argument("--cols", type=int, default=4096)
    c.add_argument("--epsg", type=int, help="default: the UTM zone of lon")
    c.set_defaults(run=crop)
    d = sub.add_parser("detail")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--water", help="GeoTIFF on the same grid, above 0 = water")
    d.add_argument("--control", action="store_true")
    d.set_defaults(run=detail)
    a = p.parse_args()
    a.run(a)


if __name__ == "__main__":
    main()
