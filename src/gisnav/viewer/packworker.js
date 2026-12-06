// Dedicated worker: copies one pack file into OPFS (blobs/<sha256>) while hashing it, then checks size and sha256.
// Sources: {kind: 'url', url}, {kind: 'url', url, offset} (a byte range of a release volume) or {kind: 'file', file, offset} (a File from the picker, optionally an entry inside a
// .tar). Blobs are content-addressed, so bytes already on disk from an interrupted copy are a valid prefix whatever
// their source: both kinds resume after re-hashing that prefix (the final sha256 check catches anything wrong).
// {kind: 'rehash'} re-reads a stored blob and checks its sha256 (deep verify). Never holds a whole file in memory.
// Stall (critique 2026-12-05 finding 16): a url job that receives no bytes for job.stall_ms (default STALL_MS) is
// aborted with a StallError; {cancel: id} aborts a job (the Cancel button) with an AbortError. The bytes already on disk
// stay as a valid prefix for the next run.
importScripts('vendor/js-sha256/sha256.min.js');

const CHUNK = 4 << 20;
const STALL_MS = 60000;
const jobs = new Map();   // id -> AbortController
let dirP = null;
const dir = () => (dirP ||= navigator.storage.getDirectory().then((r) => r.getDirectoryHandle('blobs', { create: true })));

self.onmessage = (e) => {
  const m = e.data;
  if (m.cancel != null) { const c = jobs.get(m.cancel); if (c) c.abort(); return; }
  const ctl = new AbortController();
  jobs.set(m.id, ctl);
  (m.job.src.kind === 'rehash' ? rehash(m.id, m.job, ctl.signal) : copy(m.id, m.job, ctl)).then(
    (r) => self.postMessage({ id: m.id, ok: true, ...r }),
    (err) => self.postMessage({ id: m.id, ok: false, error: (err && err.message) || String(err), name: err && err.name }),
  ).finally(() => jobs.delete(m.id));
};

function progress(id, done) { self.postMessage({ id, progress: done }); }

async function writeAll(h, u8, at, path) {
  const n = await h.write(u8, { at });
  if (n !== u8.byteLength) {
    throw Object.assign(new Error(`${path}: short write (${n} of ${u8.byteLength} bytes); storage full?`),
      { name: 'QuotaExceededError' });
  }
}

// No bytes for `ms`: abort the job's fetch and say so. Re-armed on every chunk, stopped when the job ends.
function watchdog(ctl, ms) {
  let timer = 0, stalled = false;
  const arm = () => { clearTimeout(timer); timer = setTimeout(() => { stalled = true; ctl.abort(); }, ms); };
  return { arm, stop: () => clearTimeout(timer), stalled: () => stalled };
}

async function copy(id, job, ctl) {
  const signal = ctl.signal;
  const dog = watchdog(ctl, job.stall_ms || STALL_MS);
  try {
    return await copyInner(id, job, signal, dog);
  } catch (err) {
    if (dog.stalled()) {
      throw Object.assign(new Error(`${job.path}: no data for ${Math.round((job.stall_ms || STALL_MS) / 1000)} s`),
        { name: 'StallError' });
    }
    throw err;
  } finally { dog.stop(); }
}

