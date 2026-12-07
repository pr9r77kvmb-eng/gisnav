"""Marine and land build pipelines by config (decision 0056 PROPOSED).

config/pipelines.yaml holds the step catalogue: base steps every pack runs, the marine pipeline (taken from the
Bahamas build), the land pipeline (taken from the Greater Yellowstone build) and the studies. A region turns steps on
in its `pipelines:` block in regions/regions.yaml:

    pipelines:
      marine: [chart, depth_raster, {channels: {attribution: "..."}}, ...]   # explicit list, today's packs
      land: [default]                                                          # every land step whose checks pass
      studies: [imagery_sizing]

An entry is a step id, or {step id: {param: value}} to override the step's default parameters. `default` stands for
every step of that pipeline whose `needs` pass and that is not marked `default: false`; a step that does not pass is
skipped and listed (plan(...)["skipped"]). A region without a list for a pipeline takes its template's (the Phase 3
`template:` rule); studies are never inherited. Base steps follow their checks only.

Checks read the region's config only (regions.yaml rules, config/vegetation.yaml), never data on disk, so a region's
step list is the same on every machine. A step whose data is missing at run time still logs and writes nothing, as
before.

    python -m gisnav.pipelines plan --region salish-cascades     # steps on, parameters, steps skipped and why
"""
from __future__ import annotations

import copy
import functools
import json
import sys

import yaml

from . import paths
from .regions import Region

CONFIG = paths.REPO / "src" / "gisnav" / "config" / "pipelines.yaml"
PIPELINES = ("marine", "land", "studies")
OSM_MASKS = ("osm-coastline", "osm-land-polygons")


@functools.lru_cache(maxsize=1)
def catalogue() -> dict:
    """{group: [step dict]} for base, marine, land, studies (config/pipelines.yaml)."""
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def step_defs() -> dict[str, dict]:
    """{step id: step dict with its group}; ids are unique across the groups."""
    out = {}
    for group, steps in catalogue().items():
        for s in steps:
            if s["id"] in out:
                raise ValueError(f"pipelines.yaml: step id {s['id']} twice")
            out[s["id"]] = {**s, "group": group}
    return out


@functools.lru_cache(maxsize=1)
def _nwi_states() -> dict:
    f = paths.REPO / "src" / "gisnav" / "config" / "vegetation.yaml"     # vegetation.build.cfg(), without its imports
    return yaml.safe_load(f.read_text(encoding="utf-8")).get("nwi_states", {})


# Checks: name -> (test on the region, what is missing when it fails). Config only (module docstring).
CHECKS = {
    "osm_mask": (lambda r: r.rules.get("mask") in OSM_MASKS,
                 "no OSM mask (rules.mask osm-coastline or osm-land-polygons)"),
    "enc": (lambda r: bool(r.rules.get("marine_layers")), "no NOAA ENC charts (rules.marine_layers)"),
    "osm_extract": (lambda r: bool(r.rules.get("osm_extract")),
                    "no single Geofabrik extract (rules.osm_extract); marine.osm reads one extract"),
    "sdb_settings": (lambda r: bool(r.rules.get("sdb")),
                     "no satellite-depth settings (rules.sdb: Sentinel-2 scene plan, shallow mask, ICESat-2 bins, "
                     "tide shift)"),
    "gebco": (lambda r: bool((r.rules.get("sdb") or {}).get("gebco")), "no GEBCO grid (rules.sdb.gebco)"),
    "reef_atlas": (lambda r: bool(r.rules.get("reef_atlas")),
                   "no Allen Coral Atlas geomorphic map for the region (rules.reef_atlas)"),
    "dem": (lambda r: bool(r.states), "no 3DEP state list (states)"),
    "imagery_source": (lambda r: bool(r.states), "no NAIP coverage (NAIP covers US states only; states)"),
    "nwi_states": (lambda r: r.id in _nwi_states(), "no entry in config/vegetation.yaml nwi_states"),
}


def _region_lists(region: Region) -> dict:
    """The region's pipelines block, with each missing pipeline (not studies) taken from its template."""
    own = dict(region.pipelines or {})
    if region.template:
        from .regions import load
        tpl = load()[region.template]
        for p in ("marine", "land"):
            if p not in own and p in (tpl.pipelines or {}):
                own[p] = tpl.pipelines[p]
    return own


def _entries(items) -> list[tuple[str, dict]]:
    out = []
    for it in items or []:
        if isinstance(it, str):
            out.append((it, {}))
        elif isinstance(it, dict) and len(it) == 1:
            (k, v), = it.items()
            out.append((k, dict(v or {})))
        else:
            raise ValueError(f"pipelines entry {it!r}: a step id or {{step id: {{params}}}}")
    return out


