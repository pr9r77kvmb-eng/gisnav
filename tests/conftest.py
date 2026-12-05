import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def pytest_collection_modifyitems(config, items):
    """GISNAV_TIMING_WAIVER=1 (an owner timing waiver, e.g. while the box runs CFD): skip the tests marked timing."""
    import os
    import pytest
    if os.environ.get("GISNAV_TIMING_WAIVER"):
        skip = pytest.mark.skip(reason="owner timing waiver (GISNAV_TIMING_WAIVER)")
        for it in items:
            if "timing" in it.keywords:
                it.add_marker(skip)
