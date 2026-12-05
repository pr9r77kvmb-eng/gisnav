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


@pytest.mark.pack
@sf
def test_owner_miami_key_largo_finds_a_passage(sf_cases):
    """Owner screenshot 2026-12-03-sf-route-no-passage-miami-keylargo.png: 'no passage through charted water'. The
    coarse search hit its 500 k cap; with 700 k on legs up to 120 km and least-shallow repairs the leg is found, at a
    sane length (the 3 s bench limit: test_sf_case_within_bench_time)."""
    c = sf_cases["sf-owner-miami-florida-bay"]
    assert not c["before"]["found"]
    a = c["after"]
    assert a["found"]
    straight = 109.0
    assert a["km"] < 1.3 * straight
    assert a["shallow_km"] < 15            # 11.6 km red as built: Biscayne Bay and the Florida Bay end


@pytest.mark.pack
@sf
@pytest.mark.parametrize("name", ["sf-miami-biscayne", "sf-jewfish-creek", "sf-card-sound", "sf-keys-ocean"])
def test_south_florida_legs_unchanged_or_better(sf_cases, name):
    b, a = sf_cases[name]["before"], sf_cases[name]["after"]
    assert b["found"] and a["found"]
    assert a["km"] <= 1.05 * b["km"]
    assert a["shallow_km"] <= b["shallow_km"] + 0.05
    assert a["channel_km"] >= b["channel_km"] - 0.05


@pytest.mark.pack
@sf
def test_channel_share_rises_where_there_are_channels(sf_cases):
    gained = sum(sf_cases[n]["after"]["channel_km"] - sf_cases[n]["before"]["channel_km"]
                 for n in ("sf-miami-biscayne", "sf-jewfish-creek", "sf-card-sound"))
    assert gained > 5


# Stored baseline (km, red km, hard-bottom km) of the three owner Bahamas cases at 4 ft, measured 2026-12-04 with this
# checkout's router on the 0.1.21 rasters (depth-channels.pmtiles from the sdbgrid0122 .. channels0122 job chain:
# decision 0051 satellite routing, GEBCO deep water, the owner-validated Little Bahama Bank tiles). Re-baselined as
# after the 0.1.18 rebuild (owner accepted that default, item 10), same limits. Against the 0.1.18 numbers:
# Sweetings - Moore's unchanged (47.275, 2.457, 0); Cat Cay - Bimini east 41.328 km with 32.191 km red -> 50.914 km
# with none (hard 2.051 -> 1.847); Andros - Nicholl's 56.935 km, 1.247 red -> 55.929 km, none.
BH_BASELINE = {
    "bh-sweetings-moores": (47.275, 2.457, 0.0),
    "bh-cat-cay-bimini-east": (50.914, 0.0, 1.847),
    "bh-andros-nicholls": (55.929, 0.0, 25.036),
}


@pytest.mark.pack
@bh
@pytest.mark.parametrize("name", list(BH_BASELINE))
def test_owner_bahamas_cases_unchanged(bh_cases, name):
    """The routes stay those measured on the 0.1.21 rasters (BH_BASELINE, 2026-12-04): same length within 2 %, red and
    hard-bottom length within 0.1 km (Cat Cay - Bimini east: red within 0.5 km, as before). Cat Cay - Bimini east runs
    along the owner's accepted lines (decision 0048), which carry no coral cost since decision 0050 item 3; Andros -
    Nicholls follows the owner's reviewed line inside the reef over more mapped coral: its coral length is reported,
    not bounded; length and red are."""
    km, red, hard = BH_BASELINE[name]
    a = bh_cases[name]["after"]
    assert a["found"]
    assert a["km"] <= 1.02 * km
    assert a["shallow_km"] <= red + (0.5 if name == "bh-cat-cay-bimini-east" else 0.1)
    if name != "bh-andros-nicholls":
        assert a["hard_km"] <= hard + 0.1


# Timing (the 3 s bench limit per leg) is its own test, apart from the route checks above, so a timing waiver can
# deselect it (-m "not timing", or GISNAV_TIMING_WAIVER=1) without skipping a route check.
# Owner timing waiver (2026-12-05, box conductor session): Miami - Florida Bay is over 3 s on the loaded box (3.8 s
# here); its route check (test_owner_miami_key_largo_finds_a_passage) is separate. Remove the skip with the waiver.
MIAMI_WAIVED = pytest.mark.skip(reason="owner timing waiver 2026-12-05: Miami - Florida Bay over 3 s on the box")
SF_TIMED = ["sf-owner-key-largo", pytest.param("sf-owner-miami-florida-bay", marks=MIAMI_WAIVED), "sf-miami-biscayne",
            "sf-jewfish-creek", "sf-card-sound", "sf-keys-ocean"]


@pytest.mark.pack
@pytest.mark.timing
@sf
@pytest.mark.parametrize("name", SF_TIMED)
def test_sf_case_within_bench_time(sf_cases, name):
    a = sf_cases[name]["after"]
    assert a["found"] and max(a["ms"]) < 3000


@pytest.mark.pack
@pytest.mark.timing
@bh
@pytest.mark.parametrize("name", list(BH_BASELINE))
def test_bh_case_within_bench_time(bh_cases, name):
    a = bh_cases[name]["after"]
    assert a["found"] and max(a["ms"]) < 3000
