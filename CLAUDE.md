# CLAUDE.md: project conventions

## Machine and platform
- Windows 11 laptop (Lenovo Legion), PowerShell. This laptop is the master data store and runs the pipeline and the LAN pack server.
- The owner also has an Intel MacBook (2020). Do not rely on it: current Xcode needs Apple silicon. iOS builds run on GitHub Actions macOS runners.
- iPhone; free Apple ID only (no paid Apple Developer Program). App installs via Sideloadly (first install from Windows) and SideStore (7-day auto-refresh).

## Hard rules
- Free only: no paid services, no paid SDKs, no paywalled data. Never create accounts or request API keys; tell the owner what to sign up for.
- No disclaimers: the owner removed every "Not for navigation" label and safety disclaimer from both apps and the
  packs on 2026-11-29 (personal use; decision 0013). Do not add them back. Keep source attribution (licence requirement).
- Data quarantine: raw downloads in data/raw/<source>/ (cached), intermediates in data/work/, packs in packs/<region>/. data/ and packs/ are git-ignored. Never commit data, keys or credentials. Release assets are published by the owner from packs/_dist (decision 0014, GitHub Releases); nothing under data/ or packs/ is committed.
- Budget guard: stop and ask before any single download over 20 GB, total Phase 0 downloads over 100 GB, or free disk under 150 GB.
- No admin installs (WSL2, system services) or reboots without asking the owner.
- The LAN server binds to the local network only: no port forwarding, no tunnels, no internet exposure.
- Units: metres internally; display units set in the style (feet for land contours; depths in feet with metres kept in attributes). Record units in manifests.

## Layout
- regions/: region definitions (regions.yaml + GeoJSON)
- src/gisnav/: pipeline package and CLI (python -m gisnav ...)
- ios/: iPhone app sources (built in CI)
- .github/workflows/: CI, including the iOS build
- docs/: pack format, sources, decisions, reports
- tests/: pytest

## Decision log
- docs/decisions/NNNN-kebab-title.md, status PROPOSED; listed in docs/decisions/INDEX.md. Format in docs/decisions/README.md.
- Claude Code never sets a status other than PROPOSED; the owner decides.

## Working style
- Check before inventing: look for an existing convention in this file and docs/ before adding a new one.
- Commit at sensible checkpoints with descriptive messages. Never push unless the owner says so.
- Context budget: target 400k tokens, ceiling 500k. At the target, finish the current task at a natural break, then write a self-contained handoff prompt in docs/handoff-<phase>.md and tell the owner.

## Git identity
- Before the first commit of every session, run: git config user.name "PETRAGARRIGA" and git config user.email "362543284+pr9r77kvmb-eng@users.noreply.github.com". Never commit as pg@users.noreply.github.com: GitHub maps that address to an unrelated account named "pg".
