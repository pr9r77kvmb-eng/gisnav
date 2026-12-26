"""Keys that say which pieces of road, track and trail belong to one named or numbered line (decision 0062).

The web viewer has the same rules (src/gisnav/viewer/linenames.js): the index built here and the pieces the viewer reads
from the pack's tiles must agree. tests/fixtures/line-keys.json pins both (tests/test_line_index.py, test_highlight.py).

A key is "<family> <number>[ <suffix>]" for a route number or "= <name>" for a name:
  i, us     interstates and US highways: one road through the whole pack, whatever gaps the tags have
  st        state highways, whatever their prefix (SR 9, WY 22, State Highway 108); bc, tch: Canada
  cr, fs, blm, bia, nav, tr   county, Forest Service, BLM and Indian Affairs roads, Navajo routes, numbered trails
"""
from __future__ import annotations

import re
import unicodedata

INF = float("inf")
# Largest gap (m) between two pieces of one line. Beyond it the same name or number is another road.
GAP_M = {"i": INF, "us": INF, "st": 25000.0, "bc": 25000.0, "tch": INF}
GAP_NUMBER_M = 5000.0      # cr, fs, blm, bia, nav, tr: numbered per county, forest or district
GAP_TRAIL_M = 5000.0       # a named trail (both pieces trails), as the index has merged them since O2
GAP_ROUTE_M = 25000.0      # a designated route, by its name (Florida Keys Overseas Heritage Trail): signed on and off
_ROUTE = re.compile(r"= (?:\S+ ){2,}(?:heritage|historic|historical|national|recreation|recreational)$")
_STREET = {"road", "street", "avenue", "drive", "lane", "boulevard", "highway", "parkway"}
GAP_NAME_M = 2000.0        # a named road or track: city grids break a street for a mile, two towns are further apart
# Long lines may have longer gaps: two parts of one name are also one line when the gap is at most this share of the
# shorter part (a 100-mile trail whose middle carries local names), never beyond GAP_LONG_MAX_M. Index only.
GAP_LONG_SHARE, GAP_LONG_MAX_M = 0.25, 25000.0

_NUM = r"([a-z]{0,2}\d+[a-z]{0,2}(?:\d+[a-z]{0,2})?)"
_TAIL = (r"((?: (?:toll|express|expr|exp|business|bus|historic|hist|spur|alternate|alt|truck|loop|scenic|"
         r"north|south|east|west|northeast|northwest|southeast|southwest|n|s|e|w|ne|nw|se|sw))*)$")
_FAMILIES = [
    ("i", r"(?:i|interstate|interstate highway)"),
    ("us", r"(?:us|u s|us highway|us hwy|us route|us rte|united states highway|united states route)"),
    ("st", r"(?:sr|sh|state road|state rd|state route|state rte|state highway|state hwy|"
           r"ca|nv|wy|id|mt|ut|az|nm|wa|or|fl)"),
    ("bc", r"(?:bc|bc highway|british columbia highway)"),
    ("tch", r"(?:tch|trans canada highway)"),
    ("cr", r"(?:cr|c r|co|co rd|county road|county rd|county route|county highway)"),
    ("blm", r"(?:blm|blm road|blm rd|blm route)"),
    ("bia", r"(?:bia|bia road|bia route|bureau of indian affairs road)"),
    ("nav", r"(?:n|navajo route|nav route)"),
    ("tr", r"(?:tr|trail|trail no|trail number|forest trail|fs trail)"),
]
_ROUTES = [(f, re.compile("^" + p + " ?" + _NUM + _TAIL)) for f, p in _FAMILIES]
_FS = re.compile(r"^(?:us |u s )?(?:fs|fr|fsr|nf|nfr|nfs|nfsr|nfd|nfdr|nfh|usfs|forest|forest service|forest development|"
                 r"national forest|national forest system|national forest development)"
                 r"(?: (?:service|system|development|road|rd|route|rt|highway))* ?(\d[0-9a-z]*(?: \d?[0-9a-z]{1,3})?)$")
_FS_TOWNSHIP = re.compile(r"^(\d{1,2}[ns]\d{1,3}[a-z]{0,2})$")     # 10S69: California forest road numbers, no prefix
_GENERIC = re.compile(r"^(?:highway|hwy|route|rte|road|rd) (\d+[a-z]?)" + _TAIL)
_SUFFIX = {"expr": "express", "exp": "express", "bus": "business", "hist": "historic", "alternate": "alt"}
_KEEP = {"express", "business", "historic", "spur", "alt", "truck", "loop", "scenic"}
_LAST = {"rd": "road", "st": "street", "ave": "avenue", "av": "avenue", "dr": "drive", "ln": "lane", "blvd": "boulevard",
         "ct": "court", "pl": "place", "hwy": "highway", "pkwy": "parkway", "cir": "circle", "ter": "terrace",
         "trl": "trail", "tr": "trail"}
_DIR = {"n": "north", "s": "south", "e": "east", "w": "west", "ne": "northeast", "nw": "northwest", "se": "southeast",
        "sw": "southwest"}
