"""Squares of the Sentinel-2 picture drawn again from other scenes (task #1259): kept by a rebuild, named in the source."""
import json

import pytest

from gisnav.imagery import s2


@pytest.fixture
def mended(tmp_path, monkeypatch):
    f = tmp_path / "18QXK-median.tif"
    f.write_bytes(b"x")
    row = {"scenes": [{"id": "old", "date": "2025-01-30"}], "blocks": [[0, 1]], "bytes": 1}
    f.with_suffix(".json").write_text(json.dumps({"scenes": ["old"], "blocks": [[0, 1]], "mended": "2026-12-28"}))
    monkeypatch.setattr(s2, "median_path", lambda code, job=s2.SF: f)
    return row


def test_a_mended_square_is_kept_as_it_is(mended):
    assert s2.composite_tile("18QXK", mended)["mended"] == "2026-12-28"


def test_a_mended_square_is_never_mixed_with_its_old_scenes(mended):
    with pytest.raises(RuntimeError, match="drawn again on 2026-12-28"):
        s2.composite_tile("18QXK", {**mended, "blocks": [[0, 1], [0, 2]]})


def test_source_names_the_mended_area_and_its_dates():
    p = {"tiles": {"18QXK": {"scenes": [{"date": "2025-01-30"}]}}, "years": ["2025"], "made": "2026-11-30T00:00:00"}
    assert "drawn again" not in s2.source_entry(p)["edition"]
    e = s2.source_entry({**p, "mended": {"where": "Mayaguana", "made": "2026-12-28", "dates": ["2024-01-11", "2026-12-26"]}})
    assert "Mayaguana drawn again on 2026-12-28 from 2 scenes" in e["edition"] and e["edition_date"] == "2026-12-26"