async function copyInner(id, job, signal, dog) {
  const fh = await (await dir()).getFileHandle(job.sha256, { create: true });
  const h = await fh.createSyncAccessHandle();
  let pos = 0;
  let hash = sha256.create();
  let lastPost = 0;
  const tick = () => { const now = Date.now(); if (now - lastPost > 200) { lastPost = now; progress(id, pos); } };
  const restart = async () => { await h.truncate(0); pos = 0; hash = sha256.create(); };
  try {
    const have = await h.getSize();
    if (have > 0 && have <= job.size) {
      const buf = new Uint8Array(CHUNK);
      while (pos < have) {
        const n = await h.read(buf.subarray(0, Math.min(CHUNK, have - pos)), { at: pos });
        if (!n) break;
        hash.update(buf.subarray(0, n));
        pos += n;
        tick();
      }
      if (pos === job.size && hash.hex() !== job.sha256) await restart();   // complete but wrong: start again
      else if (pos === job.size) { progress(id, pos); return { bytes: pos, resumed: true }; }
    } else if (have) {
      await restart();
    }
    if (job.src.kind === 'url' && job.src.offset != null) {
      // One pack file inside a larger resource (a release volume, decision 0031): always an exact byte range.
      if (pos < job.size) {
        const a = job.src.offset + pos, z = job.src.offset + job.size - 1;
        dog.arm();
        const r = await fetch(job.src.url, { headers: { Range: `bytes=${a}-${z}` }, cache: 'no-store', signal });
        const cr = r.headers.get('Content-Range') || '';
        if (r.status !== 206 || !cr.startsWith(`bytes ${a}-${z}/`)) {
          if (r.body) r.body.cancel().catch(() => {});
          throw new Error(r.status === 206 || r.status === 200
            ? `${job.path}: the download server did not return the requested byte range (${cr || 'HTTP ' + r.status})`
            : `HTTP ${r.status} for ${job.path}`);
        }
        const reader = r.body.getReader();
        for (;;) {
          dog.arm();
          const { done, value } = await reader.read();
          if (done) break;
          if (pos + value.byteLength > job.size) { await restart(); throw new Error(`${job.path}: more bytes than the manifest lists`); }
          await writeAll(h, value, pos, job.path);
          hash.update(value);
          pos += value.byteLength;
          tick();
        }
      }
    } else if (job.src.kind === 'url') {
      if (pos < job.size) {
        const headers = pos ? { Range: `bytes=${pos}-` } : {};
        dog.arm();
        const r = await fetch(job.src.url, { headers, cache: 'no-store', signal });
        if (pos && r.status === 206) {
          const cr = r.headers.get('Content-Range') || '';
          if (!cr.startsWith(`bytes ${pos}-`)) {
            await restart();
            throw new Error(`${job.path}: server resumed at the wrong offset (${cr || 'no Content-Range'}); retry`);
          }
        } else if (pos && r.status === 200) {
          await restart();                     // server ignored Range: take the whole file
        } else if (!r.ok) {
          if (pos) await restart();            // e.g. 416: the partial blob cannot be resumed
          throw new Error(`HTTP ${r.status} for ${job.path}`);
        }
        const reader = r.body.getReader();
        for (;;) {
          dog.arm();
          const { done, value } = await reader.read();
          if (done) break;
          if (pos + value.byteLength > job.size) { await restart(); throw new Error(`${job.path}: more bytes than the manifest lists`); }
          await writeAll(h, value, pos, job.path);
          hash.update(value);
          pos += value.byteLength;
          tick();
        }
      }
    } else {
      const f = job.src.file, off = job.src.offset || 0;
      while (pos < job.size) {
        if (signal.aborted) throw new DOMException('cancelled', 'AbortError');
        const ab = await f.slice(off + pos, off + Math.min(job.size, pos + CHUNK)).arrayBuffer();
        if (!ab.byteLength) throw new Error(`${job.path}: file ends early`);
        const u8 = new Uint8Array(ab);
        await writeAll(h, u8, pos, job.path);
        hash.update(u8);
        pos += u8.byteLength;
        tick();
      }
    }
    dog.stop();
    await h.flush();
    const onDisk = await h.getSize();
    if (onDisk < pos) throw new Error(`${job.path}: ${onDisk} bytes on disk, ${pos} written`);
    await h.truncate(pos);
    await h.flush();
    if (pos !== job.size) throw new Error(`${job.path}: ${pos} bytes, manifest says ${job.size}`);
    const hex = hash.hex();
    if (hex !== job.sha256) { await h.truncate(0); throw new Error(`${job.path}: sha256 does not match the manifest`); }
    progress(id, pos);
    return { bytes: pos };
  } finally {
    await h.close();
  }
}

async function rehash(id, job, signal) {
  const fh = await (await dir()).getFileHandle(job.sha256);
  const f = await fh.getFile();
  if (f.size !== job.size) throw new Error(`${job.path}: ${f.size} bytes on disk, manifest says ${job.size}`);
  const hash = sha256.create();
  let pos = 0, lastPost = 0;
  while (pos < f.size) {
    if (signal.aborted) throw new DOMException('cancelled', 'AbortError');
    const u8 = new Uint8Array(await f.slice(pos, Math.min(f.size, pos + CHUNK)).arrayBuffer());
    hash.update(u8);
    pos += u8.byteLength;
    const now = Date.now();
    if (now - lastPost > 200) { lastPost = now; progress(id, pos); }
  }
  if (hash.hex() !== job.sha256) throw new Error(`${job.path}: stored copy is damaged (sha256 differs)`);
  progress(id, pos);
  return { bytes: pos };
}
