# CLAUDE.md: project conventions

## Machine and platform
- Windows 11 laptop (Lenovo 7 pro rtx5090 64g ram Legion), PowerShell. This laptop is the master data store and runs the pipeline and the LAN pack server.
- iPhone. The HTML web viewer (src/gisnav/viewer) is the only supported app; the native app is frozen (decision 0025).

## Hard rules
- Free only: no paid services, no paid SDKs, no paywalled data. Never create accounts or request API keys; tell the owner what to sign up for.
  Exception (owner, 2026-12-03, decision 0046 owner answers): free accounts with ActiveCaptain and Global Fishing Watch may be
  created; read their terms before using any data; the owner sets passwords and verification codes.
- No disclaimers: the owner removed every "Not for navigation" label and safety disclaimer from both apps and the
  packs on 2026-11-29 (personal use; decision 0013). Do not add them back. Keep source attribution (licence requirement).
- Data quarantine: raw downloads in data/raw/<source>/ (cached), intermediates in data/work/, packs in packs/<region>/. data/ and packs/ are git-ignored. Never commit data, keys or credentials. Release assets are published by the owner from packs/_dist (decision 0014, GitHub Releases); nothing under data/ or packs/ is committed.
- Budget guard: stop and ask before any single download over 20 GB, total Phase 0 downloads over 100 GB, or free disk under 150 GB.
- No admin installs (WSL2, system services) or reboots without asking the owner.
- The LAN server binds to the local network only: no port forwarding, no tunnels, no internet exposure.
- Published depths win (owner, 2026-12-03): never overwrite a published figure (charted sounding, contour, dredged depth,
  depth-area limit). An inferred depth (SDB, owner estimate) only fills where there is no figure or the existing one is
  itself inferred or low confidence, and stays inside a charted band's limits. Inferred data enhances, never replaces.
- Units: metres internally; display units set in the style (feet for land contours; depths in feet with metres kept in attributes). Record units in manifests.

## Layout
- regions/: region definitions (regions.yaml + GeoJSON)
- src/gisnav/: pipeline package and CLI (python -m gisnav ...)
- ios/: native iPhone app sources, frozen and unsupported (0025); do not change
- .github/workflows/: CI, including the frozen iOS build
- docs/: pack format, sources, decisions, reports
- tests/: pytest

## Decision log
- docs/decisions/NNNN-kebab-title.md, status PROPOSED; listed in docs/decisions/INDEX.md. Format in docs/decisions/README.md.
- Claude Code never sets a status other than PROPOSED; the owner decides.

## Working style
- Check before inventing: look for an existing convention in this file and docs/ before adding a new one.
- Commit at sensible checkpoints with descriptive messages. Never push unless the owner says so.
- Handoffs (root CLAUDE.md "Session handoff"): at the end of a session or when the owner asks, never on context size (auto-compaction handles long sessions). Handoff prompts go to docs/handoffs/YYYY-MM-DD-<topic>.md. docs/STATE.md is the one current-state file: overwrite it, never append (old handoffs: docs/archive/handoffs/).
- Unattended work: the shared runner (../RUNNER; decision 0037). Queues in docs/status/; the owner queue renders into docs/STATE.md.

## Git identity
- Before the first commit of every session, run: git config user.name "PETRAGARRIGA" and git config user.email "362543284+pr9r77kvmb-eng@users.noreply.github.com". Never commit as pg@users.noreply.github.com: GitHub maps that address to an unrelated account named "pg".
