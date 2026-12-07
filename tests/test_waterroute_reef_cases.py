"""Owner route cases for the reef side (decision 0055 amendment 2026-12-07) on the built Bahamas pack, with the viewer's
own router (gisnav.routebench, headless Chromium) loading the pack's connectors as the app does.

Owner, 2026-12-07 (live test of 0.1.24, route-bimini-morgans-andros-5ft.gpx: Bimini -> Morgan's Bluff -> Andros Town,
111.2 nm): "the router being built around motorboaters should stay inside the reef of Andros, which it doesn't at 5 ft
though we know from the channel work done on sat imagery that there are multiple paths through."

"Inside the reef" is checked on the pack's own zone plane (gisnav.reef: connectors plane 2, bit ZONE_OUT = water
seaward of the Allen Coral Atlas reef system near water deeper than 25 m): the drawn line may cross at most
OUT_MAX_KM of it, at the reef cuts by the leg's ends (Morgan's Bluff and Andros Town lie on the reef edge). On 0.1.24 the leg ran 33.5 km of its 59.7 km there at 5 ft (22.6 and 23.0 km at 4 and 3 ft).
Skipped on a pack without the zone plane (0.1.24 and older)."""
import gzip
import math

import pytest

from gisnav import paths

pytest.importorskip("playwright.sync_api")
pytest.importorskip("pmtiles")

RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
CONN = paths.PACKS / "bahamas" / "routing" / "connectors.pmtiles"
# The owner's three points (the GPX's ends and its stop at Morgan's Bluff)
BIMINI, MORGANS, ANDROS_TOWN = (-79.2620039, 25.6264658), (-78.0312967, 25.1823015), (-77.7784259, 24.7279925)
OUT_MAX_KM = 0.3          # outside-the-reef cells the line may cross at the ends' reef cuts (built: 0.05-0.21)
END_KM = 6.0              # ... and only this close to an end
LEG_MAX_KM = 72.0         # Morgan's Bluff -> Andros Town inside the reef (built 0.1.25: 61.0-66.8 km; 0.1.24: 59.2-59.7)
BIMINI_MB_4FT_KM = 148.8  # Bimini -> Morgan's Bluff at 4 ft "no worse than today" (brief; 0.1.24: 143.3 on these ends)


def _has_zones() -> bool:
    if not (RASTER.exists() and CONN.exists()):
        return False
    from pmtiles.reader import MmapSource, Reader
    with CONN.open("rb") as fh:
        return Reader(MmapSource(fh)).metadata().get("format") == "gisnav-connectors-v3"


built = pytest.mark.skipif(not _has_zones(), reason="Bahamas pack without the zone plane (connectors v3) not built")


def _leg(a, b, ft):
    from gisnav import routebench as RB
    (r,) = RB.run_legs([(a, b)], ft, RASTER, {})
    assert r["connectors"] == str(CONN)
    return r


def _zone_runs(coords):
    """Outside-the-reef samples (every 10 m) of a line, read from the pack's zone plane: [(lon, lat)]."""
    import numpy as np
    from pmtiles.reader import MmapSource, Reader

    from gisnav import reef
    out, cache = [], {}
    with CONN.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        for a, b in zip(coords[:-1], coords[1:]):
            n = max(1, int(math.hypot((b[0] - a[0]) * 101000, (b[1] - a[1]) * 110574) // 10))
            for k in range(n):
                p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
                x, y = (int(v) for v in reef.px(*p, reef.ZC))
                key = (x >> 8, y >> 8)
                if key not in cache:
                    d = rd.get(reef.ZC, *key)
                    cache[key] = None if d is None else np.frombuffer(gzip.decompress(d), np.uint8)
                t = cache[key]
                if t is not None and t.size >= 3 * 65536 and t[2 * 65536 + (y & 255) * 256 + (x & 255)] & reef.ZONE_OUT:
                    out.append(p)
    return out


@built
@pytest.mark.slow
@pytest.mark.parametrize("ft", [5, 4, 3])
@pytest.mark.parametrize("ends", ["MB -> Andros Town", "Andros Town -> MB"])
def test_morgans_bluff_andros_town_stays_inside_the_reef(ft, ends):
    a, b = (MORGANS, ANDROS_TOWN) if ends.startswith("MB") else (ANDROS_TOWN, MORGANS)
    r = _leg(a, b, ft)
    assert r["found"] and r["shallow_km"] == 0, (r["reason"], r["shallow_km"])
    assert r["km"] <= LEG_MAX_KM, r["km"]
    assert r["out_km"] <= OUT_MAX_KM, r["out_km"]
    assert (r["bank_km"] or 0) == 0
    # the outside samples (the router's own count above) lie at the cuts by the ends, not along the coast between
    for p in _zone_runs(r["coords"]):
        assert min(math.hypot((p[0] - e[0]) * 101, (p[1] - e[1]) * 110.6) for e in (a, b)) < END_KM, p


@built
@pytest.mark.slow
def test_bimini_morgans_bluff_no_worse_at_4ft():
    r = _leg(BIMINI, MORGANS, 4)
    assert r["found"] and r["shallow_km"] == 0 and r["km"] <= BIMINI_MB_4FT_KM, (r["km"], r["shallow_km"])
    assert (r["bank_km"] or 0) == 0


@built
def test_zone_plane_marks_the_andros_reef_and_the_joulter_bank():
    """The pack's zone plane: the water off the Andros reef front east of Nicholls Town is outside, the lagoon inside
    it is not, and the Joulter Cays bank is a drying bank."""
    import numpy as np
    from pmtiles.reader import MmapSource, Reader

    from gisnav import reef

    def zone(lon, lat):
        x, y = (int(v) for v in reef.px(lon, lat, reef.ZC))
        with CONN.open("rb") as fh:
            d = Reader(MmapSource(fh)).get(reef.ZC, x >> 8, y >> 8)
        t = np.frombuffer(gzip.decompress(d), np.uint8)
        return int(t[2 * 65536 + (y & 255) * 256 + (x & 255)]) if t.size >= 3 * 65536 else 0
    assert zone(-77.832, 24.815) & reef.ZONE_OUT                       # the 0.1.24 5 ft line off the reef front
    assert zone(-77.822, 24.780) == 0                                   # the lagoon the 4 ft line used
    assert zone(-78.15, 25.30) & reef.ZONE_BANK
    assert zone(-79.2, 25.6) == 0                                       # Bimini: no zone
