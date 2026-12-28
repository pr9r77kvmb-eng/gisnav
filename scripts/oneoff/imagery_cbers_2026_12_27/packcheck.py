"""The new Bahamas pack, folder and tar, against its manifest and against 0.1.28's tree: packcheck.py NEW_VERSION"""
import hashlib
import json
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

V = sys.argv[1]
P = Path("/data/gisnav/packs/bahamas")
O = Path("/data/gisnav/data/work/bahamas/packs-prev/bahamas-0.1.28")
T = Path(f"/data/gisnav/packs/_dist/bahamas-{V}/bahamas-{V}-1of1.tar")
MAY = {"tiles/imagery-cbers.pmtiles", "styles/day.json"}                 # what this change may add or alter
fine = True


def say(n, good, *a):
    global fine
    fine &= bool(good)
    print("PASS" if good else "FAIL", n, *a, flush=True)


def sha(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def tree(r):
    m = json.loads((r / "manifest.json").read_text())
    fs = {f["path"]: f for f in m["files"]}
    with ThreadPoolExecutor(3) as ex:
        s = dict(zip(fs, ex.map(lambda k: sha(r / k) if (r / k).exists() else None, fs)))
    bad = [k for k, f in fs.items() if s[k] != f["sha256"] or (r / k).stat().st_size != f["size_bytes"]]
    extra = [str(q.relative_to(r)) for q in r.rglob("*") if q.is_file() and str(q.relative_to(r)) not in fs and q.name != "manifest.json"]
    return m, fs, s, bad, extra


def strip(x):
    return {k: strip(v) for k, v in x.items() if k not in ("roles_s", "seconds")} if isinstance(x, dict) else x


m, fs, s, bad, extra = tree(P)
mo, fo, so, bo, eo = tree(O)
say("folder equals its manifest", m["pack_version"] == V and not bad and not extra, len(fs), "files", sum(f["size_bytes"] for f in fs.values()), "bytes", bad, extra)
say("0.1.28 equals its manifest", mo["pack_version"] == "0.1.28" and not bo and not eo, len(fo), "files", bo, eo)
ch = {k for k in fs if s[k] != so.get(k)}
say("only the new layer and the style differ", ch == MAY and set(fs) - set(fo) == {"tiles/imagery-cbers.pmtiles"} and not set(fo) - set(fs),
    [(k, fs[k]["size_bytes"], "new" if k not in fo else "changed") for k in sorted(ch)], "gone", sorted(set(fo) - set(fs)), "a phone fetches", sum(fs[k]["size_bytes"] for k in ch))
r = [k for k in fs if k.startswith("routing/")]
say("routing files byte-equal", r and all((P / k).read_bytes() == (O / k).read_bytes() for k in r), len(r))
say("routing part of the manifest equal", strip(m["routing"]) == strip(mo["routing"]))
lay = lambda q: {x["id"]: x for x in q["layers"]}                                                              # noqa: E731
say("all other layer entries equal", {k: v for k, v in lay(m).items() if k != "imagery-cbers"} == lay(mo))
a, b = (json.loads((q / "styles/day.json").read_text()) for q in (P, O))
# main's roads task (#1175) named one more land class in the style; the Bahamas pack has no such area
b = json.loads(json.dumps(b).replace('"park"]', '"park", "reservation"]')) if '"park", "reservation"]' in json.dumps(a) else b
say("style equal but for the new layer and the land class 'reservation' (#1175)", [x for x in a["layers"] if x["id"] != "imagery-cbers"] == b["layers"]
    and {k: v for k, v in a["sources"].items() if k != "imagery-cbers"} == b["sources"] and {k: v for k, v in a.items() if k not in ("layers", "sources", "metadata")} == {k: v for k, v in b.items() if k not in ("layers", "sources", "metadata")})
with tarfile.open(T, "r:") as t:
    d = {i.name: hashlib.file_digest(t.extractfile(i), "sha256").hexdigest() for i in t if i.isfile()}
say("tar equals the manifest", set(d) == set(fs) | {"manifest.json"} and all(d[k] == f["sha256"] for k, f in fs.items())
    and d["manifest.json"] == sha(P / "manifest.json"), len(d), "members")
old = Path("/data/gisnav/packs/_dist/bahamas-0.1.28/bahamas-0.1.28-1of1.tar").stat().st_size
say("tar under 2 GB (2,000,000,000)", T.stat().st_size < 2_000_000_000, T.stat().st_size, "bytes, 0.1.28 was", old, "sha256", sha(T))
print("ALL", "PASS" if fine else "FAIL")
