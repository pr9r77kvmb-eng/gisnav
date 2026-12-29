"""Satellite-derived bathymetry (SDB): Sentinel-2 reflectance -> depth, calibrated and checked with ICESat-2 ATL24 laser
bathymetry (decision 0032, the Bahamas banks; decision 0052, part of Florida Bay by the same method, on the map only).

    python -m gisnav.sdb mask            # south-florida: layer `shallow` of mask.gpkg from the ENC (bahamas: depthmask)
    python -m gisnav.sdb refl            # 20 m reflectance median per MGRS tile (reads Earth Search COGs)
    python -m gisnav.sdb atl24           # ICESat-2 ATL24 bins over the shallow mask (OpenAltimetry, no account)
    python -m gisnav.sdb fit             # calibration + held-out-track validation report
    python -m gisnav.sdb grid            # depth raster per tile
    python -m gisnav.sdb layers          # contours, depth areas, routing depth
    python -m gisnav.sdb size|refl|fit|grid --res 10     # the same at 10 m for the region's 10 m tiles
    every command takes --region (default bahamas)

refl and atl24 are detached jobs that read the network; the others are local.

Regions: every region with a `rules.sdb` block in regions/regions.yaml (`settings`). The commands work on the current
region (`use`, `using`, `region`), bahamas unless a caller sets another; process pools pass it to their workers.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass

REGION = "bahamas"                  # the first SDB region and the default of every command


@dataclass(frozen=True)
class Settings:
    """rules.sdb of a region (regions/regions.yaml)."""
    region: str
    s2_job: str                     # s2.Job name of the reflectance scene plan
    mask: str                       # how layer `shallow` of mask.gpkg is made: gebco (gisnav.depthmask), enc (sdb.mask)
    depth_cap_m: float
    gebco: str | None               # GEBCO grid under data/raw/gebco: the fit report's baseline; None = no baseline
    atl24_dir: str                  # ICESat-2 bins under data/raw/icesat2-atl24/<atl24_dir>
    z0: str                         # MLLW shift: tile (one value per MGRS tile) or pixel (nearest stations per pixel)
    tiles_10m: tuple
    route_only: tuple               # decision 0051 item 1
    owner_gate: tuple               # decision 0051 item 6
    water: str                      # the water the layers cover, for the manifest description
    ship: bool = False              # satellite depths reach the pack and the router (has_sdb, sdb.layers); off unless
                                    # the region's decision says so (south-florida: 0052, Florida Bay)
    dropped_passes: tuple = ()      # "tile:track:date" laser passes left out of a tile (decision 0058, sdb.passes)
    check_dropped_passes: tuple = ()  # "track:date:south:north" laser left out of the open-places check only (0063 item 9)
    hold_tiles: tuple = ()          # tiles kept blank although their own score passes: they failed on other evidence (0058)
    added_dates: tuple = ()         # tiles that also fit and score the dates in bins-extra (decision 0058)
    extra_inputs: tuple = ()        # outside depth grids as extra model inputs, richest level first (0059, sdb.extra)
    extra_ramp_m: tuple = ()        # today's estimate up to the first depth, the new one from the second (empty: new)
    extra_keep: tuple = ()          # tiles that keep the model without extra inputs
    extra_relief_m: float = 0.0     # no extra input where the first grid changes by more than this around a pixel (0: no limit)
    charted_fit: tuple = ()         # tiles also fitted to the charted soundings of a lidar survey (0063, sdb.charted)
    depth_corrections: str = ""     # curated/<file>: listed corrections of the estimate (sdb.corrections)
    depth_warnings: str = ""        # curated/<file>: places old charts or a laser survey contradict (gisnav.depthwarn, 0061)
    second_opinion: bool = False    # also warn where the Thomas grid reads over 1 m shallower (0061: off, failed its test)
    chart_gate: bool = False        # second gate: charted soundings per sub-area of each tile (grid.chart_gate)
    draw_areas: str = ""            # curated/<file>: the only places a depth is drawn (0052: squares a laser survey checked); empty = all
    routing: bool = True            # may the shipped depths reach the router? (0052, Florida Bay: on the map only)
    check_note: str = ""            # an independent check of the drawn depths, for the manifest notes
    card: dict | None = None        # words of the tap card where the routing raster has no satellite depth ({error, warning})


def _load() -> dict[str, Settings]:
    from ..regions import load
    out = {}
    for rid, r in load().items():
        s = r.rules.get("sdb")
        if not s:
            continue
        out[rid] = Settings(region=rid, s2_job=str(s["s2_job"]), mask=str(s["mask"]),
                            depth_cap_m=float(s["depth_cap_m"]), gebco=s.get("gebco") or None,
                            atl24_dir=str(s.get("atl24_dir") or ""), z0=str(s.get("z0") or "tile"),
                            tiles_10m=tuple(str(c) for c in s.get("tiles_10m") or ()),
                            route_only=tuple(str(c) for c in s.get("route_only") or ()),
                            owner_gate=tuple(str(c) for c in s.get("owner_gate") or ()),
                            dropped_passes=tuple(str(c) for c in s.get("dropped_passes") or ()), water=str(s["water"]),
                            ship=s.get("ship") is True,
                            check_dropped_passes=tuple(str(c) for c in s.get("check_dropped_passes") or ()),
                            hold_tiles=tuple(str(c) for c in s.get("hold_tiles") or ()),
                            added_dates=tuple(str(c) for c in s.get("added_dates") or ()),
                            extra_inputs=tuple(str(c) for c in s.get("extra_inputs") or ()),
                            extra_ramp_m=tuple(float(v) for v in s.get("extra_ramp_m") or ()),
                            extra_keep=tuple(str(c) for c in s.get("extra_keep") or ()),
                            extra_relief_m=float(s.get("extra_relief_m") or 0),
                            charted_fit=tuple(str(c) for c in s.get("charted_fit") or ()),
                            depth_corrections=str(s.get("depth_corrections") or ""),
                            depth_warnings=str(s.get("depth_warnings") or ""), second_opinion=s.get("second_opinion") is True,
                            chart_gate=s.get("chart_gate") is True, draw_areas=str(s.get("draw_areas") or ""),
                            routing=s.get("routing", True) is True, check_note=str(s.get("check_note") or ""),
                            card=dict(s["card"]) if s.get("card") else None)
    return out


_SETTINGS = _load()
REGIONS = tuple(_SETTINGS)
_current = [REGION]


def settings(region_id: str | None = None) -> Settings:
    rid = region_id or _current[0]
    if rid not in _SETTINGS:
        raise ValueError(f"no satellite depths for region {rid!r} (regions.yaml rules.sdb): {', '.join(REGIONS)}")
    return _SETTINGS[rid]


def region() -> str:
    """The region the sdb commands work on."""
    return _current[0]


def use(region_id: str) -> Settings:
    s = settings(region_id)
    _current[0] = region_id
    return s


@contextlib.contextmanager
def using(region_id: str):
    old = _current[0]
    use(region_id)
    try:
        yield settings(region_id)
    finally:
        _current[0] = old


def held(region_id: str | None = None) -> str | None:
    """Why the region's satellite depths may not reach the pack or the router (rules.sdb.ship is not true), else None.
    The rasters, the fit and the checks can still be built; nothing reads them into a product."""
    s = settings(region_id)
    if s.ship:
        return None
    return (f"{s.region}: satellite depths are held (regions.yaml rules.sdb.ship is not true; decision 0052). "
            f"Set ship: true only on the owner's answer")


def routes(region_id: str | None = None) -> bool:
    """The region's satellite depths may reach the router: shipped, and not for the map only (rules.sdb.routing)."""
    return settings(region_id).routing and held(region_id) is None


def refuse_if_held() -> None:
    """Commands that write pack or router files (layers, routing, retile) stop on a held region."""
    why = held()
    if why:
        raise SystemExit(why)


def _run(ctx) -> None:
    """sdb.layers: package the depth rasters (built by the detached steps above) into the pack. Local only."""
    if ctx.tiny_bbox:
        ctx.log("sdb.layers skipped: tiny-bbox runs do not build satellite depths")
        return
    why = held(ctx.region.id)
    if why:
        ctx.log(f"sdb.layers skipped: {why}")
        return
    with using(ctx.region.id):
        from . import grid, layers
        if not any(grid.workdir().glob("*.tif")):
            ctx.log("sdb.layers skipped: no depth rasters (run python -m gisnav.sdb refl, atl24, fit, grid first)")
            return
        layers.build_all(ctx.log)


from ..pipeline import Step  # noqa: E402

STEPS = [Step("sdb.layers", _run, requires=["marine.depth"])]     # regions: pipelines step satellite_depths (0056)
