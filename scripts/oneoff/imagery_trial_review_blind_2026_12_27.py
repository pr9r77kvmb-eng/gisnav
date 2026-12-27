"""Imagery trial review (#1165): blind sheets. Every delivered picture at a site, letters shuffled per site, names in key.json only.
    python scripts/oneoff/imagery_trial_review_blind_2026_12_27.py SITES_DIR OUT_DIR"""
import csv, json, random, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
import imagery_trial_score_2026_12_27 as S

T = Path("/data/gisnav/data/work/bahamas/sr-trial")
PICS = {"today-s2": None, "today-composite": None, "A": "A/own-x1.5", "A-keep": "A/own-x1.5-keep", "B-stack": "B/stack",
        "B-mosaic": "B/stack-mosaic", "B-full": "B/stack-full", "C": "C/cbers-2020"}


def find(folder, site):
    for f in sorted((T / "deliver" / folder).glob("*.tif")):
        a = site.picture(f)
        if a is not None:
            return a


def main():
    src, out, n = Path(sys.argv[1]), Path(sys.argv[2]), 440
    out.mkdir(parents=True, exist_ok=True)
    rng, key = random.Random(), {}
    for d in sorted(p.parent for p in src.glob("*/site.json")):
        s = S.Site(d)
        # the window with the most real marks
        m = [(r, c) for r, c, *_ in s.marks["dark"]]
        best = max(((r, c) for r in range(0, s.h - n + 1, 64) for c in range(0, s.w - n + 1, 64)),
                   key=lambda o: sum(o[0] <= r < o[0] + n and o[1] <= c < o[1] + n for r, c in m))
        cut = np.s_[best[0]:best[0] + n, best[1]:best[1] + n]
        P = {k: (s.today if k == "today-s2" else s.picture(d / "composite.tif") if k == "today-composite" else find(v, s))
             for k, v in PICS.items()}
        names = list(P)
        rng.shuffle(names)
        key[s.id] = {"window": best, **{chr(65 + i): k for i, k in enumerate(names)}}
        lo, hi = np.percentile(s.today[cut], 0.5, axis=(0, 1)) - 12, np.percentile(s.today[cut], 99.5, axis=(0, 1)) + 12
        sheet = Image.new("RGB", (4 * n + 12, 2 * n + 4), "white")
        for i, k in enumerate(names):
            a = np.clip((P[k][cut] - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
            im = Image.fromarray(a)
            ImageDraw.Draw(im).text((6, 4), chr(65 + i), fill="red", font_size=30)
            sheet.paste(im, ((i % 4) * (n + 4), (i // 4) * (n + 4)))
        sheet.save(out / f"{s.id}.png")
        t = S.read_on(d / "truth.tif", s.bounds, s.w, s.h)[0][cut] if json.loads((d / "site.json").read_text()) else None
        g = t.mean(-1)
        a, b = np.percentile(g, [0.5, 99.5])
        Image.fromarray(np.clip((g - a) / (b - a) * 255, 0, 255).astype(np.uint8)).resize((880, 880)).save(out / f"truth-{s.id}.png")
    (out / "key.json").write_text(json.dumps(key, indent=1))


main()
