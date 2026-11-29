"""Stamp the web viewer's service worker with a hash of the app shell (docs/decisions/0011).

Usage: python scripts/stamp_sw.py [--check]
BUILD in src/gisnav/viewer/sw.js = first 12 hex of sha256 over the SHELL files (path + bytes, in list order), sw.js
itself excluded. A new BUILD makes browsers install a new shell cache; --check exits 1 if the stamp is stale.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

VIEWER = Path(__file__).resolve().parents[1] / "src" / "gisnav" / "viewer"
SW = VIEWER / "sw.js"


def shell_files(sw_text: str) -> list[str]:
    block = re.search(r"const SHELL = \[(.*?)\];", sw_text, re.S).group(1)
    return re.findall(r"'([^']+)'", block)


def build_hash(sw_text: str) -> str:
    h = hashlib.sha256()
    for rel in shell_files(sw_text):
        h.update(rel.encode() + b"\0" + (VIEWER / rel).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:12]


def current(sw_text: str) -> str:
    return re.search(r"const BUILD = '([0-9a-f]+)';", sw_text).group(1)


def main() -> int:
    text = SW.read_text(encoding="utf-8")
    want = build_hash(text)
    if "--check" in sys.argv:
        ok = current(text) == want
        print(f"sw.js BUILD {current(text)} {'ok' if ok else 'stale, want ' + want}")
        return 0 if ok else 1
    SW.write_text(re.sub(r"const BUILD = '[0-9a-f]+';", f"const BUILD = '{want}';", text), encoding="utf-8",
                  newline="\n")
    print(f"sw.js BUILD = {want}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
