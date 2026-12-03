"""Hook shim for the shared runner: copy to <project>/tools/runner_hook.py, unchanged.

    python -I tools/runner_hook.py stop|notify      (stdin: the hook's JSON)

Finds the shared runner (RUNNER_HOME, else a folder RUNNER beside the checkout, or beside
the folder holding a task worktree) and runs its Stop or Notification hook for this
checkout. When the runner is not found (a clone, GitHub, a cloud session) or anything
fails, it prints nothing and exits 0: hooks never block or fail Claude. Stdlib only.
Master copy: RUNNER/shim/runner_hook.py (its tests check every registered project's copy).
"""
import os
import sys
from pathlib import Path


def find_runner(checkout: Path):
    cands = [os.environ.get("RUNNER_HOME")] if os.environ.get("RUNNER_HOME") else []
    cands += [checkout.parent / "RUNNER", checkout.parent.parent / "RUNNER"]
    for c in cands:
        src = Path(c) / "src"
        if (src / "nightrunner" / "hooks").is_dir():
            return src
    return None


def main() -> int:
    try:
        which = sys.argv[1] if len(sys.argv) > 1 else ""
        checkout = Path(__file__).resolve().parents[1]
        src = find_runner(checkout)
        if src is None or which not in ("stop", "notify"):
            return 0
        sys.path.insert(0, str(src))
        os.environ.setdefault("RUNNER_REPO_ROOT", str(checkout))
        if which == "stop":
            from nightrunner.hooks import stop_hook as h
        else:
            from nightrunner.hooks import notify_hook as h
        h.main(checkout)
    except BaseException:  # noqa: BLE001 - never fail Claude
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
