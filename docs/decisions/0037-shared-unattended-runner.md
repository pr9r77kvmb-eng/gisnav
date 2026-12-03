# 0037 Unattended work through the shared runner; one state file with an owner queue
Status: PROPOSED
Date: 2026-12-02

## Context
The root CLAUDE.md (section "Unattended and parallel work", 2026-12-02) says unattended work
runs as queued tasks: a headless `claude -p` run per task, in its own git worktree and
branch, merged by fast-forward after its checks pass, with owner questions in a structured
queue. Boat Design Suite built such a runner (its decision 0049). It is now a shared local
repo beside the projects, `../RUNNER` (`docs/design.md` there), with one driver for every
project under one global concurrency limit. The project also had 19 `docs/handoff-*.md` files
against the root rule of one current-state file that is overwritten.

## Decision
1. Unattended tasks run through the shared runner. The config is `.claude/runner.yaml`:
   - Git Bash with `. scripts/env.sh` and a quoted `cygpath` PYTHONPATH to the worktree's `src/`;
   - no data links, since `src/gisnav/paths.py` already resolves `data/` and `packs/` to the main checkout;
   - the git identity of this file's "Git identity" rule;
   - per-commit tests `python -m pytest -q -m "not slow"`.
   Task worktrees live beside the repo in `OFFLINE GIS NAV.worktrees/<task_id>`, on branch `task/<id>`.
2. Queues are in `docs/status/`:
   - `task_queue.yaml`;
   - `owner_queue.yaml`, seeded from the Phase 5 open items and the Phase 3 follow-ups, with defaults;
   - `long_jobs.yaml`, which holds the five pack builds, all held.
3. Budget guard, unattended: a task never downloads past the guard. It ends with "BLOCKED:"
   and the runner turns that into an owner item. Pack builds stay held until released.
4. `docs/STATE.md` is the one current-state file, overwritten. The runner renders the owner
   queue into it. Old handoffs are moved (git mv) to `docs/archive/handoffs/`. New handoff
   prompts go to `docs/handoffs/YYYY-MM-DD-<topic>.md`.
5. Hooks (`.claude/settings.json`) are a Stop hook and a Notification hook. Both go
   through `tools/runner_hook.py`, a copy of the runner's shim that exits 0 silently when
   the runner is absent (clones, CI). Any `git push` needs the owner's approval (permission
   `ask`); unattended, that becomes a denial.

## Alternatives considered
- A runner copy inside this repo: it drifts from the other projects' copies, and one driver
  for all projects needs one code base.
- Keep handoff files per phase: this breaks the root rule, and the 19 files made the current
  state hard to find.
- Link `data/` and `packs/` into worktrees as BDS does: not needed, because `paths.py`
  already points at the main checkout.

## Consequences
- Tasks write `data/` and `packs/` in the main checkout. Pack builds are therefore long jobs
  that the owner releases, not tasks.
- Branch `bahamas-sdb` changes `docs/handoff-phase5.md` and `docs/decisions/INDEX.md`. When it
  merges, git follows the rename, and INDEX.md needs a hand merge of its last rows.
- A project clone without `../RUNNER` has no runner. Its hooks do nothing.
