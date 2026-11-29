// Dedicated worker: copies one pack file into OPFS (blobs/<sha256>) while hashing it, then checks size and sha256.
// Sources: {kind: 'url', url} (resumes a partial blob with a Range request) or {kind: 'file', file, offset}
// (a File from the picker, optionally an entry inside a .tar). Never holds a whole file in memory.
importScripts('vendor/js-sha256/sha256.min.js');

const CHUNK = 4 << 20;
const jobs = new Map();   // id -> AbortController
let dirP = null;
const dir = () => (dirP ||= navigator.storage.getDirectory().then((r) => r.getDirectoryHandle('blobs', { create: true })));

self.onmessage = (e) => {
  const m = e.data;
  if (m.cancel != null) { const c = jobs.get(m.cancel); if (c) c.abort(); return; }
  const ctl = new AbortController();
  jobs.set(m.id, ctl);
  copy(m.id, m.job, ctl.signal).then(
    (r) => self.postMessage({ id: m.id, ok: true, ...r }),
    (err) => self.postMessage({ id: m.id, ok: false, error: (err && err.message) || String(err), name: err && err.name }),
  ).finally(() => jobs.delete(m.id));
};

function progress(id, done) { self.postMessage({ id, progress: done }); }

async function copy(id, job, signal) {
  const fh = await (await dir()).getFileHandle(job.sha256, { create: true });
  const h = await fh.createSyncAccessHandle();
  let pos = 0;
  let hash = sha256.create();
  let lastPost = 0;
  const tick = () => { const now = Date.now(); if (now - lastPost > 200) { lastPost = now; progress(id, pos); } };
  try {
    const have = await h.getSize();
    if (job.src.kind === 'url' && have > 0 && have <= job.size) {
      // Resume: hash what is already on disk, then ask only for the rest.
      const buf = new Uint8Array(CHUNK);
      while (pos < have) {
        const n = await h.read(buf.subarray(0, Math.min(CHUNK, have - pos)), { at: pos });
        if (!n) break;
        hash.update(buf.subarray(0, n));
        pos += n;
        tick();
      }
    } else if (have) {
      await h.truncate(0);
    }
    if (job.src.kind === 'url') {
      if (pos < job.size) {
        const headers = pos ? { Range: `bytes=${pos}-` } : {};
        const r = await fetch(job.src.url, { headers, cache: 'no-store', signal });
        if (pos && r.status === 200) { await h.truncate(0); pos = 0; hash = sha256.create(); }
        else if (!r.ok) throw new Error(`HTTP ${r.status} for ${job.path}`);
        const reader = r.body.getReader();
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          if (pos + value.byteLength > job.size) throw new Error(`${job.path}: more bytes than the manifest lists`);
          await h.write(value, { at: pos });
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
        await h.write(u8, { at: pos });
        hash.update(u8);
        pos += u8.byteLength;
        tick();
      }
    }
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
