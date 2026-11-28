"""Glyphs and sprites for packs (docs/pack-format.md sections 1 and 3).

- Glyphs: prebuilt glyph PBFs from the openmaptiles/fonts v2.0 release (Open Sans, Apache License 2.0, see the
  LICENSE files copied next to them), cached in data/raw/openmaptiles-fonts/, copied to packs/<id>/assets/glyphs/.
- Sprites: spreet builds sprite{,@2x}.{json,png} from src/gisnav/style/icons/*.svg.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import zipfile
from pathlib import Path

from . import paths
from .fetch import fetch

FONTS = ["Open Sans Regular", "Open Sans Semibold", "Open Sans Italic"]
FONTS_SOURCE = "openmaptiles-fonts"
FONTS_URL = "https://github.com/openmaptiles/fonts/releases/download/v2.0/v2.0.zip"
FONT_LICENCES = {
    "LICENSE.txt": "https://raw.githubusercontent.com/openmaptiles/fonts/master/open-sans/LICENSE.txt",
    "Apache License.txt": "https://raw.githubusercontent.com/openmaptiles/fonts/master/open-sans/Apache%20License.txt",
}
ICONS = Path(__file__).parent / "style" / "icons"


def source_entry() -> dict:
    """Manifest source entry for the glyphs (the main session merges it into manifest sources)."""
    import datetime as dt
    z = paths.raw(FONTS_SOURCE) / FONTS_URL.rsplit("/", 1)[-1]
    got = dt.date.fromtimestamp(z.stat().st_mtime).isoformat() if z.exists() else dt.date.today().isoformat()
    return {"id": FONTS_SOURCE, "name": "OpenMapTiles fonts v2.0 (Open Sans glyph PBFs)", "url": FONTS_URL,
            "licence": "Apache-2.0 (Open Sans)", "edition": "v2.0", "edition_date": "2017-12-14", "retrieved": got}


def glyph_cache(region: str | None = None) -> Path:
    """Extract the three fonts once into data/raw/openmaptiles-fonts/v2.0/<font>/ (from the cached zip)."""
    raw = paths.raw(FONTS_SOURCE)
    out = raw / "v2.0"
    if all((out / f / "0-255.pbf").is_file() for f in FONTS) and (out / "LICENSE.txt").is_file():
        return out
    z = fetch(FONTS_URL, FONTS_SOURCE, region=region)
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(z) as zf:
        for name in zf.namelist():
            font, _, leaf = name.partition("/")
            # Only plain "<font>/<start>-<end>.pbf" members of the three fonts; nothing else is extracted.
            if font in FONTS and leaf.endswith(".pbf") and "/" not in leaf and ".." not in leaf:
                (out / font).mkdir(exist_ok=True)
                (out / font / leaf).write_bytes(zf.read(name))
    for fname, url in FONT_LICENCES.items():
        lic = fetch(url, FONTS_SOURCE, filename=fname.replace(" ", "-"), region=region)
        shutil.copyfile(lic, out / fname)
    return out


def copy_glyphs(dest: Path, fonts: list[str] = FONTS, region: str | None = None) -> int:
    src = glyph_cache(region)
    n = 0
    for f in fonts:
        d = dest / f
        d.mkdir(parents=True, exist_ok=True)
        for pbf in sorted((src / f).glob("*.pbf")):
            shutil.copyfile(pbf, d / pbf.name)
            n += 1
    for fname in FONT_LICENCES:
        shutil.copyfile(src / fname, dest / fname)
    return n


def spreet_exe() -> str:
    p = paths.tool("spreet")
    exe = str(p) if p.is_file() else shutil.which("spreet")
    if not exe:
        raise RuntimeError("spreet not found (expected %USERPROFILE%/gisnav-tools/spreet/spreet.exe or on PATH)")
    return exe


def build_sprites(dest: Path, icons: Path = ICONS) -> list[str]:
    """sprite.json/png and sprite@2x.json/png in dest. No SVGs -> an empty sprite (1x1 transparent), so the
    style's sprite URL always resolves. Returns the icon names."""
    dest.mkdir(parents=True, exist_ok=True)
    svgs = sorted(icons.glob("*.svg")) if icons.is_dir() else []
    if not svgs:
        from PIL import Image
        for suffix in ("", "@2x"):
            Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(dest / f"sprite{suffix}.png")
            (dest / f"sprite{suffix}.json").write_text("{}", encoding="utf-8")
        return []
    exe = spreet_exe()
    for args, name in (([], "sprite"), (["--retina"], "sprite@2x")):
        r = subprocess.run([exe, *args, "--unique", "--minify-index-file", str(icons), str(dest / name)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"spreet failed: {r.stderr.strip()}")
    return sorted(json.loads((dest / "sprite.json").read_text(encoding="utf-8")))


def build_assets(region_id: str, pack_dir: Path | None = None, icons: Path = ICONS) -> dict:
    """Glyphs + sprites into packs/<region>/assets/. Re-runnable: glyph download is cached."""
    pack_dir = pack_dir or paths.pack(region_id)
    n = copy_glyphs(pack_dir / "assets" / "glyphs", region=region_id)
    names = build_sprites(pack_dir / "assets" / "sprites", icons)
    return {"glyph_files": n, "fonts": FONTS, "icons": names}
