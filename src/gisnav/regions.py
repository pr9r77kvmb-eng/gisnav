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
    template: str = ""          # Phase 3: an existing region whose recipe this one reuses (empty = its own id)
    pipelines: dict = field(default_factory=dict)   # marine / land / studies step lists (decision 0056; gisnav.pipelines)

    @property
    def recipe(self) -> str:
        """The region id whose steps and per-region settings apply: the template, else the region itself."""
        return self.template or self.id

    def is_like(self, region_id: str) -> bool:
        return region_id in (self.id, self.recipe)

    def in_set(self, ids) -> bool:
        return self.id in ids or self.recipe in ids

    @property
    def coastal_mask(self) -> bool:
        """True when land layers and terrain clip to the mask's land_clip: south-florida (ENC mask) and its template
        users, and every region with rules.mask (OSM masks: bahamas 0023, salish-cascades 0040). False for land-only
        regions (box mask)."""
        return self.is_like("south-florida") or bool(self.rules.get("mask"))


def load() -> dict[str, Region]:
    data = yaml.safe_load(REGIONS_YAML.read_text(encoding="utf-8"))["regions"]
    out = {}
    for rid, r in data.items():
        out[rid] = Region(
            id=rid, name=r["name"], box=Box(**r["bbox"]), rules=r.get("rules", {}),
            must_contain=r.get("must_contain", []),
            sub_boxes={k: Box(**v) for k, v in (r.get("sub_boxes") or {}).items()},
            states=r.get("states", []), character=r.get("character", ""), template=r.get("template", ""),
            pipelines=r.get("pipelines") or {},
        )
    return out


def get(region_id: str) -> Region:
    return load()[region_id]


def setting(table: dict, region_id: str):
    """table[region_id], else table[<its template>] (Phase 3 regions reuse a template's per-region settings)."""
    if region_id in table:
        return table[region_id]
    return table[get(region_id).recipe]
