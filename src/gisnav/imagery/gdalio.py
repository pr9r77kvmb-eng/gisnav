"""Run GDAL command-line tools with curl tracing so /vsicurl/ window reads are measured, not guessed."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

ENV_EXTRA = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "VSI_CACHE": "TRUE",
    "VSI_CACHE_SIZE": "134217728",
    "GDAL_HTTP_MAX_RETRY": "5",
    "GDAL_HTTP_RETRY_DELAY": "3",
    "GDAL_CACHEMAX": "1024",
}


def _bin(name: str) -> str:
    env = Path(os.environ.get("CONDA_PREFIX") or (Path.home() / "miniforge3" / "envs" / "gisnav"))
    for cand in (env / "Library" / "bin" / f"{name}.exe", env / "bin" / name):
        if cand.exists():
            return str(cand)
    return name


_RANGE = re.compile(r"(\d+)-(\d+)")


def parse_bytes(trace: str) -> tuple[int, int]:
    """(bytes requested by ranged GETs, ranged GET count) from a CPL_CURL_VERBOSE trace.

    Sums the span of every `> Range: bytes=a-b[,c-d]` request header. HEAD replies (which carry the whole file's
    Content-Length but no body) are not counted; per-request lines are self-contained, so this is safe with threads.
    Slight over-count at end of file; ranges that GDAL's block cache served twice are counted twice."""
    total = n = 0
    for line in trace.splitlines():
        line = line.strip().lstrip("> ").lower()
        if line.startswith("range: bytes="):
            n += 1
            for a, b in _RANGE.findall(line):
                total += int(b) - int(a) + 1
    return total, n


def run(tool: str, args: list[str], http: bool = True, tries: int = 3) -> tuple[int, int]:
    """Run gdalwarp/gdalbuildvrt/..., return (bytes downloaded, http replies). Retries transient network failures
    (bytes of failed attempts are included in the count). Raises after the last attempt."""
    env = {**os.environ, **ENV_EXTRA}
    if http:
        env["CPL_CURL_VERBOSE"] = "YES"
    total = n = 0
    for attempt in range(tries):
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err:
            p = subprocess.run([_bin(tool), *args], env=env, stderr=err, stdout=subprocess.PIPE, text=True)
            err.seek(0)
            text = err.read()
        if http:
            b, r = parse_bytes(text)
            total, n = total + b, n + r
        if not p.returncode:
            return (total, n)
        msgs = "\n".join(l for l in text.splitlines() if re.match(r"\s*(ERROR|Warning|CPLE|HTTP error)", l))[-1500:]
        if attempt == tries - 1:
            raise RuntimeError(f"{tool} failed ({p.returncode}): {msgs}")
        time.sleep(5 * (attempt + 1))
    return (total, n)
