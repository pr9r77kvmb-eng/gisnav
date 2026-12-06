"""Run a command and print its peak memory at the end, for long jobs on Linux hosts without GNU time (/usr/bin/time).

    python scripts/peak.py python -m gisnav.sdb refl --region south-florida --workers 2

Prints `peak: max RSS <x> GB (largest process), <s> s, exit <code>` to stderr. The figure is ru_maxrss of
RUSAGE_CHILDREN: the largest resident set of any finished child process (threads count in their process; processes of
a pool count one by one, not summed). Exit code is the command's. Linux / macOS only (module resource).
"""
from __future__ import annotations

import resource
import subprocess
import sys
import time


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    t0 = time.time()
    rc = subprocess.call(argv)
    kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    gb = kb / 1024 ** 3 if sys.platform == "darwin" else kb / 1024 ** 2      # bytes on macOS, KiB on Linux
    print(f"peak: max RSS {gb:.2f} GB (largest process), {time.time() - t0:.0f} s, exit {rc}", file=sys.stderr, flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
