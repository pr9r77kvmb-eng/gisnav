"""Load src/gisnav/config/inland.yaml and the shared depth bands."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

CFG = Path(__file__).resolve().parents[1] / "config"


@lru_cache(maxsize=None)
def load() -> dict:
    return yaml.safe_load((CFG / "inland.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def depth_bands() -> dict:
    return yaml.safe_load((CFG / "depth_bands.yaml").read_text(encoding="utf-8"))


def sources() -> dict:
    return load()["sources"]


def source(src_id: str) -> dict:
    return sources()[src_id]


def doc_id(src_key: str) -> str:
    """Feature `src` value: the docs/sources/<id>.md name for a raw-cache source key."""
    s = sources().get(src_key)
    return s.get("doc", src_key) if s else src_key
