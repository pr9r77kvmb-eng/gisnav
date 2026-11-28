"""Region definitions from regions/regions.yaml."""
from __future__ import annotations

from dataclasses import dataclass, field

import yaml

from .paths import REGIONS_YAML


@dataclass(frozen=True)
class Box:
    west: float
    south: float
    east: float
    north: float

    @property
    def bbox(self) -> list[float]:
        return [self.west, self.south, self.east, self.north]

    def contains(self, lon: float, lat: float) -> bool:
        return self.west <= lon <= self.east and self.south <= lat <= self.north


@dataclass(frozen=True)
class Region:
    id: str
    name: str
    box: Box
    rules: dict
    must_contain: list[str]
    sub_boxes: dict[str, Box] = field(default_factory=dict)
    states: list[str] = field(default_factory=list)
    character: str = ""


def load() -> dict[str, Region]:
    data = yaml.safe_load(REGIONS_YAML.read_text(encoding="utf-8"))["regions"]
    out = {}
    for rid, r in data.items():
        out[rid] = Region(
            id=rid, name=r["name"], box=Box(**r["bbox"]), rules=r.get("rules", {}),
            must_contain=r.get("must_contain", []),
            sub_boxes={k: Box(**v) for k, v in (r.get("sub_boxes") or {}).items()},
            states=r.get("states", []), character=r.get("character", ""),
        )
    return out


def get(region_id: str) -> Region:
    return load()[region_id]
