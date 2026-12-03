# 0042 The Home Screen viewer updates itself in place; packs, tracks and settings stay
Status: PROPOSED
Date: 2026-12-02
Amends: 0011 (shell versioning, "Update now in Storage"). Uses 0031 (Get packs online).

## Context
Owner, 2026-12-02: to get the latest viewer on the iPhone they delete the Home Screen icon, open the page in Safari
again, add it to the Home Screen again and download every pack again. On iOS, deleting the icon deletes the app's
storage, so every pack (GBs) goes with it. The 0011 update path existed (versioned shell cache, BUILD stamp, a
waiting worker, "Update now") but did not reach the owner.

Why, from the code and from Playwright runs (Chromium and WebKit on Windows; not observed on the iPhone itself):
1. Nothing asked for an update while the app was in use. The browser looks for a new `sw.js` when it navigates to the
   page. iOS mostly resumes a Home Screen app instead of reloading it, and `app.js` never called
   `registration.update()`. (iOS behaviour inferred, not measured.)
2. When a new version had installed, the offer was only inside Storage: `renderShellUpdate` ran when Storage was
   opened, or if Storage happened to be open at the moment the install finished. On the map screen nothing showed it.
3. A race in `sw.js`: install skipped waiting whenever no page was counted as controlled. During a reload or launch the
   page being loaded is not counted yet, so a new version took over in the middle of that page's load, with no
   prompt (reproduced in Chromium: reload, then v2 controlled a page loaded by v1). One page could then mix files of
   two versions.
4. Not causes: cache-first navigation (that is what opens the app offline instantly; updates go through the worker
   lifecycle), and the HTTP cache for `sw.js` (the default `updateViaCache: 'imports'` already bypasses it for the
   worker script). The Pages CDN keeps files up to 10 minutes (`max-age=600`), so a deploy reaches phones up to
   10 minutes later; the install's `?v=BUILD` plus `cache: 'reload'` keeps old files out of a new version.

## Decision
- The viewer checks for a new version itself: on launch, when the app comes back to the foreground, and when the
  connection returns (at most once a minute), with `registration.update()`. Registration uses
  `updateViaCache: 'none'`.
- A version that is ready shows a banner over whatever screen is open: "A new version of gisnav is ready. Packs,
  tracks and settings stay on this device. [Update now] [Later]". Later hides it until the next launch. Update now
  tells the waiting worker to take over (`skipWaiting`) and reloads into it. It refuses while a pack download or
  import runs. A track being recorded resumes after the reload (tracks.js).
- Storage > Updates > **Check for app update**: offline, it says so and changes nothing. Online, it calls
  `registration.update()`, shows "Downloading the new version: n of m files" (the worker reports each shell file),
  then offers Update now. With nothing new it says "You have the latest version of the viewer (BUILD)". If the
  download fails, the current version stays and it says so.
- The worker skips waiting only on the very first install (`registration.active` is null). Every update waits for
  Update now, or until no gisnav window is open.
- Storage > Updates > **Update all packs**: each stored pack against its source. Release packs use `packs.json`
  (fetched `no-store`, 0031); packs from a pack server use its manifest (`packio.checkUpdate`). Only changed files are
  fetched. A pack keeps its complete old version until the new one has every file (the 0011 `pending` rule), and old
  files are freed only after the map has switched. Packs imported from Files are listed as needing an import. Offline
  it says so and changes nothing.
- Persistent storage (`navigator.storage.persist()`) is requested on every launch until granted, not only on the
  first run.
- What an update never touches: OPFS blobs, the IndexedDB catalog (packs, tracks, points, settings), localStorage.
  The worker deletes only `gisnav-*` shell caches other than its own, and only after the new cache is complete.

## Existing installs
The viewer deployed before this change (BUILD 91da1b2e6ae6) already offers an update in Storage once its browser has
installed the new worker. Checked with Playwright in Chromium and WebKit: v1 = that deployed viewer with a stored
pack; publish this version; launch online; Menu > Storage shows "A new version of the viewer is ready. Update now";
after the tap this version controls the page, the pack still opens, and an offline reload works. On the iPhone the
one unknown is whether iOS runs its navigation update check on a cold launch of the Home Screen app (see Context 1).

## Known limits (red-team review, 2026-12-02)
- Handled: a check gives up after 90 s (iOS may suspend the app mid-check), so it never blocks later checks. "Update
  now" offers again after 10 s if no takeover came. An update applied in another window offers a Reload instead of
  running old code silently. No app reload is allowed between two packs of "Update all packs". "Later" applies to
  that version only.
- Open: in the 10 minutes after a deploy, a Pages CDN edge that still holds the old `sw.js` could make the old
  version install as an "update". The install fetches `?v=<old BUILD>` and stores whatever the edge returns. Not
  seen; the cheapest check is to poll `sw.js` for 10 minutes after a deploy.
- Open, as before this change: a finished pack download opens that pack when the map shows a server pack or a pack
  message (`finishInstall`), so after "Update all packs" the map can show the last pack updated.
- Not measured on the iPhone: whether iOS checks for an update on a cold launch of the Home Screen app, and how a
  suspended install ends.

## Alternatives considered
- Network-first navigation (always fetch `index.html` when online): the app would wait on the network at every
  launch with weak signal, and it still would not replace the other cached files consistently. Rejected; 0011's
  offline-first start stays.
- Take over automatically (skipWaiting on every install, reload silently): no prompt, but a running page (a download,
  a track, a planned route on screen) would reload under the user. Rejected; a one-tap banner instead.
- Keep the offer in Storage only: this is what failed. Rejected.
- Version-check `index.html` and compare BUILD by hand: duplicates what the service-worker lifecycle already does
  atomically. Rejected.

## Consequences
- Getting a new viewer: open gisnav online, tap Update now on the banner (or Storage > Check for app update). No
  reinstall and no pack download.
- Getting new pack versions: Storage > Update all packs; changed files only.
- Tests: `tests/test_viewer.py::test_app_updates_in_place_keeping_packs` (Chromium) and `..._webkit` (WebKit; with a
  stored pack where WebKit can write OPFS, the macOS CI job).
