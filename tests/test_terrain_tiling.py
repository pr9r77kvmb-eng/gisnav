"""Strip jobs run in spawned workers: a forked worker can inherit a lock held by a GDAL thread and hang (Linux)."""
from gisnav.terrain import tiling


def test_strip_pool_uses_spawn(monkeypatch):
    seen = {}

    class Pool:
        def __init__(self, max_workers, mp_context=None):
            seen["method"] = mp_context.get_start_method() if mp_context else None

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, fn, jobs, chunksize=1):
            return [({(0, 0, j["ty"]): b""}, None) for j in jobs]

    monkeypatch.setattr(tiling, "ProcessPoolExecutor", Pool)
    tiles, _ = tiling.run_jobs([{"ty": i} for i in range(3)], workers=2)
    assert seen["method"] == "spawn" and len(tiles) == 3
