"""Count what the flat-run truth filter of docs/handoff-bahamas-sdb.md (P2, rule fixed 2026-12-01) would drop.

Rule: within one pass and beam, bins whose depth under that pass's own sea surface (surface_h - ortho_h) stays within
TOL_M of one value along more than MIN_LEN_M of track while GEBCO there is over GEBCO_MIN_M.
Reading used here: a run is a stretch of consecutive bins of the beam (in along-track order) whose depths span at most
2 x TOL_M, every bin over GEBCO_MIN_M of GEBCO water, first to last bin more than MIN_LEN_M apart. `--max-gap` ends a
run at a hole in the bins longer than that many metres (the rule does not say; counts are printed for three readings).

Nothing here reads the model or its predictions. Result of 2026-12-02: decision 0032, "Truth filter".

    python scripts/sdb_truth_filter_count.py
"""
from __future__ import annotations

from collections import deque

import numpy as np

from gisnav.sdb import atl24, model

TOL_M, MIN_LEN_M, GEBCO_MIN_M = 0.3, 5000.0, 4.0
SUSPECT = [(1376, "2018-12-27"), (1368, "2018-12-27")]


def flat_runs(dep: np.ndarray, s: np.ndarray, ok: np.ndarray, max_gap: float | None = None) -> np.ndarray:
    """Mask of the bins inside a run. dep = depth, s = along-track metres (ascending), ok = bin may be in a run."""
    flag = np.zeros(len(dep), bool)
    lo, hi = deque(), deque()                        # indices of the window's minima and maxima
    i = 0
    for j in range(len(dep)):
        if not ok[j] or (max_gap is not None and j and s[j] - s[j - 1] > max_gap):
            lo.clear()
            hi.clear()
            i = j if ok[j] else j + 1
            if not ok[j]:
                continue
        while lo and dep[lo[-1]] >= dep[j]:
            lo.pop()
        lo.append(j)
        while hi and dep[hi[-1]] <= dep[j]:
            hi.pop()
        hi.append(j)
        while dep[hi[0]] - dep[lo[0]] > 2 * TOL_M:
            if lo[0] == i:
                lo.popleft()
            if hi[0] == i:
                hi.popleft()
            i += 1
        if s[j] - s[i] > MIN_LEN_M:
            flag[i:j + 1] = True
    return flag


def flagged(b, max_gap: float | None = None) -> np.ndarray:
    out = np.zeros(len(b), bool)
    for _, g in b.groupby(["track", "date", "beam"], sort=False):
        g = g.sort_values("k")
        x = np.radians(g.lon.values) * np.cos(np.radians(g.lat.values.mean())) * 6371008.8
        y = np.radians(g.lat.values) * 6371008.8
        s = np.r_[0.0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        out[g.index.values] = flat_runs(g.dep.values, s, g.gebco.values > GEBCO_MIN_M, max_gap)
    return out


def main() -> None:
    b = atl24.load().drop_duplicates(["track", "date", "beam", "k"]).reset_index(drop=True)
    b["dep"] = b.surface_h - b.ortho_h
    b["gebco"] = model.gebco_at(b.lon.values, b.lat.values)
    npass = b.groupby(["track", "date"]).ngroups
    print(f"{len(b):,} bins in {npass} passes")
    for gap in (None, 1000.0, 200.0):
        f = flagged(b, gap)
        d = b[f]
        print(f"max gap {gap}: {int(f.sum()):,} bins ({f.mean():.1%}) in {d.groupby(['track', 'date']).ngroups} passes; "
              f"their depth minus GEBCO, median {np.median(d.dep - d.gebco):+.2f} m")
        for t, day in SUSPECT:
            m = ((b.track == t) & (b.date == day)).values
            sh = m & (b.dep.values < 3)
            print(f"  track {t} {day}: {int((f & m).sum()):,} of {int(m.sum()):,} bins; of its {int(sh.sum()):,} bins "
                  f"under 3 m: {int((f & sh).sum())}")


if __name__ == "__main__":
    main()
