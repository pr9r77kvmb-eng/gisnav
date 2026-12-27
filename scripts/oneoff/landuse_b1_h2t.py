"""Plain text of a saved HTML page. Usage: python -I landuse_b1_h2t.py FILE"""
import html
import re
import sys

t = open(sys.argv[1], encoding="utf8", errors="ignore").read()
t = re.sub(r"(?s)<(script|style).*?</\1>", "", t)
t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
print("\n".join(x.strip() for x in t.split("\n") if x.strip()))
