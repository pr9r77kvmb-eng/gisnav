"""Owner lines through Andros's South Bight (owner, 2026-12-07 ~11:20 ET; GISNAV owner batch 2, push 1).

The owner sent four Google Maps satellite screenshots with hand-drawn red lines (docs/screenshots/owner/
2026-12-07-south-bight-{2..5}-*.jpg (outside the repo since 2026-12-23, 0038), 1186 x 2576 as sent) and chose "Trace your lines onto the traced channel network,
add them as owner lines, rebuild the pack, check east-west routes across Andros at 3/4 ft".

1. Georeference. Google Maps is north-up Web Mercator, so a screenshot maps to z14 world pixels by one scale and one
   offset. Each was fitted against the pack's own Sentinel-2 imagery (tiles/imagery-s2.pmtiles, z14 mosaic of
   -78.2, 23.9, -77.5, 24.4) by masked normalised cross-correlation of the water masks (blue - red > 35), with the
   search bar, buttons, logo, scale bar, labels and the red strokes masked out: a scale sweep, then a fine sweep (+-5 %,
   41 steps) round the best. FITS below holds the result (`--fit` runs the fine sweep again from it). All four came out
   at the same zoom (0.785-0.789 world px per screenshot px; the scales within 0.005 of the best NCC span +-1.2 %, about
   +-60 m at a screenshot's edge). Sketches 2 and 3, 3 and 4, 4 and 5 overlap and their strokes join without a step.
2. The sketch. Waypoints read off each screenshot (WP), densified every 4 px and each point moved onto the mean of
   the red pixels within 22 px: the stroke's centre line.
3. Snap. Each owner line (LINES: sketch pieces in order) is the least-cost 8-connected path on the pack's routing
   raster (z14 cells, about 8.7 m) inside a corridor 60 cells (about 520 m) either side of its sketch. Step cost
   (1 + depth penalty 3 x (24 - dm) / 24 for water under 2.4 m + (distance to the sketch / 150 m)^2) x 0.5 on a kept
   traced piece of the #332 channel network (data/work/bahamas/channelnet/channelnet-kept.geojson, the 4,135 pieces
   0.1.25 ships), x 0.7 on any traced piece (channelnet.geojson, 41,037 before pruning); no-data 30, land 1000. So the
   line takes the traced pieces where they match the sketch and the deepest water along it where none does. Each
   line keeps to its own stroke's side: a cell nearer another line's stroke (and over 60 m from its own) is closed,
   except within 400 m of the line's own ends (an independent check found the south-east branch on the north-west
   branch's stroke for 2.1 km above the bend without this rule).
   Topology: the branches start where the entrance ends (near Tiamo), the north-west branch ends on the south-east
   branch at the bend, both exits start where the south-east branch ends, the cross-link joins the two branches.
4. Record: owner-channel lines own-andros-south-bight-*, positions as snapped (simplified to 4 m, channel_review.
   _check_coords), no depth (none stated), updated = imported = 2026-12-07. The distance of each snapped line from the
   sketch (cell centres to the nearest red pixel of any sketch) and its share on traced pieces are printed, and written
   in the line's note.

Usage: python scripts/oneoff/owner_lines_south_bight_2026_12_07.py [--fit] [--write] [--raster depth.pmtiles]
"""
import heapq
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy import ndimage as ndi
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree
from shapely.geometry import LineString

from gisnav import paths
from gisnav import waterroute as W
from gisnav.channel_review import _check_coords

WRITE = "--write" in sys.argv
FIT = "--fit" in sys.argv
RASTER = Path(sys.argv[sys.argv.index("--raster") + 1]) if "--raster" in sys.argv else \
    paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
SHOTS = paths.REPO / "docs" / "screenshots" / "owner"
CN = paths.REPO / "data" / "work" / "bahamas" / "channelnet"
DAY = "2026-12-07"
Z = 14
BBOX = (-78.2, 23.9, -77.5, 24.4)
GX0, GY0 = W.global_cell(BBOX[0], BBOX[3], Z)[0] // 256 * 256, W.global_cell(BBOX[0], BBOX[3], Z)[1] // 256 * 256
CELL = 2 * math.pi * 6378137 / (256 * 2 ** Z) * math.cos(math.radians(24.1))   # ground metres per cell here
UTM = Transformer.from_crs(4326, 32618, always_xy=True)

