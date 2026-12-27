"""Imagery trial review (#1165): the owner's pictures. iPhone width (1170 px), four panels of about 300 m: today | choice | runner-up | sharp truth.
    python scripts/oneoff/imagery_trial_review_phone_2026_12_27.py OUT_DIR"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
import imagery_trial_score_2026_12_27 as S

T = Path("/data/gisnav/data/work/bahamas/sr-trial")
X = Path("/data/runner/scratch/sr/sealed/sites")
CREDIT = "Copernicus Sentinel; Planet / Allen Coral Atlas; INPE CBERS; NOAA; Maxar Open Data"
N, W = 280, 580                                  # z17 px shown per panel, panel width on the phone's screen


def level(a, ref):
    lo, hi = np.percentile(ref, 0.5, axis=(0, 1)) - 8, np.percentile(ref, 99.5, axis=(0, 1)) + 8
    return np.clip((a - lo) / (hi - lo).clip(30) * 255, 0, 255)


def panel(a, title, sub):
    im = Image.new("RGB", (W, W + 74), "white")
    im.paste(Image.fromarray(a.astype(np.uint8)).resize((W, W), Image.BICUBIC), (0, 74))
    d = ImageDraw.Draw(im)
    d.text((6, 2), title, fill="black", font_size=34)
    d.text((6, 42), sub, fill=(70, 70, 70), font_size=23)
    return im


def sheet(out, head, note, panels):
    im = Image.new("RGB", (1170, 186 + 2 * (W + 84)), "white")
    d = ImageDraw.Draw(im)
    d.text((6, 6), head, fill="black", font_size=42)
    d.multiline_text((6, 62), note, fill=(60, 60, 60), font_size=27, spacing=6)
    for i, p in enumerate(panels):
        im.paste(p, ((i % 2) * (W + 10), 150 + (i // 2) * (W + 84)))
    d.text((6, 152 + 2 * (W + 84)), "Contrast raised to show the difference. " + CREDIT, fill=(110, 110, 110), font_size=19)
    im.save(out, quality=90)


def site(folder, box, head, note, out, items):
    s = S.Site(folder)
    r, c = box
    cut = np.s_[r:r + N, c:c + N]
    ps = []
    for title, sub, src in items:
        if src == "truth":
            t = S.read_on(folder / "truth.tif", s.bounds, s.w, s.h)[0][cut]
            t = level(t, t)
        else:
            f = folder / "composite.tif" if src == "composite" else next(f for f in sorted((T / "deliver" / src).glob("*.tif")) if s.picture(f) is not None)
            t = level(s.picture(f)[cut], s.today[cut])
        ps.append(panel(t, title, sub))
    sheet(out, head, note, ps)


def acklins(out, box):
    """Method C where it works: made from the pass of 13 March 2025; the pass of 8 March, raw, is the check."""
    import rasterio
    from rasterio.transform import from_bounds
    from rasterio.vrt import WarpedVRT
    z = np.load(T / "work-C/tmp/ack.npz")
    h, w = z["k"].shape
    px = 1.194328566955879
    e, n = 23.2 / 0.9236, 77.2 / 0.9236                                   # the review's own registration: the pass lies this far west and south, 3857 metres
    e, n = round(-8276827 / px) * px + e, round(2578954 / px) * px - n
    with rasterio.open(T / "work-C/pan/ack08.tif") as d, WarpedVRT(d, crs="EPSG:3857", resampling=rasterio.enums.Resampling.cubic, width=w, height=h,
                                                                   transform=from_bounds(e, n - h * px, e + w * px, n, w, h)) as v:
        raw = v.read(1).astype(np.float32)
    r, c = box
    cut = np.s_[r:r + N, c:c + N]
    s2 = z["s2"][cut].astype(np.float32)
    g = np.repeat(np.log(np.maximum(raw[cut], 1))[..., None], 3, -1)
    lo, hi = np.percentile(g, [0.3, 99.7])
    sheet(out, "1. Acklins bight (real picture exists)", "Same water, about 300 m across. The check is a picture from another day:\nheads that show in both are real.",
          [panel(level(z["s2"][cut].astype(np.float32), s2), "Plain satellite", "Sentinel-2, 10 m"),
           panel(level(z["comp"][cut].astype(np.float32), s2), "TODAY in the map", "with Planet 2020 detail"),
           panel(level(z["f13"][cut].astype(np.float32), s2), "CHOICE: real picture", "CBERS-4A, 13 March 2025"),
           panel(np.clip((g - lo) / (hi - lo) * 255, 0, 255), "Check: other day", "CBERS-4A alone, 8 March 2025")])


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    mix = "/data/runner/scratch/sr/review/mix/linear"
    acklins(out / "1-acklins.jpg", (900, 1750))
    today = ("TODAY in the map", "Sentinel-2 with Planet detail", "composite")
    runner = ("Runner-up: mix A + B", "computed, no new picture", mix)
    site(X / "X1", (1010, 170), "2. South-east Grand Bahama, heads on sand", "About 300 m across. One of the few northern places with a free real picture.\nToday's panel is shown without the aerial detail the map has here.",
         out / "2-grand-bahama-heads.jpg",
         [today, ("CHOICE: real picture", "CBERS-4A, 19 Nov 2020", "C/cbers-2020"), runner, ("Sharp truth", "NOAA aerial, Sept 2019", "truth")])
    site(X / "X4", (170, 650), "3. Mayaguana reef: only computing", "About 300 m across. Most of the banks have no free sharp picture. Computing adds\na little edge; most single heads stay hidden. Choice: leave the map as it is.",
         out / "3-mayaguana-reef.jpg", [("TODAY = CHOICE", "Sentinel-2 with Planet detail", "composite"), runner, ("Method B alone", "many passes stacked", "B/stack-mosaic"),
                                         ("Sharp truth", "Maxar Open Data, 4 Nov 2025", "truth")])
    site(X / "X7", (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (300, 700), "4. Harbour, north Abaco: false dots",
         "About 300 m across. Stacking draws dark dots round docks and roofs that are not\nin the sharp picture. Choice here: leave the map as it is.",
         out / "4-harbour-false-dots.jpg", [("TODAY = CHOICE", "Sentinel-2 with Planet detail", "composite"), runner, ("Method B, full strength", "false dots and rings", "B/stack-full"),
                                            ("Sharp truth", "NOAA aerial, Sept 2019", "truth")])


if __name__ == "__main__":
    main()
