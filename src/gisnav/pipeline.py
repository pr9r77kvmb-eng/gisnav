"""Step registry and runner. Each workstream module gisnav.<group> defines STEPS: list[Step]."""
from __future__ import annotations

import datetime as dt
import importlib
import json
import time
from dataclasses import dataclass, field
from typing import Callable

from . import paths
from .regions import Region, get

# Build order. A group's steps run in list order; groups run in this order.
GROUPS = ["mask", "marine", "sdb", "terrain", "land", "inland", "vegetation", "imagery", "assemble"]  # vegetation reads inland water
# "--layers all" builds every shipped layer group. Imagery is a Phase 0 sizing study (about 8 GB of reads):
# run it explicitly with --layers imagery.
ALL = [g for g in GROUPS if g != "imagery"]


@dataclass
class Ctx:
    region: Region
    force: bool = False
    tiny_bbox: list[float] | None = None   # test runs: restrict every step to this W,S,E,N
    log: Callable[[str], None] = print

    def work(self, group: str):
        return paths.work(self.region.id, group)

    @property
    def bbox(self) -> list[float]:
        return self.tiny_bbox or self.region.box.bbox


@dataclass
class Step:
    name: str                                   # "<group>.<step>", unique
    run: Callable[[Ctx], None]
    regions: set[str] | None = None             # None = every region; a region also matches through its template
    requires: list[str] = field(default_factory=list)
    always: bool = False                        # ignore the done marker (e.g. assemble)
    exact: bool = False                         # regions match by id only (neither a template recipe nor
                                                # rules.enable_groups turns it on: per-region tables, e.g. tides)

    def applies(self, region: Region) -> bool:
        if not self.regions:
            return True
        if region.id in self.regions:
            return True
        if self.exact:
            return False
        if self.group in region.rules.get("enable_groups", []):
            return True
        return region.recipe in self.regions

    @property
    def group(self) -> str:
        return self.name.split(".", 1)[0]


def _marker(ctx: Ctx, step: Step):
    tag = "tiny-" if ctx.tiny_bbox else ""
    d = paths.DATA / "work" / ctx.region.id / ".done"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{tag}{step.name}.json"


def _bbox_stamp(path):
    return path.with_name(path.name + ".bbox.json")


def same_bbox(path, bbox) -> bool:
    """A tiny run's cached file counts only for the bbox it was made for (pilot sub-boxes share the tiny- names;
    the salish-cascades pilot, 0040, found steps reusing another sub-box's cache). False when the file or its stamp
    is missing."""
    s = _bbox_stamp(path)
    return path.exists() and s.exists() and json.loads(s.read_text(encoding="utf-8")) == [round(float(v), 6)
                                                                                            for v in bbox]


def stamp_bbox(path, bbox) -> None:
    _bbox_stamp(path).write_text(json.dumps([round(float(v), 6) for v in bbox]), encoding="utf-8")


def cache_ok(path, tiny_bbox) -> bool:
    """Reuse rule for a cached intermediate: full runs reuse what exists; tiny runs only a file stamped with their
    bbox (stamp_bbox)."""
    return same_bbox(path, tiny_bbox) if tiny_bbox else path.exists()


def load_steps(groups: list[str]) -> list[Step]:
    steps: list[Step] = []
    for g in GROUPS:
        if g not in groups:
            continue
        try:
            mod = importlib.import_module(f"gisnav.{g}")
        except ModuleNotFoundError as e:
            if e.name == f"gisnav.{g}":
                continue
            raise
        steps.extend(getattr(mod, "STEPS", []))
    return steps


def build(region_id: str, layers: str = "all", force: bool = False, tiny_bbox: list[float] | None = None) -> None:
    groups = ALL if layers == "all" else ["mask", *layers.split(","), "assemble"]
    ctx = Ctx(region=get(region_id), force=force, tiny_bbox=tiny_bbox)
    for step in load_steps(groups):
        if not step.applies(ctx.region):
            continue
        m = _marker(ctx, step)
        # a tiny run's marker counts only for the same bbox (pilot sub-boxes share the tiny- markers)
        same = not ctx.tiny_bbox or (m.exists() and json.loads(m.read_text()).get("bbox") == list(ctx.tiny_bbox))
        if m.exists() and same and not force and not step.always:
            ctx.log(f"skip  {step.name} (done {json.loads(m.read_text())['finished']})")
            continue
        ctx.log(f"run   {step.name}")
        t0 = time.time()
        step.run(ctx)
        rec = {"finished": dt.datetime.now().isoformat(timespec="seconds"), "seconds": round(time.time() - t0, 1)}
        if ctx.tiny_bbox:
            rec["bbox"] = list(ctx.tiny_bbox)
        m.write_text(json.dumps(rec))
        ctx.log(f"done  {step.name} in {time.time() - t0:.1f}s")