FILES = {2: "2026-12-07-south-bight-2-east-driggs-lisbon.jpg", 3: "2026-12-07-south-bight-3-middle.jpg",
         4: "2026-12-07-south-bight-4-west-bend.jpg", 5: "2026-12-07-south-bight-5-west-exit.jpg"}
# screenshot px -> grid cell (column, row from GX0, GY0): x * scale + dx, y * scale + dy. ncc: the fit's water-mask NCC.
FITS = {2: {"scale": 0.785131, "dx": 6163, "dy": 1959, "ncc": 0.799},
        3: {"scale": 0.787099, "dx": 5632, "dy": 3022, "ncc": 0.888},
        4: {"scale": 0.789068, "dx": 4962, "dy": 3837, "ncc": 0.905},
        5: {"scale": 0.788474, "dx": 4152, "dy": 3850, "ncc": 0.613}}
MAP_ROWS = (325, 2160)                         # the map between the search bar and the place sheet
UI = [(1025, 350, 1155, 480), (1005, 1990, 1150, 2140), (35, 2055, 335, 2140), (735, 2015, 1005, 2115)]

WP = {   # waypoints read off the screenshots (px), in drawing order
    "T2": (2, [(1020, 318), (960, 400), (880, 500), (800, 610), (740, 700), (660, 830), (600, 920), (545, 1000),
               (515, 1080), (500, 1180), (495, 1235)]),
    "W2": (2, [(495, 1235), (455, 1330), (400, 1430), (370, 1510), (330, 1580), (280, 1680), (255, 1760),
               (252, 1790)]),
    "E2": (2, [(495, 1235), (520, 1255), (540, 1300), (545, 1400), (530, 1490), (500, 1560), (450, 1640),
               (395, 1740), (355, 1850), (310, 1940), (278, 1980)]),
    "L3": (3, [(990, 375), (930, 420), (850, 505), (820, 580), (790, 640), (765, 665), (700, 690), (620, 730),
               (540, 800), (470, 880), (410, 960), (370, 1040), (330, 1090), (300, 1110), (250, 1180), (210, 1260),
               (170, 1400), (140, 1500), (130, 1580), (135, 1700), (145, 1760), (145, 1860), (135, 1900)]),
    "R3": (3, [(1055, 490), (1000, 560), (950, 610), (830, 700), (720, 800), (640, 880), (590, 940), (545, 1000),
               (510, 1050), (490, 1100), (475, 1200), (465, 1330), (440, 1420), (400, 1500), (350, 1580),
               (290, 1670), (240, 1780), (220, 1850), (215, 1890)]),
    "X3": (3, [(310, 1085), (370, 1055), (450, 1025), (530, 990), (605, 955)]),
    "V4": (4, [(1040, 305), (1000, 330), (995, 450), (1000, 600), (1005, 750), (1010, 900), (1010, 1000)]),
    "R4": (4, [(1180, 535), (1150, 620), (1100, 730), (1050, 850), (1010, 940), (985, 1000), (900, 1110),
               (820, 1190), (700, 1190), (590, 1175)]),
    "U4": (4, [(590, 1175), (540, 1140), (500, 1090), (460, 1055), (400, 1040), (200, 1045), (75, 1055)]),
    "D4": (4, [(590, 1175), (520, 1130), (420, 1135), (380, 1140), (300, 1180), (145, 1225)]),
    "U5": (5, [(1180, 1063), (1040, 1058), (850, 1050), (700, 1045), (620, 1035), (580, 1030), (520, 1050),
               (490, 1090), (440, 1150), (380, 1200), (290, 1230), (200, 1280), (100, 1380), (60, 1450), (40, 1530),
               (35, 1565)]),
    "D5": (5, [(1145, 1215), (1080, 1260), (1000, 1320), (900, 1380), (830, 1440), (760, 1520), (700, 1620),
               (650, 1700), (580, 1755), (500, 1755), (430, 1740), (330, 1730), (250, 1725), (180, 1735),
               (145, 1750)]),
}
LINES = {   # id suffix -> (name, sketch pieces in order, what the owner drew)
    "entrance": ("South Bight entrance, Driggs Hill - Lisbon Creek to Tiamo (Andros)", ["T2"],
                 "sketch 2: the one line in from the north-east, past Aria Island and the blue hole, to where it "
                 "splits off Tiamo"),
    "north-west-branch": ("South Bight, north-west branch (Tiamo to the bend)", ["W2", "L3", "V4"],
                          "sketch 2's western branch, sketch 3's north-western line (west of the long island) and "
                          "sketch 4's line from the north down to the bend"),
    "south-east-branch": ("South Bight, south-east branch (Tiamo to the bend, then west)", ["E2", "R3", "R4"],
                          "sketch 2's eastern branch, sketch 3's south-eastern line (east of the long island) and "
                          "sketch 4's line round the bend into the west-running channel, to where it splits"),
    "cross-link": ("South Bight cross-link between the branches (off Natural Hole)", ["X3"],
                   "sketch 3's cross-link between the two branches"),
    "north-exit": ("South Bight west, north exit to the open water west of Andros", ["U4", "U5"],
                   "sketch 4's upper west line and sketch 5's northern line out through the creek mouth"),
    "south-exit": ("South Bight west, south exit to the open water west of Andros", ["D4", "D5"],
                   "sketch 4's lower west line and sketch 5's southern line out to the open water"),
}


