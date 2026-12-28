"""Phone-size pictures of the South Florida satellite-depth check: the pass/fail map and three places, chart against estimate
against laser. Reads sdb/sf-mosaics.npz and truth/truth.npz (scripts/sdb_sf_check.py tables, sdb_sf_truth.py merge).

    python scripts/sdb_sf_pictures.py /data/runner/reports/gisnav-sf-depths
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402

import sdb_sf_areas as A  # noqa: E402
import sdb_sf_truth as TR  # noqa: E402
from gisnav import paths  # noqa: E402

FT = 0.3048
W = paths.work("south-florida", "sdb")
STEPS = [0, 1, 2, 3, 4, 6, 9, 12, 18, 30]
COLORS = ["#7a4b1e", "#b9783a", "#e2b36a", "#f4e2a4", "#cfe8c0", "#8fd0c8", "#58a9cf", "#3277b5", "#1f4a8c"]
PLACES = [
    ("1-florida-bay", (-80.70, 25.00), 7000, "Florida Bay, off Islamorada", "The estimate passes here."),
    ("2-biscayne-bay", (-80.21, 25.50), 7000, "Biscayne Bay and Elliott Key", "Fails: often too shallow, in patches too deep."),
    ("3-worst-place-lower-matecumbe", (-80.678, 24.842), 6000, "Ocean side off Lower Matecumbe: the worst place",
     "Fails: red is over 3 ft deeper than the truth."),
]


def crop(a, lon, lat, half):
    from pyproj import Transformer
    x, y = Transformer.from_crs(4326, 32617, always_xy=True).transform(lon, lat)
    r, c, h = int((TR.Y1 - y) / 20), int((x - TR.X0) / 20), int(half / 20)
    return a[r - h:r + h, c - h:c + h]


def places(out, z, truth):
    cm = ListedColormap(COLORS)
    norm = BoundaryNorm(STEPS, len(COLORS))
    for name, (lon, lat), half, title, line in PLACES:
        lo, hi, fin, miss = (crop(z[k], lon, lat, half).astype(float) for k in ("lo", "hi", "fin", "miss"))
        las = crop(truth, lon, lat, half) / 1.0
        chart = np.where(lo >= 0, lo / 100 / FT, np.nan)                       # the chart's shallow limit, as the pack colours it
        est = np.where(fin > 0, fin / 100 / FT, np.nan)
        draw = (fin > 0) & (miss > 0) & (lo >= 0)
        pack = np.where(draw, np.clip(fin, lo, np.maximum(hi, lo)) / 100 / FT, chart)
        tru = np.where(las > 0, las / FT, np.nan)
        err = est - tru
        fig, ax = plt.subplots(3, 2, figsize=(10.8, 18.6), dpi=100)
        ext = (-half / 1000, half / 1000, -half / 1000, half / 1000)
        for a, d, t in ((ax[0, 0], chart, "BEFORE: chart, shallow limit"), (ax[0, 1], pack, "AFTER: as a pack would draw it"),
                        (ax[1, 0], est, "The estimate alone"), (ax[1, 1], tru, "TRUTH: airborne laser")):
            a.set_facecolor("#d9d9d9")
            im = a.imshow(d, cmap=cm, norm=norm, extent=ext, interpolation="nearest")
            a.set_title(t, fontsize=18)
        a = ax[2, 0]
        a.set_facecolor("#d9d9d9")
        ec = ListedColormap(["#2166ac", "#92c5de", "#f7f7f7", "#f4a582", "#b2182b"])
        e = a.imshow(err, cmap=ec, norm=BoundaryNorm([-99, -3, -1, 1, 3, 99], 5), extent=ext, interpolation="nearest")
        a.set_title("Estimate less truth", fontsize=18)
        for a in ax.flat:
            a.tick_params(labelsize=11)
            a.set_xlabel("km", fontsize=11)
        fig.subplots_adjust(left=0.05, right=0.985, top=0.905, bottom=0.035, wspace=0.12, hspace=0.17)
        ax[2, 1].axis("off")
        k = np.isfinite(err)
        c1 = fig.colorbar(im, cax=fig.add_axes([0.56, 0.255, 0.41, 0.017]), orientation="horizontal", ticks=STEPS)
        c1.set_label("depth in feet at low water (MLLW)", fontsize=15)
        c2 = fig.colorbar(e, cax=fig.add_axes([0.56, 0.18, 0.41, 0.017]), orientation="horizontal", ticks=[-3, -1, 1, 3])
        c2.set_label("feet; red = shown too deep", fontsize=15)
        for c in (c1, c2):
            c.ax.tick_params(labelsize=14)
        fig.text(0.56, 0.05, f"Over 3 ft too deep: {100 * np.mean(err[k] > 3):.1f} % of the\nchecked water in this picture.\n\n"
                 "Grey = no value or land.\nA pack draws the estimate only where\nthe chart has no reading within 820 ft,\nheld to the chart's limits.",
                 fontsize=15, va="bottom")
        fig.text(0.5, 0.965, title, ha="center", fontsize=23, weight="bold")
        fig.text(0.5, 0.94, line, ha="center", fontsize=17)
        fig.savefig(out / f"{name}.png")
        plt.close(fig)


def result_map(out, z, truth):
    """Water by outcome; tiles by their borders."""
    import geopandas as gpd
    import pyogrio
    import rasterio
    fin, pre, area = z["fin"][::10, ::10], z["pre"][::10, ::10], z["area"][::10, ::10]
    fail_a = np.zeros(pre.shape, bool)
    fig, ax = plt.subplots(figsize=(10.8, 10.9), dpi=100)
    col = np.full(pre.shape, np.nan)
    col[pre > 0] = 0                                                     # no usable laser tracks
    tiles = {}
    for p in sorted((W / "diag").glob("17*.tif")):
        with rasterio.open(p) as ds:
            tiles[p.stem] = ds.bounds
    for code in ("17RLH", "17RMH", "17RMJ"):                             # failed gate A
        b = tiles[code]
        r0, r1 = int((TR.Y1 - b.top) / 200), int((TR.Y1 - b.bottom) / 200)
        c0, c1 = max(0, int((b.left - TR.X0) / 200)), int((b.right - TR.X0) / 200)
        fail_a[r0:r1, c0:c1] = True
    col[(pre > 0) & fail_a] = 1
    col[(fin > 0) & (area != 1)] = 2
    cut = (pre > 0) & (fin <= 0) & ~fail_a & np.isin(area, (1, 3, 4))
    col[cut & (np.arange(pre.shape[1]) * 200 + TR.X0 > 500000)] = 1
    col[(fin > 0) & (area == 5)] = 2
    col[(fin > 0) & (area == 1)] = 3
    ext = (TR.X0, TR.X0 + TR.NC * 20, TR.Y1 - TR.NR * 20, TR.Y1)
    cm = ListedColormap(["#a8a8a8", "#c0392b", "#f0a030", "#2e9e4f"])
    land = pyogrio.read_dataframe(paths.mask_gpkg("south-florida"), layer="land", columns=[]).to_crs(32617)
    land.geometry = land.geometry.simplify(150)
    land.plot(ax=ax, color="#efe9da", edgecolor="#8a8266", linewidth=0.4, zorder=1)
    ax.imshow(col, cmap=cm, vmin=-0.5, vmax=3.5, extent=ext, interpolation="nearest", zorder=2)
    for c, b in tiles.items():
        ax.add_patch(plt.Rectangle((b.left, b.bottom), b.right - b.left, b.top - b.bottom, fill=False, ec="#333", lw=0.8, zorder=3))
    ax.set_xlim(300000, 605000)
    ax.set_ylim(2700000, 2920000)
    ax.set_facecolor("#dfeaf2")
    lab = gpd.GeoSeries.from_xy([-82.75, -82.0, -81.02, -82.35, -81.95, -80.28, -80.28], [25.0, 24.52, 24.60, 25.6, 25.45, 25.02, 25.95], crs=4326)
    txt = [("17RKH\nno tracks", 0), ("17RLH\nfail", 0), ("17RMH\nfail", 0), ("17RLJ\nno tracks", 0), ("17RMJ\nfail", 0), ("17RNH", 0), ("17RNJ", 0)]
    for q, (t, _) in zip(lab.to_crs(32617), txt):
        ax.text(q.x, q.y, t, ha="center", va="center", fontsize=14, weight="bold", zorder=5,
                bbox=dict(fc="white", ec="none", alpha=0.75, pad=1.5))
    q = gpd.GeoSeries.from_xy([-80.74], [25.05], crs=4326).to_crs(32617).iloc[0]
    ax.annotate("Florida Bay", (q.x, q.y), xytext=(q.x - 95000, q.y + 62000), fontsize=18, weight="bold", color="#1d6b34", zorder=6,
                arrowprops=dict(arrowstyle="->", color="#1d6b34", lw=2))
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.set_xticks([])
    ax.set_yticks([])
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(fc="#2e9e4f", label="Passes the gate and the airborne laser test"),
                       Patch(fc="#f0a030", label="Passes the gate, fails or barely has the laser test"),
                       Patch(fc="#c0392b", label="Fails the gate or the chart soundings"),
                       Patch(fc="#a8a8a8", label="Too few satellite laser tracks: no depths")],
              loc="upper center", bbox_to_anchor=(0.5, -0.015), fontsize=17, frameon=False)
    fig.text(0.5, 0.96, "South Florida satellite depths: pass or fail", ha="center", fontsize=25, weight="bold")
    fig.subplots_adjust(left=0.02, right=0.98, top=0.94, bottom=0.2)
    fig.savefig(out / "0-pass-fail-map.png")
    plt.close(fig)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    z = np.load(W / "sf-mosaics.npz")
    z = {k: z[k] for k in ("lo", "hi", "fin", "miss", "pre", "area")}
    truth = np.load(W / "truth" / "truth.npz")["laser"]
    result_map(out, z, truth)
    places(out, z, truth)
