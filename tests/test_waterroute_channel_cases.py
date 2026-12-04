"""Decision 0047 on the real rasters (skipped where they are not built): the owner's South Florida cases follow the
channel and find a passage, four more South Florida legs and the owner's Bahamas cases are unchanged or better,
against main's router (channel_cases.BASE_REV) on the rasters before 0047. End points: gisnav.channel_cases."""
import math

import pytest

from gisnav import channel_cases as CC

pytest.importorskip("playwright.sync_api")


def _built(region):
    b, a = CC.rasters(region)
    gp = CC.paths.work(region, "channels") / "channels.gpkg"
    return b.exists() and a.exists() and gp.exists()


sf = pytest.mark.skipif(not _built(CC.SF), reason="south-florida rasters before / after 0047 not built")
bh = pytest.mark.skipif(not _built(CC.BH), reason="bahamas rasters before / after 0047 not built")


@pytest.fixture(scope="module")
def sf_cases():
    return CC.run([n for n, (r, _) in CC.CASES.items() if r == CC.SF], log=lambda *_: None, write=False)


@pytest.fixture(scope="module")
def bh_cases():
    return CC.run([n for n, (r, _) in CC.CASES.items() if r == CC.BH], log=lambda *_: None, write=False)


def _min_dist_m(pieces, pt):
    """Distance (m) from pt to the drawn route."""
    import geopandas as gpd
    import shapely
    lines = [shapely.LineString(p["coords"]) for leg in pieces for p in leg if len(p["coords"]) > 1]
    g = gpd.GeoSeries(lines + [shapely.Point(pt)], crs=4326).to_crs(32617)
    return float(min(g.iloc[i].distance(g.iloc[-1]) for i in range(len(lines))))


@pytest.mark.pack
@sf
def test_owner_key_largo_leg_follows_the_icw(sf_cases):
    """Owner screenshot 2026-12-03-sf-route-misses-channel.png (4 ft): the route crossed the 0-2 ft flats beside the
    marked ICW. Before 0047 main finds no passage at all from Blackwater Sound (the dredged Grouper Creek and
    Tarpon Basin channels read 0-3 ft at their edges); after, the route runs Dusenbury Creek - Tarpon Basin - Grouper
    Creek, mostly inside the channel, red only where the chart is shallower than 4 ft."""
    c = sf_cases["sf-owner-key-largo"]
    assert not c["before"]["found"]
    a = c["after"]
    assert a["found"] and a["km"] < 13
    assert a["channel_km"] >= 0.55 * a["km"]
    # points of the ENC recommended track "Intracoastal Waterway": Dusenbury Creek, the Tarpon Basin - Buttonwood
    # Sound cut, the Grouper Creek channel; within the 50 m band that counts as channel (channels.TRACK_M)
    for pt in ((-80.42512, 25.13967), (-80.43495, 25.12729), (-80.44699, 25.11999)):
        assert _min_dist_m(a["pieces"], pt) < 50
    assert max(a["ms"]) < 3000


@pytest.mark.pack
@sf
def test_owner_miami_key_largo_finds_a_passage(sf_cases):
    """Owner screenshot 2026-12-03-sf-route-no-passage-miami-keylargo.png: 'no passage through charted water'. The
    coarse search hit its 500 k cap; with 700 k on legs up to 120 km and least-shallow repairs the leg is found, at a
    sane length and within the 3 s bench limit."""
    c = sf_cases["sf-owner-miami-florida-bay"]
    assert not c["before"]["found"]
    a = c["after"]
    assert a["found"]
    straight = 109.0
    assert a["km"] < 1.3 * straight
    assert a["shallow_km"] < 15            # 11.6 km red as built: Biscayne Bay and the Florida Bay end
    assert max(a["ms"]) < 3000


@pytest.mark.pack
@sf
@pytest.mark.parametrize("name", ["sf-miami-biscayne", "sf-jewfish-creek", "sf-card-sound", "sf-keys-ocean"])
def test_south_florida_legs_unchanged_or_better(sf_cases, name):
    b, a = sf_cases[name]["before"], sf_cases[name]["after"]
    assert b["found"] and a["found"]
    assert a["km"] <= 1.05 * b["km"]
    assert a["shallow_km"] <= b["shallow_km"] + 0.05
    assert a["channel_km"] >= b["channel_km"] - 0.05
    assert max(a["ms"]) < 3000


@pytest.mark.pack
@sf
def test_channel_share_rises_where_there_are_channels(sf_cases):
    gained = sum(sf_cases[n]["after"]["channel_km"] - sf_cases[n]["before"]["channel_km"]
                 for n in ("sf-miami-biscayne", "sf-jewfish-creek", "sf-card-sound"))
    assert gained > 5


@pytest.mark.pack
@bh
@pytest.mark.parametrize("name", ["bh-sweetings-moores", "bh-cat-cay-bimini-east", "bh-andros-nicholls"])
def test_owner_bahamas_cases_unchanged(bh_cases, name):
    """The routes stay those of 0044: same length within 2 %, red and hard-bottom length within 0.1 km. Exception:
    Cat Cay - Bimini east now runs along the owner's accepted lines (review import 2026-12-04, decision 0048), which
    cross the 0-18 ft chart band read as 0 ft until decision 0049's fill is built: red may grow by up to 0.5 km
    (33.09 against 32.90 km measured). Since decision 0050 item 3 (task owner-depth-over-satellite) a channel cell
    carries no coral cost, so Andros - Nicholls follows the owner's reviewed line inside the reef over more mapped
    coral (6.9 -> 10.8 km on the shipping raster): its coral length is reported, not bounded; length and red are."""
    b, a = bh_cases[name]["before"], bh_cases[name]["after"]
    assert b["found"] and a["found"]
    assert a["km"] <= 1.02 * b["km"]
    assert a["shallow_km"] <= b["shallow_km"] + (0.5 if name == "bh-cat-cay-bimini-east" else 0.1)
    if name != "bh-andros-nicholls":
        assert a["hard_km"] <= b["hard_km"] + 0.1
    assert max(a["ms"]) < 3000
