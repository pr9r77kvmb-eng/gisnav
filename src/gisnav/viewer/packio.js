// Getting packs onto the device: download from a pack server (the LAN server; any server that sends CORS headers),
// or import files picked from the Files app (.tar bundles from `python -m gisnav bundle`, single .pmtiles files,
// manifest.json). Every file is checked against the manifest's size and sha256 before the pack is recorded.
import * as store from './store.js';

const CONCURRENCY = 4;
let worker = null;
let seq = 0;
const pending = new Map();   // id -> {resolve, reject, onProgress}

function getWorker() {
  if (worker) return worker;
  worker = new Worker(new URL('./packworker.js', import.meta.url));
  worker.onmessage = (e) => {
    const m = e.data;
    const p = pending.get(m.id);
    if (!p) return;
    if (m.progress != null) { p.onProgress(m.progress); return; }
    pending.delete(m.id);
    if (m.ok) p.resolve(m); else p.reject(Object.assign(new Error(m.error), { name: m.name || 'Error' }));
  };
  worker.onerror = (e) => {
    for (const p of pending.values()) p.reject(new Error('pack worker failed: ' + (e.message || 'unknown')));
    pending.clear();
    worker = null;
  };
  return worker;
}

// stallMs: a download that receives no bytes for this long stops with a StallError (critique 2026-12-05 finding 16);
// the tests shorten it.
export const config = { stallMs: 60000 };

function runJob(job, onProgress) {
  const id = ++seq;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject, onProgress });
    getWorker().postMessage({ id, job: { ...job, stall_ms: config.stallMs } });
  });
}

let busy = false, cancelled = false;
export const isBusy = () => busy;
const liveFetches = new Set();   // AbortControllers of the main-thread fetches (manifests, update checks)

// Cancel the running download or import: every job in the worker stops, and so does a manifest or update-check fetch;
// bytes already copied stay on the device as the start of the next run (keepStopped), and the installed version is
// never replaced by a partial one (a stopped update is recorded as pending).
export function cancel() {
  if (!busy && !liveFetches.size) return false;
  if (busy) cancelled = true;
  for (const c of liveFetches) c.abort();
  for (const id of pending.keys()) getWorker().postMessage({ cancel: id });
  return true;
}

// A main-thread fetch with the same stall timer as the file bodies (review #147 finding 5): no response or no bytes
// for config.stallMs ends it with a StallError; cancel() ends it with an AbortError. Returns the body as an
// ArrayBuffer. check(r) may throw on the response (status, headers) before the body is read.
async function fetchBody(url, init, what, check = () => {}) {
  const ctl = new AbortController();
  let timer = 0, stalled = false;
  const arm = () => { clearTimeout(timer); timer = setTimeout(() => { stalled = true; ctl.abort(); }, config.stallMs); };
  liveFetches.add(ctl);
  try {
    if (busy && cancelled) throw Object.assign(new Error('cancelled'), { name: 'AbortError' });
    arm();
    const r = await fetch(url, { ...init, signal: ctl.signal });
    check(r);
    const parts = [];
    let n = 0;
    if (r.body && r.body.getReader) {
      const rd = r.body.getReader();
      for (;;) {
        arm();
        const { done, value } = await rd.read();
        if (done) break;
        parts.push(value); n += value.length;
      }
    } else {
      const b = new Uint8Array(await r.arrayBuffer()); parts.push(b); n = b.length;
    }
    const out = new Uint8Array(n);
    let o = 0;
    for (const v of parts) { out.set(v, o); o += v.length; }
    return out.buffer;
  } catch (e) {
    if (stalled) {
      throw Object.assign(new Error(`${what}: no data for ${Math.round(config.stallMs / 1000)} s`), { name: 'StallError' });
    }
    if (ctl.signal.aborted) throw Object.assign(new Error('cancelled'), { name: 'AbortError' });
    throw e;
  } finally {
    clearTimeout(timer);
    liveFetches.delete(ctl);
  }
}

