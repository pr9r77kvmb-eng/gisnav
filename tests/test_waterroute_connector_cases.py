"""Bank connectors on the Bahamas pack (decision 0054 PROPOSED; pg-run #304, Fable verify #260 note 3; owner 2026-12-06
"Test them too"): the router as the app runs it, with the connector plane the app loads (routebench, connectors="auto":
the pack's routing/connectors.pmtiles, or the whole-region set staged for the next assemble with this very raster),
every drawn route checked cell by cell against the pack raster (routebench.check_route):
- never a stretch drawn as water (not red) over a cell under the slider or without data (this blocks a ship);
- no red over water the pack holds at the slider (red only on cells under the slider).
Legs: Bimini -> the Andros Town channel entrance at 3 and 4 ft (owner item 30), and the 13 bench legs of #259 / #260
(scripts/waterroute_bench/run_connectors.py) at their sliders."""
import sys

import pytest

from gisnav import paths

pytest.importorskip("playwright.sync_api")

RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
sys.path.insert(0, str(paths.REPO / "scripts" / "waterroute_bench"))


def _conn():
    from gisnav import connectors
    return connectors.for_pack("bahamas", paths.PACKS / "bahamas") if RASTER.exists() else None


needs = pytest.mark.skipif(not RASTER.exists(), reason="Bahamas pack not built")

AT_LEG = ((-79.300, 25.722), (-77.7816, 24.7268))      # Bimini; the Andros Town channel entrance, 18 dm (#259)


def _check(r, ft):
    from gisnav import routebench as RB
    return RB.check_route(r, RASTER, ft)


@pytest.mark.pack
@needs
def test_routebench_loads_the_connectors_the_app_would():
    """The pack has connectors, or the next assemble ships the staged set with this raster: routebench loads them."""
    from gisnav import routebench as RB
    c = _conn()
    assert c is not None, ("no connectors for this pack: neither routing/connectors.pmtiles nor a staged whole-region "
                           "set of this raster (python -m gisnav.connectors blocks --region bahamas)")
    assert RB.connectors_for(RASTER) == c


@pytest.mark.pack
@needs
@pytest.mark.parametrize("ft", [3, 4])
def test_bimini_andros_town_channel_entrance_with_connectors(ft):
    """Found; the open search runs out and the connector search is tried (the plane is loaded); no stretch drawn as
    water over a cell under the slider; red only on cells under the slider."""
    from gisnav import routebench as RB
    r = RB.run_legs([AT_LEG], ft, RASTER, {})[0]
    assert r["connectors"], "connectors not loaded"
    assert r["found"], r["reason"]
    assert r["stats"].get("conn") is not None, r["stats"]
    chk = _check(r, ft)
    assert chk["under_not_red"] == 0, chk["examples"]
    assert chk["red_on_deep"] == 0, chk["examples"]


@pytest.mark.pack
@needs
def test_bench_legs_with_connectors_draw_red_only_on_shallow_cells():
    """The 13 bench legs at their sliders with the connectors: every route found or not as the search allows, and
    every one drawn honestly (no water stretch over a cell under the slider, no red over deep water)."""
    import run_connectors as RC
    from gisnav import routebench as RB
    bad = []
    bench = [g for g in RC.legs() if g["id"].startswith("bench")]
    for ft in sorted({g["ft"] for g in bench}):
        grp = [g for g in bench if g["ft"] == ft]
        for g, r in zip(grp, RB.run_legs([(g["a"], g["b"]) for g in grp], ft, RASTER, {})):
            assert r["connectors"]
            chk = _check(r, ft)
            if chk["under_not_red"] or chk["red_on_deep"]:
                bad.append((g["name"], ft, chk["examples"]))
    assert not bad, bad


@pytest.mark.pack
@needs
def test_bimini_andros_town_with_the_traced_pieces_off():
    """routebench pilot=False is the Menu's "Channels traced from imagery (pilot)" switch off (decision 0055): plane 0
    of the connectors only. On pack 0.1.24 (pg-run #311) the 4 ft leg is found either way, the two routes differ
    (213.18 km off against 212.69 km on), and neither crosses a cell under the slider un-red."""
    from gisnav import routebench as RB
    on = RB.run_legs([AT_LEG], 4, RASTER, {})[0]
    off = RB.run_legs([AT_LEG], 4, RASTER, {}, pilot=False)[0]
    assert on["connectors"] and off["connectors"]
    assert on["found"] and off["found"], (on["reason"], off["reason"])
    for r in (on, off):
        chk = _check(r, 4)
        assert chk["under_not_red"] == 0 and chk["red_on_deep"] == 0, chk["examples"]
