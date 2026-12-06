"""Satellite-derived bathymetry (SDB): Sentinel-2 reflectance -> depth, calibrated and checked with ICESat-2 ATL24 laser
bathymetry (decision 0032, the Bahamas banks; decision 0052 PROPOSED, South Florida by the same method).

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
                            owner_gate=tuple(str(c) for c in s.get("owner_gate") or ()), water=str(s["water"]))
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


def _run(ctx) -> None:
    """sdb.layers: package the depth rasters (built by the detached steps above) into the pack. Local only."""
    if ctx.tiny_bbox:
        ctx.log("sdb.layers skipped: tiny-bbox runs do not build satellite depths")
        return
    with using(ctx.region.id):
        from . import grid, layers
        if not any(grid.workdir().glob("*.tif")):
            ctx.log("sdb.layers skipped: no depth rasters (run python -m gisnav.sdb refl, atl24, fit, grid first)")
            return
        layers.build_all(ctx.log)


from ..pipeline import Step  # noqa: E402

STEPS = [Step("sdb.layers", _run, regions=set(REGIONS), exact=True, requires=["marine.depth"])]
