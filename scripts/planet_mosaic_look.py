"""First look at an Allen Coral Atlas "Coral Reefs 2020 Visual V1" Planet mosaic (CC BY-NC-SA 4.0, decision 0034).

For each place: a side-by-side at one zoom of the pack's own imagery layers (read from the built PMTiles, overzoomed
where a layer stops below that zoom) and the mosaic (read from its GeoTIFF, EPSG:3857, 4.777 m = the z15 pixel),
written to docs/screenshots/<prefix>-z<z>-<place>-planet-vs-pack.jpg; and the mosaic's WebP bytes per km2 at z15
over the same block, land included (quality 75, the q of the imagery layers' default encoder in imagery.tiles).
Where the pack has a 1 m layer, `blur_match` measures how sharp the mosaic and the Sentinel-2 layer are against it.

    python scripts/planet_mosaic_look.py --region south-florida
    python scripts/planet_mosaic_look.py --region bahamas
    python scripts/planet_mosaic_look.py --region bahamas --sharpness     (blur_match at every imagery-noaa site)

Results of 2026-12-02: decision 0034, "Mosaic, first look" (South Florida and Bahamas).
"""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from gisnav import paths
from gisnav.imagery import tiles as T

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
MOSAIC = {"south-florida": paths.DATA / "work" / "allen-coral-atlas" / "florida-mosaic" / "satellite_imagery_0.tif",
          "bahamas": paths.DATA / "work" / "allen-coral-atlas" / "bahamas-mosaic" / "satellite_imagery_0.tif"}
PREFIX = {"south-florida": "sf", "bahamas": "bs"}
# place: (lat, lon, z); a 4 x 3 block of tiles around it
VIEWS = {
    "south-florida": {
        "naples-gordon-pass": (26.09, -81.81, 15),       # Sentinel-2 only in the pack
        "cape-sable": (25.13, -81.17, 15),               # Sentinel-2 only
        "marquesas": (24.56, -82.12, 15),                # Sentinel-2 only
        "key-largo": (25.10, -80.43, 15),                # NAIP 2025 / NOAA 2019 in the pack
        "florida-bay-east": (25.02, -80.72, 15),         # NAIP 2025
    },
    "bahamas": {
        "fresh-creek": (24.707, -77.893, 15),            # OrbView-3 in the pack (its densest z13 blocks)
        "staniard-creek": (24.986, -77.937, 15),         # OrbView-3
        "bimini": (25.73, -79.28, 15),                   # Sentinel-2 only
        "great-harbour-cay": (25.75, -77.86, 15),        # Berry Islands, Sentinel-2 only
        "marsh-harbour": (26.55, -77.08, 15),            # Abacos, NOAA 2019
        "west-end": (26.69, -78.97, 15),                 # Grand Bahama, NOAA 2019
    },
}
LAYERS = {"south-florida": ["imagery-shallow-s2", "imagery-shallow"],
          "bahamas": ["imagery-s2", "imagery-orbview3", "imagery-noaa"]}


def block(z, lat, lon, nx=4, ny=3):
    x0, y0 = T.lonlat_to_tile(lon, lat, z)
    x0, y0 = x0 - nx // 2, y0 - ny // 2
    b0, b1 = T.tile_bounds_3857(z, x0, y0), T.tile_bounds_3857(z, x0 + nx - 1, y0 + ny - 1)
    return x0, y0, (b0[0], b1[1], b1[2], b0[3])


