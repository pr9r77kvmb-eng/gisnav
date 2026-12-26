"""Compact route panel (owner, 2026-12-07: "clean up the text so it's much shorter and only important info is called
out, compact the information"). plan.js runs in Playwright Chromium on a blank page, as in test_viewer_nav.py.

In view: one summary line (distance in nm and km, points, shallowest routed depth), the tide on one short line, and one
short line per thing the skipper must look at, only when there is some (red, thin water, outside the checked range,
coral or rock). Behind the Details tap, collapsed: every other figure and the legend, a few words per item. Every
figure of the route totals is shown somewhere; no disclaimer is added to the route texts (decision 0013): the one marine
routing disclaimer (owner, 2026-12-26) has its own line in the panel."""
import mimetypes
import re

import pytest
import yaml

from gisnav import paths

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as PL from './plan.js';
window.PL = PL;
window.ready = true;
</script></body></html>"""

# The owner's Bimini -> Nicholl's Town leg at 3 ft (Bahamas 0.1.25, 2026-12-07 screenshot), as plan.totals() gives it
LEG = {"dist_m": 151600, "shallow_m": 0, "shallow_inf_m": 0, "shoalest_ft": 3, "shoalest_code": 7, "zoc_m": 12300,
       "gebco_m": 0, "inf_m": 139300, "net_m": 1760, "thin_m": 22420, "thin7_m": 20, "loose_m": 22400, "hard_m": 600,
       "hard_max_ft": 16, "no_route": []}
DISCLAIMER = re.compile(r"not for navigation|disclaimer|at your own risk|do not rely|caution", re.I)


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://rp.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://rp.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://rp.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg
        assert errors == []
        br.close()


def _text(page, t, n=2, dft=3):
    return page.evaluate("([t, n, d]) => window.PL.waterText(t, n, d)", [t, n, dft])


def _nm(page, m):
    return page.evaluate("(m) => window.PL.fmtNm(m)", m)


def test_sample_leg_reads_short(page):
    """The sample leg: the summary, then thin water, outside the checked range and coral, one short line each (a
    390 px wide phone fits about 65 characters a line); the satellite share and amber are not called out."""
    t = _text(page, LEG)
    assert t["head"] == "81.9 nm (151.6 km) · 2 points · shallowest 3 ft (satellite)", t["head"]
    assert t["notes"] == ["Thin water (yellow): 0.01 nm (0.02 km) under 1.5 ft below keel",
                          "Outside checked range (yellow): 12.1 nm (22.4 km) under 4.5 ft",
                          "Coral or rock: 0.32 nm (0.60 km) with 16 ft or less"], t["notes"]
    assert all(len(s) <= 65 for s in t["notes"]), t["notes"]
    assert len(t["head"]) <= 65


def test_every_figure_is_shown_somewhere(page):
    """Keep every number available: each non-zero length of the totals is in the notes or the details, and the
    shallowest depth's full source is in the details."""
    t = dict(LEG, shallow_m=800, shallow_inf_m=300, gebco_m=4000)
    w = _text(page, t)
    shown = " ".join(w["notes"] + w["details"])
    for k in ("shallow_m", "shallow_inf_m", "thin7_m", "loose_m", "inf_m", "net_m", "hard_m", "gebco_m"):
        assert _nm(page, t[k]) in shown, (k, shown)
    assert _nm(page, t["zoc_m"] - t["gebco_m"]) in shown
    assert "Shallowest 3 ft: routed depth (satellite less 1 ft)." in w["details"]
    assert "16 ft or less" in shown and "Allen Coral Atlas" in shown


def test_routine_facts_are_not_called_out(page):
    """A leg wholly on good satellite depths, or over a poorly surveyed zone only, has no call-out; zero figures give
    no line anywhere."""
    quiet = dict(LEG, thin7_m=0, loose_m=0, thin_m=0, hard_m=0)
    w = _text(page, quiet)
    assert w["notes"] == [], w
    assert not any("Thin water" in s or "checked range" in s or "Coral" in s for s in w["details"]), w["details"]
    w = _text(page, dict(quiet, inf_m=0, net_m=0, zoc_m=0))
    assert w["notes"] == [] and w["details"] == ["Shallowest 3 ft: routed depth (satellite less 1 ft)."], w
    w = _text(page, dict(quiet, hard_m=10))          # under 0.01 nm of coral: not a call-out
    assert w["notes"] == []


