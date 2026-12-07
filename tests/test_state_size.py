"""docs/STATE.md holds the current state only: at most 8 KB (review #339 R7, pg-run #337).
Finished work goes in commit messages; open owner items are rendered in docs/status/owner_items.md."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "docs" / "STATE.md"
LIMIT = 8 * 1024


def test_state_at_most_8_kb():
    size = len(STATE.read_bytes())
    assert size <= LIMIT, f"docs/STATE.md is {size} B, limit {LIMIT} B: drop finished work (git keeps it)"


def test_state_has_the_section_pg_run_inserts_into():
    # pg-run applies a task's "For the state file" lines at the top of this section.
    assert "\n## Where things stand\n" in STATE.read_text(encoding="utf-8")
