"""Symbol choice (icon names in the sprite) and label strings for S-57 aids, lights and hazards.

US waters are IALA region B: red right returning, red = starboard hand (nun / triangle), green = port hand
(can / square). Light labels follow the US Chart No. 1 form: "Fl(2) G 6s 16ft 5M" (character, group, colours,
period, height in feet, nominal range in nautical miles).
"""
from __future__ import annotations

import math
import re

M_TO_FT = 1 / 0.3048

# S-57 LITCHR -> abbreviation (S-57 Appendix A, US Chart No. 1 section P)
LITCHR = {1: "F", 2: "Fl", 3: "LFl", 4: "Q", 5: "VQ", 6: "UQ", 7: "Iso", 8: "Oc", 9: "IQ", 10: "IVQ", 11: "IUQ",
          12: "Mo", 13: "FFl", 14: "Fl+LFl", 15: "OcFl", 16: "FLFl", 17: "Al.Oc", 18: "Al.LFl", 19: "Al.Fl",
          20: "Al.Gr", 25: "Q+LFl", 26: "VQ+LFl", 27: "UQ+LFl", 28: "Al", 29: "Al.FFl"}
# S-57 COLOUR -> abbreviation
COLOUR = {1: "W", 2: "B", 3: "R", 4: "G", 5: "Bu", 6: "Y", 7: "Gy", 8: "Br", 9: "Am", 10: "Vi", 11: "Or", 12: "M",
          13: "P"}


def codes(v) -> list[int]:
    """S-57 list attribute ("4,13", "[4, 13]", 4, None) -> [4, 13]."""
    if v is None:
        return []
    if isinstance(v, float):
        return [] if math.isnan(v) else [int(v)]
    if isinstance(v, int):
        return [v]
    return [int(x) for x in re.findall(r"\d+", str(v))]


def num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


FT_SNAP = 0.17   # metric-compiled values rounded to 0.1 m: error <= 0.05 m = 0.164 ft


def ft(m: float | None, nd: int = 0):
    """metres -> charted feet. NOAA ENCs compiled in feet store the value truncated to 0.1 m (12 ft = 3.6576 -> 3.6,
    18 ft -> 5.4, 15 ft -> 4.5, 30 ft -> 9.1; confirmed on 165 SF cells, docs/water-routing-pilot.md), so the charted
    value is the smallest whole foot f with m <= f x 0.3048 < m + 0.1. A value no whole foot truncates to (metric
    compilation) snaps to a whole foot within FT_SNAP; otherwise nd=0 rounds down (shoal-biased integer), nd>0 rounds
    to nd decimals. At nd=0 this equals waterroute.charted_ft (tested)."""
    m = num(m)
    if m is None:
        return None
    x = m * M_TO_FT
    f = math.ceil(x - 1e-9)
    if f * 0.3048 < m + 0.1 - 1e-9:
        return int(f) if nd == 0 else float(f)
    n = round(x)
    if abs(x - n) <= FT_SNAP:
        return int(n) if nd == 0 else float(n)
    return int(math.floor(x)) if nd == 0 else round(x, nd)


def light_label(litchr, siggrp, colour, sigper, height_m, valnmr) -> str:
    parts = []
    ch = LITCHR.get(int(litchr), "") if num(litchr) is not None else ""
    grp = str(siggrp or "").strip()
    if grp in ("", "()", "(1)", "nan", "None"):
        grp = ""
    parts.append(f"{ch}{grp}" if ch else grp)
    cols = "".join(COLOUR.get(c, "") for c in codes(colour))
    if cols:
        parts.append(cols)
    p = num(sigper)
    if p:
        parts.append(f"{p:g}s")
    h = num(height_m)
    if h:
        parts.append(f"{round(h * M_TO_FT):d}ft")
    r = num(valnmr)
    if r:
        parts.append(f"{r:g}M")
    return " ".join(x for x in parts if x)


def light_icon(colour) -> str:
    c = codes(colour)
    if not c:
        return "marine-light-magenta"
    if 3 in c and 4 not in c and 1 not in c:
        return "marine-light-red"
    if 4 in c and 3 not in c and 1 not in c:
        return "marine-light-green"
    if c == [1] or c == [6] or set(c) <= {1, 6}:
        return "marine-light-white"
    return "marine-light-magenta"


def _lat_colour(colour) -> str:
    c = codes(colour)
    if not c:
        return "other"
    if len(c) >= 3 and c[0] == 3 and c[1] == 4:
        return "rg"      # preferred channel, red top band
    if len(c) >= 3 and c[0] == 4 and c[1] == 3:
        return "gr"
    if c[0] == 3:
        return "red"
    if c[0] == 4:
        return "green"
    if c[0] == 6:
        return "yellow"
    return "other"


BOYSHP = {1: "nun", 2: "can", 3: "pillar", 4: "pillar", 5: "spar", 6: "can", 7: "pillar", 8: "pillar"}


def buoy_icon(cls: str, colour, boyshp=None, catcam=None) -> str:
    cls = cls.upper()
    if cls == "BOYCAR" or cls == "BCNCAR":
        q = {1: "n", 2: "e", 3: "s", 4: "w"}.get((codes(catcam) or [0])[0], "n")
        return f"marine-{'boy' if cls == 'BOYCAR' else 'bcn'}-car-{q}"
    if cls == "BOYSAW":
        return "marine-boy-saw"
    if cls == "BOYISD":
        return "marine-boy-isd"
    if cls == "BCNISD":
        return "marine-bcn-isd"
    if cls == "BOYSPP":
        return "marine-boy-spp"
    if cls == "BCNSPP":
        return "marine-bcn-spp"
    col = _lat_colour(colour)
    if cls == "BOYLAT":
        shape = BOYSHP.get((codes(boyshp) or [0])[0], "pillar")
        if shape == "pillar" and col in ("red", "rg"):
            shape = "pillar"
        if col not in ("red", "green", "rg", "gr"):
            return "marine-boy-spp" if col == "yellow" else "marine-boy-other"
        return f"marine-boy-{shape}-{col}"
    if cls == "BCNLAT":
        if col not in ("red", "green", "rg", "gr"):
            return "marine-bcn-other"
        return f"marine-bcn-{col}"
    return "marine-boy-other"


def short_label(objnam) -> str | None:
    """US aid number from OBJNAM, e.g. 'Key West Main Ship Channel Lighted Buoy 12' -> '"12"'."""
    if not objnam or (isinstance(objnam, float) and math.isnan(objnam)):
        return None
    m = re.search(r"\b(?:Buoy|Beacon|Daybeacon|Light|Lighted Buoy|Lighted Beacon)\s+([0-9]+[A-Z]?|[A-Z]{1,2})\s*$",
                  str(objnam))
    return f'"{m.group(1)}"' if m else None


def hazard_icon(cls: str, row) -> str:
    cls = cls.upper()
    watlev = (codes(row.get("WATLEV")) or [0])[0]
    if cls == "UWTROC":
        return {4: "marine-rock-covers", 5: "marine-rock-awash"}.get(watlev, "marine-rock-submerged")
    if cls == "WRECKS":
        catwrk = (codes(row.get("CATWRK")) or [0])[0]
        if catwrk in (4, 5) or watlev in (1, 2):
            return "marine-wreck-showing"
        if catwrk == 1:
            return "marine-wreck-nondangerous"
        return "marine-wreck-dangerous"
    if cls == "OBSTRN":
        catobs = (codes(row.get("CATOBS")) or [0])[0]
        if catobs == 1:
            return "marine-obstruction-snag"
        return "marine-obstruction"
    return "marine-obstruction"