def test_legend_is_short_and_matches_the_swatches(page):
    """The legend (behind Details): a few words per colour or dash; every swatch has a style.css rule; the coral item
    only where the pack maps the bottom."""
    css = (VIEWER / "style.css").read_text(encoding="utf-8")
    for water in (True, False):
        for bottom in (True, False):
            items = page.evaluate("([w, b]) => window.PL.legend(w, b)", [water, bottom])
            assert len(items) <= 10
            for sw, text in items:
                assert len(text) <= 105, text
                if sw:
                    assert f"#pl-help .sw-{sw} {{" in css, sw
            assert any("Coral" in x[1] for x in items) == (water and bottom)
    items = page.evaluate("() => window.PL.legend(true, true)")
    assert [x[0] for x in items if x[0]] == ["route", "shoal", "off", "none", "thin", "zoc"]
    assert sum(len(x[1]) for x in items) < 600          # was one 760-character paragraph


def test_tide_on_one_line_and_station_in_details(page):
    s = {"h_m": 0.2134, "trend": "falling", "next_type": "L", "next_h_m": 0.0305, "next_t": 1765200600000,
         "name": "North Cat Cay", "distance_m": 10000}
    line = page.evaluate("(s) => window.PL.tideNowText(s)", s)
    assert re.fullmatch(r"Tide 0\.7 ft falling · low 0\.1 ft at .+ · North Cat Cay", line), line
    assert len(line) <= 65
    d = page.evaluate("(s) => window.PL.tideDetailText(s)", s)
    assert d.startswith("Tide: North Cat Cay station, 10.0 km from point 1;") and "above MLLW" in d, d
    assert page.evaluate("() => window.PL.tideNowText(null)").startswith("Tide: none")
    assert page.evaluate("() => window.PL.tideDetailText(null)") == ""


def test_no_disclaimer_in_any_route_text(page):
    """Decision 0013 (owner, 2026-11-29): no disclaimers come back with the shorter text."""
    texts = []
    for t in (LEG, dict(LEG, shallow_m=800, shallow_inf_m=800, gebco_m=4000)):
        w = _text(page, t)
        texts += [w["head"], *w["notes"], *w["details"]]
    for water in (True, False):
        texts += [x[1] for x in page.evaluate("(w) => window.PL.legend(w, true)", water)]
    for s in texts:
        assert not DISCLAIMER.search(s), s


def test_panel_markup_keeps_the_legend_collapsed():
    """index.html: the tide line and call-outs are in view; the figures, tide station and legend are inside the
    Details element, which is closed by default; each call-out takes its own line."""
    html = (VIEWER / "index.html").read_text(encoding="utf-8")
    plan = html[html.index('<div id="plan"'):html.index('<div id="tracks"')]
    more = plan[plan.index('<details id="pl-more"'):plan.index("</details>")]
    assert "<details id=\"pl-more\" class=\"small\">" in more              # no `open`
    for el in ('id="pl-detail"', 'id="pl-tide-d"', 'id="pl-help"'):
        assert el in more, el
    for el in ('id="pl-stats"', 'id="pl-tide"', 'id="pl-note"'):
        assert el in plan and el not in more, el
    assert 'id="pl-sea"' in plan and 'id="pl-sea"' not in more                  # the disclaimer is never folded away
    css = (VIEWER / "style.css").read_text(encoding="utf-8")
    assert re.search(r"#pl-note, #pl-detail \{ white-space: pre-line; \}", css)


SEA = ("Marine routing does not replace official nautical charts. Depths and routes can be wrong. Use at your own risk: "
       "we are not responsible for any problems caused by its errors.")


def test_marine_routing_disclaimer_is_one_text_everywhere():
    """Owner, 2026-12-26: the Plan tab, the Tracks tab (saved water routes) and the Symbols page say the same words, and
    both lines start hidden (a land route never shows them)."""
    html = (VIEWER / "index.html").read_text(encoding="utf-8")
    for el in ("pl-sea", "tr-sea"):
        assert f'<p id="{el}" class="small" hidden>{SEA}</p>' in html, el
    spec = yaml.safe_load((VIEWER.parent / "config" / "glossary.yaml").read_text(encoding="utf-8"))
    assert [e.get("label") for s in spec["sections"] for e in s["entries"]].count(SEA) == 1
