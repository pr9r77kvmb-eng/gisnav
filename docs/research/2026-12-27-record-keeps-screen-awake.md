# Record keeps the screen awake

Date: 2026-12-27. Task #1183. Reader: the owner, before the next app update; later, whoever changes the recording.

WAKE READY: YES
Reason: done and tested in a browser, with a stand-in for the phone's screen lock and once with Chromium's real one. Not yet tried on an iPhone: the
5-minute test is in `docs/iphone-setup.md`, section H2.

## In plain words
- Tap **Record** and the screen stays on until you stop. Nothing to tick. After the stop the phone locks as usual.
- The checkbox in the Tracks tab stays, now called "Keep screen awake when not recording too". Recording never changes it.
- **The power button, or another app in front, still stops the position.** iOS does this to every web app. That time stays a dashed line.
- If you close gisnav while recording and open it again, a red box asks for **one tap**. iOS wants a tap before it keeps the screen on.
- If the phone refuses, the track goes on and a red box says that a lock will leave a gap. It stays until solved or closed.

## What the iPhone does (sources read 2026-12-27)
| Question | Finding | Source |
|---|---|---|
| Home Screen app | Broken until iOS 18.3: the request was granted, yet the screen still locked. Fixed in iOS 18.4 (31 March 2025). Your phone had iOS 27.2.1 in our notes | [Safari 18.4 notes](https://developer.apple.com/documentation/safari-release-notes/safari-18_4-release-notes), [bug 254545](https://bugs.webkit.org/show_bug.cgi?id=254545) |
| Is a tap needed? | Yes, once each time the app is loaded; after that also without one, such as on return to the front (fixed April 2023) | [WebKit code](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/Modules/screen-wake-lock/WakeLock.cpp), [bug 255363](https://bugs.webkit.org/show_bug.cgi?id=255363) |
| Leaving the app | iOS drops the lock as soon as the app is hidden | [WebKit code](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/Modules/screen-wake-lock/WakeLockManager.cpp) |
| Low Power Mode | Sets Auto-Lock to 30 seconds. **Not settled** whether it overrides an app that keeps the screen on: Apple's page does not say. The standard allows a phone to refuse; WebKit's request code has no such check, so a refusal might not be reported | [Apple](https://support.apple.com/en-us/101604) (21 September 2026), [W3C](https://www.w3.org/TR/screen-wake-lock/) |
| Adaptive Power | On by default on iPhone 17 models; turns on Low Power Mode at 20 % battery. One developer reports that phones locked although the app asked them not to, only with this setting on. Seen in a search summary only | [Apple](https://support.apple.com/en-us/123707), [forum thread](https://developer.apple.com/forums/thread/815962) |

**Weak point:** if iOS grants the request and locks anyway, gisnav cannot know and shows no box. Only the test on the phone shows it.

Out of reach: the Apple forum thread (bot check; no other copy found). Searched: "isIdleTimerDisabled" with "Low Power Mode" and "Adaptive Power", and
"wake lock" with "Low Power Mode", web search, 2026-12-27.

## How it works
- One function in `src/gisnav/viewer/tracks.js` (`syncWake`) asks for the lock or lets it go, from two wishes: recording, or the checkbox. The pack download keeps its own, as before.
- It asks at the tap on Record before anything else, on return to the front, and after a refusal at the next tap. A lock the system takes is asked for again at once, at most every 30 seconds; otherwise at the next tap. A refusal never starts a loop.
- A request that is answered after the stop is let go at once.

## Tests
`tests/test_viewer_wake.py`, 14 cases, each in Chromium and in WebKit (the iPhone's engine, desktop build): record, stop, GPS off, checkbox, hidden and back, system release,
reload, refusal, no support, and stop, restart or hiding during a pending request. The two main ones fail on the old code (no request at all).
