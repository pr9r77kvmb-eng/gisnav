"""Manifest assembly, hashing and schema validation (docs/pack-format.md section 4)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

import jsonschema

from . import FORMAT_VERSION, __version__, paths


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", str(paths.REPO), "rev-parse", "--short", "HEAD"],
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


# GeoPackages are a laptop/QField companion, not part of the phone pack, unless GISNAV_SHIP_FEATURES=1
# (owner decision pending; see docs/phase0-size-report.md). Temp files from writers are never listed.
def _shipped(rel: str) -> bool:
    import os
    if ".tmp" in rel or rel.endswith(".part"):
        return False
    return os.environ.get("GISNAV_SHIP_FEATURES") == "1" or not rel.startswith("features/")


def list_files(pack_dir: Path, tiles: set[str] | None = None) -> list[dict]:
    """tiles: if given, only these tiles/*.pmtiles paths are listed (others are sizing builds or unselected options)."""
    out = []
    for p in sorted(pack_dir.rglob("*")):
        rel = p.relative_to(pack_dir).as_posix()
        if tiles is not None and rel.startswith("tiles/") and rel not in tiles:
            continue
        if p.is_file() and p.name != "manifest.json" and _shipped(rel):
            out.append({"path": p.relative_to(pack_dir).as_posix(), "size_bytes": p.stat().st_size,
                        "sha256": sha256(p)})
    return out


def write(pack_dir: Path, base: dict) -> dict:
    """base holds pack_id, pack_version, region, units, layers (size/sha filled here), sources, styles,
    and optionally generator_tools {tool: version}."""
    files = list_files(pack_dir, {lyr["file"] for lyr in base["layers"]})
    by_path = {f["path"]: f for f in files}
    base = dict(base)
    tools = base.pop("generator_tools", None)
    for layer in base["layers"]:
        f = by_path[layer["file"]]
        layer["size_bytes"], layer["sha256"] = f["size_bytes"], f["sha256"]
    gen = {"name": "gisnav", "version": __version__, "git_commit": git_commit()}
    if tools:
        gen["tools"] = tools
    m = {"format_version": FORMAT_VERSION, **base,
         "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
         "generator": gen, "files": files, "total_bytes": sum(f["size_bytes"] for f in files),
         "not_for_navigation": True}
    validate(m)
    (pack_dir / "manifest.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    return m


def validate(manifest: dict) -> None:
    schema = json.loads(paths.SCHEMA.read_text(encoding="utf-8"))
    jsonschema.validate(manifest, schema, format_checker=jsonschema.FormatChecker())