def pack_layer(region, layer, z, x0, y0, nx=4, ny=3):
    """RGBA block of a pack raster layer at zoom z, overzoomed from its maxzoom if it stops lower; None if empty."""
    from pmtiles.reader import MmapSource, Reader
    man = json.loads((paths.pack(region) / "manifest.json").read_text())
    ent = next((l for l in man["layers"] if l["id"] == layer), None)
    if ent is None or not (paths.pack(region) / ent["file"]).exists():
        return None
    zz = min(z, ent["maxzoom"])
    f = 2 ** (z - zz)
    out = np.zeros((ny * 256, nx * 256, 4), np.uint8)
    hit = 0
    with open(paths.pack(region) / ent["file"], "rb") as fh:
        rd = Reader(MmapSource(fh))
        for j in range(ny):
            for i in range(nx):
                x, y = x0 + i, y0 + j
                blob = rd.get(zz, x // f, y // f)
                if not blob:
                    continue
                t = Image.open(io.BytesIO(blob)).convert("RGBA")
                if f > 1:
                    s = 256 // f
                    t = t.crop(((x % f) * s, (y % f) * s, (x % f + 1) * s, (y % f + 1) * s)).resize((256, 256),
                                                                                                   Image.BILINEAR)
                out[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = np.asarray(t)
                hit += 1
    return out if hit and out[..., 3].any() else None


def mosaic(region, bounds, w, h):
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds
    with rasterio.open(MOSAIC[region]) as s:
        a = s.read(window=from_bounds(*bounds, s.transform), out_shape=(4, h, w), resampling=Resampling.bilinear,
                   boundless=True, fill_value=0)
    return np.moveaxis(a, 0, -1)


SIGMAS = np.arange(0.0, 4.01, 0.25)      # Gaussian blur, z15 pixels


def luma(rgba):
    return rgba[..., :3].astype(np.float32).mean(axis=-1)


def blur_match(sharp, soft):
    """Effective sharpness of `soft` against a sharper picture of the same place (both RGBA, same grid): the Gaussian
    blur (sigma, z15 pixels) of `sharp` whose detail (high-passed brightness, scales under about 30 m) correlates
    best with that of `soft`, after one integer shift found by phase correlation. None if too little common water."""
    from scipy.ndimage import gaussian_filter
    from gisnav.imagery.orbview3 import _highpass, phase_shift
    ok = (sharp[..., 3] == 255) & (soft[..., 3] == 255)
    if ok.mean() < 0.3:
        return None
    a, b = luma(sharp), luma(soft)
    h, w = ok.shape
    s = min(h, w) // 2 * 2
    y0, x0 = (h - s) // 2, (w - s) // 2
    dx, dy, pk = phase_shift(_highpass(gaussian_filter(a, 1.0), ok)[y0:y0 + s, x0:x0 + s],
                             _highpass(b, ok)[y0:y0 + s, x0:x0 + s])
    ix, iy = int(round(dx)), int(round(dy))
    b = np.roll(b, (-iy, -ix), axis=(0, 1))
    ok = ok & np.roll(ok, (-iy, -ix), axis=(0, 1))
    m = 48                                            # drop the rolled edges
    ok[:m], ok[-m:], ok[:, :m], ok[:, -m:] = False, False, False, False
    hb = _highpass(b, ok)[ok]
    curve = [float(np.corrcoef(_highpass(gaussian_filter(a, sg), ok)[ok], hb)[0, 1]) for sg in SIGMAS]
    k = int(np.argmax(curve))
    return {"sigma_px": float(SIGMAS[k]), "corr": round(curve[k], 3), "corr_at_0": round(curve[0], 3),
            "shift_px": [ix, iy], "peak": round(pk, 3)}


def noaa_sites(region, min_tiles=14, spacing=0.15):
    """Centres of z13 cells where imagery-noaa has at least min_tiles of the 16 z15 tiles, at least `spacing` degrees
    apart (Manhattan), south to north."""
    import collections
    from pmtiles.reader import MmapSource, all_tiles
    c = collections.Counter()
    with open(paths.pack(region) / "tiles" / "imagery-noaa.pmtiles", "rb") as fh:
        for (z, x, y), _ in all_tiles(MmapSource(fh)):
            if z == 15:
                c[(x // 4, y // 4)] += 1
    out = []
    for (x, y), n in sorted(c.items(), key=lambda kv: (-kv[0][1], kv[0][0])):
        if n < min_tiles:
            continue
        bb = T.tile_lonlat_bbox(13, x, y)
        lat, lon = (bb[1] + bb[3]) / 2, (bb[0] + bb[2]) / 2
        if all(abs(lat - a) + abs(lon - b) > spacing for a, b in out):
            out.append((lat, lon))
    return out


def sharpness(region):
    """blur_match of the mosaic and of imagery-s2 against imagery-noaa (1 m, 2019) at every noaa_sites() place."""
    rows = []
    for lat, lon in noaa_sites(region):
        x0, y0, bounds = block(15, lat, lon)
        sharp = pack_layer(region, "imagery-noaa", 15, x0, y0)
        s2 = pack_layer(region, "imagery-s2", 15, x0, y0)
        if sharp is None or s2 is None:
            continue
        m = mosaic(region, bounds, 4 * 256, 3 * 256)
        m[..., 3] = np.where(sharp[..., 3] == 255, m[..., 3], 0)
        r = {"lat": round(lat, 3), "lon": round(lon, 3), "mosaic": blur_match(sharp, m), "imagery-s2": blur_match(sharp, s2)}
        if r["mosaic"] and r["imagery-s2"]:
            rows.append(r)
            print(r, flush=True)
    sm = [r["mosaic"]["sigma_px"] for r in rows]
    ss = [r["imagery-s2"]["sigma_px"] for r in rows]
    box = 1 / 12                                     # variance of the z15 pixel's box filter, px^2
    tot = lambda s: float(np.sqrt(np.median(s) ** 2 + box))       # noqa: E731
    out = {"sites": len(rows), "mosaic_sigma_px": {"median": float(np.median(sm)), "min": min(sm), "max": max(sm)},
           "s2_sigma_px": {"median": float(np.median(ss)), "min": min(ss), "max": max(ss)},
           "mosaic_sharper_at": sum(a < b for a, b in zip(sm, ss)), "level_at": sum(a == b for a, b in zip(sm, ss)),
           "ratio_total_blur_s2_over_mosaic": round(tot(ss) / tot(sm), 2), "rows": rows}
    f = paths.work(region, "planet-mosaic") / "sharpness.json"
    f.write_text(json.dumps(out, indent=1))
    print({k: v for k, v in out.items() if k != "rows"})
    print(f)


def label(img, text):
    im = Image.fromarray(img[..., :3])
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 9 * len(text) + 10, 22), fill=(255, 255, 255))
    d.text((5, 5), text, fill=(0, 0, 0))
    return np.asarray(im)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="south-florida", choices=sorted(MOSAIC))
    ap.add_argument("--sharpness", action="store_true", help="only blur_match at the imagery-noaa sites (Bahamas)")
    a = ap.parse_args()
    if a.sharpness:
        sharpness(a.region)
        return
    rep = {}
    for place, (lat, lon, z) in VIEWS[a.region].items():
        x0, y0, bounds = block(z, lat, lon)
        w, h = 4 * 256, 3 * 256
        panels, got = [], {}
        for layer in LAYERS[a.region]:
            t = pack_layer(a.region, layer, z, x0, y0)
            if t is not None:
                got[layer] = t
                bg = np.full_like(t[..., :3], 200)
                al = t[..., 3:4] / 255
                panels.append(label((t[..., :3] * al + bg * (1 - al)).astype(np.uint8), f"pack: {layer}"))
        m = mosaic(a.region, bounds, w, h)
        cover = float((m[..., 3] > 0).mean())
        panels.append(label(m[..., :3], "Planet 2020 mosaic (Allen Coral Atlas)"))
        sep = np.full((h, 6, 3), 255, np.uint8)
        img = panels[0]
        for p in panels[1:]:
            img = np.concatenate([img, sep, p], axis=1)
        f = OUT / f"{PREFIX[a.region]}-z{z}-{place}-planet-vs-pack.jpg"
        Image.fromarray(img).save(f, quality=88)
        nbytes = sum(len(T.encode(np.ascontiguousarray(m[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256]), "webp75"))
                     for j in range(3) for i in range(4))
        km2 = sum(T.tile_area_km2(z, y0 + j) for j in range(3)) * 4
        rep[place] = {"z": z, "mosaic_cover": round(cover, 3), "webp75_kb_per_km2_z15": round(nbytes / 1e3 / km2, 1),
                      "panels": len(panels), "file": f.name}
        # sharpness against the sharpest layer present (1 m or finer); the Sentinel-2 layer as the method's control
        sharp = next((got[l] for l in ("imagery-orbview3", "imagery-noaa", "imagery-shallow") if l in got), None)
        if sharp is not None:
            mm = m.copy()
            mm[..., 3] = np.where(sharp[..., 3] == 255, m[..., 3], 0)
            rep[place]["blur_vs_sharp"] = {"mosaic": blur_match(sharp, mm)}
            for l in ("imagery-s2", "imagery-shallow-s2"):
                if l in got:
                    rep[place]["blur_vs_sharp"][l] = blur_match(sharp, got[l])
        print(place, rep[place], flush=True)
    out = paths.work(a.region, "planet-mosaic") / "look.json"
    out.write_text(json.dumps(rep, indent=1))
    print(out)


if __name__ == "__main__":
    main()
