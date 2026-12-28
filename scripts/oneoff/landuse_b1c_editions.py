"""The 2026 Absaroka-Beartooth vehicle maps against the 2025 sheets the tables were read from (#1186): route tables, labels, drawn routes.

Run: python -I scripts/oneoff/landuse_b1c_editions.py SHEETS_DIR   with ABW25.pdf ABW26.pdf ABE25.pdf ABE26.pdf (W west, E east) in it.
Needs pdfimages, pdftoppm, pdftotext (poppler). The PDFs are downloaded files: nothing in them is run.

1 tables: each is one picture in the PDF. The same picture, or noise of the packing? Control: table cells that differ in the same sheet.
2 labels: every character inside the map frame, counted.
3 drawing: ink of one edition without ink of the other within 3 pixels (150 dpi, 21 to 25 m on the ground), inside the map frame. What is left was looked at.
"""
import collections
import html
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

Image.MAX_IMAGE_PIXELS = None
S = Path(sys.argv[1])
FRAME = {"ABW": (1345, 110, 5865, 4990), "ABE": (2690, 145, 5635, 4925)}       # pixels at 150 dpi, a little inside the frame
SIZE = {"ABW": (698, 1368), "ABE": (698, 2586)}                                # the table picture
CELLS = {"number": (2, 145), "dates": (432, 548), "from": (550, 622), "to": (628, 697)}


def table(sheet, year):
    d = S / f"img_{sheet}{year}"
    d.mkdir(exist_ok=True)
    subprocess.run(["pdfimages", "-png", S / f"{sheet}{year}.pdf", d / "i"], check=True)
    got = [im for f in sorted(d.glob("*.png")) if (im := Image.open(f)).size == SIZE[sheet]]
    assert len(got) == 1, (sheet, year, len(got))
    return got[0].convert("L")


def page(a):
    subprocess.run(["pdftoppm", "-r", "150", "-gray", "-singlefile", S / f"{a}.pdf", S / f"{a}_g"], check=True)
    return np.asarray(Image.open(S / f"{a}_g.pgm"))


def labels(sheet, year):
    t = subprocess.run(["pdftotext", "-bbox", S / f"{sheet}{year}.pdf", "-"], capture_output=True, text=True, check=True).stdout
    x0, y0, x1, y1 = (v * 72 / 150 for v in FRAME[sheet])
    return collections.Counter("".join(html.unescape(w) for a, b, w in re.findall(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)"[^>]*>([^<]*)</word>', t)
                                       if x0 < float(a) < x1 and y0 < float(b) < y1))


def control(im):
    """Largest grey difference of every pair of table cells of one column: 0 to 45 means the same text, a changed digit is far above."""
    a = np.asarray(im).astype(int)
    r = [i for i in range(len(a)) if (a[i, 150:690] < 140).mean() > 0.9]
    r = [v for i, v in enumerate(r) if i == 0 or v - r[i - 1] > 3]
    top = [p for p, q in zip(r, r[1:]) if 20 <= q - p <= 27]
    d = np.array([min(abs(a[p + 3:p + 21, x:y] - a[q + 3 + k:q + 21 + k, x:y]).max() for k in (-1, 0, 1))
                  for i, p in enumerate(top) for q in top[i + 1:] for x, y in CELLS.values()])
    return f"{len(d)} pairs of cells: {(d < 45).sum()} the same (below 45), {((d >= 45) & (d < 90)).sum()} from 45 to 90, {(d >= 90).sum()} different (90 and more)"


def alone(u, w):
    """Places with black ink in u and nothing darker than the land shading (225) or the season band (176) near it in w."""
    x = (u < 110) & ~nd.binary_dilation(w < 170, iterations=3)
    lab, n = nd.label(nd.binary_dilation(x, iterations=5))
    size = nd.sum(x, lab, range(1, n + 1))
    return sorted(((int(z), o[1].start, o[0].start, o[1].stop - o[1].start, o[0].stop - o[0].start) for z, o in zip(size, nd.find_objects(lab)) if z >= 6), reverse=True)


def erased(p, q, n=40, half=20):
    """Control: rub 500 m of a black line out of the new sheet at n random places; how many does the comparison report?"""
    rng, w = np.random.default_rng(1186), q.copy()
    y, x = np.nonzero(p < 90)
    at = [(int(y[i]), int(x[i])) for i in rng.choice(len(y), n, replace=False)]
    for a, b in at:
        w[max(0, a - half):a + half, max(0, b - half):b + half] = 225
    got = alone(p, w)
    return sum(any(x0 - 5 <= b + half and x0 + i + 5 >= b - half and y0 <= a + half and y0 + j >= a - half for _, x0, y0, i, j in got) for a, b in at), n


def main():
    names = [s + y for s in SIZE for y in ("25", "26")]
    with ThreadPoolExecutor(4) as ex:
        pages = dict(zip(names, ex.map(page, names)))
    for s in SIZE:
        old, new = table(s, "25"), table(s, "26")
        d = min((abs(np.asarray(o).astype(int) - np.asarray(new)) for o in (old, old.transpose(Image.FLIP_TOP_BOTTOM))), key=lambda x: x.mean())
        print(f"{s} table 2025 against 2026: largest grey difference {d.max()} of 255, mean {d.mean():.2f}. Control: {control(new)}")
        a, b = labels(s, "25"), labels(s, "26")
        print(f"{s} characters in the frame, only 2025: {dict(a - b)}; only 2026: {dict(b - a)}")
        x0, y0, x1, y1 = FRAME[s]
        p, q = (pages[s + y][y0:y1, x0:x1] for y in ("25", "26"))
        print(f"{s} control, black lines rubbed out of the 2026 sheet: {erased(p, q)[0]} of 40 places reported")
        for t, u, w in (("2025", p, q), ("2026", q, p)):
            big = [(z, x + x0, y + y0, i, j) for z, x, y, i, j in alone(u, w)]
            legend = [k for k in big if s == "ABW" and (k[1] < 2350 and k[2] > 3480 or 2900 < k[1] < 3670 and 840 < k[2] < 2130)]
            print(f"{s} ink only in {t}: {len(big)} places, {len(legend)} of them in the legend boxes; the others (pixels, x, y, width, height): {[k for k in big if k not in legend]}")


if __name__ == "__main__":
    main()
