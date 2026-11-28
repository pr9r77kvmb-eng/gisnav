// gisnav service worker: best-effort offline cache (a stopgap; the native app is the offline answer).
// - Viewer shell: precached, network-first with cache fallback.
// - Pack JSON / glyphs / sprites (plain GETs): network-first, cached copy when offline.
// - PMTiles byte ranges: the Cache API cannot store 206 responses, so each range is stored as a synthetic 200
//   keyed by url + "__range=<a>-<b>", and replayed as a 206 when the network fails. Only ranges fetched before
//   (tiles you have viewed) are available offline.
const SHELL = 'gisnav-shell-v1';
const DATA = 'gisnav-data-v1';
const NET_TIMEOUT_MS = 4000;
const SHELL_FILES = [
  '/', '/index.html', '/app.js', '/style.css', '/manifest.webmanifest', '/icon-180.png', '/icon-512.png',
  '/vendor/maplibre-gl/maplibre-gl.mjs', '/vendor/maplibre-gl/maplibre-gl-worker.mjs',
  '/vendor/maplibre-gl/maplibre-gl.css', '/vendor/pmtiles/pmtiles.js',
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith('gisnav-shell-') && k !== SHELL) await caches.delete(k);
    await self.clients.claim();
  })());
});

function withTimeout(p, ms) {
  return Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('network timeout')), ms))]);
}

async function networkFirst(req, cacheName, ignoreSearch) {
  const cache = await caches.open(cacheName);
  try {
    const res = await withTimeout(fetch(req), NET_TIMEOUT_MS);
    if (res.ok && res.status === 200) cache.put(req, res.clone()).catch(() => {});
    return res;
  } catch (e) {
    const hit = await cache.match(req, { ignoreSearch });
    if (hit) return hit;
    if (req.mode === 'navigate') {
      const shell = await caches.match('/index.html');
      if (shell) return shell;
    }
    return Response.error();
  }
}

function rangeKey(url, range) {
  const u = new URL(url);
  u.searchParams.set('__range', range.replace(/^bytes=/, '').replace(/\s/g, ''));
  return u.href;
}

async function rangeFetch(req, range) {
  const cache = await caches.open(DATA);
  const key = rangeKey(req.url, range);
  try {
    const res = await withTimeout(fetch(req), NET_TIMEOUT_MS);
    if (res.status === 206) {
      const copy = res.clone();
      copy.arrayBuffer().then((buf) => cache.put(key, new Response(buf, { status: 200, headers: {
        'Content-Type': copy.headers.get('Content-Type') || 'application/octet-stream',
        'X-Content-Range': copy.headers.get('Content-Range') || '',
        'ETag': copy.headers.get('ETag') || '',
      } }))).catch(() => {});
    }
    return res;
  } catch (e) {
    const hit = await cache.match(key);
    if (!hit) return Response.error();
    const buf = await hit.arrayBuffer();
    const h = { 'Content-Type': hit.headers.get('Content-Type'), 'Content-Range': hit.headers.get('X-Content-Range'),
                'Content-Length': String(buf.byteLength), 'Accept-Ranges': 'bytes' };
    if (hit.headers.get('ETag')) h.ETag = hit.headers.get('ETag');
    return new Response(buf, { status: 206, headers: h });
  }
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === '/ca.pem' || url.pathname.startsWith('/nmea/')) return;
  const range = req.headers.get('range');
  if (range) event.respondWith(rangeFetch(req, range));
  else if (url.pathname.startsWith('/packs')) event.respondWith(networkFirst(req, DATA, false));
  else event.respondWith(networkFirst(req, SHELL, true));   // ignoreSearch: maplibre adds ?v= to its worker URL
});