// A stopped run (stall, Cancel, storage full, too many failures) is recorded like a partial install (review #147
// finding 4): as the pack's unfinished update (pending) when a complete version is installed, which the map keeps
// using, else as the pack with its missing files. So every file it brought is named by a pack record: a later Delete
// of another pack or a completed install (store.gcBlobs) keeps them, Storage shows the pack as not finished with
// Resume / Check for updates, and Delete of that pack frees them. A loose file the worker was writing is named by its
// sha256, so it is kept too and the next run resumes it. Chosen over a Delete that frees only the deleted pack's files:
// that would leave a stopped run's files on the device with no record the user can see or delete.
async function keepStopped(manifest, manifestSha, source) {
  try { await recordInstall(manifest, manifestSha, source); } catch (e) { /* storage full: the record cannot be written */ }
}

// Why a run stopped, for the message: 'stall', 'cancel', 'storage' or null (any other error).
export function stopKind(err) {
  const n = err && err.name;
  return n === 'StallError' ? 'stall' : n === 'AbortError' ? 'cancel' : n === 'QuotaExceededError' ? 'storage' : null;
}

// Keep the screen on while a long copy runs: iOS suspends a locked Home Screen app mid-download.
async function withJobGuards(fn) {
  if (busy) throw new Error('another download or import is running');
  busy = true; cancelled = false;
  let lock = null;
  try { if (navigator.wakeLock) lock = await navigator.wakeLock.request('screen'); } catch (e) { /* not granted */ }
  try {
    return await fn();
  } finally {
    busy = false;
    if (lock) lock.release().catch(() => {});
  }
}

// Record a finished install. A pack that is already complete keeps its working manifest until the new version has
// every file; until then the new version waits in `pending`, so the map never switches to an incomplete version.
async function recordInstall(manifest, manifestSha, source) {
  const fresh = packRecord(manifest, { manifest_sha256: manifestSha, source });
  fresh.missing = (await store.missingFiles(fresh, true)).map((f) => f.path);
  const prev = await store.getPack(manifest.pack_id);
  const prevComplete = !!prev && !(await store.missingFiles(prev, true)).length;
  if (fresh.missing.length && prevComplete && prev.manifest_sha256 !== manifestSha) {
    const rec = { ...prev, pending: { manifest, manifest_sha256: manifestSha, source, missing: fresh.missing,
                                     pack_version: manifest.pack_version } };
    await store.put('packs', rec);
    return { pack: rec, kept: true };
  }
  await store.put('packs', fresh);
  return { pack: fresh, kept: false };
}

// Copy every job, CONCURRENCY at a time, reporting total bytes done. Records each verified blob as it lands.
async function runAll(jobs, report) {
  const total = jobs.reduce((s, j) => s + j.size, 0);
  const done = new Map();
  const sum = () => [...done.values()].reduce((a, b) => a + b, 0);
  let i = 0, failed = null;
  const failures = [];
  async function lane() {
    while (i < jobs.length && !failed && !cancelled) {
      const j = jobs[i++];
      try {
        await runJob(j, (b) => { done.set(j.sha256, b); report(sum(), total, j.path); });
        await store.put('blobs', { sha256: j.sha256, size: j.size, verified: true });
        done.set(j.sha256, j.size);
        report(sum(), total, j.path);
      } catch (e) {
        failures.push(`${j.path}: ${e.message}`);
        // A stop (stall, Cancel, storage full) ends the whole run: the other files would stall or fail the same way.
        if (cancelled || e.name === 'AbortError') failed = failed || Object.assign(new Error('cancelled'), { name: 'AbortError' });
        else if (e.name === 'StallError') {
          failed = failed || Object.assign(new Error(`the download stopped receiving data (${e.message})`), { name: 'StallError' });
          cancel();
        } else if (e.name === 'QuotaExceededError') {
          failed = failed || Object.assign(new Error('Not enough storage on this device: ' + e.message), { name: 'QuotaExceededError' });
          cancel();
        }
        if (failures.length >= 20) failed = failed || new Error(failures.slice(0, 5).join('; '));
      }
    }
  }
  await Promise.all(Array.from({ length: Math.min(CONCURRENCY, jobs.length) }, lane));
  if (failed) throw failed;
  if (cancelled) throw Object.assign(new Error('cancelled'), { name: 'AbortError' });
  return failures;
}

function uniqueBySha(files) {
  const seen = new Map();
  for (const f of files) if (!seen.has(f.sha256)) seen.set(f.sha256, f);
  return [...seen.values()];
}

function packRecord(manifest, extra) {
  return {
    id: manifest.pack_id, name: (manifest.region && manifest.region.name) || manifest.pack_id,
    pack_version: manifest.pack_version, total_bytes: manifest.total_bytes, manifest,
    installed: new Date().toISOString(), ...extra,
  };
}

