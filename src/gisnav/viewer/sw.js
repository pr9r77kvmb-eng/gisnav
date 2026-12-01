// gisnav service worker: the app shell only (docs/decisions/0011).
// - Packs and tiles never pass through here: they are read from OPFS (store.js) or fetched straight from a pack server.
// - The shell is precached into a versioned cache. A new version is installed completely before the old cache is
//   deleted (activate runs only after install succeeded).
// - A navigation never gets Response.error(): cached index.html, else the network, else offline.html, else a plain
//   readable page.
// BUILD is the sha256 (first 12 hex) of the shell files below except this one; scripts/stamp_sw.py updates it and
// tests/test_viewer.py checks it, so any shell change ships a new cache.
const BUILD = 'fb719cb7264f';
const CACHE = 'gisnav-shell-' + BUILD;
const SHELL = [
  'index.html', 'offline.html', 'app.js', 'store.js', 'packio.js', 'packworker.js', 'tracks.js', 'padus.js', 'search.js', 'routing.js', 'waterrouting.js', 'tides.js', 'plan.js', 'style.css',
  'manifest.webmanifest', 'icon-180.png', 'icon-512.png',
  'vendor/maplibre-gl/maplibre-gl.mjs', 'vendor/maplibre-gl/maplibre-gl-worker.mjs',
  'vendor/maplibre-gl/maplibre-gl.css', 'vendor/pmtiles/pmtiles.js', 'vendor/js-sha256/sha256.min.js',
];
const scope = new URL(self.registration.scope);
const shellUrl = (rel) => new URL(rel, scope).href;
const SHELL_SET = new Set(SHELL.map(shellUrl));

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    // ?v=BUILD plus cache: 'reload': neither the browser cache nor the Pages CDN (max-age 600) can hand back an older
    // file under the new version. Stored under the bare URL. Any failure fails the install; the old version stays.
    await Promise.all(SHELL.map(async (rel) => {
      const r = await fetch(new Request(`${shellUrl(rel)}?v=${BUILD}`, { cache: 'reload' }));
      if (!r.ok) throw new Error(`${rel}: HTTP ${r.status}`);
      await cache.put(shellUrl(rel), r);
    }));
    // First install: take over at once. An update waits until no page uses the old version (or the user taps
    // "Update now" in Storage), so a running page never mixes old and new files.
    if (!(await self.clients.matchAll({ includeUncontrolled: false })).length) await self.skipWaiting();
  })());
});

self.addEventListener('message', (event) => {
  if (event.data === 'skipWaiting') self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith('gisnav-') && k !== CACHE) await caches.delete(k);
    await self.clients.claim();
  })());
});

const OFFLINE_TEXT = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">' +
  '<title>gisnav offline</title><body style="font:16px system-ui;padding:2em;background:#101418;color:#eee">' +
  '<h1>gisnav is offline</h1><p>The viewer is not stored on this device yet. Open it once with a connection, ' +
  'then it works offline.</p><p><a style="color:#9cf" href="./">Try again</a></p></body>';

async function navigation(req) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(shellUrl('index.html'));
  if (hit) return hit;
  try {
    return await fetch(req);
  } catch (e) {
    return (await cache.match(shellUrl('offline.html'))) ||
      new Response(OFFLINE_TEXT, { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
  }
}

async function shellFile(req, url) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(url, { ignoreSearch: true });
  if (hit) return hit;
  try {
    return await fetch(req);
  } catch (e) {
    return new Response('offline: ' + url, { status: 504, headers: { 'Content-Type': 'text/plain' } });
  }
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== scope.origin || !url.href.startsWith(scope.href)) return;
  const bare = url.origin + url.pathname;   // maplibre adds ?v= to its worker URL
  if (req.mode === 'navigate') {
    if (bare === scope.href || bare === shellUrl('index.html')) event.respondWith(navigation(req));
    return;                                  // other pages (e.g. /ca.pem on the LAN server) go to the network
  }
  if (SHELL_SET.has(bare)) event.respondWith(shellFile(req, bare));
  // Anything else (packs, /packs index, ca.pem) goes to the network untouched.
});
