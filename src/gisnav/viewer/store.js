// On-device storage for the web viewer (docs/decisions/0011): packs live in the Origin Private File System (OPFS),
// the catalog in IndexedDB. Nothing here goes through the service worker.
//
// OPFS:      blobs/<sha256>          one file per distinct pack file (content-addressed, immutable once verified)
// IndexedDB: packs  {id, name, pack_version, manifest, manifest_sha256, source, installed, missing[], pending?}
//                   pending = a newer version whose download/import is not complete yet; the pack keeps using
//                   its complete manifest until pending has every file, then pending replaces it.
//            blobs  {sha256, size, verified}
//            kv     {k, v}           small settings (pack servers used, etc.)
//            tracks {id, ...}        web tracking (tracks.js)
//            points {id, track, t, lat, lon, acc, spd}
// A pack is usable when every file in its manifest has a verified blob. Updates download changed blobs first, then
// swap the pack record in one transaction, then drop blobs no pack references.

const DB_NAME = 'gisnav';
const DB_VERSION = 1;
let dbp = null;

export function db() {
  if (dbp) return dbp;
  dbp = new Promise((resolve, reject) => {
    const r = indexedDB.open(DB_NAME, DB_VERSION);
    r.onupgradeneeded = () => {
      const d = r.result;
      if (!d.objectStoreNames.contains('packs')) d.createObjectStore('packs', { keyPath: 'id' });
      if (!d.objectStoreNames.contains('blobs')) d.createObjectStore('blobs', { keyPath: 'sha256' });
      if (!d.objectStoreNames.contains('kv')) d.createObjectStore('kv', { keyPath: 'k' });
      if (!d.objectStoreNames.contains('tracks')) d.createObjectStore('tracks', { keyPath: 'id', autoIncrement: true });
      if (!d.objectStoreNames.contains('points')) {
        d.createObjectStore('points', { keyPath: 'id', autoIncrement: true }).createIndex('track', 'track');
      }
    };
    r.onsuccess = () => {
      const d = r.result;
      // WebKit can drop the connection while the app is suspended: reopen on next use.
      d.onclose = () => { dbp = null; };
      d.onversionchange = () => { d.close(); dbp = null; };
      resolve(d);
    };
    r.onerror = () => { dbp = null; reject(r.error); };
    r.onblocked = () => { dbp = null; reject(new Error('storage is open in an older copy of the viewer; close other tabs')); };
  });
  return dbp;
}

function req(r) {
  return new Promise((resolve, reject) => { r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error); });
}
export async function tx(stores, mode, fn, retried = false) {
  let d = await db();
  try {
    d.transaction(stores, mode).abort();   // probe: throws InvalidStateError if the connection was lost
  } catch (e) {
    if (retried) throw e;
    dbp = null;
    return tx(stores, mode, fn, true);
  }
  return new Promise((resolve, reject) => {
    const t = d.transaction(stores, mode);
    let out;
    Promise.resolve(fn(t)).then((v) => { out = v; }, (e) => { try { t.abort(); } catch (x) { /* already done */ } reject(e); });
    t.oncomplete = () => resolve(out);
    t.onerror = () => reject(t.error);
    t.onabort = () => reject(t.error || new Error('transaction aborted'));
  });
}
export const get = (store, key) => tx([store], 'readonly', (t) => req(t.objectStore(store).get(key)));
export const getAll = (store) => tx([store], 'readonly', (t) => req(t.objectStore(store).getAll()));
export const put = (store, value) => tx([store], 'readwrite', (t) => req(t.objectStore(store).put(value)));
export const del = (store, key) => tx([store], 'readwrite', (t) => req(t.objectStore(store).delete(key)));
export async function kvGet(k, dflt) { const r = await get('kv', k); return r ? r.v : dflt; }
export const kvSet = (k, v) => put('kv', { k, v });

// ------------------------------------------------------------------------------------------------ OPFS

export function opfsSupported() {
  return !!(navigator.storage && navigator.storage.getDirectory);
}
let blobDirP = null;
export function blobDir() {
  if (!blobDirP) {
    blobDirP = navigator.storage.getDirectory().then((root) => root.getDirectoryHandle('blobs', { create: true }));
    blobDirP.catch(() => { blobDirP = null; });
  }
  return blobDirP;
}
const fileCache = new Map();   // sha256 -> File (immutable blobs, so the snapshot stays valid)
export async function blobFile(sha, fresh = false) {
  let f = fresh ? null : fileCache.get(sha);
  if (f) return f;
  const h = await (await blobDir()).getFileHandle(sha);
  f = await h.getFile();
  fileCache.set(sha, f);
  return f;
}
export async function removeBlob(sha) {
  fileCache.delete(sha);
  try { await (await blobDir()).removeEntry(sha); } catch (e) { if (e.name !== 'NotFoundError') throw e; }
  await del('blobs', sha);
}

// ------------------------------------------------------------------------------------------------ packs

export const listPacks = () => getAll('packs');
export const getPack = (id) => get('packs', id);

// Verified blobs that are really on disk with their recorded size (the catalog alone can be stale).
export async function verifiedOnDisk() {
  const out = new Set();
  for (const b of await getAll('blobs')) {
    if (!b.verified) continue;
    try { if ((await blobFile(b.sha256, true)).size === b.size) out.add(b.sha256); } catch (e) { /* gone */ }
  }
  return out;
}

// Files of a manifest whose blob is not verified (or not present in OPFS with the right size).
export async function missingFiles(pack, checkDisk = false, manifest = pack.manifest) {
  const blobs = new Map((await getAll('blobs')).map((b) => [b.sha256, b]));
  const out = [];
  for (const f of manifest.files) {
    const b = blobs.get(f.sha256);
    let ok = b && b.verified && b.size === f.size_bytes;
    if (ok && checkDisk) {
      try { ok = (await blobFile(f.sha256, true)).size === f.size_bytes; } catch (e) { ok = false; }
    }
    if (!ok) out.push(f);
  }
  return out;
}

export function packFileIndex(pack) {
  return new Map(pack.manifest.files.map((f) => [f.path, f]));
}

// Delete blobs that no pack (or pending update) references. Never call while an install is running (its blobs are
// not referenced yet), nor before the map has switched to a new version (the old blobs are still being read).
export async function gcBlobs() {
  const keep = new Set();
  for (const p of await listPacks()) {
    for (const f of p.manifest.files) keep.add(f.sha256);
    if (p.pending) for (const f of p.pending.manifest.files) keep.add(f.sha256);
  }
  let freed = 0;
  for (const b of await getAll('blobs')) if (!keep.has(b.sha256)) { await removeBlob(b.sha256); freed += b.size || 0; }
  // Files on disk with no catalog record (an install killed before it recorded them).
  const dir = await blobDir();
  if (dir.keys) {
    const known = new Set((await getAll('blobs')).map((b) => b.sha256));
    for await (const name of dir.keys()) if (!keep.has(name) && !known.has(name)) { await dir.removeEntry(name); }
  }
  return freed;
}

export async function deletePack(id) {
  await del('packs', id);
  return gcBlobs();
}

// ------------------------------------------------------------------------------------------------ quota

export async function persistence(request) {
  const s = navigator.storage;
  if (!s) return { persisted: false, supported: false };
  let persisted = s.persisted ? await s.persisted() : false;
  if (!persisted && request && s.persist) persisted = await s.persist();
  const est = s.estimate ? await s.estimate() : {};
  return { persisted, supported: !!s.persist, usage: est.usage, quota: est.quota };
}
