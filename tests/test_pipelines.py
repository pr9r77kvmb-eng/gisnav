"""Decision 0056: marine and land pipelines by config. The live packs' build plans are what they were before the
change (pinned from main f266cdc); salish-cascades, the pilot, changes only where the decision says."""
import json

import pytest

from gisnav import paths, pipeline, pipelines, regions
from gisnav.regions import Box, Region

PINNED = paths.REPO / "tests" / "fixtures" / "pipeline-plan-pinned-20261207.json"
LIVE = ("bahamas", "south-florida", "greater-yellowstone", "canyon-country", "sierra-tahoe")
SC = "salish-cascades"


def effective(rid: str) -> dict:
    """The plan as the code reads it: pipeline steps that apply, the module tables the CLI and assemble steps gate on,
    and the per-region parameters (the same fields the pinned file holds)."""
    from gisnav import bottom, channelnet, channels, deepwater, reef, sdb
    from gisnav import land as gland
    from gisnav.imagery import water as W
    from gisnav.regions import setting
    r = regions.get(rid)
    steps = pipeline.load_steps(pipeline.GROUPS)
    s = sdb._SETTINGS.get(rid)
    try:
        zmax = setting(W.ZMAX, rid)
    except KeyError:
        zmax = None
    return {
        "steps": sorted(st.name for st in steps if st.applies(r)),
        "gates": {
            "channels": rid in channels.REGIONS, "channelnet": channelnet.SHIP_REGIONS.get(rid),
            "reef_areas": reef.AREAS.get(rid), "reef_banks": reef.BANKS.get(rid), "deepwater": rid in deepwater.REGIONS,
            "bottom": rid == bottom.REGION, "sdb": rid in sdb.REGIONS, "land_mask_clip": gland.clip_to_mask(r),
            "land_agency": gland.agency_on(r)},
        "params": {
            "imagery_water": W.BUILDS.get(rid), "imagery_zmax": zmax,
            "sdb": None if s is None else {k: (list(v) if isinstance(v, tuple) else v) for k, v in s.__dict__.items()},
            "channels_attribution": channels.ATTRIBUTION.get(rid)},
    }


@pytest.fixture(scope="module")
def pinned():
    return json.loads(PINNED.read_text(encoding="utf-8"))


# decision 0058 (owner, 2026-12-25): a rough laser pass leaves two tiles, so 17RQL passes and is no longer routing-only; 18RVN
# uses the dates added for it. The pinned file stays as it was; the decided changes are named here.
SDB_0058 = {"bahamas": {"dropped_passes": ["17RQK:370:2024-10-10", "17RQL:370:2024-10-10",
                                           "17QPG:1376:2018-12-27", "17RPH:1376:2018-12-27"],    # owner item 52
                        "hold_tiles": ["17QPG"], "added_dates": ["18RVN"],
                        "route_only": []},
            "south-florida": {"dropped_passes": [], "hold_tiles": [], "added_dates": []}}
# decision 0059 (owner, 2026-12-25): two outside depth grids as model inputs and a list of corrections, in the Bahamas only; Bimini
# (17RPJ) is drawn, at 20 m only
SDB_0059 = {"south-florida": {"extra_inputs": [], "extra_ramp_m": [], "extra_keep": [], "extra_relief_m": 0.0, "depth_corrections": ""},
            "bahamas": {"extra_inputs": ["tcarta", "thomas"], "extra_ramp_m": [2.0, 4.0], "extra_keep": ["17RPL", "18RUP"],
                        "extra_relief_m": 3.0, "depth_corrections": "bahamas-depth-corrections.geojson"}}
# decision 0061: a curated list of depth warnings in the Bahamas; the second opinion failed its test and is off
SDB_0061 = {"south-florida": {"depth_warnings": "", "second_opinion": False},
            "bahamas": {"depth_warnings": "bahamas-depth-warnings.geojson", "second_opinion": False}}
# decision 0063: one tile is also fitted to NOAA's lidar soundings
SDB_0063 = {"south-florida": {"charted_fit": []}, "bahamas": {"charted_fit": ["17QNG"]}}
# 0063 item 9 (owner, 2026-12-26): one laser pass out of the open-places check west of Andros, not out of the fit
SDB_0063_ITEM_9 = {"south-florida": {"check_dropped_passes": []},
                   "bahamas": {"check_dropped_passes": ["1315:2018-12-23:24.37:24.48"]}}
# decision 0052 (owner, 2026-12-28): Florida Bay ships, on the map only, in the squares of one curated file
SDB_0052 = {"south-florida": {"ship": True, "routing": False, "draw_areas": "south-florida-sdb-squares.geojson",
                              "water": "part of Florida Bay that airborne laser surveys checked"},
            "bahamas": {"routing": True, "draw_areas": "", "check_note": "", "card": None}}