async function sha256Hex(buf) {
  const d = await crypto.subtle.digest('SHA-256', buf);
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

// ------------------------------------------------------------------------------------------------ servers

export function normaliseServer(s) {
  s = String(s || '').trim().replace(/\/+$/, '');
  if (!s) throw new Error('enter a pack server address');
  if (!/^https?:\/\//.test(s)) s = 'https://' + s;
  return s.replace(/\/packs$/, '');
}

export async function listServer(server) {
  const base = normaliseServer(server);
  const r = await fetch(base + '/packs', { cache: 'no-store' });
  if (!r.ok) throw new Error(`${base}/packs: HTTP ${r.status}`);
  const idx = await r.json();
  return { base, packs: idx.packs || [] };
}

async function fetchManifest(packBase) {
  const buf = await fetchBody(packBase + '/manifest.json', { cache: 'no-store' }, 'manifest.json', (r) => {
    if (!r.ok) throw new Error(`manifest: HTTP ${r.status}`);
  });
  return { manifest: JSON.parse(new TextDecoder().decode(buf)), manifest_sha256: await sha256Hex(buf) };
}

// Changed files only: compares the server's manifest hashes with the verified blobs on this device.
export async function checkUpdate(pack) {
  if (!pack.source || pack.source.kind !== 'url') return { canCheck: false };
  const { manifest, manifest_sha256 } = await fetchManifest(pack.source.base);
  const have = await store.verifiedOnDisk();
  const need = uniqueBySha(manifest.files.filter((f) => !have.has(f.sha256)));
  return { canCheck: true, manifest, manifest_sha256,
           same: manifest_sha256 === pack.manifest_sha256 && !need.length && !pack.pending,
           files: need.length, bytes: need.reduce((s, f) => s + f.size_bytes, 0), version: manifest.pack_version };
}

export function installFromServer(packBase, report) {
  return withJobGuards(async () => {
    report(0, 0, 'manifest.json');                   // the progress box and Cancel show from the first request
    const { manifest, manifest_sha256 } = await fetchManifest(packBase);
    const have = await store.verifiedOnDisk();
    const jobs = uniqueBySha(manifest.files.filter((f) => !have.has(f.sha256))).map((f) => ({
      path: f.path, size: f.size_bytes, sha256: f.sha256,
      src: { kind: 'url', url: packBase + '/' + f.path.split('/').map(encodeURIComponent).join('/') },
    }));
    const source = { kind: 'url', base: packBase };
    let failures;
    try { failures = await runAll(jobs, report); } catch (e) { await keepStopped(manifest, manifest_sha256, source); throw e; }
    const res = await recordInstall(manifest, manifest_sha256, source);
    return { ...res, failures };
  });
}

// ------------------------------------------------------------------------------------------------ online release

// packs.json from the viewer's own site (GitHub Pages; decisions 0014, 0031), or null when there is none (the LAN
// server, an old site).
export async function listRelease(url = './packs.json') {
  let r;
  try { r = await fetch(url, { cache: 'no-store' }); } catch (e) { return null; }
  if (!r.ok) return null;
  const idx = await r.json().catch(() => null);
  return idx && idx.format === 'gisnav-release-v1' && Array.isArray(idx.packs) ? idx : null;
}

export const volumeUrl = (idx, v) => `${idx.proxy}/${encodeURIComponent(idx.tag)}/${encodeURIComponent(v.name)}`;

function fetchRange(url, offset, size, what) {
  const z = offset + size - 1;
  return fetchBody(url, { headers: { Range: `bytes=${offset}-${z}` }, cache: 'no-store' }, what, (r) => {
    const cr = r.headers.get('Content-Range') || '';
    if (r.status !== 206 || !cr.startsWith(`bytes ${offset}-${z}/`)) {
      if (r.body) r.body.cancel().catch(() => {});
      throw new Error(`${what}: the download server did not return the requested byte range (HTTP ${r.status})`);
    }
  });
}

// Install or update a pack from the release: the manifest, then every file this device lacks, each as its byte range
// of a release volume through the proxy (packworker.js checks size and sha256). Interrupted downloads resume.
export function installFromRelease(idx, entry, report) {
  return withJobGuards(async () => {
    if (!idx.proxy) throw new Error('this release has no download proxy: use the volume links and Import from Files');
    report(0, 0, 'manifest.json');
    const [mv, mo, ms] = entry.manifest;
    const buf = await fetchRange(volumeUrl(idx, entry.volumes[mv]), mo, ms, 'manifest.json');
    const sha = await sha256Hex(buf);
    if (sha !== entry.manifest_sha256) throw new Error('manifest.json: sha256 differs from packs.json');
    const manifest = JSON.parse(decoder.decode(buf));
    const have = await store.verifiedOnDisk();
    const jobs = uniqueBySha(manifest.files.filter((f) => !have.has(f.sha256))).map((f) => {
      const loc = entry.files[f.path];
      if (!loc) throw new Error(`${f.path}: not listed in packs.json`);
      return { path: f.path, size: f.size_bytes, sha256: f.sha256,
               src: { kind: 'url', url: volumeUrl(idx, entry.volumes[loc[0]]), offset: loc[1] } };
    });
    const source = { kind: 'release', tag: idx.tag, pack: entry.id };
    let failures;
    try { failures = await runAll(jobs, report); } catch (e) { await keepStopped(manifest, sha, source); throw e; }
    const res = await recordInstall(manifest, sha, source);
    return { ...res, failures };
  });
}

// ------------------------------------------------------------------------------------------------ files

const decoder = new TextDecoder();
function tarString(u8, off, len) {
  const s = decoder.decode(u8.subarray(off, off + len));
  const z = s.indexOf('\0');
  return z >= 0 ? s.slice(0, z) : s;
}
function tarOctal(u8, off, len) {
  if (u8[off] & 0x80) {          // base-256 (GNU) for sizes over 8 GiB
    let n = 0;
    for (let i = off + 1; i < off + len; i++) n = n * 256 + u8[i];
    return n;
  }
  const s = tarString(u8, off, len).trim();
  return s ? parseInt(s, 8) : 0;
}

// Entries of a ustar/pax/GNU tar, read 512-byte headers at a time from the File (no full read).
export async function tarEntries(file) {
  const out = [];
  let pos = 0, longName = null, paxPath = null;
  while (pos + 512 <= file.size) {
    const h = new Uint8Array(await file.slice(pos, pos + 512).arrayBuffer());
    if (h.every((b) => b === 0)) break;
    let name = tarString(h, 0, 100);
    const prefix = tarString(h, 345, 155);
    if (prefix && decoder.decode(h.subarray(257, 262)) === 'ustar') name = prefix + '/' + name;
    const size = tarOctal(h, 124, 12);
    const type = String.fromCharCode(h[156] || 48);
    const data = pos + 512;
    if (type === 'L') {
      longName = tarString(new Uint8Array(await file.slice(data, data + size).arrayBuffer()), 0, size);
    } else if (type === 'x') {
      const txt = decoder.decode(await file.slice(data, data + size).arrayBuffer());
      const m = /\d+ path=([^\n]*)\n/.exec(txt);
      if (m) paxPath = m[1];
    } else {
      if (type === '0' || type === '\0' || type === '7') {
        out.push({ path: (paxPath || longName || name).replace(/^\.\//, ''), offset: data, size });
      }
      longName = null; paxPath = null;
    }
    pos = data + Math.ceil(size / 512) * 512;
  }
  return out;
}

// Picked files -> one pack. A manifest.json (picked, or inside a .tar) says what belongs to the pack; .pmtiles files
// match tiles/<name>; tar entries match by path. Files already on the device are skipped.
export function importFiles(fileList, report) {
  return withJobGuards(async () => {
    const files = [...fileList];
    let manifest = null, manifestBuf = null;
    const candidates = new Map();   // pack path -> {file, offset, size}
    for (const f of files) {
      const n = f.name.toLowerCase();
      if (n.endsWith('.tar')) {
        // Bundle entries use pack-relative paths (manifest.json first), as written by `gisnav bundle`.
        for (const e of await tarEntries(f)) {
          if (e.path === 'manifest.json') {
            const buf = await f.slice(e.offset, e.offset + e.size).arrayBuffer();
            if (!manifest) { manifest = JSON.parse(decoder.decode(buf)); manifestBuf = buf; }
          } else {
            candidates.set(e.path, { file: f, offset: e.offset, size: e.size });
          }
        }
      } else if (n.endsWith('.json')) {
        const buf = await f.arrayBuffer();
        const m = JSON.parse(decoder.decode(buf));
        if (m.pack_id && m.files) { manifest = m; manifestBuf = buf; }
      } else {
        candidates.set('tiles/' + f.name, { file: f, offset: 0, size: f.size });
      }
    }
    if (!manifest) throw new Error('no manifest.json among the picked files (pick the pack .tar, or its manifest.json too)');
    const prev = await store.getPack(manifest.pack_id);
    const have = await store.verifiedOnDisk();
    const jobs = [];
    const skipped = [];
    for (const f of uniqueBySha(manifest.files)) {
      if (have.has(f.sha256)) continue;
      const c = candidates.get(f.path);
      if (!c) { skipped.push(f.path); continue; }
      if (c.size !== f.size_bytes) throw new Error(`${f.path}: ${c.size} bytes, manifest says ${f.size_bytes}`);
      jobs.push({ path: f.path, size: f.size_bytes, sha256: f.sha256, src: { kind: 'file', file: c.file, offset: c.offset } });
    }
    const source = prev && prev.source && prev.source.kind === 'url' && prev.pack_version === manifest.pack_version
      ? prev.source : { kind: 'files' };
    const msha = await sha256Hex(manifestBuf);
    let failures;
    try { failures = await runAll(jobs, report); } catch (e) { await keepStopped(manifest, msha, source); throw e; }
    const res = await recordInstall(manifest, msha, source);
    return { ...res, failures, skipped };
  });
}

// ------------------------------------------------------------------------------------------------ verify

// Every file present with the right size, then one real tile read from each archive (header + a tile near the
// archive's centre). deep = also re-read every stored file and check its sha256 (minutes for GB packs).
// Returns a list of problems (empty = good).
export async function verifyPack(pack, deep = false, report = () => {}) {
  const problems = (await store.missingFiles(pack, true)).map((f) => `missing: ${f.path}`);
  if (problems.length) return problems;
  if (deep) {
    const all = uniqueBySha(pack.manifest.files);
    const total = all.reduce((s, f) => s + f.size_bytes, 0);
    let done = 0;
    for (const f of all) {
      try {
        await runJob({ path: f.path, size: f.size_bytes, sha256: f.sha256, src: { kind: 'rehash' } },
          (b) => report(done + b, total, f.path));
      } catch (e) {
        problems.push(e.message);
        await store.put('blobs', { sha256: f.sha256, size: f.size_bytes, verified: false });
      }
      done += f.size_bytes;
    }
    if (problems.length) return problems;
  }
  for (const f of pack.manifest.files.filter((x) => x.path.endsWith('.pmtiles'))) {
    try {
      const p = new pmtiles.PMTiles(new BlobSource('verify/' + f.sha256, f.sha256));
      const h = await p.getHeader();
      const z = Math.min(Math.max(h.centerZoom || h.minZoom, h.minZoom), h.maxZoom);
      const n = 2 ** z;
      const x = Math.floor((h.centerLon + 180) / 360 * n);
      const lat = h.centerLat * Math.PI / 180;
      const y = Math.floor((1 - Math.log(Math.tan(lat) + 1 / Math.cos(lat)) / Math.PI) / 2 * n);
      await p.getZxy(z, Math.min(n - 1, Math.max(0, x)), Math.min(n - 1, Math.max(0, y)));
    } catch (e) {
      problems.push(`${f.path}: ${e.message}`);
    }
  }
  return problems;
}

// pmtiles Source over a blob in OPFS: range reads are File.slice(), so tiles never touch the network or the service
// worker. A File snapshot can go stale (app suspended, storage process restarted): on a failed read, take a fresh
// File and retry once; if that fails too, report it so the viewer names the pack and offers fixes.
export class BlobSource {
  constructor(key, sha, onReadError) { this.key = key; this.sha = sha; this.onReadError = onReadError; }
  getKey() { return this.key; }
  async getBytes(offset, length) {
    try {
      const f = await store.blobFile(this.sha);
      return { data: await f.slice(offset, offset + length).arrayBuffer() };
    } catch (e1) {
      try {
        const f = await store.blobFile(this.sha, true);
        return { data: await f.slice(offset, offset + length).arrayBuffer() };
      } catch (e2) {
        if (this.onReadError) this.onReadError(e2);
        throw e2;
      }
    }
  }
}