def _check(region: Region, step: dict, on: set[str]) -> str | None:
    """None when every need passes, else why the step is skipped."""
    for n in step.get("needs") or []:
        if n in CHECKS:
            ok, why = CHECKS[n]
            if not ok(region):
                return why
        elif n not in on:
            return f"needs step {n} (off)"
    return None


def plan(region: Region) -> dict:
    """{"steps": {step id: params} in catalogue order, "runs": [pipeline step names], "skipped": {step id: why}}."""
    defs = step_defs()
    lists = _region_lists(region)
    steps: dict[str, dict] = {}
    skipped: dict[str, str] = {}
    for s in catalogue()["base"]:
        why = _check(region, s, set(steps))
        if why is None:
            steps[s["id"]] = copy.deepcopy(s.get("params") or {})
        else:
            skipped[s["id"]] = why
    for p in PIPELINES:
        entries = _entries(lists.get(p))
        named = {k: v for k, v in entries}
        for k in named:
            if k != "default" and (k not in defs or defs[k]["group"] != p):
                raise ValueError(f"{region.id}: pipelines.{p} names {k!r}, not a {p} step in pipelines.yaml")
        dflt = "default" in named
        for s in catalogue()[p]:
            sid = s["id"]
            params = {**copy.deepcopy(s.get("params") or {}), **named.get(sid, {})}
            if sid in named:
                why = _check(region, s, set(steps)) if dflt else _needs_steps(s, set(steps))
                if why is not None:
                    raise ValueError(f"{region.id}: pipelines.{p} turns {sid} on but {why}")
                steps[sid] = params
            elif dflt:
                if s.get("default") is False:
                    skipped[sid] = "not on by default (one-region code or a study): name it to turn it on"
                    continue
                why = _check(region, s, set(steps))
                if why is None:
                    steps[sid] = params
                else:
                    skipped[sid] = why
    runs = [r for sid in steps for r in defs[sid].get("runs") or []]
    return {"steps": steps, "runs": list(dict.fromkeys(runs)), "skipped": skipped}


def _needs_steps(step: dict, on: set[str]) -> str | None:
    """Explicit lists are not checked against the config checks (today's packs predate them), only against the steps
    they depend on."""
    for n in step.get("needs") or []:
        if n not in CHECKS and n not in on:
            return f"needs step {n} (off)"
    return None


@functools.lru_cache(maxsize=None)
def _plan_by_id(region_id: str) -> dict:
    from .regions import get
    return plan(get(region_id))


@functools.lru_cache(maxsize=1)
def _all_runs() -> frozenset:
    return frozenset(r for s in step_defs().values() for r in s.get("runs") or [])


def on(region: Region, step_name: str) -> bool:
    """True when the pipeline step `<group>.<step>` runs for this region. A step no config step names runs everywhere
    (as a Step without regions did before 0056); tests/test_pipelines.py checks every real step is named."""
    return step_name not in _all_runs() or step_name in plan(region)["runs"]


def has(region_id: str, step_id: str) -> bool:
    return step_id in _plan_by_id(region_id)["steps"]


def params(region_id: str, step_id: str) -> dict:
    """The step's parameters for the region (defaults, then the region's own); KeyError when the step is off."""
    return _plan_by_id(region_id)["steps"][step_id]


def regions_with(step_id: str) -> set[str]:
    """Every region of regions.yaml whose plan turns the step on."""
    from .regions import load
    return {rid for rid in load() if has(rid, step_id)}


def report(region: Region) -> dict:
    p = plan(region)
    defs = step_defs()
    return {"region": region.id,
            "on": [{"step": sid, "group": defs[sid]["group"], "runs": defs[sid].get("runs", []),
                    "cli": defs[sid].get("cli", []), "viewer": bool(defs[sid].get("viewer")),
                    **({"params": prm} if prm else {})} for sid, prm in p["steps"].items()],
            "skipped": [{"step": sid, "group": defs[sid]["group"], "why": why} for sid, why in p["skipped"].items()]}


def main(argv: list[str]) -> int:
    import argparse
    from .regions import get
    ap = argparse.ArgumentParser(prog="python -m gisnav.pipelines")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("plan", help="steps on (with parameters) and steps skipped for a region")
    pl.add_argument("--region", required=True)
    pl.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rep = report(get(a.region))
    if a.json:
        print(json.dumps(rep, indent=1))
        return 0
    print(f"{rep['region']}: {len(rep['on'])} steps on, {len(rep['skipped'])} skipped")
    for s in rep["on"]:
        how = "viewer" if s["viewer"] else ", ".join(s["runs"] + s["cli"]) or "assemble"
        print(f"  on    {s['group']:<7} {s['step']:<20} {how}")
    for s in rep["skipped"]:
        print(f"  skip  {s['group']:<7} {s['step']:<20} {s['why']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
