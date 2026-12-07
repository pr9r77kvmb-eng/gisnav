"""What the inferred (satellite-depth) layers draw at z10-z15 on the Bahamas pack (owner, 2026-12-07: "at
intermediate/higher zoom levels the inferred coral and other features are way too busy").

Per sample view and zoom: features per source-layer in the tile under the view centre, of both satellite-depth
sources (depth-sdb z10-13, depth-sdb-hd z10-14; deeper zooms overzoom the last tile, a quarter / sixteenth of it is
on screen), contour vertices, and how many contour lines are small closed rings (extent under 16 / 32 / 64 screen px
at that zoom), i.e. the tangles round coral heads. Spots counted with the label size and padding the style gives.

Run: python scripts/oneoff/declutter_measure_2026_12_07.py [pack dir] > report.md
"""
from __future__ import annotations

import gzip
import math
import sys
from collections import Counter
from pathlib import Path

import mapbox_vector_tile as mvt
from pmtiles.reader import MmapSource, Reader

VIEWS = {   # name: (lon, lat); the owner's two screenshots and two more reef banks
    "douglas-channel": (-77.0823, 25.1348),
    "north-andros-reef": (-78.06, 25.19),
    "berry-islands": (-77.75, 25.55),
    "exumas-north": (-76.75, 24.55),
}
SOURCES = {"depth-sdb": 13, "depth-sdb-hd": 14}
OLD_LOW = {6, 12, 30}                       # before: these below z12, every level from z12
NEW_FROM = {6: 0, 12: 0, 3: 13, 9: 14}      # after (gisnav.sdb.style LEVEL_MINZOOM): every other level from z15


def drawn_old(d, z):
    return z >= 12 or d in OLD_LOW


def drawn_new(d, z):
    return z >= NEW_FROM.get(d, 15)


def tile_of(lon, lat, z):
    n = 1 << z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def read(reader, z, x, y):
    data = reader.get(z, x, y)
    if not data:
        return {}
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return mvt.decode(data, default_options={"y_coord_down": True})


def lines(geom):
    t, c = geom["type"], geom["coordinates"]
    return [c] if t == "LineString" else c if t == "MultiLineString" else []


def main(pack: Path):
    readers = {}
    for s in SOURCES:
        f = open(pack / "tiles" / f"{s}.pmtiles", "rb")
        readers[s] = Reader(MmapSource(f))
    print("| view | z | source | areas | contours (lines) | vertices | rings <16 px | <32 px | <64 px | spots |"
          " lines drawn before | of them halo | lines drawn after | of them halo |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for name, (lon, lat) in VIEWS.items():
        for z in range(10, 16):
            for s, zmax in SOURCES.items():
                zt = min(z, zmax)
                x, y = tile_of(lon, lat, zt)
                t = read(readers[s], zt, x, y)
                if not t:
                    continue
                ext = t.get("sdb_contour", {}).get("extent", 4096)
                px = ext / (256 << (z - zt))   # tile units per screen px at zoom z
                nl = nv = 0
                small = Counter()
                depths = Counter()
                dr = Counter()
                for f in t.get("sdb_contour", {}).get("features", []):
                    depths[f["properties"].get("depth_ft")] += 1
                    d = f["properties"].get("depth_ft")
                    for ln in lines(f["geometry"]):
                        nl += 1
                        dr["old"] += drawn_old(d, z)
                        dr["new"] += drawn_new(d, z)
                        dr["new_halo"] += drawn_new(d, z) and d in (3, 6)
                        nv += len(ln)
                        if len(ln) > 2 and ln[0] == ln[-1]:
                            xs = [p[0] for p in ln]
                            ys = [p[1] for p in ln]
                            span = max(max(xs) - min(xs), max(ys) - min(ys)) / px
                            for lim in (16, 32, 64):
                                if span < lim:
                                    small[lim] += 1
                na = len(t.get("sdb_area", {}).get("features", []))
                ns = len(t.get("sdb_spot", {}).get("features", []))
                # tiles are overzoomed past zmax: the screen shows 1/4^(z-zt) of the tile; scale to one screen tile
                k = 4 ** (z - zt)
                note = f" (/{k} on a 256 px tile)" if k > 1 else ""
                print(f"| {name} | {z} | {s} {zt}/{x}/{y} | {na} | {nl}{note} | {nv} | {small[16]} | {small[32]} | "
                      f"{small[64]} | {ns} | {dr['old']} | {dr['old']} | {dr['new']} | {dr['new_halo']} |")
            if z == 14:
                for s in SOURCES:
                    zt = min(z, SOURCES[s])
                    t = read(readers[s], zt, *tile_of(lon, lat, zt))
                    d = Counter(f["properties"].get("depth_ft") for f in t.get("sdb_contour", {}).get("features", []))
                    if d:
                        print(f"|  | contour levels {s} z{zt} | " + ", ".join(f"{k} ft: {v}" for k, v in sorted(d.items()))
                              + " |||||||")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/data/gisnav/packs/bahamas"))