@pytest.mark.parametrize("rid", LIVE)
def test_live_pack_plans_unchanged(rid, pinned):
    want = json.loads(json.dumps(pinned[rid]))
    if rid in SDB_0058:
        want["params"]["sdb"].update(SDB_0058[rid])
        want["params"]["sdb"].update(SDB_0059[rid])
        want["params"]["sdb"].update(SDB_0061[rid])
        want["params"]["sdb"].update(SDB_0063[rid])
        want["params"]["sdb"].update(SDB_0063_ITEM_9[rid])
        want["params"]["sdb"].update(SDB_0052[rid])
        if rid == "south-florida":
            r = regions.load()[rid].rules["sdb"]                       # words only: the manifest's note and the tap card
            want["params"]["sdb"].update(check_note=r["check_note"], card=r["card"])
        if rid == "bahamas":
            want["params"]["sdb"]["tiles_10m"] = [c for c in want["params"]["sdb"]["tiles_10m"] if c != "17RPJ"]
    assert effective(rid) == want


def test_salish_changes_only_as_decided(pinned):
    """0056 pilot: the channels step (USACE NCF + ENC, data on hand) is new; the coast imagery is a second build of
    the imagery.water step (W.builds), so the step list and the lake build stay as they were."""
    want = json.loads(json.dumps(pinned[SC]))
    want["gates"]["channels"] = True
    want["params"]["channels_attribution"] = ("Channels: U.S. Army Corps of Engineers National Channel Framework; "
                                              "NOAA Office of Coast Survey ENC")
    assert effective(SC) == want
    from gisnav.imagery import water as W
    b = [x["step"] for x in W.builds(SC)]
    assert b == ["lake_imagery", "shallow_imagery"]
    coast = W.builds(SC)[1]
    assert coast["layer"] == "imagery-shallow" and coast["mask"] == "enc" and coast["depth_m"] == pytest.approx(6.096)
    assert coast["packager"] == "naip-store" and coast["inland"] is False


def test_salish_default_plan_lists_what_it_skips():
    p = pipelines.plan(regions.get(SC))
    on = set(p["steps"])
    assert {"chart", "depth_raster", "tides", "channels", "shallow_imagery", "declutter", "route_text"} <= on
    assert {"terrain", "slope", "lake_bathy", "land_features", "inland_water", "vegetation", "lake_imagery",
            "trails", "coast"} <= on
    skipped = set(p["skipped"])
    assert {"osm_hazards", "light_list", "deep_contours", "map_rocks", "depth_warnings", "coral_heads", "satellite_depths", "wide_band_fill", "deep_water", "hard_bottom", "connectors",
            "channel_network", "reef_zones", "topobathy"} == skipped
    assert "rules.sdb" in p["skipped"]["satellite_depths"]
    assert not on & skipped


def test_every_step_name_in_config_exists():
    """Each `runs` entry names a real pipeline step and every pipeline step is in some config step."""
    names = {s.name for s in pipeline.load_steps(pipeline.GROUPS)}
    runs = {r for s in pipelines.step_defs().values() for r in s.get("runs") or []}
    assert runs == names


def test_every_region_resolves():
    for rid, r in regions.load().items():
        p = pipelines.plan(r)
        assert "mask" in p["steps"] and "assemble" in p["steps"], rid


def _r(rid, template="", pipes=None, rules=None):
    return Region(id=rid, name=rid, box=Box(0, 0, 1, 1), rules=rules or {}, must_contain=[], template=template,
                  pipelines=pipes or {}, states=["XX"])


def test_new_region_by_default_gets_what_its_config_supports():
    """A new coastal region with charts but no satellite depths: the marine pipeline's chart steps, channels and
    coast imagery; the Bahamas-only steps are skipped with a reason."""
    r = _r("new-coast", pipes={"marine": ["default"], "land": ["default"]},
           rules={"marine_layers": "ENC by bbox", "mask": "osm-land-polygons"})
    p = pipelines.plan(r)
    assert {"chart", "depth_raster", "tides", "channels", "shallow_imagery", "coast", "terrain"} <= set(p["steps"])
    assert "satellite_depths" in p["skipped"] and "vegetation" in p["skipped"]   # no nwi_states entry


def test_template_inherits_lists_but_not_studies():
    r = _r("canyon-like", template="greater-yellowstone")
    run = set(pipelines.plan(r)["runs"])
    assert {"terrain.dem", "terrain.slope", "imagery.water", "vegetation.cover"} <= run
    assert not {"imagery.download", "imagery.measure"} & run
    assert not any(n.startswith("marine.") for n in run)


def test_explicit_list_must_respect_step_needs():
    r = _r("bad", pipes={"marine": ["wide_band_fill"]})
    with pytest.raises(ValueError, match="satellite_depths"):
        pipelines.plan(r)


def test_unknown_or_wrong_pipeline_step_is_an_error():
    with pytest.raises(ValueError, match="not a land step"):
        pipelines.plan(_r("bad", pipes={"land": ["chart"]}))


def test_config_agrees_with_what_is_still_code():
    """Where a setting still lives outside pipelines (rules.sdb, bottom.REGION, nwi_states, rules.mask), the config
    turns the step on for exactly those regions (decision 0056, "Still region code")."""
    from gisnav import bottom, sdb
    from gisnav.mask import coast_regions
    assert pipelines.regions_with("satellite_depths") == set(sdb.REGIONS)
    assert pipelines.regions_with("hard_bottom") == {bottom.REGION}
    assert pipelines.regions_with("vegetation") == set(pipelines._nwi_states())
    assert pipelines.regions_with("coast") == coast_regions()
