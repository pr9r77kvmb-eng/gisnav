"""Owner queue is well formed and rendered into docs/status/owner_items.md (decision 0037; the
block left docs/STATE.md in pg-run #337 to keep that file under 8 KB)."""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "docs" / "status" / "owner_queue.yaml"
RENDERED = ROOT / "docs" / "status" / "owner_items.md"
ARCHIVE = ROOT / "docs" / "status" / "archive" / "owner_queue-closed.yaml"
KEYS = {"id", "date", "text", "default", "status", "state", "blocks", "reversible",
        "options", "latest_attempt", "recommendation", "confidence", "evidence", "card"}


@pytest.fixture(scope="module")
def items():
    return yaml.safe_load(QUEUE.read_text(encoding="utf-8"))["items"]


def test_keys(items):
    assert items
    for it in items:
        missing = KEYS - set(it)
        assert not missing, f"item {it.get('id')} lacks {sorted(missing)}"


def test_ids_unique_integers(items):
    ids = [it["id"] for it in items]
    assert all(isinstance(i, int) and not isinstance(i, bool) for i in ids)
    assert len(ids) == len(set(ids))


def test_date_and_state(items):
    for it in items:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(it["date"])), it["id"]
        assert it["state"] in {"open", "default_taken", "closed"}, it["id"]


def test_rendered(items):
    text = RENDERED.read_text(encoding="utf-8")
    assert text.count("owner_queue:begin") == 1
    assert text.count("owner_queue:end") == 1
    block = text.split("owner_queue:begin")[1].split("owner_queue:end")[0]
    lines = block.splitlines()
    for it in items:
        assert any(ln.startswith(f"{it['id']}. ") for ln in lines), f"item {it['id']} not rendered"


@pytest.fixture(scope="module")
def closed():
    return yaml.safe_load(ARCHIVE.read_text(encoding="utf-8"))["items"]


def test_live_file_has_no_closed_items(items):
    assert [it["id"] for it in items if it["state"] == "closed"] == [], \
        "move closed items to docs/status/archive/owner_queue-closed.yaml"


def test_archive_well_formed_and_ids_never_reused(items, closed):
    for it in closed:
        assert not KEYS - set(it), it.get("id")
        assert it["state"] == "closed", it["id"]
    live, old = {it["id"] for it in items}, [it["id"] for it in closed]
    assert len(old) == len(set(old))
    assert not live & set(old), f"ids in both files: {sorted(live & set(old))}"
