"""Long sea legs (owner, 2026-12-05: the browser router gave up on Bimini - Chub Cay without the owner line): the
coarse search cap now grows with the leg's length (viewer/waterrouting.js coarseCap, docs/bimini-chub-dog-leg.md).

The case runs on the built Bahamas pack raster with the owner channel rt-bimini-chub-bank taken out of its channel
plane (channels.routing_without, a copy in a temporary folder; the pack is not changed), at the app's defaults. Before
the change it found no route ("no passage through charted water": the 500 k coarse cap of legs over 120 km was hit in
every window). Now it finds 139.4 km (the same route as with a flat 2 M cap), but up to 7.1 km north of the owner's red
line in mid-bank: that is the cost model's choice, not the search limit's (xfail below)."""
import pytest

from gisnav import channels as CH
from gisnav import paths

import test_waterroute_owner_route_cases as OR

pytest.importorskip("playwright.sync_api")

GPKG = paths.work("bahamas", "channels") / "channels.gpkg"
built = pytest.mark.skipif(not (OR.RASTER.exists() and OR.MARINE.exists() and GPKG.exists()),
                           reason="Bahamas pack or its channels.gpkg not built")
LEN_MAX = 1.15            # route length over the red line's span / red line length (brief, 2026-12-05)


@pytest.fixture(scope="module")
def no_owner_line(tmp_path_factory):
    out = tmp_path_factory.mktemp("long-leg") / "depth-no-bimini-chub.pmtiles"
    rep = CH.routing_without(OR.RASTER, GPKG, {"rt-bimini-chub-bank"}, out)
    assert rep["dropped"] == 1 and rep["tiles_changed"] > 0
    return out


def _route(raster):
    from gisnav import routebench as RB
    return RB.run_legs([tuple(OR.BIMINI_CHUB)], OR.DFT, raster, {})[0]


@pytest.fixture(scope="module")
def route(no_owner_line):
    return _route(no_owner_line)


@pytest.mark.pack
@built
def test_bimini_chub_cay_found_without_the_owner_line(route):
    """Found at 4 ft with the defaults (2026-12-05: 139.4 km, 0.30 km red), within 1.15 x the red line's length over
    its span (1.03), with next to nothing drawn red."""
    assert route["found"], route["reason"]
    off, back, ratio = OR.offsets(route["coords"], OR._red()[0])
    assert ratio <= LEN_MAX
    assert route["km"] <= 1.15 * 134.4                   # the straight line is 134.4 km
    assert route["shallow_km"] < 0.5


@pytest.mark.pack
@built
@pytest.mark.xfail(strict=True, reason="cost model, not search limit: without the owner line the cheapest route "
                   "runs up to 7.1 km north of the red line in mid-bank (the same route with a 2 M cap); with "
                   "channels off it is 2.6 km. Owner question, docs/bimini-chub-dog-leg.md")
def test_bimini_chub_cay_without_the_owner_line_keeps_to_the_red_line(route):
    """The owner-route case's tolerance (500 m from the red line and back) without the owner line."""
    assert route["found"]
    off, back, _ = OR.offsets(route["coords"], OR._red()[0])
    assert off <= OR.MAX_OFFSET_M and back <= OR.MAX_OFFSET_M
