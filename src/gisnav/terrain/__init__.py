"""Terrain and depth (workstream C): hillshade, contours, terrain-RGB, slope, topobathy, lake bathymetry.

Steps (python -m gisnav build --region <id> --layers terrain):
  terrain.dem         3DEP 1/3" COG windows -> zoom-grid DEMs (EPSG:3857, tile aligned)
  terrain.hillshade   raster, land only (SF: clipped to land_clip)
  terrain.contours    vector; GY 40 ft / 200 ft index, SF 1 ft / 5 ft index (SF clipped to land_clip)
  terrain.slope       GY only: slope bands 27-29, 30-34, 35-45, 46+ deg
  terrain.terrain_rgb raster-dem (optional layer; size measured)
  terrain.lake_bathy  GY only: published lake surveys -> depth areas + depth contours
  terrain.topobathy   SF only: NCEI CUDEM 1/9" topobathy for the biscayne-bay sub-box
  terrain.manifest    data/work/<region>/terrain/manifest-part.json
"""
from ..pipeline import Step
from . import build

GY, SF = "greater-yellowstone", "south-florida"


def _lake(ctx):
    """Yellowstone Lake (GY's own survey) for GY; published bathymetry grids (rules.lake_grids) elsewhere."""
    if ctx.region.id == GY:
        from . import lakes
        lakes.step_lake_bathy(ctx)
    elif ctx.region.rules.get("lake_grids"):
        from . import lakegrid
        lakegrid.step_lake_grids(ctx)
    else:
        ctx.log("  no lake bathymetry for this region")


def _topobathy(ctx):
    from . import topobathy
    topobathy.step_topobathy(ctx)


STEPS: list[Step] = [
    Step("terrain.dem", build.step_dem, {GY, SF}),
    Step("terrain.hillshade", build.step_hillshade, {GY, SF}, ["terrain.dem"]),
    Step("terrain.contours", build.step_contours, {GY, SF}, ["terrain.dem"]),
    Step("terrain.slope", build.step_slope, {GY}, ["terrain.dem"]),
    Step("terrain.terrain_rgb", build.step_terrain_rgb, {GY, SF}, ["terrain.dem"]),
    Step("terrain.lake_bathy", _lake, {GY}),
    Step("terrain.topobathy", _topobathy, {SF}, exact=True),
    Step("terrain.manifest", build.step_manifest, {GY, SF}),
]
