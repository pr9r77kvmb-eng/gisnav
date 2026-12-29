"""Before/after sheet for a phone: python sheet.py PICTURES_DIR OUT.jpg"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROWS = [("owner-z10", "West end of New Providence (your screenshot)", 560), ("andros-z12", "East Andros, closer in", 330),
        ("bimini-z10", "Bimini, chart figures on the light blue", 330)]
W, H, GAP, HEAD = 1179, 1300, 24, 90          # one phone screen wide, cut to 1300 high
font = lambda s: ImageFont.truetype("DejaVuSans-Bold.ttf", s)   # noqa: E731

src, out = Path(sys.argv[1]), Path(sys.argv[2])
S = Image.new("RGB", (2 * W + 3 * GAP, len(ROWS) * (H + HEAD + GAP) + 20), "white")
d, y = ImageDraw.Draw(S), 10
for name, title, top in ROWS:
    d.text((GAP, y + 18), title, font=font(50), fill="black")
    y += HEAD
    for i, v in enumerate(("before", "after")):
        im = Image.open(src / f"{name}-{v}.png").convert("RGB").crop((0, top, W, top + H))
        x = GAP + i * (W + GAP)
        S.paste(im, (x, y))
        d.rectangle((x + 20, y + 20, x + 330, y + 110), fill="white", outline="black", width=3)
        d.text((x + 40, y + 32), v.upper(), font=font(56), fill="#b71c1c" if i == 0 else "#1b5e20")
    y += H + GAP
S = S.resize((S.width * 2 // 3, S.height * 2 // 3), Image.LANCZOS)
S.save(out, quality=88)
print(out, S.size, out.stat().st_size // 1000, "kB")