_DIRS = set(_DIR.values())
# Long trails by the letters their pieces carry as a number, and the shorter ways they are named (trails only).
TRAIL_ALIAS = {"pct": "pacific crest trail", "cdt": "continental divide trail", "nst cdt": "continental divide trail",
                "trt": "tahoe rim trail", "jmt": "john muir trail", "azt": "arizona trail", "nst azt": "arizona trail",
                "pnt": "pacific northwest trail", "nst pnt": "pacific northwest trail", "nst pct": "pacific crest trail",
                "continental divide": "continental divide trail"}
NO_NAME = {"", "no name", "noname", "unnamed", "un named", "unknown", "none", "n a", "name"}


def normalize(s) -> str:
    """Lower case, no accents or apostrophes, everything else that is not a letter or digit a space (search.js)."""
    s = "".join(c for c in unicodedata.normalize("NFD", str(s)) if not "\u0300" <= c <= "\u036f").lower()
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"[\u2019'`]", "", s)).strip()


def _number(n: str) -> str:
    """Leading zeros mean nothing: 082 = 82, 05N02 = 5N2."""
    n = n.replace(" ", "")
    m = re.match(r"^0*(\d+)([nsew])0*(\d.*)$", n)
    return m.group(1) + m.group(2) + m.group(3) if m else re.sub(r"^0+(?=\d)", "", n)


def ref_key(text) -> str | None:
    """The key of a route number however it is written, or None: "US-89", "US Highway 89" -> "us 89"."""
    n = normalize(text)
    m = _FS.match(n) or _FS_TOWNSHIP.match(n)
    if m:
        return "fs " + _number(m.group(1))
    for fam, rx in _ROUTES:
        m = rx.match(n)
        if m:
            tail = [_SUFFIX.get(w, w) for w in m.group(2).split()]
            return " ".join([fam, _number(m.group(1))] + [w for w in tail if w in _KEEP])
    return None


def name_key(text, trail: bool = False) -> str | None:
    n = normalize(text)
    if n in NO_NAME:
        return None
    w = n.split(" ")
    if len(w) > 2:                                         # SW 7th St = Southwest 7th Street
        w[0], w[-1] = _DIR.get(w[0], w[0]), _DIR.get(w[-1], w[-1])
    last = len(w) - 2 if len(w) > 2 and w[-1] in _DIRS else len(w) - 1
    if last > 0:
        w[last] = _LAST.get(w[last], w[last])
    n = " ".join(w)
    if trail:
        n = TRAIL_ALIAS.get(n, re.sub(r"(?<=.) national scenic trail$", " trail", n))
    w = n.split(" ")                                       # Teton Crest = Teton Crest Trail; Airport Road Trail stays
    if len(w) > 1 and w[-1] == "trail" and w[-2] not in _STREET and re.search("[a-z]{3}", n[:-6]):
        n = n[:-6]
    return "= " + n


def row_key(name, kind: str) -> str | None:
    """The key an index row stands for, from the name it shows."""
    return any_key(name, kind == "trail")


def any_key(text, trail: bool = False) -> str | None:
    """A route number's key, else the name's. A section named after a trail is the trail: Tahoe Rim Trail (Marlette Peak)."""
    t = re.sub(r"\([^)]*\)\s*$", "", str(text)) if trail else text
    return ref_key(t) or name_key(t, trail)


def _names(name, trail: bool) -> list[str]:
    """The names of a piece: "A;B", and on a trail "A / B" too (two trails sharing the path)."""
    return re.split(r"[;/]" if trail else ";", str(name or ""))


def line_keys(layer: str, cls, subclass, name, ref) -> list[str]:
    """Every key a piece carries: its route numbers, and its name unless that only spells out one of the numbers.
    layer: transportation or trails. Railways and ramps (class rail, subclass *_link) carry none."""
    if cls == "rail" or str(subclass or "").endswith("_link"):
        return []
    trail = layer == "trails"
    out: list[str] = []
    for r in str(ref or "").split(";"):
        r = r.strip()
        n = normalize(r)
        if not n:
            continue
        k = ref_key(r)
        if re.fullmatch(r"\d+( \d+)?[a-z]?", n):       # a bare number: a trail's, or a Forest Service road's
            k = "tr " + _number(n) if trail else "fs " + _number(n) if cls == "track" or subclass == "nfs_road" else None
        elif trail and n in TRAIL_ALIAS:
            k = name_key(r, True)
        elif k is None and len(n) <= 12 and re.search(r"\d", n):
            k = name_key(r)                               # L-31E: a levee, a bike route
        if k and k not in out:
            out.append(k)
    for part in _names(name, trail):
        n = normalize(part)
        if n in NO_NAME:
            continue
        g = _GENERIC.match(n)
        if g and any(k.split(" ")[1] == _number(g.group(1)) for k in out if not k.startswith("=")):
            continue                                      # "Highway 89" on US 89
        if out and re.fullmatch(r"\d+[a-z]?", n):
            continue                                      # agency names that are the road's number
        k = any_key(part, trail)
        if k and k not in out:
            out.append(k)
    return out


def gap_m(key: str, trail_a: bool, trail_b: bool) -> float:
    fam = key.split(" ")[0]
    if fam == "=":
        if trail_a and trail_b:
            return GAP_ROUTE_M if _ROUTE.match(key) else GAP_TRAIL_M
        return GAP_NAME_M
    return GAP_M.get(fam, GAP_NUMBER_M)
