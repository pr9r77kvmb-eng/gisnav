# 0006 Cloud iOS build on GitHub Actions, signing with a free Apple ID (Sideloadly, SideStore)
Status: ACCEPTED (owner, 2026-11-28)
Applies to the native app only, frozen by 0025 (2026-11-30).
Date: 2026-11-28

## Context
The owner has a Windows laptop and an Intel MacBook that cannot run current Xcode, and only a free Apple ID (hard
rule: no paid services). The app must still be built from source and installed on the iPhone.

Facts checked 2026-11-28:
- GitHub-hosted `macos-26` (arm64) image 20261123 ships Xcode 26.0.1 to 26.6 (default 26.6) with iOS 26.2/26.4/26.5
  simulators; Xcode 27 is a preview image only (github.com/actions/runner-images, README and
  images/macos/macos-26-arm64-Readme.md).
- Billing (docs.github.com/en/billing/concepts/product-billing/github-actions): GitHub Free includes USD 12 of
  Actions compute per month and 500 MB artifact storage; macOS 3/4-core costs USD 0.062 per minute (Linux 2-core
  0.006, about 10x); standard runners in public repositories are free and do not use the allowance; without a
  payment method, usage is blocked when the allowance is used up. So a private repo gets about 190 macOS minutes a
  month (12 / 0.062, our arithmetic).
- Free Apple ID: 3 active sideloaded apps (SideStore counts as one), 10 app IDs per 7 days, apps expire after 7 days
  (docs.sidestore.io/docs/faq; sideloadly.io).
- Sideloadly 0.71.0 on Windows needs the web (non-Microsoft Store) iTunes and iCloud (sideloadly.io).
- SideStore: installed with iloader (iloader.app) from a computer once; refreshes on the phone with the LocalDevVPN
  App Store app connected (docs.sidestore.io/docs/installation/prerequisites and /install).

## Decision
- Build in CI: `.github/workflows/ios-build.yml` on `macos-26`, Xcode 26.6 selected explicitly, XcodeGen generates
  the project, unit tests run on an iPhone simulator, an unsigned Release `.app` (CODE_SIGNING_ALLOWED=NO) is zipped
  as `Payload/GisNav.app` into `GisNav-unsigned.ipa` and uploaded as an artifact (14-day retention).
- Triggers: push touching `ios/**` or the workflow, and manual `workflow_dispatch`, to save macOS minutes.
- Repo public (owner, 2026-11-28): github.com/pr9r77kvmb-eng/gisnav. Standard macOS runners are free and unlimited
  for a public repo, which covers the compile-fix loop. Only code is public: data/, packs/ and *.pem stay git-ignored.
- Sign and install on Windows with Sideloadly and the free Apple ID; set up SideStore (iloader + LocalDevVPN) for
  on-phone 7-day refresh. Owner steps: docs/ios-build-and-install.md.

## Alternatives considered
- Paid Apple Developer Program (1-year signing, TestFlight): violates the free-only rule.
- AltStore classic / AltServer on Windows: same 7-day limit, needs the PC on the same Wi-Fi to refresh; SideStore
  refreshes from the phone.
- Build on the Intel Mac: current Xcode needs Apple silicon (CLAUDE.md); older Xcode cannot target the latest iOS SDK.
- Other free macOS CI (e.g. Codemagic, Bitrise free tiers): extra accounts; GitHub is also where the code lives.
- Commit a generated .xcodeproj: noisy diffs and hard to edit without a Mac; XcodeGen keeps a readable spec.

## Consequences
Every build uses about 10-20 macOS minutes (estimate, not measured), so roughly 10-15 builds a month fit a private
repo. The app expires 7 days after the last refresh. Every refresh (SideStore or Sideloadly) signs through Apple's
servers, so it needs an internet connection; SideStore also needs LocalDevVPN connected. On a trip longer than 7 days
without internet the app stops opening, and no free method avoids that: refresh right before leaving, and keep the
web viewer (Safari, cached) as the fallback. Data normally survives a re-sign with the same bundle ID (unverified).
Restricted entitlements (e.g. multicast for UDP broadcast NMEA) are unavailable to free accounts.
