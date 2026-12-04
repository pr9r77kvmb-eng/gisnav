"""The Symbols page (owner, 2026-12-04: one full-screen glossary for every pack): viewer/glossary.json is the current
output of `python -m gisnav.glossary`, every icon and every gisnav:legend of the style fragments appears in it, and the
viewer-drawn samples (routes, tracks) use the colours the viewer draws."""
import re

import yaml

from gisnav import glossary as G
from gisnav import paths

VIEWER = paths.REPO / "src" / "gisnav" / "viewer"


def test_glossary_json_is_current():
    assert G.OUT.read_text(encoding="utf-8") == G.dumps(G.build()), "run: python -m gisnav.glossary"


def test_every_icon_is_in_the_glossary():
    used = set(G.build()["icons"])
    assert set(G.icon_names()) <= used, sorted(set(G.icon_names()) - used)


def test_every_legend_is_in_the_glossary():
    spec = yaml.safe_load(G.SPEC.read_text(encoding="utf-8"))
    named = set()
    for s in spec["sections"]:
        for e in s["entries"]:
            named.update(e.get("covers", []))
            if "legend" in e:
                named.add(e["legend"])
            for k in ("fill", "line", "text"):
                if isinstance(e.get(k), dict) and "layer" in e[k]:
                    named.add(e[k]["layer"])
    legends = {lid for lid, lyr in G.fragment_layers().items() if lyr.get("metadata", {}).get("gisnav:legend")}
    assert legends <= named, sorted(legends - named)


def test_viewer_drawn_samples_use_the_viewer_colours():
    js = (VIEWER / "plan.js").read_text(encoding="utf-8") + (VIEWER / "tracks.js").read_text(encoding="utf-8")
    mine = [e for s in G.build()["sections"] if s["title"] == "Your routes and tracks" for e in s["entries"]]
    assert len(mine) >= 5
    for e in mine:
        assert e["color"].lower() in js.lower(), e


def test_glossary_entries_are_complete():
    g = G.build()
    for s in g["sections"]:
        assert s["entries"], s["title"]
        for e in s["entries"]:
            assert e["label"].strip() and e["kind"] in ("fill", "line", "icon", "text", "compass"), e
            if e["kind"] in ("line", "text"):
                assert re.fullmatch(r"#[0-9a-fA-F]{3,8}", e["color"]), e
            for n in e.get("icons", []) + ([e["pattern"]] if e.get("pattern") else []):
                assert g["icons"][n].startswith("<svg"), n
