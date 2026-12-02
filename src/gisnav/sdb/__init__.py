"""Satellite-derived bathymetry (SDB) for the Bahamas banks: Sentinel-2 reflectance -> depth, calibrated and checked
with ICESat-2 ATL24 laser bathymetry (decision 0032).

    python -m gisnav.sdb refl            # 20 m reflectance median per MGRS tile (reads Earth Search COGs)
    python -m gisnav.sdb atl24           # ICESat-2 ATL24 bins over the shallow mask (OpenAltimetry, no account)
    python -m gisnav.sdb fit             # calibration + held-out-track validation report
    python -m gisnav.sdb grid            # depth raster per tile
    python -m gisnav.sdb layers          # contours, depth areas, routing depth
    python -m gisnav.sdb size|refl|fit|grid --res 10     # the same at 10 m for the priority tiles (refl.P10M)

refl and atl24 are detached jobs that read the network; the others are local.
"""
REGION = "bahamas"


def _run(ctx) -> None:
    """sdb.layers: package the depth rasters (built by the detached steps above) into the pack. Local only."""
    from . import grid, layers
    if ctx.tiny_bbox:
        ctx.log("sdb.layers skipped: tiny-bbox runs do not build satellite depths")
        return
    if not any(grid.workdir().glob("*.tif")):
        ctx.log("sdb.layers skipped: no depth rasters (run python -m gisnav.sdb refl, atl24, fit, grid first)")
        return
    layers.build_all(ctx.log)


from ..pipeline import Step  # noqa: E402

STEPS = [Step("sdb.layers", _run, regions={REGION}, exact=True, requires=["marine.depth"])]
