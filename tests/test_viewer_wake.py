"""Record keeps the screen awake by itself (tracks.js "wake lock", decision 0012; owner, 2026-12-27).

The full viewer runs with a fake navigator.wakeLock that follows WebKit: a request needs a tap until one was granted on
this page load, a hidden page is refused, hiding the page releases every lock."""
import pytest

pytest.importorskip("playwright.sync_api")
from test_viewer import (CHROMIUM_ARGS, Server, feed, open_tracks, packs, pw, wait_ready,  # noqa: E402,F401
                         watch_console)
from gisnav import serve  # noqa: E402

FAKE = """(() => {
  const F = window.F = { asked: 0, granted: 0, live: new Set(), most: 0, mode: 'webkit', hold: false, waiting: [],
                         authorized: false, vis: 'visible', tapAt: -1e9 };
  try { F.mode = sessionStorage.getItem('fake-wake') || F.mode; } catch (e) {}
  // Playwright's evaluate() counts as a user action in Chromium: only real clicks count here, for 5 s as in the browsers.
  Object.defineProperty(navigator, 'userActivation', { configurable: true,
    get: () => ({ isActive: performance.now() - F.tapAt < 5000 }) });
  for (const ev of ['pointerup', 'click']) window.addEventListener(ev, (e) => { if (e.isTrusted) F.tapAt = performance.now(); }, true);
  class Sentinel extends EventTarget {
    constructor() { super(); this.released = false; this.type = 'screen'; F.live.add(this); F.most = Math.max(F.most, F.live.size); }
    async release() { if (this.released) return; this.released = true; F.live.delete(this); this.dispatchEvent(new Event('release')); }
  }
  const no = (n) => { throw new DOMException('refused by the fake', n); };
  const wakeLock = { request: async () => {
    F.asked += 1;
    const tap = navigator.userActivation.isActive;
    if (F.hold) await new Promise((res) => F.waiting.push(res));
    if (F.vis !== 'visible') no('InvalidStateError');
    if (F.mode === 'refuse') no('NotAllowedError');
    if (F.mode === 'webkit' && !tap && !F.authorized) no('NotAllowedError');
    F.authorized = true; F.granted += 1;
    return new Sentinel();
  } };
  Object.defineProperty(navigator, 'wakeLock', { configurable: true, get: () => (F.mode === 'none' ? undefined : wakeLock) });
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => F.vis });
  F.go = () => { F.hold = false; for (const r of F.waiting.splice(0)) r(); };
  F.system = () => { for (const s of [...F.live]) s.release(); };           // the system takes the lock away
  F.see = (v) => { F.vis = v; if (v === 'hidden') F.system(); document.dispatchEvent(new Event('visibilitychange')); };
})()"""


@pytest.fixture(scope="module")
def server(packs):  # noqa: F811
    with Server(serve.create_app(packs_dir=packs)) as srv:
        yield srv


@pytest.fixture(scope="module", params=["chromium", "webkit"])
def engine(request, pw):  # noqa: F811
    try:
        b = getattr(pw, request.param).launch(args=CHROMIUM_ARGS if request.param == "chromium" else [])
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"{request.param} not installed for playwright: {e}")
    yield b
    b.close()


@pytest.fixture
def page(server, engine):
    ctx = engine.new_context(viewport={"width": 390, "height": 760}, has_touch=True, permissions=["geolocation"],
                              geolocation={"latitude": 25.53, "longitude": -80.27, "accuracy": 5})
    ctx.add_init_script(FAKE)
    pg = ctx.new_page()
    errors = watch_console(pg)
    pg.goto(server.url + "/?sw=0")
    wait_ready(pg)
    yield pg
    ctx.close()
    assert not errors, errors


def F(page, js):
    return page.evaluate("(() => { const F = window.F; return " + js + "; })()")


def settle(page):
    page.wait_for_timeout(150)


def menu(page):
    if page.locator("#rec").is_hidden():
        page.click("#panel-toggle")


def record(page, on=True):
    menu(page)
    page.click("#rec")
    page.wait_for_function(f"(window.gisnav.tracks._state.active !== null) === {str(on).lower()}")
    settle(page)


def box(page, on):
    open_tracks(page)
    settle(page)
    page.set_checked("#tr-wake", on)
    page.evaluate("document.getElementById('routes').hidden = true")
    settle(page)


def held(page):
    return F(page, "F.live.size")


def notice(page):
    return page.inner_text("#rec-wake") if page.locator("#rec-wake").is_visible() else ""


def test_record_asks_for_the_lock_and_stop_releases_it(page):
    assert F(page, "F.asked") == 0
    record(page)
    assert held(page) == 1 and F(page, "F.asked") == 1
    assert notice(page) == ""
    assert page.evaluate("localStorage.getItem('gisnav:wake')") is None      # the saved choice is not touched
    record(page, False)
    assert held(page) == 0
    assert page.evaluate("localStorage.getItem('gisnav:wake')") is None


def test_the_request_leaves_with_the_tap_before_any_wait(page):
    """In the same task as the click: nothing (IndexedDB, tide table) is awaited first."""
    menu(page)
    assert page.evaluate("() => { document.getElementById('rec').click(); return window.F.asked; }") == 1
    page.wait_for_function("window.gisnav.tracks._state.active !== null")


