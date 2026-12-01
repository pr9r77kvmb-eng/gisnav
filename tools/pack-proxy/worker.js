// gisnav pack proxy (decision 0031): passes GitHub release downloads of this repository's data releases through with
// the CORS headers GitHub does not send, so the web viewer can download a pack straight into its storage.
//
//   GET <worker>/<tag>/<asset>   ->  https://github.com/<REPO>/releases/download/<tag>/<asset>
//
// Only this repository, only data-YYYY.MM tags, only .tar / .json assets: not an open proxy. Range requests pass
// through (the viewer asks for one pack file's byte range of a volume; resumes ask for the rest). Bodies are streamed,
// never buffered or cached here. Deploy: Cloudflare dashboard > Workers & Pages > Create > Worker, paste this file
// (docs/release-packs.md). Free plan: 100,000 requests a day; a pack install is about one request per pack file.

export const REPO = 'pr9r77kvmb-eng/gisnav';
const PATH_RE = /^\/(data-\d{4}\.\d{2}(?:\.\d+)?)\/([A-Za-z0-9._-]+\.(?:tar|json))$/;
const MAX_HOPS = 4;
const ALLOWED_HOSTS = /^(github\.com|objects\.githubusercontent\.com|release-assets\.githubusercontent\.com)$/;

const CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS',
  'Access-Control-Allow-Headers': 'Range',
  'Access-Control-Expose-Headers': 'Content-Length, Content-Range, Accept-Ranges, ETag',
  'Access-Control-Max-Age': '86400',
};
const PASS = ['Content-Type', 'Content-Length', 'Content-Range', 'Accept-Ranges', 'ETag', 'Last-Modified'];

function reply(status, text) {
  return new Response(text, { status, headers: { ...CORS, 'Content-Type': 'text/plain; charset=utf-8' } });
}

export async function handle(request, fetchImpl = fetch) {
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
  if (request.method !== 'GET' && request.method !== 'HEAD') return reply(405, 'GET, HEAD or OPTIONS only');
  const m = PATH_RE.exec(new URL(request.url).pathname);
  if (!m) return reply(404, 'expected /data-YYYY.MM/<asset>.tar or .json');
  let url = `https://github.com/${REPO}/releases/download/${m[1]}/${m[2]}`;
  /** @type {Record<string, string>} */
  const headers = {};
  const range = request.headers.get('Range');
  if (range) {
    if (!/^bytes=\d+-\d*$/.test(range)) return reply(416, 'one byte range only');
    headers.Range = range;
  }
  // Follow GitHub's redirect to its asset host by hand, so the Range header goes to the host that serves the bytes.
  for (let hop = 0; hop < MAX_HOPS; hop++) {
    const r = await fetchImpl(url, { method: request.method, headers, redirect: 'manual' });
    if (r.status >= 300 && r.status < 400 && r.headers.get('Location')) {
      const next = new URL(r.headers.get('Location'), url);
      if (next.protocol !== 'https:' || !ALLOWED_HOSTS.test(next.hostname)) return reply(502, 'unexpected redirect');
      url = next.href;
      continue;
    }
    const out = new Headers(CORS);
    for (const h of PASS) { const v = r.headers.get(h); if (v != null) out.set(h, v); }
    out.set('Cache-Control', 'no-store');
    return new Response(request.method === 'HEAD' ? null : r.body, { status: r.status, headers: out });
  }
  return reply(508, 'too many redirects');
}

export default { fetch: (request) => handle(request) };
