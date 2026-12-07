# Docs index: which file holds what

Read CLAUDE.md and docs/STATE.md first; open the rest only when the task needs it.

- docs/STATE.md: current state (at most 8 KB, overwritten).
- docs/status/owner_items.md: open owner items, rendered from docs/status/owner_queue.yaml (edit the YAML).
  Closed items: docs/status/archive/owner_queue-closed.yaml.
- docs/status/long_jobs.yaml: long jobs not yet finished (state in out/runner/jobs.json); finished ones in
  docs/status/archive/long_jobs-done.yaml. docs/status/task_queue.yaml is not maintained (pg-run's queue.db).
- docs/decisions/INDEX.md: every decision with its status; the records are docs/decisions/NNNN-*.md.
- docs/phase1-issues.md: open issue list and holds (e.g. O6).
- docs/pack-format.md: the pack contract (manifest, layers, routing planes).
- docs/release-packs.md: release and upload steps (0014, 0031).
- docs/sources/README.md and docs/sources/*.md: data sources, licences and attribution.
- docs/phase5-lessons.md: build checklist for a new region.
- docs/land-schema.md, vegetation-schema.md, masks.md, usgs-symbol-gaps.md: layer schemas and rules.
- docs/bahamas-*.md, bimini-chub-dog-leg.md, water-routing-pilot.md: Bahamas imagery and router background.
- docs/nmea-input.md, iphone-setup.md, qfield.md, ios-build-and-install.md: devices (native app frozen, 0025).
- docs/reports/, docs/research/: dated measurements and research cited by decisions.
- docs/phase0-*.md, phase3-options.md, phase5-pilot.md: finished phases, kept because decisions cite them.
- docs/archive/handoffs/: finished handoffs. New handoffs go to docs/handoffs/.
