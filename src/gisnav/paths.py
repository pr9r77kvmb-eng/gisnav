"""Filesystem layout. GISNAV_DATA / GISNAV_PACKS override the defaults so agent worktrees share one cache."""
from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _main_repo() -> Path:
    # In a git worktree under <main>/.claude/worktrees/<name>, default to the main repo's data so caches are shared.
    parts = REPO.parts
    if ".claude" in parts and "worktrees" in parts:
        return Path(*parts[: parts.index(".claude")])
    # The shared runner (decision 0037) puts task worktrees in <main>.worktrees/<task>
    if REPO.parent.name.endswith(".worktrees"):
        main = REPO.parent.with_name(REPO.parent.name[: -len(".worktrees")])
        if (main / ".git").exists():
            return main
    return REPO


DATA = Path(os.environ.get("GISNAV_DATA", _main_repo() / "data"))
PACKS = Path(os.environ.get("GISNAV_PACKS", _main_repo() / "packs"))
TOOLS = Path(os.environ.get("GISNAV_TOOLS", Path.home() / "gisnav-tools"))
REGIONS_YAML = REPO / "regions" / "regions.yaml"
SCHEMA = REPO / "schemas" / "manifest.schema.json"


def raw(source: str) -> Path:
    p = DATA / "raw" / source
    p.mkdir(parents=True, exist_ok=True)
    return p


def work(region: str, group: str) -> Path:
    p = DATA / "work" / region / group
    p.mkdir(parents=True, exist_ok=True)
    return p


def pack(region: str) -> Path:
    p = PACKS / region
    p.mkdir(parents=True, exist_ok=True)
    return p


def mask_gpkg(region: str) -> Path:
    return DATA / "work" / region / "mask" / "mask.gpkg"


def tool(name: str) -> Path:
    """Single-binary tools in %USERPROFILE%/gisnav-tools: pmtiles, mkcert, planetiler.jar, spreet."""
    candidates = {
        "pmtiles": TOOLS / "pmtiles" / "pmtiles.exe",
        "mkcert": TOOLS / "mkcert.exe",
        "planetiler": TOOLS / "planetiler.jar",
        "spreet": TOOLS / "spreet" / "spreet.exe",
    }
    return candidates[name]
