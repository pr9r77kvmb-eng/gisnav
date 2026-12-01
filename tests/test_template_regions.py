"""Phase 3: a region with `template:` reuses that region's steps and settings, except steps marked exact."""
from gisnav import pipeline
from gisnav.regions import Box, Region, setting


def _r(rid, template="", rules=None):
    return Region(id=rid, name=rid, box=Box(0, 0, 1, 1), rules=rules or {}, must_contain=[], template=template)


def test_template_inherits_steps_but_not_exact_ones():
    new = _r("canyon-country", "greater-yellowstone")
    steps = {s.name: s for s in pipeline.load_steps(pipeline.GROUPS)}
    run = {n for n, s in steps.items() if s.applies(new)}
    gy = {n for n, s in steps.items() if s.applies(_r("greater-yellowstone"))}
    assert {"terrain.dem", "terrain.slope", "terrain.contours", "terrain.lake_bathy", "imagery.water"} <= run
    assert not {"imagery.download", "imagery.measure", "imagery.shallow", "terrain.topobathy"} & run
    assert {"imagery.download", "imagery.measure"} <= gy           # GY itself unchanged
    assert not any(n.startswith("marine.") for n in run)


def test_enable_groups_adds_marine():
    tahoe = _r("sierra-tahoe", "greater-yellowstone", {"enable_groups": ["marine"]})
    steps = pipeline.load_steps(pipeline.GROUPS)
    assert {s.name for s in steps if s.applies(tahoe) and s.group == "marine"} == {
        "marine.cells", "marine.prepare", "marine.tiles", "marine.manifest"}   # not depth / tides (exact, 0027)


def test_exact_steps_ignore_enable_groups():
    tahoe = _r("sierra-tahoe", "greater-yellowstone", {"enable_groups": ["marine", "vegetation"]})
    steps = {s.name: s for s in pipeline.load_steps(pipeline.GROUPS)}
    assert not steps["marine.depth"].applies(tahoe) and not steps["marine.tides"].applies(tahoe)
    for rid in ("south-florida", "bahamas"):
        assert steps["marine.depth"].applies(_r(rid)) and steps["marine.tides"].applies(_r(rid))


def test_existing_regions_gate_as_before():
    steps = pipeline.load_steps(pipeline.GROUPS)
    for rid in ("south-florida", "greater-yellowstone", "bahamas"):
        r = _r(rid)
        old = {s.name for s in steps if not s.regions or rid in s.regions}
        new = {s.name for s in steps if s.applies(r)}
        assert old == new, rid


def test_setting_falls_back_to_template(monkeypatch):
    import gisnav.regions as R
    monkeypatch.setattr(R, "get", lambda rid: _r(rid, "greater-yellowstone"))
    table = {"greater-yellowstone": 18, "south-florida": 19}
    assert setting(table, "south-florida") == 19
    assert setting(table, "canyon-country") == 18


def test_fetch_resumes_a_cut_download(tmp_path, monkeypatch):
    """A body that ends early is resumed with a Range request until Content-Length is reached."""
    import io
    from gisnav import fetch, paths
    data = bytes(range(256)) * 40
    calls = []

    class R(io.BytesIO):
        def __init__(self, body, status, n):
            super().__init__(body)
            self.status, self.headers = status, {"Content-Length": str(n)}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=0):
        rng = req.headers.get("Range")
        calls.append(rng)
        start = int(rng.split("=")[1].rstrip("-")) if rng else 0
        rest = data[start:]
        return R(rest[:3000], 206 if rng else 200, len(rest))   # every response is cut after 3000 bytes

    monkeypatch.setattr(paths, "DATA", tmp_path)
    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    p = fetch.fetch("https://example.test/f.bin", "t")
    assert p.read_bytes() == data
    assert calls[0] is None and calls[1] == "bytes=3000-" and len(calls) == 4
