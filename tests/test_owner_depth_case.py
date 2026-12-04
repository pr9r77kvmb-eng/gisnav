"""Task owner-depth-over-satellite on the real rasters (skipped until a raster with the owner lift is built: the 0050
evaluation raster of gisnav.depthconf.evaluate, or the shipping chain after its jobs). Owner, 2026-12-03, east
Andros: a motor boat drawing 3-4 ft passes inside the reef from Staniard Creek to Fresh Creek. End points and the
inside test: gisnav.channel_cases.OWNER_CASES."""
import pytest

from gisnav import channel_cases as CC

pytest.importorskip("playwright.sync_api")
RAS = CC.owner_case_raster(CC.BH)
built = pytest.mark.skipif(RAS is None, reason="no bahamas raster with the owner lift built")


@pytest.fixture(scope="module")
def andros():
    return CC.owner_cases(["bh-east-andros-inside-reef", "bh-east-andros-inside-reef-line"], raster=RAS,
                          log=lambda *_: None, write=False)


@pytest.mark.pack
@built
@pytest.mark.parametrize("ft", ["3", "4"])
def test_east_andros_stays_inside_the_reef(andros, ft):
    """The conductor's end points: inside the reef at 3 and 4 ft, no red at 3 ft. At 4 ft the start (Staniard Creek,
    1.2 km west of the owner line, read 3.6-4 ft as the estimate less 1 ft) has no 4 ft way to the line, so the leg is
    the least-shallow route (red at the approach and where it cuts a corner); owner question in decision 0050."""
    d = andros["bh-east-andros-inside-reef"]["drafts"][ft]
    assert d["found"] and (ft == "4" or d["shallow_km"] == 0)
    assert d["inside"], f"route runs {d['max_east_m']} m east of the owner line"
    assert d["km"] < 19.4                               # the outer strip measured by the conductor: 19.4 km at 3 ft


@pytest.mark.pack
@built
@pytest.mark.parametrize("ft", ["3", "4"])
def test_east_andros_owner_line_ends_inside_no_red(andros, ft):
    d = andros["bh-east-andros-inside-reef-line"]["drafts"][ft]
    assert d["found"] and d["shallow_km"] == 0 and d["inside"]


@pytest.mark.pack
@built
def test_east_andros_at_5_ft_is_routed(andros):
    for c in andros.values():
        assert c["drafts"]["5"]["found"]                # outside or with red: either is allowed (owner vouches 4 ft)