def test_gps_off_stops_the_recording_and_releases(page):
    record(page)
    page.wait_for_function("window.gisnav.pos.on")
    page.click("#gps")
    page.wait_for_function("window.gisnav.tracks._state.active === null")
    settle(page)
    assert held(page) == 0


def test_checkbox_and_recording_share_one_lock(page):
    box(page, True)
    assert held(page) == 1
    record(page)
    assert held(page) == 1 and F(page, "F.asked") == 1
    record(page, False)
    assert held(page) == 1                                                   # the checkbox still wants it
    assert page.evaluate("localStorage.getItem('gisnav:wake')") == "1"
    record(page)
    box(page, False)
    assert held(page) == 1                                                   # now the recording does
    record(page, False)
    assert held(page) == 0 and F(page, "F.most") == 1


def test_asked_again_when_the_app_returns_to_the_front(page):
    record(page)
    page.evaluate("window.F.see('hidden')")
    settle(page)
    assert held(page) == 0 and F(page, "F.asked") == 1                       # nothing is asked while hidden
    page.evaluate("window.F.see('visible')")
    settle(page)
    assert held(page) == 1 and F(page, "F.asked") == 2 and notice(page) == ""


def test_system_release_is_asked_again_once_not_in_a_loop(page):
    record(page)
    page.evaluate("window.F.system()")
    settle(page)
    assert held(page) == 1 and F(page, "F.asked") == 2
    page.evaluate("window.F.system()")                                       # again within WAKE_RETRY_MS
    page.wait_for_timeout(500)
    assert held(page) == 0 and F(page, "F.asked") == 2
    assert "Tap the screen once" in notice(page)
    page.click("#rec-wake")
    settle(page)
    assert held(page) == 1 and notice(page) == ""


def test_resumed_recording_gets_the_lock_at_the_next_tap(page):
    record(page)
    page.reload()
    wait_ready(page)
    page.wait_for_function("window.gisnav.tracks._state.active !== null")
    settle(page)
    assert F(page, "F.asked") == 1 and held(page) == 0                       # refused: no tap on this page yet
    assert "Tap the screen once" in notice(page)
    page.wait_for_timeout(500)
    assert F(page, "F.asked") == 1                                           # no loop
    page.touchscreen.tap(195, 300)                                           # anywhere: the map or a panel
    settle(page)
    assert held(page) == 1 and notice(page) == ""
    record(page, False)
    assert held(page) == 0


@pytest.mark.parametrize("mode,words", [("refuse", "did not allow"), ("none", "cannot keep the screen on")])
def test_no_lock_is_said_and_recording_goes_on(page, mode, words):
    page.evaluate("(m) => { window.F.mode = m; }", mode)
    record(page)
    assert words in notice(page) and "gap" in notice(page)
    assert held(page) == 0
    page.wait_for_function("window.gisnav.tracks._state.pts.length === 1", timeout=10000)
    page.evaluate("navigator.geolocation.clearWatch(window.gisnav.pos.watch)")
    feed(page, [[6, 7, 0, 5], [12, 14, 0, 5]])
    assert page.evaluate("window.gisnav.tracks._state.pts.length") == 3
    n = F(page, "F.asked")
    page.wait_for_timeout(500)
    assert F(page, "F.asked") == n                                           # no loop
    page.click("#rec-wake")                                                  # closed for this recording ...
    settle(page)
    assert notice(page) == ""
    record(page, False)
    record(page)
    assert words in notice(page)                                             # ... and said again for the next one
    record(page, False)
    assert notice(page) == ""


def test_stop_while_the_request_is_pending_leaves_no_lock(page):
    page.evaluate("window.F.hold = true")
    record(page)
    assert F(page, "F.asked") == 1 and held(page) == 0
    record(page, False)
    page.evaluate("window.F.go()")
    settle(page)
    assert F(page, "F.granted") == 1 and held(page) == 0 and notice(page) == ""


def test_stop_and_start_while_pending_makes_one_request(page):
    page.evaluate("window.F.hold = true")
    record(page)
    record(page, False)
    record(page)
    assert F(page, "F.asked") == 1
    page.evaluate("window.F.go()")
    settle(page)
    assert held(page) == 1 and F(page, "F.most") == 1 and F(page, "F.asked") == 1


def test_hidden_and_back_while_pending_asks_once_more(page):
    page.evaluate("window.F.hold = true")
    record(page)
    page.evaluate("window.F.see('hidden')")
    page.evaluate("window.F.go()")                                           # refused: the page is hidden
    settle(page)
    assert held(page) == 0 and notice(page) == ""
    page.evaluate("window.F.see('visible')")
    settle(page)
    assert held(page) == 1 and F(page, "F.asked") == 2


def test_a_tap_that_no_longer_counts_waits_for_the_next(page):
    """Back in the front with the grant forgotten and the last tap long past: the notice asks for a tap."""
    record(page)
    page.evaluate("window.F.tapAt = -1e9; window.F.see('hidden'); window.F.authorized = false; window.F.see('visible')")
    settle(page)
    assert held(page) == 0 and "Tap the screen once" in notice(page)
    page.click("#rec-wake")
    settle(page)
    assert held(page) == 1 and notice(page) == ""


def test_the_tracks_tab_says_that_recording_does_it_by_itself(page):
    open_tracks(page)
    text = page.inner_text("#tracks")
    assert "Recording (Menu > Record) keeps the screen awake by itself." in text
    assert "power button" in text and "another app" in text
    assert "Keep screen awake when not recording too" in text