def shot(i):
    return np.asarray(Image.open(SHOTS / FILES[i]).convert("RGB")).astype(int)


def red_mask(I):
    m = (I[..., 0] > 150) & (I[..., 1] < 90) & (I[..., 2] < 80) & (I[..., 0] - I[..., 1] > 90)
    m[:MAP_ROWS[0]] = False
    m[MAP_ROWS[1]:] = False
    return m


def to_cell(i, pts):
    f = FITS[i]
    return [(f["dx"] + f["scale"] * x, f["dy"] + f["scale"] * y) for x, y in pts]


def mosaic():
    """The pack's Sentinel-2 imagery over BBOX at z14, grid origin GX0, GY0."""
    from pmtiles.reader import MmapSource, Reader
    gx1, gy1 = W.global_cell(BBOX[2], BBOX[1], Z)
    nx, ny = gx1 // 256 - GX0 // 256 + 1, gy1 // 256 - GY0 // 256 + 1
    img = Image.new("RGB", (nx * 256, ny * 256))
    with (paths.PACKS / "bahamas" / "tiles" / "imagery-s2.pmtiles").open("rb") as fh:
        rd = Reader(MmapSource(fh))
        for ty in range(ny):
            for tx in range(nx):
                d = rd.get(Z, GX0 // 256 + tx, GY0 // 256 + ty)
                if d:
                    img.paste(Image.open(io.BytesIO(d)).convert("RGB"), (tx * 256, ty * 256))
    return np.asarray(img).astype(float)


def fit(i, R):
    """Fine sweep (scale +-5 %, offset +-120 cells) round FITS[i]: masked NCC of the water masks."""
    I = shot(i).astype(float)
    water = lambda a: ((a[..., 2] - a[..., 0] > 35) & (a[..., 2] > 90)).astype(float)
    valid = np.zeros(I.shape[:2], bool)
    valid[MAP_ROWS[0]:MAP_ROWS[1]] = True
    for x0, y0, x1, y1 in UI:
        valid[y0:y1, x0:x1] = False
    valid &= ~ndi.binary_dilation(red_mask(I.astype(int)), iterations=6)
    valid &= ~ndi.binary_dilation(I.min(2) > 225, iterations=3)
    Ws, H, Wd = water(I), I.shape[0], I.shape[1]
    f = FITS[i]
    cx, cy = f["dx"] + f["scale"] * Wd / 2, f["dy"] + f["scale"] * H / 2
    best = []
    for a in f["scale"] * np.linspace(0.95, 1.05, 41):
        h, w = int(H * a), int(Wd * a)
        t = np.asarray(Image.fromarray((Ws * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)) / 255.
        m = np.asarray(Image.fromarray((valid * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)) > 200
        n = m.sum()
        T = np.where(m, t - (t * m).sum() / n, 0)[::-1, ::-1]
        M = m.astype(float)[::-1, ::-1]
        wx0, wy0 = int(cx - a * Wd / 2) - 120, int(cy - a * H / 2) - 120
        Rw = water(R[wy0:wy0 + h + 240, wx0:wx0 + w + 240])
        num, s1, s2 = (fftconvolve(Rw, T, "valid"), fftconvolve(Rw, M, "valid"), fftconvolve(Rw ** 2, M, "valid"))
        ncc = num / np.sqrt(np.maximum(s2 - s1 ** 2 / n, 1e-6) * (T ** 2).sum())
        j = np.unravel_index(np.argmax(ncc), ncc.shape)
        best.append((float(ncc[j]), float(a), int(j[1]) + wx0, int(j[0]) + wy0))
    best.sort(reverse=True)
    near = [b[1] for b in best if b[0] > best[0][0] - 0.005]
    return best[0], (min(near), max(near))


def sketch(piece, reds):
    i, pts = WP[piece]
    rp = reds[i]
    t = cKDTree(rp)
    out = []

    def pull(x, y):
        idx = t.query_ball_point((x, y), 22)
        return tuple(rp[idx].mean(0)) if idx else (x, y)
    for (xa, ya), (xb, yb) in zip(pts[:-1], pts[1:]):
        n = max(1, int(math.hypot(xb - xa, yb - ya) / 4))
        out += [pull(xa + (xb - xa) * k / n, ya + (yb - ya) * k / n) for k in range(n)]
    out.append(pull(*pts[-1]))
    return to_cell(i, out)


def piece_raster(path, shape):
    im = Image.new("L", (shape[1], shape[0]), 0)
    d = ImageDraw.Draw(im)
    for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
        g = f["geometry"]
        for cs in ([g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]):
            q = [W.global_cell(lo, la, Z) for lo, la in cs]
            q = [(x - GX0, y - GY0) for x, y in q]
            if any(0 <= x < shape[1] and 0 <= y < shape[0] for x, y in q):
                d.line(q, fill=1, width=1)
    return ndi.binary_dilation(np.asarray(im).astype(bool))


def dijkstra(cost, start, goals):
    H, Wd = cost.shape
    dist = np.full(cost.shape, np.inf)
    prev = -np.ones(cost.shape, np.int64)
    dist[start] = 0
    h = [(0.0, *start)]
    goals = set(goals)
    nb = [(-1, -1, 1.4142), (-1, 0, 1), (-1, 1, 1.4142), (0, -1, 1), (0, 1, 1), (1, -1, 1.4142), (1, 0, 1),
          (1, 1, 1.4142)]
    while h:
        dd, y, x = heapq.heappop(h)
        if dd > dist[y, x]:
            continue
        if (y, x) in goals:
            p = [(y, x)]
            while prev[p[-1]] >= 0:
                k = prev[p[-1]]
                p.append((k // Wd, k % Wd))
            return p[::-1]
        for dy, dx, s in nb:
            ny, nx = y + dy, x + dx
            if 0 <= ny < H and 0 <= nx < Wd and np.isfinite(cost[ny, nx]):
                nd = dd + s * 0.5 * (cost[y, x] + cost[ny, nx])
                if nd < dist[ny, nx]:
                    dist[ny, nx] = nd
                    prev[ny, nx] = y * Wd + x
                    heapq.heappush(h, (nd, ny, nx))
    raise RuntimeError("no path in the corridor")


def main():
    if FIT:
        R = mosaic()
        for i in FITS:
            (ncc, a, dx, dy), spread = fit(i, R)
            print(f"sketch {i}: ncc {ncc:.3f} scale {a:.6f} dx {dx} dy {dy} (FITS: {FITS[i]}); scales within 0.005 "
                  f"of the best: {spread[0]:.4f}-{spread[1]:.4f}")
    reds = {}
    for i in FITS:
        ys, xs = np.nonzero(red_mask(shot(i)))
        reds[i] = np.c_[xs + 0.5, ys + 0.5]
    red_cells = cKDTree(np.vstack([np.array(to_cell(i, reds[i])) for i in FITS]))
    r = W.Raster(RASTER)
    dep, gx0, gy0 = W.grid(r, BBOX)
    r.close()
    assert (gx0, gy0) == (GX0, GY0)
    kept = piece_raster(CN / "channelnet-kept.geojson", dep.shape)
    traced = piece_raster(CN / "channelnet.geojson", dep.shape)
    CORR = 60
    snapped = {}
    sketches = {lid: [p for piece in LINES[lid][1] for p in sketch(piece, reds)] for lid in LINES}

    def dist_to(lines, x0, y0, x1, y1):
        im = Image.new("L", (x1 - x0, y1 - y0), 0)
        for sk in lines:
            ImageDraw.Draw(im).line([(x - x0, y - y0) for x, y in sk], fill=1, width=1)
        return ndi.distance_transform_edt(np.asarray(im) == 0) * CELL

    def snap(lid, start=None, end_on=None):
        sk = sketches[lid]
        xs_, ys_ = np.array(sk).T
        y0, y1 = int(ys_.min()) - CORR - 2, int(ys_.max()) + CORR + 2
        x0, x1 = int(xs_.min()) - CORR - 2, int(xs_.max()) + CORR + 2
        d = dist_to([sk], x0, y0, x1, y1)
        # own side (independent check of this snap, 2026-12-07: the south-east branch rode the north-west branch's
        # stroke for 2.1 km above the bend): a cell nearer another line's stroke than this line's, and over 60 m from
        # this one, is closed, but within 400 m of this line's own ends, where lines join
        do = dist_to([v for k, v in sketches.items() if k != lid], x0, y0, x1, y1)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        ends = np.minimum(np.hypot(xx - sk[0][0], yy - sk[0][1]), np.hypot(xx - sk[-1][0], yy - sk[-1][1])) * CELL
        other_side = (do < d) & (d > 60) & (ends > 400)
        v = dep[y0:y1, x0:x1].astype(float)
        c = 1 + 3 * np.clip((24 - v) / 24, 0, 1) + (d / 150) ** 2
        c[v == W.NODATA] = 30
        c *= np.where(kept[y0:y1, x0:x1], 0.5, np.where(traced[y0:y1, x0:x1], 0.7, 1.0))
        c[v == W.LAND] = 1000
        c[(d > CORR * CELL) | other_side] = np.inf

        def near_ok(x, y):
            yy, xx = np.nonzero(np.isfinite(c) & (c < 1000))
            k = np.argmin((yy - (y - y0)) ** 2 + (xx - (x - x0)) ** 2)
            return int(yy[k]), int(xx[k])
        s = near_ok(*sk[0]) if start is None else (start[0] - y0, start[1] - x0)
        if end_on is None:
            goal = near_ok(*sk[-1])
        else:
            q = min(end_on, key=lambda p: (p[0] - sk[-1][1]) ** 2 + (p[1] - sk[-1][0]) ** 2)
            goal = (q[0] - y0, q[1] - x0)
        for g in (s, goal):
            if not np.isfinite(c[g]):
                c[g] = 1
        snapped[lid] = [(y + y0, x + x0) for y, x in dijkstra(c, s, [goal])]
        return snapped[lid]

    snap("entrance")
    snap("south-east-branch", start=snapped["entrance"][-1])
    snap("north-west-branch", start=snapped["entrance"][-1], end_on=snapped["south-east-branch"])
    snap("north-exit", start=snapped["south-east-branch"][-1])
    snap("south-exit", start=snapped["south-east-branch"][-1])
    sk0 = sketch("X3", reds)[0]
    a = min(snapped["north-west-branch"], key=lambda q: (q[0] - sk0[1]) ** 2 + (q[1] - sk0[0]) ** 2)
    snap("cross-link", start=a, end_on=snapped["south-east-branch"])

    feats, report = {}, {}
    for lid, p in snapped.items():
        p = np.array(p)
        v = dep[p[:, 0], p[:, 1]].astype(int)
        dsk = red_cells.query(np.c_[p[:, 1] + 0.5, p[:, 0] + 0.5])[0] * CELL
        ll = [W.cell_lonlat(x + GX0 + 0.5, y + GY0 + 0.5, Z) for y, x in p]
        ll[0] = W.cell_lonlat(p[0][1] + GX0 + 0.5, p[0][0] + GY0 + 0.5, Z)
        ux, uy = UTM.transform(*zip(*ll))
        line = LineString(list(zip(ux, uy))).simplify(4.0)
        lo, la = UTM.transform(*zip(*line.coords), direction="INVERSE")
        cs = _check_coords({"type": "LineString", "coordinates": [[x, y] for x, y in zip(lo, la)]})
        seg = np.r_[0, np.hypot(*np.diff(p, axis=0).T)] * CELL
        rep = {"km": round(line.length / 1000, 2), "points": len(cs),
               "sketch_m_median": int(round(np.median(dsk))), "sketch_m_p90": int(round(np.percentile(dsk, 90))),
               "sketch_m_max": int(round(dsk.max())),
               "on_kept_pct": round(100 * float(kept[p[:, 0], p[:, 1]].mean()), 1),
               "on_traced_pct": round(100 * float(traced[p[:, 0], p[:, 1]].mean()), 1),
               "km_under_3ft": round(float(seg[(v < W.need(3)) | (v == W.NODATA)].sum()) / 1000, 2),
               "km_under_4ft": round(float(seg[(v < W.need(4)) | (v == W.NODATA)].sum()) / 1000, 2)}
        report[lid] = rep
        print(f"own-andros-south-bight-{lid}: {rep}")
        fid = f"own-andros-south-bight-{lid}"
        name, pieces, drawn = LINES[lid]
        note = (f"Owner, 2026-12-07 ~11:20 ET: four Google Maps satellite screenshots with red lines through the South "
                f"Bight (docs/screenshots/owner/2026-12-07-south-bight-*.jpg); \"Trace your lines onto the traced "
                f"channel network, add them as owner lines, rebuild the pack, check east-west routes across Andros at "
                f"3/4 ft\". This line: {drawn}. Screenshots georeferenced on the pack's Sentinel-2 imagery, the line "
                f"snapped to the traced channel network (#332) or the deepest water along the sketch "
                f"(scripts/oneoff/owner_lines_south_bight_2026_12_07.py): {rep['km']} km, {rep['on_traced_pct']} % on "
                f"traced pieces; from the sketch median {rep['sketch_m_median']} m, 90 % within {rep['sketch_m_p90']} m, "
                f"at most {rep['sketch_m_max']} m. No depth stated; on the 0.1.25 routing raster {rep['km_under_3ft']} km "
                f"under 3 ft and {rep['km_under_4ft']} km under 4 ft (satellite depths, not raised by this line).")
        feats[fid] = {"type": "Feature", "id": fid, "geometry": {"type": "LineString", "coordinates": cs},
                      "properties": {"id": fid, "kind": "owner-channel", "name": name, "note": note,
                                     "depth_ft": None, "depth_m": None, "source": "owner", "confidence": "owner",
                                     "from_candidate": None, "candidate_source": None, "edited": True,
                                     "updated": DAY, "imported": DAY}}
    owner = json.loads(CUR.read_text(encoding="utf-8"))
    have = {f["id"]: f for f in owner["features"]}
    print("replaces" if set(feats) & set(have) else "adds", len(feats), "lines")
    have.update(feats)
    owner["features"] = [have[k] for k in sorted(have)]
    imp = {"file": "owner screenshots 2026-12-07 (South Bight, Andros; georeferenced, snapped to the channel network)",
           "exported": None, "candidates_build": None, "imported": DAY, "accepted": 0, "rejected": 0,
           "drawn": len(feats), "deleted": 0, "notes": 0, "withdrawn": 0, "older_skipped": 0, "stale_skipped": 0}
    owner["imports"] = [i for i in owner["imports"] if i.get("file") != imp["file"]] + [imp]
    out = paths.REPO / "tests" / "fixtures" / "south-bight-owner-sketch.json"
    if WRITE:
        CUR.write_text(json.dumps(owner, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("wrote", CUR)
        # the sketch centre lines (lon/lat) and the snap report, for the tests
        sk = {lid: [[round(c, 6) for c in W.cell_lonlat(x + GX0, y + GY0, Z)]
                    for x, y in [q for piece in LINES[lid][1] for q in sketch(piece, reds)][::5]] for lid in LINES}
        out.write_text(json.dumps({"fits": FITS, "sketch": sk, "report": report}, indent=1) + "\n",
                       encoding="utf-8", newline="\n")
        print("wrote", out)


if __name__ == "__main__":
    main()
