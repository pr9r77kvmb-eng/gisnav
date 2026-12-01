"""Contract tests: schema is valid, regions load, a minimal manifest validates."""
import json

import jsonschema
import pytest

from gisnav import FORMAT_VERSION, manifest, paths, regions


def test_schema_is_valid_draft_2020_12():
    schema = json.loads(paths.SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)


def test_regions_load_with_sub_boxes_inside():
    rs = regions.load()
    assert set(rs) >= {"south-florida", "greater-yellowstone"}
    for r in rs.values():
        for sb in r.sub_boxes.values():
            assert r.box.west <= sb.west < sb.east <= r.box.east
            assert r.box.south <= sb.south < sb.north <= r.box.north


def _minimal(tmp_path):
    (tmp_path / "tiles").mkdir()
    (tmp_path / "styles").mkdir()
    (tmp_path / "tiles" / "marine.pmtiles").write_bytes(b"x")
    (tmp_path / "styles" / "day.json").write_text("{}")
    return {
        "pack_id": "test", "pack_version": "0.0.1",
        "region": {"id": "test", "name": "Test", "bbox": [-80.3, 25.5, -80.2, 25.6]},
        "units": {"internal": "m", "display": {"depth": "ft", "contours": "ft"}},
        "layers": [{"id": "marine", "file": "tiles/marine.pmtiles", "kind": "vector", "encoding": "mvt",
                    "minzoom": 0, "maxzoom": 14, "bounds": [-80.3, 25.5, -80.2, 25.6], "sources": ["noaa-enc"]}],
        "sources": [{"id": "noaa-enc", "name": "NOAA ENC", "url": "https://charts.noaa.gov/ENCs/ENCs.shtml",
                     "licence": "US public domain", "edition": "x", "edition_date": None, "retrieved": "2026-11-28",
                     "cells": [{"name": "US5FL14M", "band": 5, "cscale": 20000, "edition": "3", "update": "2",
                                "issue_date": "2026-10-01"}]}],
        "styles": [{"id": "day", "file": "styles/day.json", "palette": "day"}],
    }


def test_minimal_manifest_validates(tmp_path):
    m = manifest.write(tmp_path, _minimal(tmp_path))
    assert m["total_bytes"] == 3 and m["format_version"] == FORMAT_VERSION
    assert "not_for_navigation" not in m          # removed in format 0.2.0 (owner, 2026-11-29; decision 0013)


def test_format_010_packs_still_validate(tmp_path):
    """Packs built before 0.2.0 carry not_for_navigation: true; the server keeps serving them until rebuilt."""
    m = manifest.write(tmp_path, _minimal(tmp_path))
    manifest.validate({**m, "format_version": "0.1.0", "not_for_navigation": True})
    with pytest.raises(jsonschema.ValidationError):
        manifest.validate({**m, "format_version": "0.3.0"})
