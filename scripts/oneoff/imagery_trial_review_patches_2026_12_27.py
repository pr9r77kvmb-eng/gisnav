"""Imagery trial review (#1165): every invented patch (or every lost large head) of one picture as a contact sheet.
Per patch: sharp picture | today's Sentinel-2 | the picture, 110 m wide, circle = the patch. Red number = made up.
    python scripts/oneoff/imagery_trial_review_patches_2026_12_27.py SITES_DIR SCORES_DIR NAME FOLDER OUT.png [invented|lost] [dark|pale] [SITE]"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
import imagery_trial_score_2026_12_27 as S


def main():
    src, sc, name, folder, out = sys.argv[1:6]
    what, kind = (sys.argv[6:] + ["invented", "dark"][len(sys.argv[6:8]):])[:2]
    only = sys.argv[8] if len(sys.argv) > 8 else None
    res = json.loads((Path(sc) / f"{name}.json").read_text())["result"]
    bic = json.loads((Path(sc) / "bicubic.json").read_text())["result"]
    cells = []
    for i, r in res.items():
        if only and i != only:
            continue
        s = S.Site(Path(src) / i)
        if what == "invented":
            pts = [(p[0], p[1], p[2], p[3], p[4]) for p in r[f"_{kind}_invented"]]
        else:
            pts = [(*m, False) for m, a, b in zip(s.marks[kind], bic[i][f"_{kind}_status"], r[f"_{kind}_status"])
                   if m[2] >= 7.9 and a == "found" and b == "missed"]
        if not pts:
            continue
        a = next(a for a in (s.picture(f) for f in sorted(Path(folder).glob("*.tif"))) if a is not None)
        t = s.truth
        for q, (y, x, w, c, made) in enumerate(pts):
            k = 48
            y0, x0 = int(np.clip(y - k, 0, s.h - 2 * k)), int(np.clip(x - k, 0, s.w - 2 * k))
            cut = np.s_[y0:y0 + 2 * k, x0:x0 + 2 * k]
            row = Image.new("RGB", (3 * 194, 212), "white")
            for j, g in enumerate((t, S.tone(S.luma(s.today)), S.tone(S.luma(a)))):
                p = g[cut]
                m = float(np.median(p))
                im = Image.fromarray(np.clip((p - m) / 0.7 * 255 + 128, 0, 255).astype(np.uint8)).resize((192, 192), 3).convert("RGB")
                d, e = ImageDraw.Draw(im), max(w, 8) / s.px
                cy, cx = 2 * (y - y0), 2 * (x - x0)
                d.ellipse((cx - e - 6, cy - e - 6, cx + e + 6, cy + e + 6), outline=(255, 210, 0))
                row.paste(im, (j * 194, 18))
            ImageDraw.Draw(row).text((2, 0), f"{i} #{q} {w:.0f} m contrast {c:.2f}" + (" MADE UP" if made else ""), fill="red" if made else "black", font_size=14)
            cells.append(row)
    n = 3
    per = 24
    for pg in range(0, len(cells), per):
        part = cells[pg:pg + per]
        sheet = Image.new("RGB", (n * 592, -(-len(part) // n) * 216), "white")
        for q, c in enumerate(part):
            sheet.paste(c, ((q % n) * 592, (q // n) * 216))
        sheet.save(Path(out).with_name(f"{Path(out).stem}-{pg // per}.png"))
    print(name, what, kind, len(cells))


main()
